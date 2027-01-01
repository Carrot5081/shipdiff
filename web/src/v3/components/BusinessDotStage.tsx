import { useEffect, useMemo, useRef, useState } from 'react';
import type { CohortAtomV3 } from '../types';
import { computeDotLayout, type DotLayoutMode } from '../dotLayout';
import { marketLabelZh } from '../verifiers';

interface BusinessDotStageProps {
  atoms: CohortAtomV3[];
}

interface StepDef {
  id: DotLayoutMode;
  label: string;
  caption: string;
}

const STEPS: StepDef[] = [
  {
    id: 'cohorts',
    label: '第 1 步：表面看降了（45.8% → 33.5%）',
    caption:
      '如果只看合并后的总账：旧版本组 380 条评论里低星占 45.8%，新版本组 1,081 条里低星占 33.5%，表面下降了 12.3 个百分点。看起来像是改版立功了。',
  },
  {
    id: 'split',
    label: '第 2 步：按地区拆开真相大反转',
    caption:
      '一旦把三个地区拆开：美国区评论从 4 条暴涨到 997 条（占比 1.1% → 92.2%），而德国区差评率其实从 48.6% 反涨到了 53.7%（+5.1 个百分点）！',
  },
  {
    id: 'time',
    label: '第 3 步：为什么会这样？时间断层揭秘',
    caption:
      '因为商店分页抓评论有数量上限：美国区流量太大，只抓到了最近 100 天的新版评论；德国抓到 2.3 年，日本抓到了 10.9 年前的老评论。新旧版本根本不是同一拨人在评价。',
  },
];

interface TooltipState {
  x: number;
  y: number;
  title: string;
  detail: string;
}

export function BusinessDotStage({ atoms }: BusinessDotStageProps) {
  const [stepId, setStepId] = useState<DotLayoutMode>('cohorts');
  const [tooltip, setTooltip] = useState<TooltipState | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const stepRef = useRef<DotLayoutMode>(stepId);
  const curPosRef = useRef<{ xs: Float32Array; ys: Float32Array } | null>(null);
  const sizeRef = useRef({ w: 960, h: 310 });

  stepRef.current = stepId;

  const activeStep = useMemo(
    () => STEPS.find((s) => s.id === stepId) ?? STEPS[0],
    [stepId]
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    const wrap = wrapRef.current;
    if (!canvas || !wrap || atoms.length === 0) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    const w = Math.max(360, wrap.clientWidth - 24);
    const h = 310;
    sizeRef.current = { w, h };

    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.width = `${w}px`;
    canvas.style.height = `${h}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const layouts: Record<string, ReturnType<typeof computeDotLayout>> = {
      cohorts: computeDotLayout(atoms, 'cohorts', w, h),
      split: computeDotLayout(atoms, 'split', w, h),
      time: computeDotLayout(atoms, 'time', w, h),
    };

    if (!curPosRef.current || curPosRef.current.xs.length !== atoms.length) {
      curPosRef.current = {
        xs: new Float32Array(layouts.cohorts.xs),
        ys: new Float32Array(layouts.cohorts.ys),
      };
    }

    let raf = 0;
    const n = atoms.length;

    const renderFrame = () => {
      const mode = stepRef.current;
      const dst = layouts[mode];
      const pos = curPosRef.current!;

      ctx.clearRect(0, 0, w, h);

      // Plain Chinese canvas labels (zero engineering jargon)
      ctx.fillStyle = 'rgba(245, 245, 247, 0.72)';
      ctx.font = '600 12px -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif';
      if (mode === 'cohorts') {
        ctx.fillText('旧版本组（380 条 · 低星 45.8%）', 28, 24);
        ctx.fillText('新版本组（1,081 条 · 低星 33.5%）', w * 0.36 + 18, 24);
        ctx.fillStyle = 'rgba(245, 245, 247, 0.42)';
        ctx.font = '11px -apple-system, "PingFang SC", sans-serif';
        ctx.fillText('未纳入比较的其它记录（1,878 条）', 28, h - 42);
      } else if (mode === 'split') {
        const uw = w - 40;
        const colW = (uw - 30) / 3;
        const labels = [
          '美国区（1.1% → 92.2%）',
          '德国区（差评反涨 +5.1%）',
          '日本区（新版仅 17 条）',
        ];
        labels.forEach((lbl, idx) => {
          ctx.fillStyle = idx === 1 ? '#ff9f9a' : 'rgba(245, 245, 247, 0.78)';
          ctx.fillText(lbl, 34 + idx * (colW + 10), 22);
        });
        ctx.fillStyle = 'rgba(245, 245, 247, 0.52)';
        ctx.fillText('旧', 12, h * 0.30);
        ctx.fillText('新', 12, h * 0.68);
      } else {
        const bandH = (h - 76) / 3;
        const lanes = [
          { lbl: '美国', color: '#6cb8ff' },
          { lbl: '德国', color: '#6ee78f' },
          { lbl: '日本', color: '#ffbf5e' },
        ];
        lanes.forEach((ln, idx) => {
          ctx.fillStyle = ln.color;
          ctx.fillText(ln.lbl, 12, 40 + idx * bandH + bandH * 0.5);
        });
        ctx.fillStyle = 'rgba(245, 245, 247, 0.5)';
        ctx.fillText('2016 年', 58, h - 8);
        ctx.fillText('2021 年', w * 0.5 - 12, h - 8);
        ctx.fillText('2026 年底（美国仅近 100 天）', w - 196, h - 8);
      }

      const ease = reduced ? 1 : 0.14;
      for (let i = 0; i < n; i += 1) {
        pos.xs[i] += (dst.xs[i] - pos.xs[i]) * ease;
        pos.ys[i] += (dst.ys[i] - pos.ys[i]) * ease;
        const r = dst.rs[i];
        ctx.fillStyle = dst.cols[i];
        ctx.fillRect(pos.xs[i] - r, pos.ys[i] - r, r * 2, r * 2);
      }

      if (!reduced) {
        raf = requestAnimationFrame(renderFrame);
      }
    };

    renderFrame();

    const handleMove = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      const pos = curPosRef.current;
      if (!pos) return;
      let best = -1;
      let bestDist2 = 12 * 12;
      for (let i = 0; i < n; i += 1) {
        const dx = pos.xs[i] - mx;
        const dy = pos.ys[i] - my;
        const d2 = dx * dx + dy * dy;
        if (d2 < bestDist2) {
          bestDist2 = d2;
          best = i;
        }
      }
      if (best < 0) {
        setTooltip(null);
        return;
      }
      const a = atoms[best];
      const grp =
        a.cohort === 'early'
          ? '旧版本组'
          : a.cohort === 'late'
            ? '新版本组'
            : '未纳入对比';
      setTooltip({
        x: e.clientX,
        y: e.clientY,
        title: `${marketLabelZh(a.market)} · ${a.rating}★ · ${a.version || '无版本号'}`,
        detail: `${grp} · ${a.created_day}`,
      });
    };

    const handleLeave = () => setTooltip(null);
    canvas.addEventListener('mousemove', handleMove);
    canvas.addEventListener('mouseleave', handleLeave);

    return () => {
      if (raf) cancelAnimationFrame(raf);
      canvas.removeEventListener('mousemove', handleMove);
      canvas.removeEventListener('mouseleave', handleLeave);
    };
  }, [atoms, stepId]);

  return (
    <div>
      <div className="biz-stage-tabs" role="tablist" aria-label="真相拆解三步图">
        {STEPS.map((st) => (
          <button
            key={st.id}
            type="button"
            role="tab"
            aria-selected={stepId === st.id}
            className={`biz-step-btn${stepId === st.id ? ' is-on' : ''}`}
            onClick={() => setStepId(st.id)}
          >
            {st.label}
          </button>
        ))}
      </div>

      <div className="biz-stage-frame" ref={wrapRef}>
        <canvas ref={canvasRef} className="biz-stage-canvas" />
      </div>

      <div className="biz-stage-caption">{activeStep.caption}</div>

      <div
        style={{
          marginTop: 8,
          display: 'flex',
          flexWrap: 'wrap',
          gap: 14,
          fontSize: 12,
          color: '#6e6e73',
        }}
      >
        <span>每个小方块代表 1 条真实评论（共 {atoms.length.toLocaleString('en-US')} 条）</span>
        <span style={{ color: '#c0392b' }}>● 珊瑚红：1–2 星差评</span>
        <span style={{ color: '#6e6e73' }}>● 浅灰蓝：3–5 星评价</span>
        <span>悬停圆点可查看地区、星级与日期</span>
      </div>

      {tooltip && (
        <div
          className="sd-tooltip"
          style={{
            left: Math.min(tooltip.x + 14, (typeof window !== 'undefined' ? window.innerWidth : 1200) - 240),
            top: Math.max(12, tooltip.y - 54),
          }}
        >
          <strong>{tooltip.title}</strong>
          <div>{tooltip.detail}</div>
        </div>
      )}
    </div>
  );
}
