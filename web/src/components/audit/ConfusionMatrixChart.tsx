import { useEffect, useRef } from 'react';
import { echarts, getEChartsTheme } from '../../lib/echarts';
import type { ThemeMode, UiLang } from '../../types/shipdiff';
import { getCategoryLabel } from '../../lib/format';

interface ConfusionMatrixChartProps {
  labels: string[];
  matrix: number[][];
  systemId: string;
  theme: ThemeMode;
  lang: UiLang;
}

export function ConfusionMatrixChart({
  labels,
  matrix,
  systemId,
  theme,
  lang,
}: ConfusionMatrixChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const isDark = theme === 'dark';
  const isZh = lang === 'zh';

  useEffect(() => {
    const el = containerRef.current;
    if (!el || labels.length === 0) return;

    const chart = echarts.init(el, undefined, { renderer: 'canvas' });
    const palette = getEChartsTheme(isDark);

    const shortLabels = labels.map((l) => getCategoryLabel(l, lang));
    const heatData: Array<[number, number, number]> = [];
    let maxVal = 1;

    for (let r = 0; r < matrix.length; r++) {
      for (let c = 0; c < (matrix[r]?.length ?? 0); c++) {
        const val = matrix[r][c] ?? 0;
        if (val > maxVal) maxVal = val;
        heatData.push([c, matrix.length - 1 - r, val]);
      }
    }

    const yLabels = shortLabels.slice().reverse();

    chart.setOption({
      animation: false,
      grid: { top: 14, right: 16, bottom: 78, left: 108 },
      tooltip: {
        position: 'top',
        backgroundColor: palette.tooltipBg,
        borderColor: palette.tooltipBorder,
        borderWidth: 1,
        textStyle: { color: palette.tooltipText, fontSize: 12 },
        formatter: (params: { data: [number, number, number] }) => {
          const [predIdx, revGoldIdx, count] = params.data;
          const goldIdx = matrix.length - 1 - revGoldIdx;
          return isZh
            ? `人工标准：${shortLabels[goldIdx]}<br/>模型预测：${shortLabels[predIdx]}<br/>样本数：${count}`
            : `Gold: ${shortLabels[goldIdx]}<br/>Predicted: ${shortLabels[predIdx]}<br/>Count: ${count}`;
        },
      },
      xAxis: {
        type: 'category',
        data: shortLabels,
        axisLine: { lineStyle: { color: palette.axisLine } },
        axisTick: { show: false },
        axisLabel: {
          color: palette.ink2,
          fontSize: 12,
          rotate: 28,
        },
      },
      yAxis: {
        type: 'category',
        data: yLabels,
        axisLine: { lineStyle: { color: palette.axisLine } },
        axisTick: { show: false },
        axisLabel: {
          color: palette.ink2,
          fontSize: 12,
        },
      },
      visualMap: {
        show: false,
        min: 0,
        max: maxVal,
        inRange: {
          color: palette.heatmapRange,
        },
      },
      series: [
        {
          type: 'heatmap',
          data: heatData,
          itemStyle: {
            borderColor: palette.heatmapBorder,
            borderWidth: 3,
            borderRadius: 6,
          },
          label: {
            show: true,
            fontSize: 12,
            fontWeight: 600,
            formatter: (params: { data: [number, number, number] }) =>
              params.data[2] > 0 ? String(params.data[2]) : '',
            color: (params: { data: [number, number, number] }) =>
              params.data[2] >= maxVal * 0.55
                ? palette.heatmapTextLight
                : palette.heatmapTextDark,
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
  }, [labels, matrix, isDark, lang, isZh]);

  return (
    <div>
      <p className="mb-3 text-[13px] text-[var(--apple-ink-2)]">
        {isZh
          ? `纵轴为人工标注标准分类，横轴为系统预测结果（${systemId}），对角线颜色越深代表一致度越高。`
          : `Rows show human-adjudicated labels; columns show predicted labels (${systemId}). Darker diagonals indicate stronger agreement.`}
      </p>
      <div ref={containerRef} className="h-[360px] w-full" />
    </div>
  );
}
