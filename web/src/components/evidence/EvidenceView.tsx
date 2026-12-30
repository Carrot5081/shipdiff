import { useMemo, useState, useEffect } from 'react';
import { Search, ShieldCheck, MessageSquareReply, RotateCcw } from 'lucide-react';
import type {
  EvidenceRecord,
  ExperienceMode,
  MatchupEvidence,
  ThemeMode,
  UiLang,
  ViewMode,
} from '../../types/shipdiff';
import {
  formatDateShort,
  formatInt,
  getCategoryLabel,
  getMarketLabel,
  getSubIssueLabel,
} from '../../lib/format';
import { pickBilingualText, pickLocalizedLabel } from '../../lib/compliance';
import { sliceHighlightUtf16 } from '../../lib/highlightUtf16';
import { buildEvidenceSearchIndex, searchEvidenceIds } from '../../lib/chineseSearch';
import { BeeswarmChart } from './BeeswarmChart';

type QuickFilter = 'all' | 'rational_2_3' | 'critical_1' | 'unreplied' | 'abstain' | 'l2_audited';
type ViewDisplay = 'wall' | 'beeswarm' | 'table';
type StoryPreset = 'none' | 'paywall' | 'stability' | 'unreplied_low' | 'ironic';

interface EvidenceViewProps {
  evidence: MatchupEvidence;
  mode: ViewMode;
  expMode: ExperienceMode;
  lang: UiLang;
  theme: ThemeMode;
  selectedRecordId: string | null;
  initialCategory?: string;
  initialRationalPain?: boolean;
  initialUnreplied?: boolean;
  onSelectRecord: (record: EvidenceRecord) => void;
}

function getDynamicPlaceholder(matchupId: string, lang: UiLang): string {
  if (lang === 'zh') {
    switch (matchupId) {
      case 'capcut_vs_filmora':
        return '搜索剪辑痛点，例如：付费墙、水印、闪退、export';
      case 'dji_vs_insta360':
        return '搜索影像痛点，例如：图传、断连、固件、SDK';
      case 'anker_vs_ecoflow':
        return '搜索硬件痛点，例如：充电、蓝牙、续航、客服';
      case 'byod_internal_tickets':
        return '搜索工单关键词，例如：延迟、崩溃、权限、退款';
      default:
        return '搜索用户原话，支持中文与英文关键词';
    }
  }
  switch (matchupId) {
    case 'capcut_vs_filmora':
      return 'Search editor pain (e.g. paywall, watermark, crash, 付费墙)';
    case 'dji_vs_insta360':
      return 'Search imaging issues (e.g. disconnect, firmware, SDK, 断连)';
    case 'anker_vs_ecoflow':
      return 'Search hardware feedback (e.g. battery, bluetooth, warranty)';
    case 'byod_internal_tickets':
      return 'Search tickets (e.g. crash, billing, timeout, refund)';
    default:
      return 'Search verbatim voices in English or Chinese';
  }
}

export function EvidenceView({
  evidence,
  mode,
  expMode,
  lang,
  theme,
  selectedRecordId,
  initialCategory,
  initialRationalPain,
  initialUnreplied,
  onSelectRecord,
}: EvidenceViewProps) {
  const isZh = lang === 'zh';
  const isEngineer = expMode === 'engineer';

  const [quickFilter, setQuickFilter] = useState<QuickFilter>(
    initialRationalPain ? 'rational_2_3' : initialUnreplied ? 'unreplied' : 'all'
  );
  const [categoryFilter, setCategoryFilter] = useState<string>(initialCategory ?? 'all');
  const [display, setDisplay] = useState<ViewDisplay>('wall');
  const [searchQuery, setSearchQuery] = useState('');
  const [storyPreset, setStoryPreset] = useState<StoryPreset>('none');
  const [visibleCount, setVisibleCount] = useState(18);

  useEffect(() => {
    if (initialRationalPain) {
      setQuickFilter('rational_2_3');
      setCategoryFilter('all');
    } else if (initialUnreplied) {
      setQuickFilter('unreplied');
      setCategoryFilter('all');
    } else if (initialCategory) {
      setCategoryFilter(initialCategory);
      setQuickFilter('all');
    }
  }, [initialCategory, initialRationalPain, initialUnreplied]);

  useEffect(() => {
    if (!isEngineer && display === 'table') {
      setDisplay('wall');
    }
  }, [isEngineer, display]);

  // Reset pagination when switching matchup
  useEffect(() => {
    setVisibleCount(18);
    setStoryPreset('none');
  }, [evidence.matchup_id]);

  const searchIndex = useMemo(
    () => buildEvidenceSearchIndex(evidence.records, mode),
    [evidence.records, mode]
  );

  const searchHitSet = useMemo(() => {
    if (!searchQuery.trim()) return null;
    return new Set(searchEvidenceIds(searchIndex, searchQuery, 200));
  }, [searchIndex, searchQuery]);

  const filtered = useMemo(() => {
    return evidence.records.filter((r) => {
      if (quickFilter === 'rational_2_3' && r.rating !== 2 && r.rating !== 3) return false;
      if (quickFilter === 'critical_1' && r.rating !== 1) return false;
      if (quickFilter === 'unreplied' && (r.reply_content !== null || (r.rating !== null && r.rating > 2))) {
        return false;
      }
      if (quickFilter === 'abstain' && r.category !== 'ABSTAIN') return false;
      if (quickFilter === 'l2_audited' && !r.l2_audited) return false;
      if (categoryFilter !== 'all' && r.category !== categoryFilter) return false;
      if (searchHitSet && !searchHitSet.has(r.record_id)) return false;
      return true;
    });
  }, [evidence.records, quickFilter, categoryFilter, searchHitSet]);

  const sortedWall = useMemo(() => {
    return filtered
      .slice()
      .sort(
        (a, b) =>
          Number(b.l2_audited) - Number(a.l2_audited) || (b.thumbs_up ?? 0) - (a.thumbs_up ?? 0)
      );
  }, [filtered]);

  const quickCounts = useMemo(() => {
    let rational = 0;
    let crit1 = 0;
    let unreplied = 0;
    let abstain = 0;
    let l2 = 0;
    for (const r of evidence.records) {
      if (r.rating === 2 || r.rating === 3) rational++;
      if (r.rating === 1) crit1++;
      if (r.reply_content === null && r.rating !== null && r.rating <= 2) unreplied++;
      if (r.category === 'ABSTAIN') abstain++;
      if (r.l2_audited) l2++;
    }
    return { rational, crit1, unreplied, abstain, l2 };
  }, [evidence.records]);

  const storyPredicate = useMemo<((rec: EvidenceRecord) => boolean) | null>(() => {
    switch (storyPreset) {
      case 'paywall':
        return (r) => r.category === 'pricing_paywall';
      case 'stability':
        return (r) => r.category === 'stability_performance' || r.category === 'connectivity_hardware';
      case 'unreplied_low':
        return (r) => r.reply_content === null && r.rating !== null && r.rating <= 2;
      case 'ironic':
        return (r) => r.is_ironic_or_implicit || r.l2_audited;
      default:
        return null;
    }
  }, [storyPreset]);

  const hasFilters = quickFilter !== 'all' || categoryFilter !== 'all' || searchQuery.trim() !== '';

  const pills: Array<{ id: QuickFilter; label: string }> = [
    { id: 'all', label: isZh ? `全部 (${formatInt(evidence.records.length)})` : `All (${formatInt(evidence.records.length)})` },
    { id: 'rational_2_3', label: isZh ? `2–3★ 理性建议 (${formatInt(quickCounts.rational)})` : `2–3★ Constructive (${formatInt(quickCounts.rational)})` },
    { id: 'critical_1', label: isZh ? `1★ 严重差评 (${formatInt(quickCounts.crit1)})` : `1★ Critical (${formatInt(quickCounts.crit1)})` },
    { id: 'unreplied', label: isZh ? `官方未回复 (${formatInt(quickCounts.unreplied)})` : `Unreplied 1–2★ (${formatInt(quickCounts.unreplied)})` },
  ];

  if (isEngineer) {
    pills.push(
      { id: 'abstain', label: isZh ? `存疑拒答 (${formatInt(quickCounts.abstain)})` : `ABSTAIN (${formatInt(quickCounts.abstain)})` },
      { id: 'l2_audited', label: isZh ? `L2 已复核 (${formatInt(quickCounts.l2)})` : `L2 Audited (${formatInt(quickCounts.l2)})` }
    );
  }

  return (
    <div className="space-y-6">
      {/* Header + Search + Display Segmented Switch */}
      <section className="apple-card p-6 sm:p-7">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <h1 className="text-[24px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
              {isZh ? '用户原声' : 'Real User Voices'}
            </h1>
            <p className="mt-1 text-[14px] text-[var(--apple-ink-2)] tabular-nums">
              {isZh
                ? `当前展示 ${formatInt(filtered.length)} / ${formatInt(evidence.records.length)} 条真实反馈，点击任意卡片或散点查看全文高亮。`
                : `Showing ${formatInt(filtered.length)} of ${formatInt(evidence.records.length)} captured records. Click any card or dot for full UTF-16 highlighting.`}
            </p>
          </div>

          {/* Segmented toggle */}
          <div
            role="tablist"
            aria-label={isZh ? '切换展示视图' : 'Switch display mode'}
            className="inline-flex shrink-0 self-start rounded-full bg-[var(--apple-surface-subtle)] p-1 md:self-auto"
          >
            <button
              type="button"
              role="tab"
              aria-selected={display === 'wall'}
              onClick={() => setDisplay('wall')}
              className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-all ${
                display === 'wall'
                  ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-sm'
                  : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
              }`}
            >
              {isZh ? '精选原声墙' : 'Quote Wall'}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={display === 'beeswarm'}
              onClick={() => setDisplay('beeswarm')}
              className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-all ${
                display === 'beeswarm'
                  ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-sm'
                  : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
              }`}
            >
              {isZh ? '互动分布蜂群图' : 'Beeswarm Map'}
            </button>
            {isEngineer && (
              <button
                type="button"
                role="tab"
                aria-selected={display === 'table'}
                onClick={() => setDisplay('table')}
                className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-all ${
                  display === 'table'
                    ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-sm'
                    : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
                }`}
              >
                {isZh ? '全字段数据表' : 'Full Table'}
              </button>
            )}
          </div>
        </div>

        {/* Search Input + Plain Filter Pills */}
        <div className="mt-5 flex flex-col gap-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--apple-ink-3)]" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={getDynamicPlaceholder(evidence.matchup_id, lang)}
              aria-label={isZh ? '搜索原声关键词' : 'Search voices'}
              className="h-11 w-full rounded-full bg-[var(--apple-surface-subtle)] pl-11 pr-4 text-[14px] text-[var(--apple-ink-1)] placeholder-[var(--apple-ink-3)] focus:bg-[var(--apple-surface)] focus:shadow-[var(--apple-shadow-card)] focus:outline-none focus:ring-2 focus:ring-[var(--apple-blue)]/40"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {pills.map((pill) => {
              const active = quickFilter === pill.id;
              return (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => setQuickFilter(pill.id)}
                  className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium tabular-nums transition-colors ${
                    active
                      ? 'bg-[var(--apple-blue)] text-white'
                      : 'bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
                  }`}
                >
                  {pill.label}
                </button>
              );
            })}

            {categoryFilter !== 'all' && (
              <span className="inline-flex items-center gap-1 rounded-full bg-[var(--apple-blue-soft)] px-3 py-1.5 text-[13px] font-medium text-[var(--apple-blue-link)]">
                {getCategoryLabel(categoryFilter, lang)}
              </span>
            )}

            {hasFilters && (
              <button
                type="button"
                onClick={() => {
                  setQuickFilter('all');
                  setCategoryFilter('all');
                  setSearchQuery('');
                }}
                className="inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-[13px] font-medium text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>{isZh ? '重置' : 'Reset'}</span>
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Display 1: Default 3-Col Quote Wall */}
      {display === 'wall' && (
        <>
          {sortedWall.length === 0 ? (
            <div className="apple-card px-6 py-16 text-center text-[14px] text-[var(--apple-ink-2)]">
              {isZh ? '当前筛选条件下暂无匹配原声，试试重置筛选。' : 'No matching voices. Try resetting filters.'}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
              {sortedWall.slice(0, visibleCount).map((rec) => {
                const seg = sliceHighlightUtf16(
                  rec.full_text,
                  rec.quote_start_utf16,
                  rec.quote_end_utf16,
                  rec.verbatim_quote
                );
                const catLabel = pickBilingualText(
                  lang,
                  rec.category_label_zh,
                  rec.category_label_en,
                  getCategoryLabel(rec.category, lang)
                );
                const subLabel = getSubIssueLabel(
                  rec.sub_issue,
                  lang,
                  rec.sub_issue_label_zh,
                  rec.sub_issue_label_en
                );
                const isSelected = rec.record_id === selectedRecordId;
                const displayText = seg.match ? seg.match : rec.full_text.slice(0, 120);

                return (
                  <button
                    key={rec.record_id}
                    type="button"
                    onClick={() => onSelectRecord(rec)}
                    className={`apple-card flex h-full flex-col p-6 text-left transition-all hover:-translate-y-0.5 ${
                      isSelected ? 'ring-2 ring-[var(--apple-blue)]' : ''
                    }`}
                  >
                    {/* Meta strip: 地区 · 星级 · 中文痛点 · 回复状态 */}
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-[var(--apple-ink-2)]">
                      <span>{getMarketLabel(rec.market, lang)}</span>
                      <span>·</span>
                      <span className="font-medium text-[var(--apple-ink-1)] tabular-nums">
                        {rec.rating !== null ? `${rec.rating}★` : 'GitHub'}
                      </span>
                      <span>·</span>
                      <span className="text-[var(--apple-blue-link)]">{catLabel}</span>
                    </div>

                    {/* Soft-highlighted UTF-16 verbatim quote */}
                    <blockquote className="mt-3.5 flex-1 text-[15px] leading-[1.68] text-[var(--apple-ink-1)]">
                      <span className="rounded-[6px] bg-[var(--apple-blue-soft)] box-decoration-clone px-1.5 py-0.5">
                        「{displayText}」
                      </span>
                    </blockquote>

                    {/* 1-line summary */}
                    <p className="mt-3.5 line-clamp-1 text-[13px] text-[var(--apple-ink-2)]">
                      {(isZh ? rec.summary_zh : rec.summary_en) || subLabel}
                    </p>

                    {/* Footer status */}
                    <div className="mt-4 flex items-center justify-between gap-2 border-t border-[var(--apple-hairline)] pt-3 text-[12px] text-[var(--apple-ink-3)]">
                      <span className="inline-flex items-center gap-1">
                        <MessageSquareReply className="h-3.5 w-3.5" />
                        <span>
                          {rec.reply_content
                            ? isZh
                              ? '官方已回复'
                              : 'Replied'
                            : isZh
                            ? '暂未回复'
                            : 'No reply'}
                        </span>
                      </span>

                      {isEngineer ? (
                        <span className="truncate font-mono tabular-nums">
                          {rec.record_id.slice(0, 12)}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[var(--apple-green)]">
                          <ShieldCheck className="h-3.5 w-3.5" />
                          <span>{isZh ? '已锚定' : 'Grounded'}</span>
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {sortedWall.length > visibleCount && (
            <div className="flex justify-center pt-2">
              <button
                type="button"
                onClick={() => setVisibleCount((n) => n + 18)}
                className="rounded-full bg-[var(--apple-surface)] px-6 py-2.5 text-[14px] font-medium text-[var(--apple-ink-1)] shadow-[var(--apple-shadow-card)] transition-opacity hover:opacity-85 tabular-nums"
              >
                {isZh
                  ? `展开更多原声（剩余 ${formatInt(sortedWall.length - visibleCount)} 条）`
                  : `Show more voices (${formatInt(sortedWall.length - visibleCount)} remaining)`}
              </button>
            </div>
          )}
        </>
      )}

      {/* Display 2: Interactive Beeswarm with 4 Pudding Story Presets */}
      {display === 'beeswarm' && (
        <section className="apple-card overflow-hidden p-5 sm:p-7">
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <span className="mr-1 text-[12px] font-medium text-[var(--apple-ink-3)]">
              {isZh ? '故事高亮：' : 'Highlight story:'}
            </span>
            {[
              { id: 'none' as StoryPreset, zh: '全部散点', en: 'All dots' },
              { id: 'paywall' as StoryPreset, zh: '付费墙争议', en: 'Paywall friction' },
              { id: 'stability' as StoryPreset, zh: '稳定性与断连', en: 'Stability & link' },
              { id: 'unreplied_low' as StoryPreset, zh: '未回复 1–2★', en: 'Unreplied 1–2★' },
              { id: 'ironic' as StoryPreset, zh: '反讽 / 复核点', en: 'Implicit & L2' },
            ].map((preset) => {
              const active = storyPreset === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => setStoryPreset(preset.id)}
                  className={`rounded-full px-3 py-1 text-[12px] font-medium transition-colors ${
                    active
                      ? 'bg-[var(--apple-blue)] text-white'
                      : 'bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
                  }`}
                >
                  {isZh ? preset.zh : preset.en}
                </button>
              );
            })}
          </div>

          <BeeswarmChart
            records={filtered}
            lanes={evidence.beeswarm_meta.lanes}
            xMin={evidence.beeswarm_meta.x_min}
            xMax={evidence.beeswarm_meta.x_max}
            yMin={evidence.beeswarm_meta.y_min}
            yMax={evidence.beeswarm_meta.y_max}
            mode={mode}
            lang={lang}
            theme={theme}
            selectedId={selectedRecordId}
            storyPredicate={storyPredicate}
            matchupId={evidence.matchup_id}
            onSelectRecord={onSelectRecord}
          />
        </section>
      )}

      {/* Display 3: Engineer-Only Full Field Data Table */}
      {display === 'table' && isEngineer && (
        <section className="apple-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] border-collapse text-left text-[12px]">
              <thead className="border-b border-[var(--apple-hairline)] bg-[var(--apple-surface-subtle)]/60 text-[var(--apple-ink-2)]">
                <tr>
                  <th className="px-4 py-3 font-medium">record_id</th>
                  <th className="px-3 py-3 font-medium">{isZh ? '对象 / 地区' : 'Brand / Market'}</th>
                  <th className="px-3 py-3 font-medium">{isZh ? '星级 · 版本' : 'Rating · Ver'}</th>
                  <th className="px-3 py-3 font-medium">category</th>
                  <th className="px-3 py-3 font-medium">{isZh ? '原文摘录' : 'Verbatim Quote'}</th>
                  <th className="px-4 py-3 text-right font-medium">L1 / L2</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--apple-hairline)]">
                {sortedWall.slice(0, 80).map((rec) => (
                  <tr
                    key={rec.record_id}
                    onClick={() => onSelectRecord(rec)}
                    className={`cursor-pointer transition-colors hover:bg-[var(--apple-surface-subtle)]/50 ${
                      rec.record_id === selectedRecordId ? 'bg-[var(--apple-blue-soft)]' : ''
                    }`}
                  >
                    <td className="max-w-[160px] truncate px-4 py-3 font-mono text-[var(--apple-blue-link)] tabular-nums">
                      {rec.record_id}
                    </td>
                    <td className="px-3 py-3 whitespace-nowrap text-[var(--apple-ink-1)]">
                      <div>
                        {pickLocalizedLabel(
                          mode,
                          pickBilingualText(lang, rec.brand_label_neutral_zh, undefined, rec.brand_label_neutral),
                          pickBilingualText(lang, rec.brand_label_real_zh, undefined, rec.brand_label_real)
                        )}
                      </div>
                      <div className="text-[var(--apple-ink-3)]">
                        {getMarketLabel(rec.market, lang)} · {formatDateShort(rec.created_at)}
                      </div>
                    </td>
                    <td className="px-3 py-3 font-mono whitespace-nowrap text-[var(--apple-ink-2)] tabular-nums">
                      {rec.rating !== null ? `${rec.rating}★` : 'GH'} · {rec.version || '–'}
                    </td>
                    <td className="px-3 py-3 font-mono whitespace-nowrap text-[var(--apple-ink-2)]">
                      {rec.category}
                    </td>
                    <td className="max-w-[300px] truncate px-3 py-3 text-[var(--apple-ink-1)]">
                      「{rec.verbatim_quote || rec.full_text.slice(0, 80)}」
                    </td>
                    <td className="px-4 py-3 text-right font-mono whitespace-nowrap text-[var(--apple-green)]">
                      {rec.l1_verified ? 'L1' : '–'}
                      {rec.l2_audited ? ' · L2' : ''}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
