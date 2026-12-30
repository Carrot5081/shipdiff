import { useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { CategoryDiffRow, DataHealthRow, ExperienceMode, UiLang, ViewMode } from '../../types/shipdiff';
import {
  formatCi,
  formatDeltaPp,
  formatHumanDelta,
  formatInt,
  formatPValue,
  formatPct,
  getCategoryLabel,
} from '../../lib/format';
import { pickBilingualText, pickLocalizedLabel } from '../../lib/compliance';

interface CategoryDiffTableProps {
  rows: CategoryDiffRow[];
  dataHealth: DataHealthRow[];
  mode: ViewMode;
  expMode: ExperienceMode;
  lang: UiLang;
  onInspectStat: (statId: string) => void;
  onFilterCategory: (category: string) => void;
}

const VERSION_OR_SPRINT_RE = /^v?\d+(\.\d+)*([a-z0-9_-]*)$/i;

export function resolveGroupLabel(
  rawGroup: string | undefined,
  fallback: string,
  dataHealth: DataHealthRow[],
  mode: ViewMode,
  lang?: UiLang
): string {
  if (!rawGroup) return fallback;
  const hit = dataHealth.find((d) => d.brand_id === rawGroup);
  if (hit) {
    if (lang === 'zh') {
      return pickLocalizedLabel(
        mode,
        hit.brand_label_neutral_zh || hit.brand_label_neutral,
        hit.brand_label_real_zh || hit.brand_label_real
      );
    }
    if (lang === 'en') {
      return pickLocalizedLabel(
        mode,
        hit.brand_label_neutral_en || hit.brand_label_neutral,
        hit.brand_label_real_en || hit.brand_label_real
      );
    }
    return pickLocalizedLabel(mode, hit.brand_label_neutral, hit.brand_label_real);
  }
  if (VERSION_OR_SPRINT_RE.test(rawGroup)) return rawGroup;
  return mode === 'neutral' ? fallback : rawGroup;
}

export function CategoryDiffTable({
  rows,
  dataHealth,
  mode,
  expMode,
  lang,
  onInspectStat,
  onFilterCategory,
}: CategoryDiffTableProps) {
  const [expanded, setExpanded] = useState(false);
  const isZh = lang === 'zh';
  const isEngineer = expMode === 'engineer';

  const maxRate = Math.max(
    0.15,
    ...rows.flatMap((r) => [r.ci_a[1], r.ci_b[1], r.rate_a, r.rate_b])
  );
  const scaleMax = Math.min(1, Math.ceil(maxRate * 10) / 10);

  const first = rows[0];
  const groupALabel = first
    ? mode === 'neutral'
      ? pickBilingualText(
          lang,
          first.group_a_neutral_zh,
          first.group_a_neutral_en,
          resolveGroupLabel(first.group_a, isZh ? '对象 A' : 'Group A', dataHealth, mode, lang)
        )
      : pickBilingualText(
          lang,
          first.group_a_real_zh,
          first.group_a_real_en,
          resolveGroupLabel(first.group_a, 'Group A', dataHealth, mode, lang)
        )
    : isZh
    ? '对象 A'
    : 'Group A';

  const groupBLabel = first
    ? mode === 'neutral'
      ? pickBilingualText(
          lang,
          first.group_b_neutral_zh,
          first.group_b_neutral_en,
          resolveGroupLabel(first.group_b, isZh ? '对象 B' : 'Group B', dataHealth, mode, lang)
        )
      : pickBilingualText(
          lang,
          first.group_b_real_zh,
          first.group_b_real_en,
          resolveGroupLabel(first.group_b, 'Group B', dataHealth, mode, lang)
        )
    : isZh
    ? '对象 B'
    : 'Group B';

  const isActionableRow = (row: CategoryDiffRow) => {
    if (typeof row.is_actionable === 'boolean') return row.is_actionable;
    return row.category !== 'other_non_actionable' && row.category !== 'ABSTAIN';
  };

  // Prioritize significant actionable rows for Reader Mode Top 5
  const ranked = rows.slice().sort((a, b) => {
    const scoreA = (isActionableRow(a) ? 2 : 0) + (a.is_significant ? 1 : 0);
    const scoreB = (isActionableRow(b) ? 2 : 0) + (b.is_significant ? 1 : 0);
    if (scoreB !== scoreA) return scoreB - scoreA;
    return Math.abs(b.delta_pp) - Math.abs(a.delta_pp);
  });

  const primaryRows = ranked.slice(0, 5);
  const secondaryRows = ranked.slice(5);
  const visibleRows = isEngineer || expanded ? ranked : primaryRows;

  return (
    <section className="apple-card p-6 sm:p-8">
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h3 className="text-[20px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
            {isZh ? '核心体验维度对比' : 'Key Feedback Category Comparison'}
          </h3>
          <p className="mt-1 text-[14px] leading-relaxed text-[var(--apple-ink-2)]">
            {isZh
              ? '对比两组样本在主要反馈维度上的占比差异，点击任意一行即可下钻查看原声。'
              : 'Share of real feedback across major themes. Click any row to jump to matching voices.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-[12px] text-[var(--apple-ink-2)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[var(--apple-blue)]" />
            <span>{groupALabel}</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[var(--apple-ink-3)]" />
            <span>{groupBLabel}</span>
          </span>
        </div>
      </div>

      {/* Horizontal Dumbbell Rows */}
      <div className="divide-y divide-[var(--apple-hairline)]">
        {visibleRows.map((row) => {
          const dotA = (row.rate_a / scaleMax) * 100;
          const dotB = (row.rate_b / scaleMax) * 100;
          const bridgeLeft = Math.min(dotA, dotB);
          const bridgeWidth = Math.max(1.2, Math.abs(dotA - dotB));

          const ciALeft = (row.ci_a[0] / scaleMax) * 100;
          const ciAWidth = Math.max(1, ((row.ci_a[1] - row.ci_a[0]) / scaleMax) * 100);
          const ciBLeft = (row.ci_b[0] / scaleMax) * 100;
          const ciBWidth = Math.max(1, ((row.ci_b[1] - row.ci_b[0]) / scaleMax) * 100);

          const isNegativeRisk =
            row.category !== 'praise_strength' && row.category !== 'other_non_actionable';
          const deltaTone = row.underpowered
            ? 'text-[var(--apple-ink-3)]'
            : row.is_significant
            ? row.delta_pp > 0
              ? isNegativeRisk
                ? 'text-[var(--apple-red)]'
                : 'text-[var(--apple-green)]'
              : isNegativeRisk
              ? 'text-[var(--apple-green)]'
              : 'text-[var(--apple-red)]'
            : 'text-[var(--apple-ink-2)]';

          const catTitle = pickBilingualText(
            lang,
            row.category_label_zh,
            row.category_label_en,
            getCategoryLabel(row.category, lang)
          );
          const deltaLabel = isEngineer
            ? formatDeltaPp(row.delta_pp)
            : pickBilingualText(
                lang,
                row.direction_zh,
                row.direction_en,
                formatHumanDelta(row.delta_pp, lang)
              );

          return (
            <div
              key={row.stat_id}
              onClick={() => onFilterCategory(row.category)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onFilterCategory(row.category);
                }
              }}
              className="group grid cursor-pointer grid-cols-1 gap-3 py-4 transition-colors hover:bg-[var(--apple-surface-subtle)]/45 sm:grid-cols-12 sm:items-center sm:gap-4 sm:rounded-[14px] sm:px-3"
            >
              {/* Category label */}
              <div className="sm:col-span-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[14px] font-semibold text-[var(--apple-ink-1)]">
                    {catTitle}
                  </span>
                  {row.is_significant && !row.underpowered && (
                    <span className="rounded-full bg-[var(--apple-blue-soft)] px-2 py-0.5 text-[12px] font-medium text-[var(--apple-blue-link)]">
                      {isZh ? '显著' : 'Sig.'}
                    </span>
                  )}
                </div>
                {isEngineer && (
                  <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[12px] text-[var(--apple-ink-3)] tabular-nums">
                    <span>q={formatPValue(row.q_value)}</span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onInspectStat(row.stat_id);
                      }}
                      className="text-[var(--apple-blue-link)] hover:underline"
                    >
                      {isZh ? '查 SQL' : 'SQL'}
                    </button>
                  </div>
                )}
              </div>

              {/* Dumbbell Track */}
              <div className="sm:col-span-5">
                <div className="relative h-6 w-full">
                  {/* Track hairline */}
                  <div className="absolute inset-x-0 top-1/2 h-[2px] -translate-y-1/2 rounded-full bg-[var(--apple-surface-subtle)]" />

                  {/* Engineer Mode Wilson 95% CI ranges */}
                  {isEngineer && (
                    <>
                      <div
                        className="absolute top-[7px] h-[3px] rounded-full bg-[var(--apple-blue)]/25"
                        style={{ left: `${ciALeft}%`, width: `${ciAWidth}%` }}
                        title={`${groupALabel} 95% CI: ${formatCi(row.ci_a)}`}
                      />
                      <div
                        className="absolute bottom-[7px] h-[3px] rounded-full bg-[var(--apple-ink-3)]/30"
                        style={{ left: `${ciBLeft}%`, width: `${ciBWidth}%` }}
                        title={`${groupBLabel} 95% CI: ${formatCi(row.ci_b)}`}
                      />
                    </>
                  )}

                  {/* Connecting Dumbbell Bridge */}
                  <div
                    className={`absolute top-1/2 h-[3px] -translate-y-1/2 rounded-full ${
                      row.is_significant
                        ? 'bg-[var(--apple-blue)]/35'
                        : 'bg-[var(--apple-ink-3)]/25'
                    }`}
                    style={{ left: `${bridgeLeft}%`, width: `${bridgeWidth}%` }}
                  />

                  {/* Group B Marker */}
                  <div
                    className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[var(--apple-surface)] bg-[var(--apple-ink-3)] shadow-sm"
                    style={{ left: `${dotB}%` }}
                    title={`${groupBLabel}: ${formatPct(row.rate_b)}`}
                  />

                  {/* Group A Marker */}
                  <div
                    className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[var(--apple-surface)] bg-[var(--apple-blue)] shadow-sm"
                    style={{ left: `${dotA}%` }}
                    title={`${groupALabel}: ${formatPct(row.rate_a)}`}
                  />
                </div>

                {/* Numeric shares */}
                <div className="mt-1 flex items-center justify-between text-[12px] text-[var(--apple-ink-2)] tabular-nums">
                  <span>
                    <strong className="font-medium text-[var(--apple-ink-1)]">
                      {formatPct(row.rate_a)}
                    </strong>{' '}
                    vs {formatPct(row.rate_b)}
                  </span>
                  {isEngineer && (
                    <span className="font-mono text-[var(--apple-ink-3)]">
                      n={formatInt(row.n_a)} / {formatInt(row.n_b)}
                    </span>
                  )}
                </div>
              </div>

              {/* Plain Delta & Drill Link */}
              <div className="flex items-center justify-between gap-2 sm:col-span-4 sm:justify-end">
                <span className={`text-[13px] font-medium tabular-nums ${deltaTone}`}>
                  {deltaLabel}
                </span>
                <span className="inline-flex shrink-0 items-center gap-0.5 text-[13px] font-medium text-[var(--apple-blue-link)] transition-transform group-hover:translate-x-0.5">
                  <span>{isZh ? '看原声' : 'Voices'}</span>
                  <ChevronRight className="h-3.5 w-3.5" />
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Progressive disclosure for remaining rows */}
      {!isEngineer && secondaryRows.length > 0 && (
        <div className="mt-4 flex justify-center border-t border-[var(--apple-hairline)] pt-4">
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-full bg-[var(--apple-surface-subtle)] px-4 py-2 text-[13px] font-medium text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
          >
            <span>
              {expanded
                ? isZh
                  ? '收起次要维度'
                  : 'Hide additional categories'
                : isZh
                ? `展开其余 ${secondaryRows.length} 个维度`
                : `Show ${secondaryRows.length} more categories`}
            </span>
            <ChevronDown
              className={`h-4 w-4 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`}
            />
          </button>
        </div>
      )}
    </section>
  );
}
