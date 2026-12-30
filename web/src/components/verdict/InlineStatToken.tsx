import { useRef, useState, type ReactNode } from 'react';
import type { ExperienceMode, StatEntry, UiLang } from '../../types/shipdiff';
import { formatDeltaPp, formatPValue } from '../../lib/format';
import { pickBilingualText } from '../../lib/compliance';

interface InlineStatTokenProps {
  text: string;
  statsRegistry: Record<string, StatEntry>;
  onSelectStat: (statId: string) => void;
  expMode?: ExperienceMode;
  lang?: UiLang;
}

const INLINE_TOKEN_REGEX = /(\[#STAT[-_][A-Z0-9_-]+\]|`[^`]+`)/g;

export function InlineCodeText({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`)/g);
  return (
    <>
      {parts.map((part, idx): ReactNode => {
        if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
          return (
            <span
              key={idx}
              className="mx-0.5 inline rounded-md bg-[var(--apple-surface-subtle)] px-1.5 py-0.5 text-[0.95em] font-medium text-[var(--apple-ink-1)]"
            >
              {part.slice(1, -1)}
            </span>
          );
        }
        return <span key={idx}>{part}</span>;
      })}
    </>
  );
}

interface CitationPillProps {
  statId: string;
  citationIndex: number;
  entry?: StatEntry;
  expMode: ExperienceMode;
  lang: UiLang;
  onSelectStat: (statId: string) => void;
}

function CitationPill({
  statId,
  citationIndex,
  entry,
  expMode,
  lang,
  onSelectStat,
}: CitationPillProps) {
  const [hoverOpen, setHoverOpen] = useState(false);
  const timerRef = useRef<number | null>(null);

  const isZh = lang === 'zh';

  const handleEnter = () => {
    timerRef.current = window.setTimeout(() => setHoverOpen(true), 180);
  };
  const handleLeave = () => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setHoverOpen(false);
  };

  const explainer = entry
    ? pickBilingualText(
        lang,
        entry.plain_explainer_zh || entry.label_zh,
        entry.plain_explainer_en || entry.label_en
      )
    : '';

  if (expMode === 'engineer') {
    return (
      <button
        type="button"
        onClick={() => onSelectStat(statId)}
        title={
          entry
            ? `${entry.metric}: ${(entry.rate_a * 100).toFixed(1)}% vs ${(entry.rate_b * 100).toFixed(1)}% (${formatDeltaPp(entry.delta_pp)}, q=${formatPValue(entry.q_value)})`
            : `Inspect ${statId}`
        }
        className="mx-0.5 inline-flex items-center rounded-md bg-[var(--apple-blue-soft)] px-1.5 py-0.5 align-baseline font-mono text-[12px] font-medium text-[var(--apple-blue-link)] tabular-nums transition-opacity hover:opacity-80"
      >
        [#{statId}]
      </button>
    );
  }

  return (
    <span
      className="relative inline-block align-baseline"
      onMouseEnter={handleEnter}
      onMouseLeave={handleLeave}
    >
      <button
        type="button"
        onClick={() => onSelectStat(statId)}
        aria-label={isZh ? `查看统计依据 ${citationIndex}` : `Inspect statistical citation ${citationIndex}`}
        className="mx-0.5 inline-flex h-[18px] min-w-[18px] -translate-y-[0.2em] items-center justify-center rounded-full bg-[var(--apple-blue-soft)] px-1 text-[12px] font-semibold leading-none text-[var(--apple-blue-link)] tabular-nums transition-colors hover:bg-[var(--apple-blue)] hover:text-white"
      >
        {citationIndex}
      </button>
      {hoverOpen && entry && (
        <span
          role="tooltip"
          className="pointer-events-none absolute bottom-full left-1/2 z-40 mb-2 w-[260px] -translate-x-1/2 rounded-[14px] border border-[var(--apple-hairline)] bg-[var(--apple-surface)] p-3 text-left text-[12px] leading-relaxed text-[var(--apple-ink-1)] shadow-[var(--apple-shadow-popover)]"
        >
          <span className="block font-semibold text-[var(--apple-ink-1)]">
            {explainer ||
              (isZh
                ? `两组占比对比（差值 ${formatDeltaPp(entry.delta_pp)}）`
                : `Group comparison (${formatDeltaPp(entry.delta_pp)})`)}
          </span>
          <span className="mt-1 block text-[var(--apple-ink-2)] tabular-nums">
            {(entry.rate_a * 100).toFixed(1)}% vs {(entry.rate_b * 100).toFixed(1)}% ·{' '}
            {entry.is_significant
              ? isZh
                ? '差异显著'
                : 'Statistically sig.'
              : isZh
              ? '未达显著阈值'
              : 'Not significant'}
          </span>
          <span className="mt-1 block text-[var(--apple-blue-link)]">
            {isZh ? '点击查看 SQL 计算过程 ›' : 'Click to inspect DuckDB SQL ›'}
          </span>
        </span>
      )}
    </span>
  );
}

export function InlineStatToken({
  text,
  statsRegistry,
  onSelectStat,
  expMode = 'engineer',
  lang = 'zh',
}: InlineStatTokenProps) {
  const parts = text.split(INLINE_TOKEN_REGEX);
  const seenIds = new Map<string, number>();

  return (
    <>
      {parts.map((part, idx): ReactNode => {
        if (part.startsWith('[#STAT') && part.endsWith(']')) {
          const statId = part.slice(2, -1);
          if (!seenIds.has(statId)) {
            seenIds.set(statId, seenIds.size + 1);
          }
          const citationIndex = seenIds.get(statId) ?? 1;
          return (
            <CitationPill
              key={`${statId}-${idx}`}
              statId={statId}
              citationIndex={citationIndex}
              entry={statsRegistry[statId]}
              expMode={expMode}
              lang={lang}
              onSelectStat={onSelectStat}
            />
          );
        }
        if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
          return (
            <code
              key={`code-${idx}`}
              className="mx-0.5 rounded-md bg-[var(--apple-surface-subtle)] px-1.5 py-0.5 font-mono text-[12px] text-[var(--apple-ink-1)]"
            >
              {part.slice(1, -1)}
            </code>
          );
        }
        return <span key={idx}>{part}</span>;
      })}
    </>
  );
}
