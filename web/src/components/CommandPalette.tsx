import { useEffect, useMemo, useState } from 'react';
import { Command } from 'cmdk';
import { Search, ShieldCheck, X } from 'lucide-react';
import type { EvidenceRecord, ExperienceMode, UiLang, ViewMode } from '../types/shipdiff';
import { buildEvidenceSearchIndex, searchEvidenceIds } from '../lib/chineseSearch';
import { getCategoryLabel, getMarketLabel } from '../lib/format';
import { pickBilingualText, pickLocalizedLabel } from '../lib/compliance';

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  records: EvidenceRecord[];
  mode: ViewMode;
  lang: UiLang;
  expMode: ExperienceMode;
  onSelectRecord: (record: EvidenceRecord) => void;
}

export function CommandPalette({
  open,
  onOpenChange,
  records,
  mode,
  lang,
  expMode,
  onSelectRecord,
}: CommandPaletteProps) {
  const [query, setQuery] = useState('');
  const isZh = lang === 'zh';

  useEffect(() => {
    if (!open) {
      setQuery('');
      return;
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onOpenChange(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onOpenChange]);

  const { index, byId } = useMemo(() => {
    const map = new Map<string, EvidenceRecord>();
    for (const r of records) map.set(r.record_id, r);
    return {
      index: buildEvidenceSearchIndex(records, mode),
      byId: map,
    };
  }, [records, mode]);

  const matchedRecords = useMemo(() => {
    if (!query.trim()) {
      return records
        .slice()
        .sort(
          (a, b) =>
            Number(b.l2_audited) - Number(a.l2_audited) || (b.thumbs_up ?? 0) - (a.thumbs_up ?? 0)
        )
        .slice(0, 10);
    }
    const ids = searchEvidenceIds(index, query, 24);
    return ids.map((id) => byId.get(id)).filter((r): r is EvidenceRecord => Boolean(r));
  }, [query, index, byId, records]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/30 px-4 pt-[12vh] backdrop-blur-[2px]"
      onClick={() => onOpenChange(false)}
    >
      <div
        className="apple-glass-drawer w-full max-w-[640px] overflow-hidden rounded-[22px] border border-[var(--apple-hairline)]"
        onClick={(e) => e.stopPropagation()}
      >
        <Command shouldFilter={false} className="flex flex-col">
          <div className="flex items-center gap-3 border-b border-[var(--apple-hairline)] px-4 py-3.5">
            <Search className="h-4 w-4 shrink-0 text-[var(--apple-ink-2)]" />
            <Command.Input
              autoFocus
              value={query}
              onValueChange={setQuery}
              placeholder={
                isZh
                  ? '搜索真实原声（例如：付费墙、断连、闪退、crash）'
                  : 'Search voices in Chinese or English (e.g. paywall, crash, 付费墙)'
              }
              className="w-full bg-transparent text-[15px] text-[var(--apple-ink-1)] placeholder-[var(--apple-ink-3)] focus:outline-none"
            />
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              aria-label={isZh ? '关闭搜索' : 'Close search'}
              className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>

          <Command.List className="max-h-[54dvh] overflow-y-auto p-2">
            {matchedRecords.length === 0 ? (
              <div className="px-4 py-10 text-center text-[13px] text-[var(--apple-ink-2)]">
                {isZh ? `未找到与「${query}」匹配的用户原声。` : `No voices matched "${query}".`}
              </div>
            ) : (
              <Command.Group
                heading={
                  <span className="px-3 py-1.5 text-[12px] font-medium text-[var(--apple-ink-3)]">
                    {query.trim()
                      ? isZh
                        ? `找到 ${matchedRecords.length} 条相关原声`
                        : `${matchedRecords.length} matching voices`
                      : isZh
                      ? `热门原声（共 ${records.length} 条已索引）`
                      : `Featured voices (${records.length} indexed)`}
                  </span>
                }
              >
                {matchedRecords.map((rec) => {
                  const brandLabel = pickLocalizedLabel(
                    mode,
                    pickBilingualText(
                      lang,
                      rec.brand_label_neutral_zh,
                      undefined,
                      rec.brand_label_neutral
                    ),
                    pickBilingualText(lang, rec.brand_label_real_zh, undefined, rec.brand_label_real)
                  );
                  const catLabel = pickBilingualText(
                    lang,
                    rec.category_label_zh,
                    rec.category_label_en,
                    getCategoryLabel(rec.category, lang)
                  );
                  return (
                    <Command.Item
                      key={rec.record_id}
                      value={rec.record_id}
                      onSelect={() => {
                        onSelectRecord(rec);
                        onOpenChange(false);
                      }}
                      className="flex cursor-pointer flex-col gap-1 rounded-[14px] px-3 py-2.5 text-left transition-colors aria-selected:bg-[var(--apple-blue-soft)]"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                        <div className="flex flex-wrap items-center gap-1.5 text-[var(--apple-ink-2)]">
                          <span className="font-medium text-[var(--apple-ink-1)]">
                            {brandLabel}
                          </span>
                          <span>·</span>
                          <span className="tabular-nums">
                            {rec.rating !== null ? `${rec.rating}★` : 'GitHub'}
                          </span>
                          <span>·</span>
                          <span>{getMarketLabel(rec.market, lang)}</span>
                          <span className="rounded-full bg-[var(--apple-surface-subtle)] px-2 py-0.5 text-[12px] text-[var(--apple-ink-2)]">
                            {catLabel}
                          </span>
                        </div>
                        {rec.l1_verified && (
                          <span className="inline-flex items-center gap-1 text-[12px] text-[var(--apple-green)]">
                            <ShieldCheck className="h-3.5 w-3.5" />
                            <span>{isZh ? '已核验' : 'Verified'}</span>
                          </span>
                        )}
                      </div>
                      <p className="line-clamp-1 text-[14px] text-[var(--apple-ink-1)]">
                        「{rec.verbatim_quote || rec.full_text.slice(0, 100)}」
                      </p>
                      <p className="line-clamp-1 text-[12px] text-[var(--apple-ink-2)]">
                        {isZh ? rec.summary_zh || rec.summary_en : rec.summary_en || rec.summary_zh}
                      </p>
                      {expMode === 'engineer' && (
                        <span className="font-mono text-[12px] text-[var(--apple-ink-3)] tabular-nums">
                          {rec.record_id}
                        </span>
                      )}
                    </Command.Item>
                  );
                })}
              </Command.Group>
            )}
          </Command.List>
        </Command>
      </div>
    </div>
  );
}
