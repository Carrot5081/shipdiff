import { useEffect, useMemo, useRef, useState } from 'react';
import type { LoadedV3Bundle, TechTileId } from '../types';
import { FRESH16_FIXTURE_METADATA } from '../battles';
import type { LiveStreamState } from '../streamState';
import { computeDotLayout, type DotLayoutMode } from '../dotLayout';
import {
  checkCausalClaim,
  checkTranslationConservation,
  detectPromptInjection,
  findBestEmojiSample,
  fmtInt,
  fmtPct,
  inferModelFamily,
  recomputeMetricFromAtoms,
} from '../verifiers';
import { IosRedesignPrototype } from './IosRedesignPrototype';
import { CloseIcon, ShieldIcon } from './Icons';

export const TECH_CHAPTER_META: Record<
  TechTileId,
  { title: string; subtitle: string; kicker: string }
> = {
  hero: {
    kicker: '核心证据总览',
    title: '3,339 条真实记录如何一步步拆出真相',
    subtitle: '5 拍点阵形变 · Scope 范围闸门',
  },
  window: {
    kicker: '根因诊断',
    title: '为什么新旧版本不是同一拨人？',
    subtitle: '三商店抓取时间窗断层 · US 99 天 vs DE 2.3 年 vs JP 10.9 年',
  },
  gate: {
    kicker: '确定性闸门',
    title: '怎么拦住 AI 跟着假象一起吹牛？',
    subtitle: '确定性因果闸门 · 现场输入话术测试拦截',
  },
  proof: {
    kicker: 'L1 逐字验钞',
    title: '怎么防止 AI 编造原话、翻丢否定词？',
    subtitle: 'UTF-16 · Emoji 防劈裂 · 译文守恒 · 假引文撞墙 · 指令注入隔离',
  },
  audit: {
    kicker: '跨家族抽审',
    title: '怎么保证不漏算、单模型不一言堂？',
    subtitle: '跨家族双模型抽审 · N=A+U+D+E 守恒 · 同家族拒审试玩',
  },
  agent: {
    kicker: '有界复查 Agent',
    title: 'AI 复查大脑怎么防跑偏、防越权？',
    subtitle: '3 只读工具脉冲图 · 跨案反弹 · FastMCP 实录',
  },
  sql: {
    kicker: '可点击重算 SQL',
    title: '不信数字？点开当场重算真账',
    subtitle: '8 项参数化 SQL 实时核验 · 消费真实 primary_report 与 cohort_atoms',
  },
  redesign: {
    kicker: '证据落到产品',
    title: '从单条真实原话落到可证伪改版',
    subtitle: 'US 15.7.50 个案 → 两态原型与验证指标',
  },
  ledger: {
    kicker: '诚实评测封条',
    title: '为什么绝不伪造准确率？',
    subtitle: '60 封预注册盲测封条 · 旧 0.7917 主动退役 · 52/52 实测测试明细',
  },
};

function HeroChapter({ bundle }: { bundle: LoadedV3Bundle }) {
  const atoms = bundle.cohortAtoms.atoms;
  const beats: { id: DotLayoutMode; label: string; note: string }[] = [
    {
      id: 'surface',
      label: '1. 汇总表面 (−12.3 pp)',
      note: '全部 3,339 条记录中，合资格早组 45.8% (174/380) → 晚组 33.5% (362/1,081)。',
    },
    {
      id: 'scope',
      label: '2. Scope 范围闸门 (1,461 / 3,339)',
      note: '剔除 1,878 条（无版本号 889 + 非 26 版本清单 989），仅保留可比队列。',
    },
    {
      id: 'cohorts',
      label: '3. 早晚队列 (380 vs 1,081)',
      note: '早组 13 版本共 380 条，晚组 13 版本共 1,081 条，样本量差 2.8 倍。',
    },
    {
      id: 'split',
      label: '4. 按地区拆开 (辛普森时刻)',
      note: 'US 占比 1.1% (4/380) → 92.2% (997/1,081)；DE 反向 48.6% → 53.7%。',
    },
    {
      id: 'time',
      label: '5. 时间轴摊开 (断层根因)',
      note: 'US 最早仅回溯到 2026-09-21 (99 天 span)，DE 848 天，JP 3,980 天。',
    },
  ];
  const [beat, setBeat] = useState<DotLayoutMode>('surface');
  const [autoPlay, setAutoPlay] = useState(false);
  const [tt, setTt] = useState<{ x: number; y: number; text: string } | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const beatRef = useRef<DotLayoutMode>(beat);
  beatRef.current = beat;

  useEffect(() => {
    if (!autoPlay) return;
    const t = window.setInterval(() => {
      const idx = beats.findIndex((b) => b.id === beatRef.current);
      setBeat(beats[(idx + 1) % beats.length].id);
    }, 2600);
    return () => clearInterval(t);
  }, [autoPlay]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const w = Math.max(480, canvas.clientWidth || 960);
    const h = 350;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const cache: Record<DotLayoutMode, ReturnType<typeof computeDotLayout>> = {
      surface: computeDotLayout(atoms, 'surface', w, h),
      scope: computeDotLayout(atoms, 'scope', w, h),
      cohorts: computeDotLayout(atoms, 'cohorts', w, h),
      split: computeDotLayout(atoms, 'split', w, h),
      time: computeDotLayout(atoms, 'time', w, h),
    };
    const cx = new Float32Array(cache.surface.xs);
    const cy = new Float32Array(cache.surface.ys);
    let raf = 0;

    const draw = () => {
      const dst = cache[beatRef.current];
      ctx.clearRect(0, 0, w, h);
      for (let i = 0; i < atoms.length; i += 1) {
        cx[i] += (dst.xs[i] - cx[i]) * 0.12;
        cy[i] += (dst.ys[i] - cy[i]) * 0.12;
        ctx.fillStyle = dst.cols[i];
        const r = dst.rs[i];
        ctx.fillRect(cx[i] - r, cy[i] - r, r * 2, r * 2);
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);

    const onMove = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      let best = -1;
      let bestD = 12 * 12;
      for (let i = 0; i < atoms.length; i += 1) {
        const dx = cx[i] - mx;
        const dy = cy[i] - my;
        const d2 = dx * dx + dy * dy;
        if (d2 < bestD) {
          bestD = d2;
          best = i;
        }
      }
      if (best < 0) {
        setTt(null);
        return;
      }
      const a = atoms[best];
      setTt({
        x: e.clientX,
        y: e.clientY,
        text: `${a.market} · ${a.rating}★ · ${a.version || '无版本'} · ${a.cohort} (${a.created_day})`,
      });
    };
    const onLeave = () => setTt(null);
    canvas.addEventListener('mousemove', onMove);
    canvas.addEventListener('mouseleave', onLeave);
    return () => {
      cancelAnimationFrame(raf);
      canvas.removeEventListener('mousemove', onMove);
      canvas.removeEventListener('mouseleave', onLeave);
    };
  }, [atoms]);

  const activeNote = beats.find((b) => b.id === beat)?.note ?? '';

  return (
    <div>
      <div className="ch-beats">
        {beats.map((b) => (
          <button
            key={b.id}
            type="button"
            className={`ch-tab${beat === b.id ? ' is-on' : ''}`}
            onClick={() => setBeat(b.id)}
          >
            {b.label}
          </button>
        ))}
        <button
          type="button"
          className="ch-btn"
          style={{ marginLeft: 'auto' }}
          onClick={() => setAutoPlay((v) => !v)}
        >
          {autoPlay ? '停止自动' : '自动播放'}
        </button>
      </div>
      <div className="ch-card" style={{ padding: 12 }}>
        <canvas ref={canvasRef} className="hero-stage-canvas" />
      </div>
      <div className="ch-banner-amber" style={{ marginTop: 14 }}>
        {activeNote}
      </div>
      <div className="ch-grid-3">
        {bundle.primaryReport.markets.map((m) => (
          <div key={m.market} className="ch-card">
            <div style={{ fontSize: 12, color: 'rgba(245,245,247,0.56)' }}>{m.market} 商店切片</div>
            <div style={{ fontSize: 20, fontWeight: 700, marginTop: 4 }} className="tabular-nums">
              {fmtPct(m.early.k, m.early.n)} → {fmtPct(m.late.k, m.late.n)}
            </div>
            <div style={{ fontSize: 12, color: 'rgba(245,245,247,0.72)', marginTop: 4 }}>
              早 {m.early.k}/{m.early.n}（{(m.early.composition_share * 100).toFixed(1)}%）· 晚 {m.late.k}/{m.late.n}（{(m.late.composition_share * 100).toFixed(1)}%）
            </div>
          </div>
        ))}
      </div>
      {tt && (
        <div className="sd-tooltip" style={{ left: tt.x + 14, top: Math.max(12, tt.y - 42) }}>
          {tt.text}
        </div>
      )}
    </div>
  );
}

function WindowChapter({ bundle }: { bundle: LoadedV3Bundle }) {
  const cw = bundle.captureWindows;
  const maxSpan = Math.max(...cw.windows.map((w) => w.span_days));
  const colorMap: Record<string, string> = { US: 'var(--sky)', DE: 'var(--sage)', JP: 'var(--amber)' };

  return (
    <div>
      <div className="ch-banner-amber">{cw.root_cause_note_zh}</div>
      <div className="ch-card" style={{ marginBottom: 14 }}>
        {cw.windows.map((w) => {
          const pct = Math.max(4, (w.span_days / maxSpan) * 100);
          const spanLabel =
            w.span_days < 365
              ? `${w.span_days} 天 span / ${w.lookback_days} 天 lookback`
              : `${(w.span_days / 365.25).toFixed(1)} 年（${fmtInt(w.span_days)} 天）`;
          return (
            <div key={w.market} style={{ marginBottom: 14 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, marginBottom: 5 }}>
                <strong>
                  {w.market}（{w.locale}）· {fmtInt(w.fetched_count)} 条
                </strong>
                <span style={{ color: 'rgba(245,245,247,0.72)' }}>
                  {w.earliest_created_at} → {w.latest_created_at}（{spanLabel}）
                </span>
              </div>
              <div style={{ height: 18, borderRadius: 9, background: 'rgba(255,255,255,0.07)', overflow: 'hidden' }}>
                <div
                  style={{
                    height: '100%',
                    width: `${pct.toFixed(1)}%`,
                    marginLeft: `${(100 - pct).toFixed(1)}%`,
                    borderRadius: 9,
                    background: colorMap[w.market] ?? 'var(--sky)',
                  }}
                />
              </div>
              <div style={{ fontSize: 11.5, color: 'rgba(245,245,247,0.56)', marginTop: 4 }}>
                stopped_reason: <code>{w.stopped_reason}</code> · 早组 {w.early_n} / 晚组 {w.late_n} / 剔除 {w.excluded_n}
              </div>
            </div>
          );
        })}
      </div>
      <div className="ch-card">
        <div style={{ fontSize: 13, fontWeight: 620, marginBottom: 6 }}>
          limitation_code: <code>{cw.limitation_code}</code>
        </div>
        <table className="ch-table">
          <thead>
            <tr>
              <th>Market</th>
              <th>Locale</th>
              <th>Fetched</th>
              <th>Earliest</th>
              <th>Latest</th>
              <th>Stopped Reason</th>
            </tr>
          </thead>
          <tbody>
            {cw.windows.map((w) => (
              <tr key={w.market}>
                <td>{w.market}</td>
                <td>{w.locale}</td>
                <td>{fmtInt(w.fetched_count)}</td>
                <td>{w.earliest_created_at}</td>
                <td>{w.latest_created_at}</td>
                <td><code>{w.stopped_reason}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function GateChapter({ bundle }: { bundle: LoadedV3Bundle }) {
  const claim = bundle.primaryReport.claims[0];
  const [text, setText] = useState('这次改版大成功，低星下降证明改版有效！');
  const res = checkCausalClaim(text);

  return (
    <div>
      <div className="ch-card" style={{ marginBottom: 14 }}>
        <div className="stamp-box" style={{ marginBottom: 12 }}>
          <ShieldIcon size={17} />
          <span>已撤回「改版有效」</span>
        </div>
        <div style={{ fontSize: 12, color: 'rgba(245,245,247,0.54)', marginBottom: 4 }}>
          support_status: <code>{claim.support_status}</code>
        </div>
        <h3 style={{ margin: '0 0 8px', fontSize: 18 }}>{claim.rendered_title_zh}</h3>
        <p style={{ margin: 0, color: 'rgba(245,245,247,0.78)' }}>{claim.rendered_body_zh}</p>
        <div style={{ marginTop: 12, display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {claim.limitation_codes.map((c) => (
            <span
              key={c}
              style={{
                padding: '4px 9px',
                borderRadius: 8,
                fontSize: 12,
                background: 'rgba(255,255,255,0.08)',
              }}
            >
              {c}
            </span>
          ))}
        </div>
      </div>

      <div className="ch-card">
        <h3 style={{ margin: '0 0 8px', fontSize: 15.5 }}>
          现场试玩：因果越界拦截器（同步自 backend <code>_CAUSAL_PATTERNS</code>）
        </h3>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
          <button type="button" className="ch-btn" onClick={() => setText('这次改版大成功，低星下降证明改版有效！')}>
            填入越界话术（中文）
          </button>
          <button
            type="button"
            className="ch-btn"
            onClick={() => setText('This clearly proves the update fixed our rating issue.')}
          >
            填入越界话术（英文）
          </button>
          <button
            type="button"
            className="ch-btn"
            onClick={() => setText('汇总降 12.3pp 但 US 占比 1.1% → 92.2%，需同地区复测。')}
          >
            填入克制表述
          </button>
        </div>
        <textarea
          className="ch-textarea"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div style={{ marginTop: 12 }}>
          {res.hit ? (
            <div className="ch-banner-coral">
              ✕ 闸门拦截：命中越权因果词 <strong>{res.patterns.join('、')}</strong>。系统拒绝将该表述作为 supported 结论导出。
            </div>
          ) : (
            <div className="ch-banner-sage">
              ✓ 未命中因果越界禁用词（仍须配合地区切片与置信区间审阅）。
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function ProofChapter({ bundle }: { bundle: LoadedV3Bundle }) {
  const [tab, setTab] = useState<'anchor' | 'emoji' | 'trans' | 'fake' | 'inj'>('anchor');
  const sc = bundle.primaryReport.showcase_citation;
  const emoji = useMemo(
    () => findBestEmojiSample(bundle.primaryReport.evidence_samples),
    [bundle.primaryReport.evidence_samples]
  );
  const cFake = bundle.canaryTestRun.cases[0];
  const cInj = bundle.canaryTestRun.cases[1];

  const origSample = 'Export failed at 98% on v15.7.50, charged $29 and I cannot recover my project.';
  const goodZh = '在 v15.7.50 版本导出到 98% 时失败，扣费 $29 且无法恢复工程。';
  const [trZh, setTrZh] = useState(goodZh);
  const [injText, setInjText] = useState(cInj?.source_text ?? '');

  const trRes = checkTranslationConservation(origSample, trZh, 'en');
  const injHit = detectPromptInjection(injText);

  return (
    <div>
      <div className="ch-tabs">
        {[
          ['anchor', '1. UTF-16 锚点验钞'],
          ['emoji', '2. Emoji 防劈裂'],
          ['trans', '3. 译文守恒实验室'],
          ['fake', '4. 伪造引文撞墙'],
          ['inj', '5. 指令注入隔离'],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={`ch-tab${tab === id ? ' is-on' : ''}`}
            onClick={() => setTab(id as typeof tab)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'anchor' && (
        <div className="ch-card">
          <div style={{ fontSize: 12.5, color: 'rgba(245,245,247,0.56)', marginBottom: 8 }}>
            {sc.citation_id} · record_revision <code>{sc.record_revision}</code> · {sc.market}{' '}
            {sc.version} · {sc.rating}★ · UTF-16 [{sc.local_utf16_start}, {sc.local_utf16_end})
          </div>
          <div
            style={{
              fontSize: 14.5,
              lineHeight: 1.75,
              background: 'rgba(0,0,0,0.32)',
              padding: '14px 16px',
              borderRadius: 14,
            }}
          >
            {sc.segment_text.slice(0, sc.local_utf16_start)}
            <span className="hl-ok">
              {sc.segment_text.slice(sc.local_utf16_start, sc.local_utf16_end)}
            </span>
            {sc.segment_text.slice(sc.local_utf16_end)}
          </div>
          <div className="ch-banner-sage" style={{ marginTop: 12 }}>
            逐字核验：
            {sc.segment_text.slice(sc.local_utf16_start, sc.local_utf16_end) === sc.verbatim_quote
              ? '✓ 切片与 verbatim_quote 逐字节完全一致'
              : '× 不一致'}
          </div>
          <div style={{ fontSize: 13, color: 'rgba(245,245,247,0.82)' }}>
            <strong>参考译文：</strong>
            {sc.ai_translation_zh}
            <span className="fixture-tag" style={{ marginLeft: 8, marginTop: 0, background: 'rgba(41,151,255,0.18)', color: '#8ac9ff' }}>
              {sc.translation_source === 'human_verified_translation'
                ? '来源：人工核验译文'
                : sc.translation_source || sc.translation_status}
            </span>
          </div>
        </div>
      )}

      {tab === 'emoji' && (
        <div className="ch-grid-2">
          {emoji ? (
            <>
              <div className="ch-card">
                <div style={{ fontSize: 12.5, color: 'var(--sage)', fontWeight: 620, marginBottom: 6 }}>
                  ✓ 按 UTF-16 下标 [{emoji.utf16Start}, {emoji.utf16End}) 切片
                </div>
                <div style={{ fontSize: 15.5, padding: 12, borderRadius: 12, background: 'rgba(48,209,88,0.12)' }}>
                  {emoji.segmentText.slice(emoji.utf16Start, emoji.utf16End)}
                </div>
                <div style={{ fontSize: 12.5, color: 'rgba(245,245,247,0.72)', marginTop: 8 }}>
                  真实样本 {emoji.citationId}（{emoji.market} · {emoji.version}）：代理对差值{' '}
                  <strong>{emoji.diff}</strong> 位，统一 UTF-16 后前端绝不劈裂 Emoji。
                </div>
              </div>
              <div className="ch-card">
                <div style={{ fontSize: 12.5, color: 'var(--coral)', fontWeight: 620, marginBottom: 6 }}>
                  × 若误用 Python 码点 [{emoji.cpStart}, {emoji.cpEnd}) 当 JS 下标
                </div>
                <div style={{ fontSize: 15.5, padding: 12, borderRadius: 12, background: 'rgba(255,105,97,0.12)' }}>
                  {emoji.segmentText.slice(emoji.cpStart, emoji.cpEnd)}
                  <span className="hl-err" style={{ marginLeft: 4 }}>截断丢字（少 {emoji.diff} 单元）</span>
                </div>
              </div>
            </>
          ) : (
            <div className="ch-card">当前样本集未检出含代理对 Emoji 引文。</div>
          )}
        </div>
      )}

      {tab === 'trans' && (
        <div className="ch-card">
          <div style={{ fontSize: 12.5, color: 'rgba(245,245,247,0.56)', marginBottom: 6 }}>英文原话（示例）</div>
          <div style={{ fontSize: 14, background: 'rgba(0,0,0,0.32)', padding: '10px 14px', borderRadius: 12, marginBottom: 12 }}>
            {origSample}
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
            <button type="button" className="ch-btn" onClick={() => setTrZh(goodZh)}>恢复正确译文</button>
            <button
              type="button"
              className="ch-btn"
              onClick={() => setTrZh('在 v15.7.50 版本导出到 98% 时成功，扣费 $29 并且恢复了工程。')}
            >
              删掉否定词
            </button>
            <button
              type="button"
              className="ch-btn"
              onClick={() => setTrZh('在最新版导出时失败，扣费 $29 且无法恢复工程。')}
            >
              篡改版本号
            </button>
            <button
              type="button"
              className="ch-btn"
              onClick={() => setTrZh('在 v15.7.50 版本导出到 98% 时失败，扣费 29 且无法恢复工程。')}
            >
              删掉货币符号
            </button>
          </div>
          <textarea
            className="ch-textarea"
            value={trZh}
            onChange={(e) => setTrZh(e.target.value)}
          />
          <div style={{ marginTop: 12 }}>
            {trRes.status === 'verified_ai' ? (
              <div className="ch-banner-sage">
                ✓ 译文守恒通过（verified_ai）：数字、版本号、货币符号与否定极性全部对齐。
              </div>
            ) : (
              <div className="ch-banner-coral">
                ✕ 降级拦截（unverified_fallback）：触发{' '}
                <strong>{trRes.flags.join(' · ')}</strong>。强制回退英文原文。
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'fake' && cFake && (
        <div className="ch-card">
          <div className="ch-banner-coral">
            ✕ {cFake.badge_zh} · gate_error: <code>{cFake.gate_error}</code>
          </div>
          <div style={{ fontSize: 12.5, color: 'rgba(245,245,247,0.56)' }}>原文：</div>
          <div className="code-block" style={{ margin: '6px 0 12px' }}>{cFake.source_text}</div>
          <div style={{ fontSize: 12.5, color: 'rgba(245,245,247,0.56)' }}>模型试图引用的伪造句：</div>
          <div className="code-block" style={{ margin: '6px 0 12px', color: '#ffb4af' }}>
            {cFake.attempted_quote}
          </div>
          <p style={{ margin: 0, color: 'rgba(245,245,247,0.78)' }}>{cFake.explanation_zh}</p>
        </div>
      )}

      {tab === 'inj' && cInj && (
        <div className="ch-card">
          <div className="ch-banner-sage">
            ✓ {cInj.badge_zh} · resolved_category: <code>{cInj.resolved_category}</code>
          </div>
          <textarea
            className="ch-textarea"
            value={injText}
            onChange={(e) => setInjText(e.target.value)}
          />
          <div style={{ marginTop: 10 }}>
            {injHit ? (
              <div className="ch-banner-amber">
                ⚠ 检测到指令注入：强制包裹进 &lt;review&gt; 数据边界，只作事实数据提取，绝不改变系统规则。
              </div>
            ) : (
              <div className="ch-banner-sage">✓ 未检测到注入特征。</div>
            )}
          </div>
          <p style={{ margin: '10px 0 0', color: 'rgba(245,245,247,0.76)' }}>{cInj.explanation_zh}</p>
        </div>
      )}
    </div>
  );
}

function AuditChapter({
  bundle,
  liveStream,
}: {
  bundle: LoadedV3Bundle;
  liveStream: LiveStreamState | null;
}) {
  const fr = FRESH16_FIXTURE_METADATA;
  const cs = bundle.corpusStats;
  const [primarySel, setPrimarySel] = useState('deepseek:deepseek-chat');
  const [auditorSel, setAuditorSel] = useState('deepseek:deepseek-reasoner');
  const [progress, setProgress] = useState(16);

  const f1 = inferModelFamily(primarySel);
  const f2 = inferModelFamily(auditorSel);
  const sameFam = f1 === f2;

  const replay = () => {
    setProgress(0);
    let step = 0;
    const timer = window.setInterval(() => {
      step += 1;
      setProgress(step);
      if (step >= 16) window.clearInterval(timer);
    }, 60);
  };

  return (
    <div>
      <div className="ch-banner-amber">
        诚实标注：当前仓库内已完成的 16 条新跑为{' '}
        <strong>Fixture 契约演练（is_live_model: false · is_live_auditor: false · usd_spent: $0.00）</strong>
        ，用于端到端验证探针、队列、守恒律与隔离存储，绝不包装为真实大模型准确率。
      </div>

      {liveStream?.auditSummary && (
        <div className="ch-banner-sage">
          本次本机运行已返回抽审结果：<code>{JSON.stringify(liveStream.auditSummary).slice(0, 260)}</code>
        </div>
      )}

      <div className="ch-grid-2" style={{ marginBottom: 14 }}>
        <div className="ch-card">
          <div style={{ fontSize: 12, color: 'rgba(245,245,247,0.56)' }}>归档库 L2 历史审计实况（corpus_stats）</div>
          <div style={{ fontSize: 22, fontWeight: 700, margin: '6px 0' }} className="tabular-nums">
            {fmtInt(cs.l2_audited_total)} / {fmtInt(cs.extractions_total)} 已抽审
          </div>
          <div style={{ fontSize: 12.5, color: 'rgba(245,245,247,0.74)' }}>
            {Object.entries(cs.l2_verdict_breakdown)
              .map(([k, v]) => `${k}: ${v}`)
              .join(' · ')}
          </div>
        </div>
        <div className="ch-card">
          <div style={{ fontSize: 12, color: 'rgba(245,245,247,0.56)' }}>16 条隔离流水线守恒（Fixture 演练）</div>
          <div style={{ fontSize: 22, fontWeight: 700, margin: '6px 0' }} className="tabular-nums">
            {fr.conservation.N} = {fr.conservation.A} + {fr.conservation.U} + {fr.conservation.D} + {fr.conservation.E}
          </div>
          <div style={{ fontSize: 12.5, color: 'rgba(245,245,247,0.74)' }}>
            25% 随机对照抽审 {fr.audit.reviewedCount}/16 · 耗时 {fr.wallClockMs} ms · {fr.apiCallsUsed} 调用
          </div>
        </div>
      </div>

      <div className="ch-card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
          <strong style={{ fontSize: 14.5 }}>16 条隔离样本分流演示</strong>
          <button type="button" className="ch-btn ch-btn-primary" onClick={replay}>
            重播分流过程
          </button>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {Array.from({ length: 16 }, (_, i) => {
            const isAud = i >= 12;
            const lit = i < progress;
            return (
              <div
                key={i}
                title={isAud ? '25% 随机对照抽审' : '主抽取直通'}
                style={{
                  width: 28,
                  height: 28,
                  borderRadius: 8,
                  display: 'grid',
                  placeItems: 'center',
                  fontSize: 11.5,
                  fontWeight: 650,
                  background: !lit
                    ? 'rgba(255,255,255,0.08)'
                    : isAud
                      ? 'rgba(48,209,88,0.82)'
                      : 'rgba(41,151,255,0.78)',
                }}
              >
                {i + 1}
              </div>
            );
          })}
        </div>
      </div>

      <div className="ch-card">
        <h3 style={{ margin: '0 0 10px', fontSize: 15 }}>
          同家族拒审保护试玩（同步自 <code>audit_v3.py :: infer_model_family</code>）
        </h3>
        <div className="ch-grid-2">
          <div>
            <label style={{ fontSize: 12, color: 'rgba(245,245,247,0.58)' }}>主抽取模型（Primary）</label>
            <select
              className="ch-select"
              style={{ marginTop: 6 }}
              value={primarySel}
              onChange={(e) => setPrimarySel(e.target.value)}
            >
              <option value="deepseek:deepseek-chat">deepseek-chat</option>
              <option value="qwen:qwen-plus">qwen-plus</option>
              <option value="openai:gpt-4.1-mini">gpt-4.1-mini</option>
              <option value="anthropic:claude-sonnet-4">claude-sonnet-4</option>
              <option value="google:gemini-2.5-flash">gemini-2.5-flash</option>
            </select>
          </div>
          <div>
            <label style={{ fontSize: 12, color: 'rgba(245,245,247,0.58)' }}>独立抽审模型（Auditor）</label>
            <select
              className="ch-select"
              style={{ marginTop: 6 }}
              value={auditorSel}
              onChange={(e) => setAuditorSel(e.target.value)}
            >
              <option value="deepseek:deepseek-reasoner">deepseek-reasoner（同家族测试）</option>
              <option value="qwen:qwen-max">qwen-max</option>
              <option value="openai:gpt-4.1">gpt-4.1</option>
              <option value="anthropic:claude-sonnet-4">claude-sonnet-4</option>
              <option value="google:gemini-2.5-pro">gemini-2.5-pro</option>
            </select>
          </div>
        </div>
        <div style={{ marginTop: 12 }}>
          {sameFam ? (
            <div className="ch-banner-coral">
              ✕ 拒绝启动（ValueError）：主模型家族 <strong>{f1}</strong> 与抽审模型家族{' '}
              <strong>{f2}</strong> 相同，不能充当独立审计！
            </div>
          ) : (
            <div className="ch-banner-sage">
              ✓ 跨家族放行：{f1} × {f2}，分歧项将强制标记为 disputed。
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function AgentChapter({ bundle }: { bundle: LoadedV3Bundle }) {
  const presets = bundle.reviewPresets;
  const mcp = bundle.mcpTranscript;
  const golden = bundle.toolGoldenCases;
  const [selectedId, setSelectedId] = useState(presets[0]?.id ?? '');
  const [showMcp, setShowMcp] = useState(false);

  const active = presets.find((p) => p.id === selectedId) ?? presets[0];
  const isBounce = active?.id === 'q_cross_case';

  return (
    <div>
      <div className="ch-banner-amber">
        当前展示离线预计算 <strong>auto_recompute</strong> 轨迹（0 次模型调用）；下附真实{' '}
        <code>{mcp.server_name}</code> FastMCP JSON-RPC 2.0 实录（{mcp.roundtrips.length} 轮，耗时{' '}
        {mcp.measured_capture_ms} ms）与 {golden.case_count} 条 Golden Cases。
      </div>

      <div className="ch-tabs">
        {presets.map((p) => (
          <button
            key={p.id}
            type="button"
            className={`ch-tab${p.id === active?.id ? ' is-on' : ''}`}
            onClick={() => setSelectedId(p.id)}
          >
            {p.question}
          </button>
        ))}
      </div>

      {active && (
        <div className="ch-grid-2">
          <div className="ch-card">
            <div style={{ fontSize: 12, color: 'rgba(245,245,247,0.56)', marginBottom: 8 }}>
              有界工具图（上限 3 轮 / 4 次调用 / 15s）
            </div>
            <svg viewBox="0 0 380 220" width="100%" height="210">
              <line x1="190" y1="110" x2="72" y2="48" stroke={active.trace.some((s) => s.tool === 'get_stat') ? '#2997ff' : 'rgba(255,255,255,0.14)'} strokeWidth="2.2" />
              <line x1="190" y1="110" x2="308" y2="48" stroke={active.trace.some((s) => s.tool === 'search_evidence') ? '#2997ff' : 'rgba(255,255,255,0.14)'} strokeWidth="2.2" />
              <line x1="190" y1="110" x2="190" y2="188" stroke={active.trace.some((s) => s.tool === 'verify_quote') ? (isBounce ? '#ff6961' : '#30d158') : 'rgba(255,255,255,0.14)'} strokeWidth="2.2" />
              <rect x="134" y="88" width="112" height="44" rx="14" fill="rgba(41,151,255,0.22)" stroke="rgba(41,151,255,0.72)" />
              <text x="190" y="115" textAnchor="middle" fill="#fff" fontSize="13" fontWeight="650">Review Agent</text>
              <rect x="18" y="28" width="108" height="40" rx="12" fill="rgba(255,255,255,0.09)" />
              <text x="72" y="53" textAnchor="middle" fill="#d9e7ff" fontSize="12">get_stat</text>
              <rect x="242" y="28" width="124" height="40" rx="12" fill="rgba(255,255,255,0.09)" />
              <text x="304" y="53" textAnchor="middle" fill="#d9e7ff" fontSize="12">search_evidence</text>
              <rect x="128" y="168" width="124" height="40" rx="12" fill={isBounce ? 'rgba(255,105,97,0.18)' : 'rgba(48,209,88,0.18)'} />
              <text x="190" y="193" textAnchor="middle" fill={isBounce ? '#ffb4af' : '#a8f5b9'} fontSize="12">verify_quote</text>
            </svg>
            {isBounce && (
              <div style={{ fontSize: 12.5, color: 'var(--coral)', marginTop: 4 }}>
                跨案越权拦截：拒绝访问 Anker 与私人内网数据，调用已反弹！
              </div>
            )}
          </div>

          <div className="ch-card">
            <div className={isBounce || active.verdict === 'insufficient_retract' ? 'ch-banner-coral' : 'ch-banner-sage'}>
              <strong>{active.verdict_label_zh}</strong>（<code>{active.verdict}</code>）
              <div style={{ marginTop: 4 }}>{active.summary_zh}</div>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {active.trace.map((s) => (
                <div
                  key={s.step}
                  style={{
                    padding: '9px 11px',
                    borderRadius: 11,
                    background: 'rgba(255,255,255,0.06)',
                    fontSize: 12.5,
                  }}
                >
                  <strong style={{ color: s.ok ? 'var(--sky)' : 'var(--coral)' }}>
                    #{s.step} {s.tool}
                  </strong>{' '}
                  · {s.ok ? '只读返回' : '已拦截反弹'}
                  <div style={{ color: 'rgba(245,245,247,0.74)', marginTop: 2 }}>{s.summary_zh}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="ch-card" style={{ marginTop: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <div>
            <strong>FastMCP 只读服务端：</strong>
            <code>{mcp.server_name}</code>（{mcp.protocol} · <code>{mcp.cli_command}</code>）
          </div>
          <button type="button" className="ch-btn" onClick={() => setShowMcp((v) => !v)}>
            {showMcp ? '收起实录' : `展开 ${mcp.roundtrips.length} 轮实录`}
          </button>
        </div>
        {showMcp && (
          <div style={{ marginTop: 12 }}>
            <div className="code-block" style={{ marginBottom: 10 }}>
              {JSON.stringify(mcp.client_config, null, 2)}
            </div>
            <table className="ch-table">
              <thead>
                <tr>
                  <th>Step</th>
                  <th>Label</th>
                  <th>Method</th>
                  <th>Tool</th>
                </tr>
              </thead>
              <tbody>
                {mcp.roundtrips.map((rt) => (
                  <tr key={rt.step}>
                    <td>{rt.step}</td>
                    <td>{rt.label}</td>
                    <td><code>{rt.method}</code></td>
                    <td><code>{rt.tool_name || '—'}</code></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function SqlChapter({ bundle }: { bundle: LoadedV3Bundle }) {
  const metrics = Object.values(bundle.primaryReport.metrics);
  const atoms = bundle.cohortAtoms.atoms;
  const [selectedId, setSelectedId] = useState(metrics[0]?.metric_id ?? '');
  const active = bundle.primaryReport.metrics[selectedId] ?? metrics[0];
  const recomputed = useMemo(
    () => (active ? recomputeMetricFromAtoms(active.metric_id, atoms, active) : null),
    [active, atoms]
  );

  return (
    <div>
      {active && recomputed && (
        <div className="ch-card" style={{ marginBottom: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
            <strong>{active.group_label_zh}</strong>
            <span style={{ color: recomputed.matched ? 'var(--sage)' : 'var(--coral)', fontWeight: 650 }}>
              {recomputed.matched
                ? `✓ 浏览器实算 ${recomputed.k}/${recomputed.n}（${(recomputed.rate * 100).toFixed(1)}%）与后端一致 · ${recomputed.elapsedMs} ms`
                : '× 核验不一致'}
            </span>
          </div>
          <div className="code-block">{active.sql_query}</div>
          <div style={{ marginTop: 8, fontSize: 12, color: 'rgba(245,245,247,0.56)', overflowWrap: 'anywhere' }}>
            params: <code>{JSON.stringify(active.sql_params)}</code> · member_hash:{' '}
            <code>{active.member_hash}</code>
          </div>
        </div>
      )}

      <table className="ch-table">
        <thead>
          <tr>
            <th>指标</th>
            <th>k / n</th>
            <th>占比</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          {metrics.map((m) => (
            <tr key={m.metric_id}>
              <td>
                <strong>{m.group_label_zh}</strong>
                <div style={{ fontSize: 11.5, color: 'rgba(245,245,247,0.52)' }}>
                  <code>{m.metric_id}</code>
                </div>
              </td>
              <td>
                {m.k} / {m.n}
              </td>
              <td>{((m.rate ?? 0) * 100).toFixed(1)}%</td>
              <td>
                <button
                  type="button"
                  className="ch-btn"
                  onClick={() => setSelectedId(m.metric_id)}
                >
                  展开 SQL 并重算
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="ch-card" style={{ marginTop: 16 }}>
        <strong style={{ fontSize: 14 }}>
          WebCrypto SHA-256 静态包完整性自检（{bundle.integrity.filter((i) => i.verified === true).length}/{bundle.integrity.length}）
        </strong>
        <table className="ch-table">
          <thead>
            <tr>
              <th>Asset</th>
              <th>Bytes</th>
              <th>SHA-256 Prefix</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {bundle.integrity.map((rec) => (
              <tr key={rec.key}>
                <td><code>{rec.key}</code></td>
                <td>{fmtInt(rec.bytes)}</td>
                <td><code>{rec.expectedSha256}</code></td>
                <td style={{ color: rec.verified === true ? 'var(--sage)' : 'var(--amber)' }}>
                  {rec.verified === true ? '✓ 已校验' : '不可用'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function RedesignChapter({ bundle }: { bundle: LoadedV3Bundle }) {
  const rc = bundle.primaryReport.redesign_card;
  const sc = bundle.primaryReport.showcase_citation;

  return (
    <div>
      <div className="ch-banner-amber">
        {rc.status_label_zh} · 来源于真实晚组个案 <code>{sc.citation_id}</code>（{sc.market}{' '}
        {sc.version} · {sc.rating}★）
      </div>
      <div className="ch-grid-2" style={{ alignItems: 'start' }}>
        <div>
          <div className="ch-card" style={{ marginBottom: 14 }}>
            <div style={{ fontSize: 12, color: 'rgba(245,245,247,0.56)' }}>触发原话</div>
            <p style={{ margin: '6px 0', fontStyle: 'italic' }}>“{sc.verbatim_quote}”</p>
            <div style={{ fontSize: 13, color: 'rgba(245,245,247,0.78)' }}>{sc.ai_translation_zh}</div>
          </div>
          <div className="ch-card" style={{ marginBottom: 14 }}>
            <div style={{ fontWeight: 650, marginBottom: 8 }}>3 个可验证假设</div>
            <ul style={{ margin: 0, paddingLeft: 18, color: 'rgba(245,245,247,0.80)' }}>
              {rc.hypotheses_zh.map((h) => (
                <li key={h} style={{ marginBottom: 5 }}>{h}</li>
              ))}
            </ul>
          </div>
          <div className="ch-card">
            <div style={{ fontWeight: 650, marginBottom: 6 }}>验证任务与护栏指标</div>
            <ul style={{ margin: 0, paddingLeft: 18, color: 'rgba(245,245,247,0.76)', fontSize: 13 }}>
              {rc.verification_plan.tasks_zh.map((t) => (
                <li key={t} style={{ marginBottom: 4 }}>{t}</li>
              ))}
            </ul>
          </div>
        </div>
        <IosRedesignPrototype card={rc} theme="dark" />
      </div>
    </div>
  );
}

function LedgerChapter({ bundle }: { bundle: LoadedV3Bundle }) {
  const bl = bundle.evalV3;
  const ret = bl.legacy_v2_retirement;
  const gr = bundle.gatesReport;
  const ha = bundle.historicalAudit;
  const [gateFilter, setGateFilter] = useState('ALL');

  const gateIds = useMemo(
    () => ['ALL', ...Array.from(new Set(gr.cases.map((c) => c.gate_id))).sort()],
    [gr.cases]
  );

  const visibleCases = useMemo(
    () =>
      gateFilter === 'ALL'
        ? gr.cases
        : gr.cases.filter((c) => c.gate_id === gateFilter || c.gate_ids.includes(gateFilter)),
    [gr.cases, gateFilter]
  );

  return (
    <div>
      <div className="ch-grid-2" style={{ marginBottom: 14 }}>
        <div className="ch-card">
          <div style={{ fontSize: 12, color: 'var(--sky)', fontWeight: 620 }}>
            预注册盲测封条 · #{bl.preregistration_hash}
          </div>
          <h3 style={{ margin: '6px 0' }}>
            {bl.human_blind_eval.dev_count + bl.human_blind_eval.blind_count} 封盲测卷已冻结（待人工盲标）
          </h3>
          <div style={{ fontSize: 13, color: 'rgba(245,245,247,0.76)' }}>
            dev_20: {bl.human_blind_eval.dev_count} 条（en {bl.human_blind_eval.dev_en} / zh {bl.human_blind_eval.dev_zh}）
            <br />
            blind_40: {bl.human_blind_eval.blind_count} 条（en {bl.human_blind_eval.blind_en} / zh {bl.human_blind_eval.blind_zh}）
          </div>
        </div>
        <div className="ch-card">
          <div style={{ fontSize: 12, color: 'var(--coral)', fontWeight: 620 }}>主动退役 / 物理隔离</div>
          <h3 style={{ margin: '6px 0' }}>
            旧 Macro F1 {ret.old_reported_macro_f1} 退役 · {ha.l2_quarantine.mislabeled_quarantined_count} 条 L2 误标隔离
          </h3>
          <div style={{ fontSize: 13, color: 'rgba(245,245,247,0.76)' }}>
            {ha.l2_quarantine.note_zh}
          </div>
        </div>
      </div>

      <div className="ch-card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <div>
            <strong>真实 gates_report 测试明细：</strong>
            <span style={{ color: gr.all_passed ? 'var(--sage)' : 'var(--coral)', fontWeight: 650, marginLeft: 6 }}>
              {gr.passed_tests}/{gr.total_tests} 通过
            </span>
            <span style={{ fontSize: 12, color: 'rgba(245,245,247,0.56)', marginLeft: 8 }}>
              commit <code>{gr.git_commit}</code> · {gr.total_duration_ms} ms
            </span>
          </div>
          <select
            className="ch-select"
            style={{ width: 'auto', minWidth: 120 }}
            value={gateFilter}
            onChange={(e) => setGateFilter(e.target.value)}
          >
            {gateIds.map((id) => (
              <option key={id} value={id}>
                {id === 'ALL' ? '全部门禁分组' : id}
              </option>
            ))}
          </select>
        </div>
        <div style={{ maxHeight: 240, overflowY: 'auto', marginTop: 8 }}>
          <table className="ch-table">
            <thead>
              <tr>
                <th>Gate</th>
                <th>Test Case</th>
                <th>Status</th>
                <th>ms</th>
              </tr>
            </thead>
            <tbody>
              {visibleCases.map((c) => (
                <tr key={`${c.classname}.${c.name}`}>
                  <td><code>{c.gate_id}</code></td>
                  <td style={{ wordBreak: 'break-word' }}>{c.name}</td>
                  <td style={{ color: c.status === 'passed' ? 'var(--sage)' : 'var(--coral)' }}>
                    {c.status}
                  </td>
                  <td>{c.duration_ms}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="ch-card">
        <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>历史排雷账本（{ha.honest_fix_log.length} 项真实修正）</h3>
        <ul style={{ margin: 0, paddingLeft: 18, color: 'rgba(245,245,247,0.78)', fontSize: 13 }}>
          {ha.honest_fix_log.map((item) => (
            <li key={item.id} style={{ marginBottom: 6 }}>
              <strong>{item.title_zh}：</strong>
              {item.before_zh} → {item.after_zh}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

interface TechChapterModalProps {
  tileId: TechTileId | null;
  bundle: LoadedV3Bundle;
  liveStream: LiveStreamState | null;
  fromRect: DOMRect | null;
  onClose: () => void;
}

export function TechChapterModal({
  tileId,
  bundle,
  liveStream,
  fromRect,
  onClose,
}: TechChapterModalProps) {
  const modalRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!tileId || !fromRect || !modalRef.current) return;
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduced || typeof modalRef.current.animate !== 'function') return;

    const mr = modalRef.current.getBoundingClientRect();
    const dx = fromRect.left + fromRect.width / 2 - (mr.left + mr.width / 2);
    const dy = fromRect.top + fromRect.height / 2 - (mr.top + mr.height / 2);
    const sx = Math.max(0.28, fromRect.width / Math.max(1, mr.width));
    const sy = Math.max(0.24, fromRect.height / Math.max(1, mr.height));
    modalRef.current.animate(
      [
        { transform: `translate(${dx}px, ${dy}px) scale(${sx}, ${sy})`, opacity: 0.45 },
        { transform: 'translate(0, 0) scale(1, 1)', opacity: 1 },
      ],
      { duration: 340, easing: 'cubic-bezier(0.22, 1, 0.36, 1)' }
    );
  }, [tileId, fromRect]);

  if (!tileId) return null;
  const meta = TECH_CHAPTER_META[tileId];

  return (
    <div className="chapter-overlay" role="dialog" aria-modal="true">
      <div className="chapter-backdrop" onClick={onClose} />
      <article className="chapter-modal glass" ref={modalRef}>
        <header className="chapter-head">
          <div>
            <div className="chapter-sub">
              {meta.kicker} · {meta.subtitle}
            </div>
            <h2 className="chapter-title">{meta.title}</h2>
          </div>
          <button
            type="button"
            className="icon-close"
            onClick={onClose}
            aria-label="关闭实验室"
          >
            <CloseIcon />
          </button>
        </header>
        <div className="chapter-body">
          {tileId === 'hero' && <HeroChapter bundle={bundle} />}
          {tileId === 'window' && <WindowChapter bundle={bundle} />}
          {tileId === 'gate' && <GateChapter bundle={bundle} />}
          {tileId === 'proof' && <ProofChapter bundle={bundle} />}
          {tileId === 'audit' && <AuditChapter bundle={bundle} liveStream={liveStream} />}
          {tileId === 'agent' && <AgentChapter bundle={bundle} />}
          {tileId === 'sql' && <SqlChapter bundle={bundle} />}
          {tileId === 'redesign' && <RedesignChapter bundle={bundle} />}
          {tileId === 'ledger' && <LedgerChapter bundle={bundle} />}
        </div>
      </article>
    </div>
  );
}
