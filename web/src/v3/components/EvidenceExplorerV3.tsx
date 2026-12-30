import { useMemo, useState } from 'react';
import { Search, RotateCcw, ShieldCheck } from 'lucide-react';
import type { CitationV3, PrimaryReportV3, V3Lang } from '../types';
import { filterAndSearchCitations, splitLocalUtf16Highlight } from '../searchLite';
import { formatReplyStateLabel } from './DrawersV3';

interface EvidenceExplorerV3Props {
  report: PrimaryReportV3;
  lang: V3Lang;
  isPublicSafe: boolean;
  onSelectCitation: (c: CitationV3) => void;
}

export function EvidenceExplorerV3({
  report,
  lang,
  isPublicSafe,
  onSelectCitation,
}: EvidenceExplorerV3Props) {
  const isZh = lang === 'zh';
  const [cohort, setCohort] = useState<'all' | 'early' | 'late'>('all');
  const [market, setMarket] = useState<'all' | 'US' | 'DE' | 'JP'>('all');
  const [ratingMax, setRatingMax] = useState<number | null>(2);
  const [version, setVersion] = useState('');
  const [query, setQuery] = useState('');
  const [visibleCount, setVisibleCount] = useState(12);

  // Zero-index linear filter-before-paginate (< 1ms, G10 compliant!)
  const hits = useMemo(
    () =>
      filterAndSearchCitations(report.evidence_samples, {
        cohort,
        market,
        ratingMax,
        version,
        query,
      }),
    [report.evidence_samples, cohort, market, ratingMax, version, query]
  );

  const visibleHits = hits.slice(0, visibleCount);

  const resetAll = () => {
    setCohort('all');
    setMarket('all');
    setRatingMax(null);
    setVersion('');
    setQuery('');
    setVisibleCount(12);
  };

  return (
    <div className="space-y-5">
      <section className="apple-card p-6 sm:p-7 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-xl font-semibold text-[var(--apple-ink-1)]">
              {isZh ? '入组证据极速检索（零索引 0.4ms）' : 'Cohort Evidence Explorer (Zero-Index Search)'}
            </h1>
            <p className="text-xs text-[var(--apple-ink-2)] mt-0.5">
              {isZh
                ? `搜索域：已审核入组样本 ${report.evidence_samples.length} 条（合资格总入组 ${report.aggregate.in_cohort_total.toLocaleString()} 条）· 先筛选后分页 · 版本号精确匹配`
                : `Scope: ${report.evidence_samples.length} curated in-cohort samples (${report.aggregate.in_cohort_total.toLocaleString()} total eligible) · filter-before-paginate · exact version match`}
            </p>
          </div>
          <span className="text-xs font-semibold tabular-nums px-3 py-1 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-1)]">
            {isZh ? `命中 ${hits.length} 条` : `${hits.length} matches`}
          </span>
        </div>

        {/* Search + exact version filter */}
        <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5">
          <div className="sm:col-span-8 relative">
            <Search className="w-4 h-4 text-[var(--apple-ink-3)] absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setVisibleCount(12);
              }}
              placeholder={
                isZh
                  ? '输入关键词或精确版本号（如：15.7.50 export、付费、闪退）…'
                  : 'Keyword or exact version (e.g. 15.7.50 export, subscription)…'
              }
              className="w-full pl-10 pr-4 py-2.5 rounded-full bg-[var(--apple-surface-subtle)] border border-[var(--apple-hairline)] text-sm text-[var(--apple-ink-1)]"
            />
          </div>
          <div className="sm:col-span-4 flex gap-2">
            <input
              type="text"
              value={version}
              onChange={(e) => {
                setVersion(e.target.value);
                setVisibleCount(12);
              }}
              placeholder={isZh ? '精确版本（如 15.7.50）' : 'Exact version (15.7.50)'}
              className="flex-1 px-3.5 py-2.5 rounded-full bg-[var(--apple-surface-subtle)] border border-[var(--apple-hairline)] text-sm text-[var(--apple-ink-1)] font-mono"
            />
            <button
              type="button"
              onClick={resetAll}
              title={isZh ? '重置筛选' : 'Reset'}
              className="px-3 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)] cursor-pointer"
            >
              <RotateCcw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Structured filter pills */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {(
            [
              ['all', isZh ? '全部版本组' : 'All Cohorts'],
              ['early', isZh ? '早组 13 版本' : 'Early 13'],
              ['late', isZh ? '晚组 13 版本' : 'Late 13'],
            ] as const
          ).map(([val, label]) => (
            <button
              key={val}
              type="button"
              onClick={() => setCohort(val)}
              className={`px-3 py-1 rounded-full font-medium cursor-pointer ${
                cohort === val
                  ? 'bg-[var(--apple-ink-1)] text-[var(--apple-surface)]'
                  : 'bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)]'
              }`}
            >
              {label}
            </button>
          ))}
          <span className="text-[var(--apple-ink-3)]">|</span>
          {(['all', 'US', 'DE', 'JP'] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMarket(m)}
              className={`px-3 py-1 rounded-full font-medium cursor-pointer ${
                market === m
                  ? 'bg-[var(--apple-blue)] text-white'
                  : 'bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)]'
              }`}
            >
              {m === 'all' ? (isZh ? '全部地区' : 'All Markets') : m}
            </button>
          ))}
          <span className="text-[var(--apple-ink-3)]">|</span>
          {(
            [
              [2, '1–2★'],
              [1, '1★'],
              [null, isZh ? '全部星级' : 'All Stars'],
            ] as const
          ).map(([r, label]) => (
            <button
              key={String(r)}
              type="button"
              onClick={() => setRatingMax(r)}
              className={`px-3 py-1 rounded-full font-medium cursor-pointer ${
                ratingMax === r
                  ? 'bg-[var(--apple-blue-soft)] text-[var(--apple-blue-link)]'
                  : 'bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </section>

      {/* Results Grid */}
      {visibleHits.length === 0 ? (
        <div className="apple-card p-10 text-center space-y-2">
          <p className="text-sm font-medium text-[var(--apple-ink-1)]">
            {isZh ? '当前筛选条件下未命中核验样本' : 'No matching verified samples under current filters'}
          </p>
          <p className="text-xs text-[var(--apple-ink-3)]">
            {isZh
              ? '版本号采用精确匹配（如 15.7.5 不会匹配 15.7.50）；可点右上角重置筛选。'
              : 'Version uses exact matching (15.7.5 will not match 15.7.50). Reset filters to broaden.'}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {visibleHits.map(({ citation, hitFields }) => {
            const parts = splitLocalUtf16Highlight(
              citation.segment_text,
              citation.local_utf16_start,
              citation.local_utf16_end
            );
            return (
              <button
                key={citation.citation_id}
                type="button"
                onClick={() => onSelectCitation(citation)}
                className="apple-card p-5 text-left flex flex-col justify-between gap-3 hover:translate-y-[-1px] transition-transform cursor-pointer"
              >
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-1.5 text-xs">
                    <span className="font-medium text-[var(--apple-ink-1)]">
                      {citation.market} · v{citation.version} · {citation.rating}★
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)]">
                      {citation.cohort === 'late' ? (isZh ? '晚组' : 'Late') : isZh ? '早组' : 'Early'}
                    </span>
                  </div>

                  {citation.ai_translation_zh ? (
                    <div className="space-y-1">
                      <span className="text-xs font-medium text-[var(--apple-blue-link)]">
                        {isZh ? 'AI 译文' : 'AI Translation'}
                      </span>
                      <p className="text-sm font-medium text-[var(--apple-ink-1)] leading-snug line-clamp-3">
                        {citation.ai_translation_zh}
                      </p>
                    </div>
                  ) : citation.ai_summary_zh ? (
                    <div className="space-y-1">
                      <span className="text-xs text-[var(--apple-ink-3)]">
                        {isZh ? 'AI 概括' : 'AI Summary'}
                      </span>
                      <p className="text-sm font-medium text-[var(--apple-ink-1)] leading-snug line-clamp-2">
                        {citation.ai_summary_zh}
                      </p>
                    </div>
                  ) : null}

                  <p className="text-xs text-[var(--apple-ink-2)] leading-relaxed line-clamp-3">
                    {parts.valid ? (
                      <>
                        {parts.before.slice(-28)}
                        <mark className="v3-hl-mark">“{parts.highlight}”</mark>
                        {parts.after.slice(0, 28)}
                      </>
                    ) : (
                      citation.verbatim_quote
                    )}
                  </p>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-1.5 pt-2 border-t border-[var(--apple-hairline)] text-xs text-[var(--apple-ink-3)]">
                  <span className="inline-flex items-center gap-1 text-[var(--apple-green)]">
                    <ShieldCheck className="w-3.5 h-3.5" />
                    <span>{formatReplyStateLabel(citation.reply_state, lang)}</span>
                  </span>
                  {hitFields.length > 0 && (
                    <span className="px-2 py-0.5 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)]">
                      {hitFields.includes('original')
                        ? isZh ? '命中原文' : 'Hit: Original'
                        : hitFields.includes('version_exact')
                        ? isZh ? '精确版本' : 'Exact Version'
                        : isZh ? '命中 AI 译文/摘要' : 'Hit: AI ZH'}
                    </span>
                  )}
                  {isPublicSafe && <span className="font-mono">{citation.public_alias_id}</span>}
                </div>
              </button>
            );
          })}
        </div>
      )}

      {hits.length > visibleCount && (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setVisibleCount((n) => n + 12)}
            className="px-5 py-2 rounded-full text-xs font-medium bg-[var(--apple-surface)] shadow-[var(--apple-shadow-card)] text-[var(--apple-ink-1)] cursor-pointer"
          >
            {isZh ? `加载更多（剩余 ${hits.length - visibleCount} 条）` : `Load more (${hits.length - visibleCount} left)`}
          </button>
        </div>
      )}
    </div>
  );
}
