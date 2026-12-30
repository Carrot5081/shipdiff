import { useEffect, useState } from 'react';
import {
  X,
  Copy,
  Check,
  ShieldCheck,
  MessageSquareReply,
  ThumbsUp,
  Clock,
} from 'lucide-react';
import type { EvidenceRecord, ExperienceMode, UiLang, ViewMode } from '../types/shipdiff';
import { sliceHighlightUtf16 } from '../lib/highlightUtf16';
import {
  formatDateShort,
  formatHours,
  getCategoryLabel,
  getComplianceTierLabel,
  getMarketLabel,
  getSourceLabel,
  getSubIssueLabel,
} from '../lib/format';
import { pickBilingualText, pickLocalizedLabel } from '../lib/compliance';
import { copyTextWithFallback } from '../lib/copy';
import { DisclosureSection } from './DisclosureSection';

interface EvidenceDrawerProps {
  record: EvidenceRecord | null;
  onClose: () => void;
  mode: ViewMode;
  lang?: UiLang;
  expMode?: ExperienceMode;
}

export function EvidenceDrawer({
  record,
  onClose,
  mode,
  lang = 'zh',
  expMode = 'reader',
}: EvidenceDrawerProps) {
  const [copiedId, setCopiedId] = useState(false);

  useEffect(() => {
    setCopiedId(false);
  }, [record?.record_id]);

  useEffect(() => {
    if (!record) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [record, onClose]);

  if (!record) return null;

  const isZh = lang === 'zh';
  const seg = sliceHighlightUtf16(
    record.full_text,
    record.quote_start_utf16,
    record.quote_end_utf16,
    record.verbatim_quote
  );

  const brandLabel = pickLocalizedLabel(
    mode,
    pickBilingualText(lang, record.brand_label_neutral_zh, undefined, record.brand_label_neutral),
    pickBilingualText(lang, record.brand_label_real_zh, undefined, record.brand_label_real)
  );
  const categoryLabel = pickBilingualText(
    lang,
    record.category_label_zh,
    record.category_label_en,
    getCategoryLabel(record.category, lang)
  );
  const subIssueLabel = getSubIssueLabel(
    record.sub_issue,
    lang,
    record.sub_issue_label_zh,
    record.sub_issue_label_en
  );
  const tier = getComplianceTierLabel(record.source_compliance_tier, lang);

  const headline =
    (isZh ? record.summary_zh : record.summary_en) ||
    record.summary_zh ||
    record.summary_en ||
    categoryLabel;

  const handleCopyId = async () => {
    const ok = await copyTextWithFallback(record.record_id);
    if (ok) {
      setCopiedId(true);
      setTimeout(() => setCopiedId(false), 1600);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-end bg-black/30 backdrop-blur-[2px] sm:items-stretch"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={isZh ? '用户原声详情' : 'Evidence detail'}
    >
      <aside
        className="apple-glass-drawer flex max-h-[88dvh] w-full flex-col overflow-hidden rounded-t-[24px] border-t border-[var(--apple-hairline)] sm:h-full sm:max-h-none sm:w-[min(460px,92vw)] sm:rounded-l-[24px] sm:rounded-tr-none sm:border-l sm:border-t-0"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-[var(--apple-hairline)] px-6 py-5">
          <div className="min-w-0 flex-1">
            <div className="mb-1.5 flex flex-wrap items-center gap-2 text-[12px] text-[var(--apple-ink-2)]">
              <span className="font-medium text-[var(--apple-ink-1)]">{brandLabel}</span>
              <span>·</span>
              <span>{getMarketLabel(record.market, lang)}</span>
              <span>·</span>
              <span className="tabular-nums">
                {record.rating !== null ? `${record.rating}★` : 'GitHub'}
              </span>
              {record.l1_verified && (
                <span className="inline-flex items-center gap-1 rounded-full bg-[var(--apple-green-bg)] px-2 py-0.5 text-[12px] font-medium text-[var(--apple-green)]">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {isZh ? '原文核验' : 'Verified'}
                </span>
              )}
            </div>
            <h2 className="text-[18px] font-semibold leading-snug tracking-tight text-[var(--apple-ink-1)]">
              {headline}
            </h2>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label={isZh ? '关闭原声详情' : 'Close drawer'}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          {/* Category & Sub-issue chips */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-[var(--apple-blue-soft)] px-3 py-1 text-[12px] font-medium text-[var(--apple-blue-link)]">
              {categoryLabel}
            </span>
            <span className="rounded-full bg-[var(--apple-surface-subtle)] px-3 py-1 text-[12px] font-medium text-[var(--apple-ink-2)]">
              {subIssueLabel}
            </span>
            {record.is_ironic_or_implicit && (
              <span className="rounded-full bg-[var(--apple-amber-bg)] px-3 py-1 text-[12px] font-medium text-[var(--apple-amber)]">
                {isZh ? '含反讽或隐含抱怨' : 'Implicit / ironic'}
              </span>
            )}
          </div>

          {/* 15px Verbatim Text with exact UTF-16 highlight */}
          <section className="rounded-[20px] bg-[var(--apple-surface)] p-5 shadow-[var(--apple-shadow-card)]">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-[12px] text-[var(--apple-ink-3)]">
              <span>{isZh ? '用户完整原话' : 'Full Verbatim Text'}</span>
              <button
                type="button"
                onClick={handleCopyId}
                className="inline-flex items-center gap-1 rounded-full bg-[var(--apple-surface-subtle)] px-2.5 py-0.5 text-[12px] text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
              >
                {copiedId ? (
                  <>
                    <Check className="h-3 w-3 text-[var(--apple-green)]" />
                    <span>{isZh ? '已复制编号' : 'Copied ID'}</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3 w-3" />
                    <span>{isZh ? '复制编号' : 'Copy ID'}</span>
                  </>
                )}
              </button>
            </div>
            <p className="whitespace-pre-wrap break-words text-[15px] leading-[1.75] text-[var(--apple-ink-1)]">
              {seg.before}
              {seg.match && (
                <mark
                  data-testid="utf16-highlight"
                  className="rounded-[4px] bg-[var(--apple-blue-soft)] px-1 py-0.5 text-[var(--apple-ink-1)] underline decoration-[var(--apple-blue)] decoration-2 underline-offset-4"
                >
                  {seg.match}
                </mark>
              )}
              {seg.after}
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-[var(--apple-ink-3)] tabular-nums">
              <span>{formatDateShort(record.created_at)}</span>
              {record.version && (
                <span>
                  {isZh ? `版本 ${record.version}` : `v${record.version}`}
                </span>
              )}
              <span className="inline-flex items-center gap-1">
                <ThumbsUp className="h-3 w-3" />
                {record.thumbs_up}
              </span>
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3 w-3" />
                {record.reply_latency_hours !== null
                  ? formatHours(record.reply_latency_hours, 1, lang)
                  : isZh
                  ? '暂无官方回复'
                  : 'No reply'}
              </span>
            </div>
          </section>

          {/* Official Developer Reply */}
          {record.reply_content && (
            <section className="rounded-[20px] bg-[var(--apple-green-bg)] p-5">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[12px]">
                <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--apple-green)]">
                  <MessageSquareReply className="h-4 w-4" />
                  {isZh ? '官方开发者回复' : 'Official Developer Reply'}
                </span>
                <span className="text-[var(--apple-ink-2)] tabular-nums">
                  {record.replied_at ? formatDateShort(record.replied_at) : ''}
                  {record.reply_latency_hours !== null
                    ? ` · ${formatHours(record.reply_latency_hours, 1, lang)}`
                    : ''}
                </span>
              </div>
              <p className="whitespace-pre-wrap break-words text-[14px] leading-relaxed text-[var(--apple-ink-1)]">
                {record.reply_content}
              </p>
            </section>
          )}

          {/* Folded Technical Metadata & L1/L2 Logs (auto-expanded in Engineer Mode) */}
          <DisclosureSection
            title={isZh ? '底层证据元数据与核验日志' : 'Technical Metadata & Audit Logs'}
            badge={record.l2_audited ? (isZh ? 'L2 已复核' : 'L2 Audited') : 'L1'}
            forceOpen={expMode === 'engineer'}
          >
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[12px]">
              <div className="col-span-2">
                <dt className="text-[var(--apple-ink-3)]">record_id</dt>
                <dd className="mt-0.5 break-all font-mono text-[var(--apple-ink-1)] tabular-nums">
                  {record.record_id}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--apple-ink-3)]">
                  {isZh ? 'UTF-16 字符偏移' : 'UTF-16 Span'}
                </dt>
                <dd className="mt-0.5 font-mono text-[var(--apple-ink-1)] tabular-nums">
                  [{record.quote_start_utf16}, {record.quote_end_utf16})
                </dd>
              </div>
              <div>
                <dt className="text-[var(--apple-ink-3)]">
                  {isZh ? '抽取置信度' : 'Confidence'}
                </dt>
                <dd className="mt-0.5 font-mono text-[var(--apple-ink-1)] tabular-nums">
                  {(record.confidence * 100).toFixed(0)}%
                </dd>
              </div>
              <div>
                <dt className="text-[var(--apple-ink-3)]">
                  {isZh ? '来源渠道' : 'Source'}
                </dt>
                <dd className="mt-0.5 text-[var(--apple-ink-1)]">
                  {getSourceLabel(record.source, lang)} · {tier.shortLabel}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--apple-ink-3)]">
                  {isZh ? 'L2 复核结论' : 'L2 Verdict'}
                </dt>
                <dd className="mt-0.5 font-mono text-[var(--apple-ink-1)]">
                  {record.l2_audited ? record.l2_verdict || 'AUDITED' : 'L1 ONLY'}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--apple-ink-3)]">category / sub_issue</dt>
                <dd className="mt-0.5 break-all font-mono text-[var(--apple-ink-2)]">
                  {record.category} / {record.sub_issue}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--apple-ink-3)]">severity / lang</dt>
                <dd className="mt-0.5 font-mono text-[var(--apple-ink-2)]">
                  {record.severity} · {record.lang}
                </dd>
              </div>
              {record.l2_note && (
                <div className="col-span-2 rounded-[12px] bg-[var(--apple-surface-subtle)] p-3">
                  <dt className="text-[var(--apple-ink-3)]">
                    {isZh ? 'L2 复核备注' : 'L2 Audit Note'}
                  </dt>
                  <dd className="mt-1 leading-relaxed text-[var(--apple-ink-1)]">
                    {record.l2_note}
                  </dd>
                </div>
              )}
            </dl>
          </DisclosureSection>
        </div>
      </aside>
    </div>
  );
}
