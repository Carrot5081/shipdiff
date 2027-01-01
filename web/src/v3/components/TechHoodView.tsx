/**
 * View B: Tech Hood — Deep-Space Glass 9-Tile Bento Laboratory Grid.
 * Clicking any tile FLIP-expands into its full interactive TechChapterModal.
 */

import { useEffect, useMemo, useRef } from 'react';
import type { BattleId, LoadedV3Bundle, TechTileId } from '../types';
import { FRESH16_FIXTURE_METADATA } from '../battles';
import type { LiveStreamState } from '../streamState';
import { computeDotLayout, type DotLayoutMode } from '../dotLayout';
import { findBestEmojiSample } from '../verifiers';
import { ArrowUpRightIcon, ShieldIcon } from './Icons';
import { TECH_CHAPTER_META } from './TechChapterModal';

interface TechHoodViewProps {
  battleId: BattleId;
  bundle: LoadedV3Bundle;
  liveStream: LiveStreamState | null;
  modalOpen: boolean;
  onOpenTile: (id: TechTileId, fromEl: HTMLElement | null) => void;
}

const TILE_ORDER: { id: TechTileId; cls: string }[] = [
  { id: 'hero', cls: 'tile-a' },
  { id: 'window', cls: 'tile-b' },
  { id: 'gate', cls: 'tile-c' },
  { id: 'proof', cls: 'tile-d' },
  { id: 'audit', cls: 'tile-e' },
  { id: 'agent', cls: 'tile-f' },
  { id: 'sql', cls: 'tile-g' },
  { id: 'redesign', cls: 'tile-h' },
  { id: 'ledger', cls: 'tile-i' },
];

export function TechHoodView({
  battleId,
  bundle,
  liveStream,
  modalOpen,
  onOpenTile,
}: TechHoodViewProps) {
  const heroCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const pulseRef = useRef<SVGCircleElement | null>(null);
  const modalOpenRef = useRef(modalOpen);
  modalOpenRef.current = modalOpen;

  const atoms = bundle.cohortAtoms.atoms;
  const emoji = useMemo(
    () => findBestEmojiSample(bundle.primaryReport.evidence_samples),
    [bundle.primaryReport.evidence_samples]
  );

  // Subtle ambient animation on Tile A dot matrix + Tile F agent pulse (paused when modal open)
  useEffect(() => {
    const canvas = heroCanvasRef.current;
    if (!canvas || atoms.length === 0) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const parent = canvas.parentElement;
    const w = Math.max(300, parent?.clientWidth || 620);
    const h = Math.max(200, (parent?.clientHeight || 320) - 64);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const modes: DotLayoutMode[] = ['surface', 'cohorts', 'split', 'time'];
    const layouts = modes.map((m) => computeDotLayout(atoms, m, w, h));
    const cx = new Float32Array(layouts[0].xs);
    const cy = new Float32Array(layouts[0].ys);
    let beatIdx = 0;
    let lastSwitch = performance.now();
    let pulsePhase = 0;
    let raf = 0;

    const targets = [
      { x: 53, y: 26 },
      { x: 266, y: 26 },
      { x: 160, y: 96 },
    ];

    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    const tick = (ts: number) => {
      if (!modalOpenRef.current) {
        if (!reduced && ts - lastSwitch > 2800) {
          lastSwitch = ts;
          beatIdx = (beatIdx + 1) % layouts.length;
        }
        const dst = layouts[beatIdx];
        ctx.clearRect(0, 0, w, h);
        const ease = reduced ? 1 : 0.09;
        for (let i = 0; i < atoms.length; i += 1) {
          cx[i] += (dst.xs[i] - cx[i]) * ease;
          cy[i] += (dst.ys[i] - cy[i]) * ease;
          ctx.fillStyle = dst.cols[i];
          const r = dst.rs[i];
          ctx.fillRect(cx[i] - r, cy[i] - r, r * 2, r * 2);
        }

        if (pulseRef.current && !reduced) {
          pulsePhase = (pulsePhase + 0.018) % 3;
          const idx = Math.floor(pulsePhase);
          const f = pulsePhase - idx;
          const ping = f < 0.5 ? f * 2 : (1 - f) * 2;
          const tg = targets[idx];
          pulseRef.current.setAttribute('cx', (160 + (tg.x - 160) * ping).toFixed(1));
          pulseRef.current.setAttribute('cy', (55 + (tg.y - 55) * ping).toFixed(1));
        }
      }
      if (!reduced) {
        raf = requestAnimationFrame(tick);
      }
    };

    tick(performance.now());
    return () => {
      if (raf) cancelAnimationFrame(raf);
    };
  }, [atoms]);

  const wins = bundle.captureWindows.windows;
  const us = wins.find((w) => w.market === 'US') ?? wins[0];
  const de = wins.find((w) => w.market === 'DE') ?? wins[1];
  const jp = wins.find((w) => w.market === 'JP') ?? wins[2];
  const maxSpan = jp?.span_days || 3980;
  const fr = FRESH16_FIXTURE_METADATA;
  const agg = bundle.primaryReport.aggregate;
  const bl = bundle.evalV3;
  const gr = bundle.gatesReport;

  const renderTileBody = (id: TechTileId) => {
    if (id === 'hero') {
      return (
        <div className="tile-viz">
          <canvas ref={heroCanvasRef} className="tile-hero-canvas" />
          <div className="tile-hero-metrics">
            <div>
              <div className="hero-stat-num" style={{ color: 'var(--coral)' }}>−12.3 pp</div>
              <div className="hero-stat-sub">表面低星 45.8% → 33.5% · 拆开后撤回庆功</div>
            </div>
            <div style={{ textAlign: 'right' }}>
              <div className="hero-stat-num" style={{ fontSize: 27, color: 'var(--sky)' }}>
                1.1% → 92.2%
              </div>
              <div className="hero-stat-sub">美区权重剧变 · 点击展开 5 拍形变</div>
            </div>
          </div>
        </div>
      );
    }

    if (id === 'window') {
      return (
        <>
          <div className="tile-viz">
            <div className="mini-bars">
              {[
                { label: 'US', span: us.span_days, color: 'var(--sky)', text: `${us.span_days} 天` },
                {
                  label: 'DE',
                  span: de.span_days,
                  color: 'var(--sage)',
                  text: `${(de.span_days / 365.25).toFixed(1)} 年`,
                },
                {
                  label: 'JP',
                  span: jp.span_days,
                  color: 'var(--amber)',
                  text: `${(jp.span_days / 365.25).toFixed(1)} 年`,
                },
              ].map((b) => (
                <div key={b.label} className="mini-bar-item">
                  <span style={{ color: b.color }}>{b.label}</span>
                  <div className="mini-bar-track">
                    <div
                      className="mini-bar-fill"
                      style={{
                        width: `${Math.max(4, (b.span / maxSpan) * 100).toFixed(1)}%`,
                        background: b.color,
                      }}
                    />
                  </div>
                  <span className="mini-bar-val">{b.text}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="tile-foot">早组 DE+JP 占 98.9%，晚组 US 占 92.2% —— 时间窗断层</div>
        </>
      );
    }

    if (id === 'gate') {
      return (
        <>
          <div className="tile-viz" style={{ justifyContent: 'center', gap: 10 }}>
            <div className="stamp-box">
              <ShieldIcon size={17} />
              <span>已撤回「改版有效」</span>
            </div>
            <div style={{ fontSize: 13, color: 'var(--ink-2)' }}>
              DE 切片反向升 <strong style={{ color: 'var(--coral)' }}>+5.1 pp</strong>（48.6% → 53.7%）
            </div>
          </div>
          <div className="tile-foot">点击输入任意总结话术，现场测试拦截</div>
        </>
      );
    }

    if (id === 'proof') {
      return (
        <>
          <div className="tile-viz" style={{ gap: 10 }}>
            <div className="emoji-preview">
              {emoji ? (
                <>
                  UTF-16 [{emoji.utf16Start}, {emoji.utf16End}) vs 码点 [{emoji.cpStart}, {emoji.cpEnd})
                  <br />
                  <span className="hl-ok">完整保留 👍</span> &nbsp;
                  <span className="hl-err">下标差 {emoji.diff} 位</span>
                </>
              ) : (
                'UTF-16 锚点 · 译文守恒 · 反注入测试'
              )}
            </div>
            <div style={{ fontSize: 12.5, color: 'var(--ink-2)' }}>
              另含译文守恒校验、伪造引文撞墙与指令注入隔离
            </div>
          </div>
          <div className="tile-foot">5 个可交互验钞实验室</div>
        </>
      );
    }

    if (id === 'audit') {
      const c = fr.conservation;
      return (
        <>
          <div className="tile-viz">
            <div className="eq-big">
              {c.N} = {c.A} + {c.U} + {c.D} + {c.E}
            </div>
            <div className="eq-sub">
              隔离 16 条新跑 · 抽审 {fr.audit.reviewedCount} 条（25% 随机对照）
            </div>
            <div className="fixture-tag">Fixture 契约演练 · 非真实模型成绩</div>
          </div>
          <div className="tile-foot">含同家族拒审试玩与 L2 历史审计统计</div>
        </>
      );
    }

    if (id === 'agent') {
      return (
        <>
          <div className="tile-viz">
            <svg viewBox="0 0 320 110" width="100%" height="106" style={{ overflow: 'visible' }}>
              <line x1="160" y1="55" x2="58" y2="28" stroke="rgba(255,255,255,0.16)" strokeWidth="1.5" />
              <line x1="160" y1="55" x2="262" y2="28" stroke="rgba(255,255,255,0.16)" strokeWidth="1.5" />
              <line x1="160" y1="55" x2="160" y2="96" stroke="rgba(255,255,255,0.16)" strokeWidth="1.5" />
              <circle ref={pulseRef} cx="160" cy="55" r="4.5" fill="#2997ff" />
              <rect x="118" y="39" width="84" height="32" rx="10" fill="rgba(41,151,255,0.22)" stroke="rgba(41,151,255,0.55)" />
              <text x="160" y="59" textAnchor="middle" fill="#fff" fontSize="11.5" fontWeight="600">Agent</text>
              <rect x="10" y="12" width="86" height="28" rx="8" fill="rgba(255,255,255,0.08)" />
              <text x="53" y="30" textAnchor="middle" fill="#d9e7ff" fontSize="10.5">get_stat</text>
              <rect x="218" y="12" width="96" height="28" rx="8" fill="rgba(255,255,255,0.08)" />
              <text x="266" y="30" textAnchor="middle" fill="#d9e7ff" fontSize="10.5">search_evidence</text>
              <rect x="112" y="84" width="96" height="24" rx="8" fill="rgba(48,209,88,0.16)" />
              <text x="160" y="100" textAnchor="middle" fill="#a8f5b9" fontSize="10.5">verify_quote</text>
            </svg>
          </div>
          <div className="tile-foot">
            上限 3 轮 / 4 次 / 15s · FastMCP {bundle.mcpTranscript.roundtrips.length} 轮实录
          </div>
        </>
      );
    }

    if (id === 'sql') {
      return (
        <>
          <div className="tile-viz">
            <div className="eq-big">
              {agg.early.k}/{agg.early.n} · {agg.late.k}/{agg.late.n}
            </div>
            <div className="eq-sub">
              WebCrypto SHA-256 核验 {bundle.integrity.filter((i) => i.verified === true).length}/{bundle.integrity.length} 份文件
            </div>
            <div style={{ marginTop: 10, fontFamily: 'var(--mono)', fontSize: 11, color: '#7cc4ff', opacity: 0.9 }}>
              SELECT SUM(CASE WHEN rating IN (1,2)…)
            </div>
          </div>
          <div className="tile-foot">点击对着 3,339 条原子数组当场重算</div>
        </>
      );
    }

    if (id === 'redesign') {
      return (
        <>
          <div className="tile-viz">
            <div style={{ background: 'rgba(245,245,247,0.95)', color: '#1d1d1f', borderRadius: 14, padding: '12px 14px', fontSize: 12.5 }}>
              <div style={{ fontWeight: 700, marginBottom: 4 }}>为什么已付费却不能导出？</div>
              <div style={{ color: '#6e6e73', fontSize: 11.5 }}>
                US 15.7.50 真实 1★ 原话 · 两态诊断与分流
              </div>
            </div>
          </div>
          <div className="tile-foot">点击展开两态弹窗与验证指标</div>
        </>
      );
    }

    return (
      <>
        <div className="tile-viz">
          <div className="eq-big">
            {gr.passed_tests}/{gr.total_tests}{' '}
            <span style={{ fontSize: 15, fontWeight: 560, color: 'var(--sage)' }}>实测通过</span>
          </div>
          <div className="eq-sub">
            {bl.human_blind_eval.dev_count + bl.human_blind_eval.blind_count} 封盲测卷已冻结 · 旧 F1 {bl.legacy_v2_retirement.old_reported_macro_f1} 退役
          </div>
          <div className="fixture-tag">
            commit {gr.git_commit} · {bundle.historicalAudit.l2_quarantine.mislabeled_quarantined_count} 条误标隔离
          </div>
        </div>
        <div className="tile-foot">展开查看 52 条门禁明细与历史排雷账本</div>
      </>
    );
  };

  return (
    <div className="dash-container">
      {/* Contextual engineering strip for non-Filmora / live SSE runs */}
      {battleId === 'capcut_vs_filmora' && (
        <div className="tech-context-banner glass">
          <div>
            <strong style={{ color: '#ffbf5e' }}>CapCut vs Filmora 工程快照：</strong>
            <span style={{ fontSize: 13, color: 'rgba(245,245,247,0.8)', marginLeft: 6 }}>
              检测到 {bundle.historicalAudit.capcut_vs_filmora.reversed_play_reply_timestamps} 条逆序时间戳熔断 SLA · 隔离 Wink {bundle.historicalAudit.capcut_vs_filmora.reference_wink_unreplied_low_star} 条 · 以下为完整 Filmora 9 大实验室
            </span>
          </div>
        </div>
      )}

      {battleId === 'dji_vs_insta360' && (
        <div className="tech-context-banner glass">
          <div>
            <strong style={{ color: '#82c6ff' }}>DJI vs Insta360 工程快照：</strong>
            <span style={{ fontSize: 13, color: 'rgba(245,245,247,0.8)', marginLeft: 6 }}>
              GitHub {bundle.historicalAudit.dji_vs_insta360.github_issues_count + bundle.historicalAudit.dji_vs_insta360.github_releases_count} 条独立轨道 · Play 未回复低星 {bundle.historicalAudit.dji_vs_insta360.insta360_play_unreplied_low_total} / 抽取 {bundle.historicalAudit.dji_vs_insta360.insta360_play_unreplied_low_extracted} 四口径分离
            </span>
          </div>
        </div>
      )}

      {battleId === 'live_run' && liveStream && (
        <div className="tech-context-banner glass">
          <div style={{ fontSize: 13 }}>
            <strong style={{ color: '#6ee78f' }}>本机实时 SSE 遥测：</strong>
            run_id <code>{liveStream.runId}</code> · 已处理事件 {liveStream.seenSeqs.length}（乱序{' '}
            {liveStream.outOfOrderCount} / 重复跳过 {liveStream.duplicateSeqCount} / 缺序{' '}
            {liveStream.missingSeqCount}）· verified {liveStream.verifiedItems.length} / rejected{' '}
            {liveStream.rejectedItems.length}
          </div>
        </div>
      )}

      <div className="bento-grid">
        {TILE_ORDER.map(({ id, cls }) => {
          const meta = TECH_CHAPTER_META[id];
          return (
            <button
              key={id}
              type="button"
              className={`tile glass ${cls}`}
              data-tile={id}
              onClick={(e) => onOpenTile(id, e.currentTarget)}
            >
              <div className="tile-head">
                <div>
                  <h3 className="tile-title">{meta.title}</h3>
                  <div className="tile-sub">{meta.subtitle}</div>
                </div>
                <span className="tile-open-hint">
                  <ArrowUpRightIcon size={14} />
                </span>
              </div>
              {renderTileBody(id)}
            </button>
          );
        })}
      </div>

      <footer className="dash-foot">
        ShipDiff V3 · 技术引擎盖视图 · 快照 {bundle.manifest.snapshot_id} · 计算耗时{' '}
        {bundle.manifest.measured_compute_ms ?? bundle.manifest.real_duration_ms} ms · 零外部 CDN
      </footer>
    </div>
  );
}
