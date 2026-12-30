import { useEffect, useState } from 'react';
import { X, Copy, Check, Database } from 'lucide-react';
import type { MatchupSummary, SqlProvenanceSample, StatEntry, UiLang, ViewMode } from '../types/shipdiff';
import { formatDateTime, formatDeltaPp, formatPValue } from '../lib/format';
import { pickBilingualText } from '../lib/compliance';
import { copyTextWithFallback } from '../lib/copy';

interface InspectorDrawerProps {
  open: boolean;
  onClose: () => void;
  summary: MatchupSummary | null;
  focusedStatId: string | null;
  sqlSamples?: SqlProvenanceSample[];
  lang: UiLang;
  mode: ViewMode;
}

export function InspectorDrawer({
  open,
  onClose,
  summary,
  focusedStatId,
  sqlSamples = [],
  lang,
  mode,
}: InspectorDrawerProps) {
  const [subTab, setSubTab] = useState<'sql' | 'json'>('sql');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open || !summary) return null;

  const isZh = lang === 'zh';
  const statsList: StatEntry[] = Object.values(summary.stats_registry);
  const highlighted = focusedStatId ? summary.stats_registry[focusedStatId] : null;
  const orderedStats = highlighted
    ? [highlighted, ...statsList.filter((s) => s.stat_id !== highlighted.stat_id)]
    : statsList;

  const jsonDump = JSON.stringify(highlighted ?? summary.stats_registry, null, 2);

  const handleCopy = async () => {
    const ok = await copyTextWithFallback(
      subTab === 'json' ? jsonDump : orderedStats.map((s) => `-- ${s.stat_id}\n${s.sql_provenance}`).join('\n\n')
    );
    if (ok) {
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-end bg-black/25 backdrop-blur-[2px] sm:items-stretch"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={isZh ? '数据溯源与 SQL 检查器' : 'Provenance Inspector'}
    >
      <aside
        className="apple-glass-drawer flex max-h-[82dvh] w-full flex-col overflow-hidden rounded-t-[24px] border-t border-[var(--apple-hairline)] sm:h-full sm:max-h-none sm:w-[min(460px,92vw)] sm:rounded-l-[24px] sm:rounded-tr-none sm:border-l sm:border-t-0"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-[var(--apple-hairline)] px-6 py-5">
          <div>
            <div className="flex items-center gap-2 text-[17px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
              <Database className="h-4 w-4 text-[var(--apple-blue)]" />
              <span>{isZh ? '统计溯源与 DuckDB 查询' : 'DuckDB Provenance Inspector'}</span>
            </div>
            <p className="mt-1 font-mono text-[12px] text-[var(--apple-ink-3)] tabular-nums">
              sha256: {summary.corpus_sha256.slice(0, 12)} · {formatDateTime(summary.generated_at)}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={isZh ? '关闭检查器' : 'Close inspector'}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Sub-toolbar */}
        <div className="flex items-center justify-between gap-2 border-b border-[var(--apple-hairline)] px-6 py-3">
          <div className="inline-flex rounded-full bg-[var(--apple-surface-subtle)] p-0.5 text-[12px]">
            <button
              type="button"
              onClick={() => setSubTab('sql')}
              className={`rounded-full px-3 py-1 font-medium transition-all ${
                subTab === 'sql'
                  ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-sm'
                  : 'text-[var(--apple-ink-2)]'
              }`}
            >
              SQL ({orderedStats.length})
            </button>
            <button
              type="button"
              onClick={() => setSubTab('json')}
              className={`rounded-full px-3 py-1 font-medium transition-all ${
                subTab === 'json'
                  ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-sm'
                  : 'text-[var(--apple-ink-2)]'
              }`}
            >
              JSON
            </button>
          </div>

          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 rounded-full bg-[var(--apple-surface-subtle)] px-3 py-1 text-[12px] font-medium text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
          >
            {copied ? (
              <>
                <Check className="h-3.5 w-3.5 text-[var(--apple-green)]" />
                <span>{isZh ? '已复制' : 'Copied'}</span>
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5" />
                <span>{isZh ? '复制' : 'Copy'}</span>
              </>
            )}
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-3 overflow-y-auto px-6 py-4">
          {subTab === 'sql' ? (
            <>
              {orderedStats.map((st) => {
                const isFocused = focusedStatId === st.stat_id;
                const explainer = pickBilingualText(
                  lang,
                  st.plain_explainer_zh || st.label_zh,
                  st.plain_explainer_en || st.label_en
                );
                return (
                  <div
                    key={st.stat_id}
                    className={`rounded-[18px] p-4 transition-colors ${
                      isFocused
                        ? 'bg-[var(--apple-blue-soft)] ring-1 ring-[var(--apple-blue)]/40'
                        : 'bg-[var(--apple-surface)] shadow-[var(--apple-shadow-card)]'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                      <span className="font-mono font-semibold text-[var(--apple-blue-link)]">
                        [#{st.stat_id}]
                      </span>
                      <span className="font-mono text-[var(--apple-ink-2)] tabular-nums">
                        Δ {formatDeltaPp(st.delta_pp)} · q={formatPValue(st.q_value)}
                      </span>
                    </div>
                    {explainer && (
                      <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--apple-ink-1)]">
                        {explainer}
                      </p>
                    )}
                    <div className="mt-1.5 flex flex-wrap gap-3 text-[12px] text-[var(--apple-ink-2)] tabular-nums">
                      <span>nA = {st.n_a} ({(st.rate_a * 100).toFixed(1)}%)</span>
                      <span>nB = {st.n_b} ({(st.rate_b * 100).toFixed(1)}%)</span>
                    </div>
                    <pre className="mt-3 overflow-x-auto rounded-[12px] bg-[var(--apple-surface-subtle)] p-3 font-mono text-[12px] leading-relaxed text-[var(--apple-ink-1)] whitespace-pre-wrap break-all">
                      {st.sql_provenance}
                    </pre>
                  </div>
                );
              })}

              {orderedStats.length === 0 && sqlSamples.length > 0 && (
                <div className="space-y-3">
                  {sqlSamples.map((sample, i) => (
                    <div
                      key={`${sample.stat_id}-${i}`}
                      className="rounded-[18px] bg-[var(--apple-surface)] p-4 shadow-[var(--apple-shadow-card)]"
                    >
                      <div className="text-[12px] font-medium text-[var(--apple-ink-2)]">
                        {mode === 'neutral'
                          ? pickBilingualText(lang, sample.matchup_label_neutral_zh, sample.matchup_label_neutral_en, sample.matchup_id)
                          : pickBilingualText(lang, sample.matchup_label_real_zh, sample.matchup_label_real_en, sample.matchup_id)}
                      </div>
                      {(sample.summary_zh || sample.summary_en) && (
                        <p className="mt-1 text-[13px] text-[var(--apple-ink-1)]">
                          {pickBilingualText(lang, sample.summary_zh, sample.summary_en)}
                        </p>
                      )}
                      <pre className="mt-2 overflow-x-auto rounded-[12px] bg-[var(--apple-surface-subtle)] p-3 font-mono text-[12px] leading-relaxed text-[var(--apple-ink-1)] whitespace-pre-wrap break-all">
                        {sample.sql}
                      </pre>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : (
            <pre className="overflow-x-auto rounded-[18px] bg-[var(--apple-surface)] p-4 font-mono text-[12px] leading-relaxed text-[var(--apple-ink-1)] shadow-[var(--apple-shadow-card)] whitespace-pre-wrap break-all">
              {jsonDump}
            </pre>
          )}
        </div>
      </aside>
    </div>
  );
}
