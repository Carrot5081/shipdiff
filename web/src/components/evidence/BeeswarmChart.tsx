import { useEffect, useRef } from 'react';
import { echarts, getEChartsTheme } from '../../lib/echarts';
import type { BeeswarmLane, EvidenceRecord, ThemeMode, UiLang, ViewMode } from '../../types/shipdiff';
import { pickBilingualText, pickLocalizedLabel } from '../../lib/compliance';
import { getCategoryLabel, getMarketLabel } from '../../lib/format';

interface BeeswarmChartProps {
  records: EvidenceRecord[];
  lanes: BeeswarmLane[];
  xMin: number;
  xMax: number;
  yMin: number;
  yMax: number;
  mode: ViewMode;
  lang: UiLang;
  theme: ThemeMode;
  selectedId: string | null;
  storyPredicate?: ((rec: EvidenceRecord) => boolean) | null;
  matchupId: string;
  onSelectRecord: (record: EvidenceRecord) => void;
}

function prefixVersionLane(
  rawLabel: string,
  lane: BeeswarmLane,
  matchupId: string,
  mode: ViewMode,
  lang: UiLang
): string {
  const compact = rawLabel.replace(/\s*\([^)]*\)/g, '').trim();
  // Already prefixed with · or space brand name
  if (compact.includes('·') || /^[A-Za-z\u4e00-\u9fff]{2,}\s+\d/.test(compact)) {
    return compact;
  }
  if (matchupId === 'capcut_vs_filmora' && /^\d+\.\d+/.test(compact)) {
    const isFilmora = lane.id.toLowerCase().includes('filmora') || compact.startsWith('15.') || compact.startsWith('14.') || compact.startsWith('13.');
    const prefix = isFilmora
      ? mode === 'real'
        ? 'Filmora'
        : lang === 'zh'
        ? '剪辑应用 B'
        : 'Editor B'
      : mode === 'real'
      ? 'CapCut'
      : lang === 'zh'
      ? '剪辑应用 A'
      : 'Editor A';
    return `${prefix} · ${compact}`;
  }
  return compact;
}

export function BeeswarmChart({
  records,
  lanes,
  xMin,
  xMax,
  yMin,
  yMax,
  mode,
  lang,
  theme,
  selectedId,
  storyPredicate,
  matchupId,
  onSelectRecord,
}: BeeswarmChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const onSelectRef = useRef(onSelectRecord);
  onSelectRef.current = onSelectRecord;

  const isDark = theme === 'dark';
  const isZh = lang === 'zh';

  // Filter out empty lanes while preserving original y index mapping for points
  const nonEmptyLanes = lanes
    .map((lane, origIdx) => ({ lane, origIdx }))
    .filter(({ lane }) => lane.count > 0 || records.some((r) => r.lane_id === lane.id));

  const activeLanes = nonEmptyLanes.length > 0 ? nonEmptyLanes : lanes.map((lane, origIdx) => ({ lane, origIdx }));
  const remapY = new Map<number, number>();
  activeLanes.forEach(({ origIdx }, newIdx) => remapY.set(origIdx, newIdx));

  const chartHeight = Math.max(440, activeLanes.length * 60 + 72);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = echarts.init(el, undefined, { renderer: 'canvas' });
    const palette = getEChartsTheme(isDark);

    const colorForRecord = (rec: EvidenceRecord): string => {
      if (rec.category === 'ABSTAIN') return palette.amber;
      if (rec.rating === 1) return palette.red;
      if (rec.rating === 2 || rec.rating === 3) return palette.amber;
      if (rec.rating === 4) return palette.blue;
      if (rec.rating === 5) return palette.green;
      return palette.blue;
    };

    const hasStory = typeof storyPredicate === 'function';

    const seriesData = records.map((r) => {
      const isSelected = r.record_id === selectedId;
      const matchesStory = hasStory ? storyPredicate(r) : true;
      const baseY = Math.round(r.beeswarm_y);
      const offsetY = r.beeswarm_y - baseY;
      const mappedY = (remapY.get(baseY) ?? baseY) + offsetY;

      const opacity = isSelected
        ? 1
        : hasStory
        ? matchesStory
          ? 0.96
          : 0.14
        : r.l2_audited
        ? 0.92
        : 0.72;

      return {
        value: [r.beeswarm_x, mappedY],
        record: r,
        symbolSize: isSelected ? 12 : hasStory && matchesStory ? 8.5 : r.l2_audited ? 7.5 : 5.5,
        itemStyle: {
          color: colorForRecord(r),
          opacity,
          borderColor: isSelected
            ? palette.selectedBorder
            : r.l2_audited && matchesStory
            ? palette.auditedRing
            : 'transparent',
          borderWidth: isSelected ? 2 : r.l2_audited && matchesStory ? 1 : 0,
        },
      };
    });

    const laneLabelMap = new Map<number, string>();
    activeLanes.forEach(({ lane }, newIdx) => {
      const localized =
        mode === 'neutral'
          ? pickBilingualText(lang, lane.label_neutral_zh, lane.label_neutral_en, lane.label_neutral)
          : pickBilingualText(lang, lane.label_real_zh, lane.label_real_en, lane.label_real);
      laneLabelMap.set(newIdx, prefixVersionLane(localized, lane, matchupId, mode, lang));
    });

    const safeXMin = Math.min(0, xMin - 0.03);
    const safeXMax = Math.max(1, xMax + 0.03);
    const maxLaneIdx = Math.max(0, activeLanes.length - 1);
    const safeYMin = Math.min(-0.55, Math.min(yMin, 0) - 0.15);
    const safeYMax = Math.max(maxLaneIdx + 0.55, activeLanes.length > 0 ? maxLaneIdx + 0.55 : yMax);
    const laneTickValues = activeLanes.map((_, idx) => idx);
    const ratingTicks = [0.08, 0.29, 0.5, 0.71, 0.92];
    const ratingLabels = new Map<number, string>([
      [0.08, '1★'],
      [0.29, '2★'],
      [0.5, '3★'],
      [0.71, '4★'],
      [0.92, '5★'],
    ]);

    const buildOption = (width: number) => {
      const isCompact = width < 640;
      const maxLabelChars = isCompact ? 14 : 24;
      const leftPad = isCompact ? 108 : 196;

      return {
        animation: false,
        grid: { top: 20, right: 26, bottom: 38, left: leftPad, containLabel: false },
        tooltip: {
          trigger: 'item',
          confine: true,
          backgroundColor: palette.tooltipBg,
          borderColor: palette.tooltipBorder,
          borderWidth: 1,
          textStyle: { color: palette.tooltipText, fontSize: 12 },
          formatter: (params: { data?: { record?: EvidenceRecord } }) => {
            const rec = params.data?.record;
            if (!rec) return '';
            const brand = pickLocalizedLabel(
              mode,
              pickBilingualText(lang, rec.brand_label_neutral_zh, undefined, rec.brand_label_neutral),
              pickBilingualText(lang, rec.brand_label_real_zh, undefined, rec.brand_label_real)
            );
            const rating = rec.rating !== null ? `${rec.rating}★` : 'GitHub';
            const cat = pickBilingualText(
              lang,
              rec.category_label_zh,
              rec.category_label_en,
              getCategoryLabel(rec.category, lang)
            );
            const quote = (rec.verbatim_quote || rec.full_text).slice(0, 92);
            const escaped = quote.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
            return [
              `<div style="max-width:290px;white-space:normal;line-height:1.5;">`,
              `<div style="font-size:12px;font-weight:600;color:${palette.blue};margin-bottom:3px;">${brand} · ${rating} · ${getMarketLabel(rec.market, lang)}</div>`,
              `<div style="font-size:12px;color:${palette.ink2};margin-bottom:4px;">${cat}${rec.l2_audited ? (isZh ? ' · L2 已核' : ' · L2') : ''}</div>`,
              `<div style="font-size:12px;color:${palette.ink1};">「${escaped}${quote.length >= 92 ? '…' : ''}」</div>`,
              `</div>`,
            ].join('');
          },
        },
        xAxis: {
          type: 'value',
          min: safeXMin,
          max: safeXMax,
          axisLine: { lineStyle: { color: palette.axisLine } },
          axisTick: { show: false },
          splitLine: { lineStyle: { color: palette.splitLine, type: 'dashed' } },
          axisLabel: {
            color: palette.ink2,
            fontSize: 12,
            fontWeight: 500,
            customValues: ratingTicks,
            formatter: (val: number) => {
              const key = Number(val.toFixed(2));
              return ratingLabels.get(key) ?? '';
            },
          },
        },
        yAxis: {
          type: 'value',
          min: safeYMin,
          max: safeYMax,
          axisLine: { show: false },
          axisTick: { show: false },
          splitLine: { show: false },
          axisLabel: {
            color: palette.ink2,
            fontSize: 12,
            margin: 12,
            customValues: laneTickValues,
            showMinLabel: true,
            showMaxLabel: true,
            formatter: (val: number) => {
              const rounded = Math.round(val);
              if (Math.abs(val - rounded) > 0.05) return '';
              const label = laneLabelMap.get(rounded);
              if (!label) return '';
              return label.length > maxLabelChars ? `${label.slice(0, maxLabelChars - 1)}…` : label;
            },
          },
        },
        series: [
          {
            type: 'scatter',
            data: seriesData,
            large: records.length > 3500,
            largeThreshold: 3500,
            progressive: 800,
            emphasis: {
              scale: 1.45,
              itemStyle: { borderColor: palette.selectedBorder, borderWidth: 1.8, opacity: 1 },
            },
          },
        ],
      };
    };

    chart.setOption(buildOption(el.clientWidth || 960));

    chart.on('click', (params) => {
      const data = params.data as { record?: EvidenceRecord } | null | undefined;
      if (data?.record) onSelectRef.current(data.record);
    });

    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width ?? el.clientWidth;
      chart.setOption(buildOption(w));
      chart.resize();
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.dispose();
    };
  }, [records, lanes, xMin, xMax, yMin, yMax, mode, lang, isDark, selectedId, storyPredicate, matchupId]);

  return (
    <div
      ref={containerRef}
      style={{ height: `${chartHeight}px` }}
      className="min-h-[440px] w-full"
      aria-label={isZh ? '用户原声互动分布蜂群图' : 'Voices beeswarm distribution chart'}
    />
  );
}
