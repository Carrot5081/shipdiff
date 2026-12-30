import { useEffect, useRef } from 'react';
import { ArrowRight } from 'lucide-react';
import { echarts, getEChartsTheme } from '../../lib/echarts';
import type { JCurveData, ThemeMode, UiLang } from '../../types/shipdiff';
import { formatInt, formatPct } from '../../lib/format';

interface JCurveChartProps {
  data: JCurveData;
  theme: ThemeMode;
  lang: UiLang;
  onSelectRationalPain: () => void;
}

export function JCurveChart({
  data,
  theme,
  lang,
  onSelectRationalPain,
}: JCurveChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const isDark = theme === 'dark';
  const isZh = lang === 'zh';

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = echarts.init(el, undefined, { renderer: 'canvas' });
    const palette = getEChartsTheme(isDark);

    const ratings = [1, 2, 3, 4, 5];
    const map = new Map(data.overall.map((b) => [b.rating, b]));
    const values = ratings.map((r) => {
      const bucket = map.get(r) ?? { rating: r, count: 0, share: 0 };
      const color =
        r === 2 || r === 3
          ? palette.amber
          : r === 1
          ? palette.red
          : palette.blue;
      return {
        value: Number((bucket.share * 100).toFixed(1)),
        count: bucket.count,
        itemStyle: {
          color,
          opacity: r === 2 || r === 3 ? 1 : r === 1 ? 0.72 : 0.45,
          borderRadius: [8, 8, 2, 2],
        },
      };
    });

    chart.setOption({
      animationDuration: 260,
      grid: { top: 32, right: 16, bottom: 28, left: 42 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(110,110,115,0.06)' } },
        backgroundColor: palette.tooltipBg,
        borderColor: palette.tooltipBorder,
        borderWidth: 1,
        textStyle: { color: palette.tooltipText, fontSize: 12 },
        formatter: (params: Array<{ name: string; data: { value: number; count: number } }>) => {
          const item = params[0];
          if (!item) return '';
          return isZh
            ? `${item.name}<br/>占比：${item.data.value.toFixed(1)}%<br/>数量：${item.data.count} 条`
            : `${item.name}<br/>Share: ${item.data.value.toFixed(1)}%<br/>Count: ${item.data.count}`;
        },
      },
      xAxis: {
        type: 'category',
        data: ['1★', '2★', '3★', '4★', '5★'],
        axisLine: { lineStyle: { color: palette.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: palette.ink2, fontSize: 12, fontWeight: 500 },
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          color: palette.ink3,
          fontSize: 12,
          formatter: '{value}%',
        },
        splitLine: { lineStyle: { color: palette.splitLine } },
      },
      series: [
        {
          type: 'bar',
          barWidth: '50%',
          data: values,
          label: {
            show: true,
            position: 'top',
            formatter: '{c}%',
            color: palette.ink2,
            fontSize: 12,
            fontWeight: 500,
          },
          markArea: {
            silent: true,
            itemStyle: { color: palette.markAreaAmber, borderRadius: 8 },
            data: [[{ xAxis: '2★' }, { xAxis: '3★' }]],
          },
        },
      ],
    });

    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.dispose();
    };
  }, [data, isDark, isZh]);

  return (
    <section className="apple-card flex h-full flex-col p-6 sm:p-7">
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center rounded-full bg-[var(--apple-amber-bg)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--apple-amber)]">
          {isZh ? '2–3★ 理性金矿' : '2–3★ Rational Goldmine'}
        </span>
      </div>

      <h3 className="mt-3 text-[19px] font-semibold leading-snug tracking-tight text-[var(--apple-ink-1)]">
        {isZh
          ? `${formatPct(data.rational_pain_2_3_share)} 反馈集中在 2–3★ 理性吐槽`
          : `${formatPct(data.rational_pain_2_3_share)} sits in constructive 2–3★ reviews`}
      </h3>
      <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--apple-ink-2)]">
        {isZh
          ? '相比纯粹发泄情绪的 1★，中低星用户更容易给出具体场景与可改版建议。'
          : 'Compared to emotional 1★ rants, 2–3★ voices pinpoint concrete friction and actionable fixes.'}
      </p>

      <div ref={containerRef} className="mt-3 h-[220px] w-full flex-1" />

      <div className="mt-4 pt-2">
        <button
          type="button"
          onClick={onSelectRationalPain}
          className="inline-flex items-center gap-1.5 rounded-full bg-[var(--apple-amber-bg)] px-4 py-2 text-[13px] font-medium text-[var(--apple-amber)] transition-opacity hover:opacity-85 tabular-nums"
        >
          <span>
            {isZh
              ? `阅读这 ${formatInt(data.rational_pain_2_3_count)} 条理性吐槽`
              : `Read these ${formatInt(data.rational_pain_2_3_count)} constructive voices`}
          </span>
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </section>
  );
}
