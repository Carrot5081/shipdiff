import { useMemo, useRef, useState } from 'react';
import type {
  CategoryId,
  DiscoverCandidate,
  DiscoverResponse,
  FrozenBattleId,
  LiveHealth,
  LiveTargetSpec,
  PlatformId,
  RunModeId,
} from '../types';
import type { FrozenBattleConfig } from '../battles';
import { discoverLiveTargets } from '../liveClient';
import { fmtInt, platformLabelZh } from '../verifiers';
import {
  ArrowUpIcon,
  BoltIcon,
  BrandMark,
  CheckIcon,
  GitHubIcon,
  LayersIcon,
  LockIcon,
  PlatformIcon,
  PlusIcon,
  SearchIcon,
  ShieldIcon,
} from './Icons';

const PLATFORM_LIST: { id: PlatformId; label: string }[] = [
  { id: 'google_play', label: 'Google Play' },
  { id: 'apple_rss', label: 'App Store' },
  { id: 'github_api', label: 'GitHub' },
];

const CATEGORIES: { id: CategoryId; label: string; topic: string }[] = [
  { id: 'cohort', label: '版本口碑复盘', topic: 'update version' },
  { id: 'paywall', label: '付费与导出卡点', topic: 'export paywall' },
  { id: 'stability', label: '崩溃与断连', topic: 'crash freeze' },
  { id: 'all_low', label: '差评全扫描', topic: '' },
];

interface LaunchpadStageProps {
  battles: FrozenBattleConfig[];
  liveHealth: LiveHealth | null;
  onStartOffline: (
    battleId: FrozenBattleId,
    platforms: PlatformId[],
    category: CategoryId,
    fromRect: DOMRect | null
  ) => void;
  onStartLive: (params: {
    companyQuery: string;
    targets: LiveTargetSpec[];
    focusTopic: string;
    mode: RunModeId;
    category: CategoryId;
    fromRect: DOMRect | null;
  }) => Promise<void>;
  onOpenSheet: (sheet: 'about' | 'local') => void;
}

function candidateKey(c: DiscoverCandidate): string {
  return `${c.platform}::${c.target_id}`;
}

export function LaunchpadStage({
  battles,
  liveHealth,
  onStartOffline,
  onStartLive,
  onOpenSheet,
}: LaunchpadStageProps) {
  const isLive = Boolean(liveHealth?.ok);
  const searchShellRef = useRef<HTMLDivElement | null>(null);

  const [query, setQuery] = useState('');
  const [selectedBattleId, setSelectedBattleId] = useState<FrozenBattleId>('filmora');
  const [presetLocked, setPresetLocked] = useState(true);
  const [platforms, setPlatforms] = useState<Record<PlatformId, boolean>>({
    google_play: true,
    apple_rss: true,
    github_api: false,
  });
  const [category, setCategory] = useState<CategoryId>('cohort');
  const [mode, setMode] = useState<RunModeId>(isLive ? 'fast_demo' : 'deep_audit');

  const [notice, setNotice] = useState<{ text: string; isInfo: boolean } | null>(null);
  const [discovering, setDiscovering] = useState(false);
  const [discoverRes, setDiscoverRes] = useState<DiscoverResponse | null>(null);
  const [pickedKeys, setPickedKeys] = useState<Record<string, boolean>>({});
  const [startingLive, setStartingLive] = useState(false);

  const activeBattle = useMemo(
    () => battles.find((b) => b.id === selectedBattleId) ?? battles[0],
    [battles, selectedBattleId]
  );

  const enabledPlatforms = useMemo(
    () => PLATFORM_LIST.map((p) => p.id).filter((pid) => platforms[pid]),
    [platforms]
  );

  const matchedBattleForQuery = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return activeBattle;
    return (
      battles.find(
        (b) =>
          b.title.toLowerCase().includes(q) ||
          b.id === q ||
          b.keywords.some((kw) => q.includes(kw.toLowerCase()))
      ) ?? null
    );
  }, [query, activeBattle, battles]);

  const handleSelectChip = (battle: FrozenBattleConfig) => {
    setSelectedBattleId(battle.id);
    setQuery(battle.title);
    setPresetLocked(true);
    setDiscoverRes(null);
    setNotice(null);
    setPlatforms({
      google_play: battle.platforms.google_play.available,
      apple_rss: battle.platforms.apple_rss.available,
      github_api: battle.platforms.github_api.available,
    });
    if (!isLive) {
      setMode('deep_audit');
    }
  };

  const togglePlatform = (pid: PlatformId) => {
    // In offline frozen preset mode, respect platform availability
    if (!isLive || presetLocked) {
      const meta = activeBattle.platforms[pid];
      if (!meta.available) {
        setNotice({ text: meta.noteZh, isInfo: true });
        return;
      }
    }
    const currentlyOn = platforms[pid];
    const onCount = PLATFORM_LIST.filter((p) => platforms[p.id]).length;
    if (currentlyOn && onCount <= 1) {
      setNotice({ text: '请至少保留一个数据平台。', isInfo: true });
      return;
    }
    setPlatforms((prev) => ({ ...prev, [pid]: !prev[pid] }));
    setNotice(null);
  };

  const runLiveDiscover = async (q: string) => {
    const plats = enabledPlatforms.length > 0 ? enabledPlatforms : (['google_play', 'apple_rss'] as PlatformId[]);
    setDiscovering(true);
    setNotice(null);
    try {
      const res = await discoverLiveTargets(q, plats);
      setDiscoverRes(res);
      // Pre-select the top match per platform for 1-second confirmation
      const nextPicked: Record<string, boolean> = {};
      const seenPlat = new Set<PlatformId>();
      for (const c of res.candidates) {
        if (!seenPlat.has(c.platform)) {
          seenPlat.add(c.platform);
          nextPicked[candidateKey(c)] = true;
        }
      }
      setPickedKeys(nextPicked);
      if (res.candidates.length === 0) {
        setNotice({
          text: `没有在所选平台找到「${q}」的公开条目，请换个英文名或勾选更多平台重试。`,
          isInfo: true,
        });
      }
    } catch (err) {
      setNotice({
        text: err instanceof Error ? err.message : '搜索候选失败，可改用下方冻结战局离线回放。',
        isInfo: false,
      });
    } finally {
      setDiscovering(false);
    }
  };

  const handleSubmit = () => {
    const rect = searchShellRef.current?.getBoundingClientRect() ?? null;
    const rawQ = query.trim();

    // If user clicked a frozen battle chip (and didn't edit text), launch offline replay smoothly
    if (presetLocked && (!rawQ || rawQ === activeBattle.title)) {
      if (!isLive && mode === 'fast_demo') {
        setNotice({
          text: '快速 Demo 实时采样需在本机启动服务（uv run shipdiff serve-v3）。请切回「深度全量」回放真实快照，或点击右上角查看部署步骤。',
          isInfo: true,
        });
        return;
      }
      const validPlats = PLATFORM_LIST.map((p) => p.id).filter(
        (pid) => activeBattle.platforms[pid].available && platforms[pid]
      );
      const finalPlats =
        validPlats.length > 0
          ? validPlats
          : PLATFORM_LIST.map((p) => p.id).filter((pid) => activeBattle.platforms[pid].available);
      onStartOffline(activeBattle.id, finalPlats, category, rect);
      return;
    }

    // If live engine is online and user typed a company/app query -> real /api/v3/discover!
    if (isLive && rawQ) {
      void runLiveDiscover(rawQ);
      return;
    }

    // Offline mode: match frozen battle or show helpful notice (never red error!)
    if (!matchedBattleForQuery) {
      setNotice({
        text: `离线作品集暂未收录「${rawQ}」。请点击下方 3 个真实战局之一，或在本机运行 serve-v3 实时调研任意竞品。`,
        isInfo: true,
      });
      return;
    }
    const validPlats = PLATFORM_LIST.map((p) => p.id).filter(
      (pid) => matchedBattleForQuery.platforms[pid].available && platforms[pid]
    );
    const finalPlats =
      validPlats.length > 0
        ? validPlats
        : PLATFORM_LIST.map((p) => p.id).filter(
            (pid) => matchedBattleForQuery.platforms[pid].available
          );
    onStartOffline(matchedBattleForQuery.id, finalPlats, category, rect);
  };

  const toggleCandidate = (c: DiscoverCandidate) => {
    const k = candidateKey(c);
    setPickedKeys((prev) => ({ ...prev, [k]: !prev[k] }));
  };

  const selectedCandidates = useMemo(() => {
    if (!discoverRes) return [];
    return discoverRes.candidates.filter((c) => pickedKeys[candidateKey(c)]);
  }, [discoverRes, pickedKeys]);

  const handleConfirmLive = async () => {
    if (!discoverRes || selectedCandidates.length === 0) return;
    setStartingLive(true);
    setNotice(null);
    const rect = searchShellRef.current?.getBoundingClientRect() ?? null;
    const catDef = CATEGORIES.find((c) => c.id === category) ?? CATEGORIES[0];
    try {
      await onStartLive({
        companyQuery: discoverRes.query,
        targets: selectedCandidates.map((c) => ({
          platform: c.platform,
          target_id: c.target_id,
          name: c.name,
          country: c.country ?? 'us',
          lang: c.lang ?? 'en',
        })),
        focusTopic: catDef.topic,
        mode,
        category,
        fromRect: rect,
      });
    } catch (err) {
      setNotice({
        text: err instanceof Error ? err.message : '启动实时调研失败。',
        isInfo: false,
      });
      setStartingLive(false);
    }
  };

  const groupedCandidates = useMemo(() => {
    if (!discoverRes) return [];
    const byPlat = new Map<PlatformId, DiscoverCandidate[]>();
    for (const c of discoverRes.candidates) {
      const list = byPlat.get(c.platform) ?? [];
      list.push(c);
      byPlat.set(c.platform, list);
    }
    return [...byPlat.entries()];
  }, [discoverRes]);

  const offlineSelectedCount = useMemo(() => {
    return PLATFORM_LIST.filter(
      (p) => activeBattle.platforms[p.id].available && platforms[p.id]
    ).reduce((acc, p) => acc + activeBattle.platforms[p.id].fetched, 0);
  }, [activeBattle, platforms]);

  return (
    <main className="sd-view view-launcher" aria-label="调研启动台">
      <header className="top-nav">
        <div className="brand-group">
          <button
            type="button"
            className="brand-lockup"
            onClick={() => {
              setDiscoverRes(null);
              setNotice(null);
            }}
          >
            <span className="brand-mark">
              <BrandMark size={21} />
            </span>
            <span className="brand-name">ShipDiff</span>
            <span className="brand-ver">V3</span>
          </button>

          <span
            className={`engine-pill ${isLive ? 'is-live' : 'is-offline'}`}
            title={
              isLive
                ? '已自动探测到本机实时服务 127.0.0.1:8787'
                : '当前为公网零费用离线作品集模式'
            }
          >
            <span className="engine-dot" />
            <span>{isLive ? '本机实时引擎已连接' : '离线作品集模式 · 零费用'}</span>
          </span>
        </div>

        <div className="top-nav-actions">
          <button type="button" className="nav-link" onClick={() => onOpenSheet('about')}>
            这是什么？
          </button>
          <button type="button" className="nav-cta" onClick={() => onOpenSheet('local')}>
            <GitHubIcon size={15} />
            <span>GitHub 开源 · 本机接入你的 AI</span>
          </button>
        </div>
      </header>

      <section className="launcher-center">
        <h1 className="launcher-title">
          把竞品差评，变成<span className="title-accent">可核验的证据</span>
        </h1>
        <p className="launcher-sub">
          {isLive
            ? '输入任意公司或应用（如大疆、安克、剪映、Filmora、拓竹）实时拉取公开原声，或点选下方真实战局'
            : '多平台真实快照 · 先看懂商业真相，再一键掀开技术引擎盖'}
        </p>

        {/* 64px Daylight Search Shell */}
        <div className="search-shell" ref={searchShellRef}>
          <span className="search-ico">
            <SearchIcon size={20} />
          </span>
          <input
            type="text"
            className="search-input"
            value={query}
            autoComplete="off"
            spellCheck={false}
            placeholder={
              isLive
                ? '输入任意公司或应用名搜索，如 Anker、DJI、剪映、Filmora…'
                : '输入想查看的战局，如 Filmora、CapCut、DJI…'
            }
            aria-label="输入竞品名称"
            onChange={(e) => {
              const v = e.target.value;
              setQuery(v);
              setPresetLocked(false);
              setDiscoverRes(null);
              setNotice(null);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                handleSubmit();
              } else if (e.key === 'Escape') {
                setDiscoverRes(null);
              }
            }}
          />
          <button
            type="button"
            className="search-go"
            disabled={discovering}
            aria-label={isLive && !presetLocked && query.trim() ? '搜索官方应用候选' : '开始调研'}
            title={isLive && !presetLocked && query.trim() ? '搜索官方候选' : '开始调研'}
            onClick={handleSubmit}
          >
            {discovering ? (
              <span style={{ fontSize: 12, fontWeight: 600 }}>…</span>
            ) : (
              <ArrowUpIcon size={20} />
            )}
          </button>
        </div>

        {/* Live 1-second official candidate confirmation popover */}
        {discoverRes && (
          <div className="discover-popover" role="region" aria-label="确认官方目标候选">
            <div className="discover-head">
              <div>
                <div className="discover-title">
                  找到「{discoverRes.query}」的公开官方候选（点选确认）
                </div>
                <div className="discover-sub">
                  已为每个平台默认预选首个匹配项，可勾选多个并一键启动
                </div>
              </div>
              <button
                type="button"
                className="btn-ghost-pill"
                style={{ padding: '4px 10px', fontSize: 12 }}
                onClick={() => setDiscoverRes(null)}
              >
                收起
              </button>
            </div>

            {groupedCandidates.map(([plat, list]) => (
              <div key={plat} className="discover-group">
                <div className="discover-group-label">
                  <PlatformIcon platform={plat} size={14} />
                  <span>{platformLabelZh(plat)}</span>
                  <span style={{ color: '#86868b', fontWeight: 400 }}>（{list.length} 项）</span>
                </div>
                <div className="discover-list">
                  {list.slice(0, 4).map((c) => {
                    const checked = Boolean(pickedKeys[candidateKey(c)]);
                    return (
                      <button
                        key={candidateKey(c)}
                        type="button"
                        className={`discover-item${checked ? ' is-checked' : ''}`}
                        onClick={() => toggleCandidate(c)}
                      >
                        <div className="discover-item-left">
                          <span className="discover-check">
                            {checked && <CheckIcon size={11} />}
                          </span>
                          <div style={{ minWidth: 0 }}>
                            <div className="discover-item-name">{c.name}</div>
                            <div className="discover-item-meta">
                              {c.developer || c.target_id} · {c.target_id}
                            </div>
                          </div>
                        </div>
                        <span className="discover-badge">
                          {typeof c.stars === 'number'
                            ? `★ ${fmtInt(c.stars)}`
                            : typeof c.rating === 'number'
                              ? `${c.rating.toFixed(1)} 分`
                              : '公开源'}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}

            {Object.entries(discoverRes.platform_status)
              .filter(([, st]) => !st.ok)
              .map(([plat, st]) => (
                <div
                  key={plat}
                  style={{ marginTop: 8, fontSize: 12, color: '#8a5100' }}
                >
                  {platformLabelZh(plat)} 暂未返回结果：{st.error || '超时'}
                </div>
              ))}

            <div className="discover-footer">
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {matchedBattleForQuery && (
                  <button
                    type="button"
                    className="btn-ghost-pill"
                    onClick={() => {
                      const rect = searchShellRef.current?.getBoundingClientRect() ?? null;
                      const valid = PLATFORM_LIST.map((p) => p.id).filter(
                        (pid) => matchedBattleForQuery.platforms[pid].available
                      );
                      onStartOffline(matchedBattleForQuery.id, valid, category, rect);
                    }}
                  >
                    改用「{matchedBattleForQuery.title}」冻结快照
                  </button>
                )}
              </div>
              <button
                type="button"
                className="btn-primary-pill"
                disabled={selectedCandidates.length === 0 || startingLive}
                onClick={() => void handleConfirmLive()}
              >
                <BoltIcon size={14} />
                <span>
                  {startingLive
                    ? '正在启动…'
                    : `确认并启动实时调研（${selectedCandidates.length} 个目标）`}
                </span>
              </button>
            </div>
          </div>
        )}

        {notice && (
          <div className={`launcher-notice${notice.isInfo ? ' is-info' : ''}`}>
            {notice.text}
          </div>
        )}

        {/* 3 Frozen Real Battle Chips */}
        <div className="battle-chips" aria-label="已冻结真实战局快捷入口">
          {battles.map((b) => {
            const selected = presetLocked && b.id === selectedBattleId;
            return (
              <button
                key={b.id}
                type="button"
                className={`battle-chip${selected ? ' is-selected' : ''}`}
                onClick={() => handleSelectChip(b)}
              >
                <span className="chip-dot" />
                <span>{b.title}</span>
              </button>
            );
          })}
        </div>

        {/* Parameter Control Card */}
        <div className="param-card">
          <div className="param-row">
            <span className="param-label">数据平台</span>
            <div className="param-controls">
              {PLATFORM_LIST.map((p) => {
                const availOffline = activeBattle.platforms[p.id].available;
                const lockedDisabled = (!isLive || presetLocked) && !availOffline;
                const on = platforms[p.id] && !lockedDisabled;
                return (
                  <button
                    key={p.id}
                    type="button"
                    aria-disabled={lockedDisabled}
                    className={`toggle-btn${on ? ' is-on' : ''}${lockedDisabled ? ' is-disabled' : ''}`}
                    title={
                      lockedDisabled
                        ? activeBattle.platforms[p.id].noteZh
                        : isLive && !presetLocked
                          ? `实时搜索并采集 ${p.label}`
                          : activeBattle.platforms[p.id].noteZh
                    }
                    onClick={() => togglePlatform(p.id)}
                  >
                    <PlatformIcon platform={p.id} size={15} />
                    <span>{p.label}</span>
                  </button>
                );
              })}
              <button
                type="button"
                className="toggle-btn is-disabled"
                aria-disabled="true"
                onClick={() =>
                  setNotice({
                    text: '目前真实接入 Google Play、App Store 与 GitHub 三个公开渠道；更多渠道拓展中。',
                    isInfo: true,
                  })
                }
              >
                <PlusIcon size={14} />
                <span>更多平台 · 拓展中</span>
              </button>
            </div>
          </div>

          <div className="param-row">
            <span className="param-label">调研类别</span>
            <div className="param-controls">
              {CATEGORIES.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className={`toggle-btn is-cat${category === c.id ? ' is-on' : ''}`}
                  onClick={() => setCategory(c.id)}
                >
                  {c.label}
                </button>
              ))}
            </div>
          </div>

          <div className="param-row">
            <span className="param-label">运行档位</span>
            <div className="param-controls">
              <div className="mode-seg" role="group" aria-label="运行档位切换">
                <button
                  type="button"
                  className={`mode-btn${mode === 'fast_demo' ? ' is-on' : ''}`}
                  onClick={() => {
                    setMode('fast_demo');
                    if (!isLive) {
                      setNotice({
                        text: '当前未连上本机引擎：快速 Demo 实时采样需在本机启动 uv run shipdiff serve-v3。切回「深度全量」可直接零费用回放真实快照。',
                        isInfo: true,
                      });
                    } else {
                      setNotice(null);
                    }
                  }}
                >
                  <BoltIcon size={14} />
                  <span>快速 Demo · ~100条 30秒</span>
                </button>
                <button
                  type="button"
                  className={`mode-btn${mode === 'deep_audit' ? ' is-on' : ''}`}
                  onClick={() => {
                    setMode('deep_audit');
                    setNotice(null);
                  }}
                >
                  <LayersIcon size={14} />
                  <span>深度全量</span>
                </button>
              </div>
            </div>
          </div>

          <div className="param-hint">
            {!isLive && mode === 'fast_demo' ? (
              <>
                <LockIcon size={14} />
                <span>离线作品集模式不发起实时抓取 · 点击上方「深度全量」或本机启动 serve-v3 体验实时采样</span>
              </>
            ) : isLive && !presetLocked ? (
              <>
                <ShieldIcon size={14} />
                <span>
                  本机实时引擎在线：点击回车搜索官方应用候选 ·{' '}
                  {liveHealth?.llm_keys_configured.any_live_llm
                    ? '已检测到大模型 Key'
                    : '未配置大模型 Key，将诚实走确定性规则分类 + 逐字核验（零费用）'}
                </span>
              </>
            ) : (
              <>
                <ShieldIcon size={14} />
                <span>
                  已选战局「{activeBattle.title}」· 真实冻结快照共 {fmtInt(offlineSelectedCount)} 条 · 直接点右侧箭头零费用启动
                </span>
              </>
            )}
          </div>
        </div>

        <footer className="launcher-foot">
          {isLive
            ? '本机回环引擎（127.0.0.1:8787）已就绪 · 公网版仍保持零游客费用离线回放 · 2026-12-30 快照'
            : '公网作品集离线回放 · 零外部 CDN / 零 Token 消耗 · 2026-12-30 真实快照'}
        </footer>
      </section>
    </main>
  );
}
