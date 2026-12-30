import { ArrowRight, Check, AlertCircle } from 'lucide-react';
import type { UiLang, WireframePatch } from '../../types/shipdiff';
import { pickBilingualText } from '../../lib/compliance';

interface WireframePatchCardProps {
  patch: WireframePatch;
  lang: UiLang;
}

export function WireframePatchCard({ patch, lang }: WireframePatchCardProps) {
  const isZh = lang === 'zh';

  const principle = pickBilingualText(lang, patch.principle_zh, patch.principle_en, patch.principle);
  const citation = pickBilingualText(lang, patch.citation_zh, patch.citation_en, patch.citation);

  const beforeSide = (isZh ? patch.before_zh : patch.before_en) ?? patch.before;
  const afterSide = (isZh ? patch.after_zh : patch.after_en) ?? patch.after;

  const beforeNotes = beforeSide.friction_notes ?? patch.before.friction_notes ?? [];
  const afterBadges = afterSide.badges ?? patch.after.badges ?? [];
  const afterNotes = afterSide.gain_notes ?? patch.after.gain_notes ?? [];

  return (
    <div className="mt-6 rounded-[20px] bg-[var(--apple-surface-subtle)] p-5 sm:p-6">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-[15px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
          {isZh ? '改版原型前后对比' : 'Paywall Prototype Before & After'}
        </h4>
        <span className="rounded-full bg-[var(--apple-surface)] px-3 py-1 text-[12px] font-medium text-[var(--apple-ink-2)] shadow-sm">
          {principle} · {citation}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_auto_1fr] md:items-stretch">
        {/* BEFORE: Soft-red pain phone mockup */}
        <div className="flex flex-col rounded-[18px] bg-[var(--apple-red-bg)] p-4">
          <div className="mb-3 flex items-center justify-between text-[12px] font-semibold text-[var(--apple-red)]">
            <span>{isZh ? '现状痛点' : 'Before · Friction'}</span>
          </div>

          <div className="flex-1 rounded-[18px] border border-[var(--apple-hairline)] bg-[var(--apple-surface)] p-5 text-center shadow-sm">
            <div className="mb-4 flex items-center justify-between">
              <div className="h-1.5 w-10 rounded-full bg-[var(--apple-surface-subtle)]" />
              <span className="text-[12px] text-[var(--apple-ink-3)]">×</span>
            </div>

            <div className="text-[15px] font-semibold text-[var(--apple-ink-1)]">
              {beforeSide.headline}
            </div>
            <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--apple-ink-2)]">
              {beforeSide.subtext}
            </p>

            <div className="my-4 rounded-[12px] bg-[var(--apple-surface-subtle)] px-3 py-2.5 text-[13px] font-medium text-[var(--apple-ink-1)] tabular-nums">
              {beforeSide.price_line}
            </div>

            <div className="rounded-full bg-[var(--apple-surface-subtle)] py-2.5 text-[13px] font-semibold text-[var(--apple-ink-2)]">
              {beforeSide.cta_label}
            </div>
          </div>

          <ul className="mt-3.5 space-y-1.5 text-[13px] leading-snug text-[var(--apple-ink-1)]">
            {beforeNotes.map((n, i) => (
              <li key={i} className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--apple-red)]" />
                <span>{n}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="hidden items-center justify-center md:flex">
          <ArrowRight className="h-5 w-5 text-[var(--apple-ink-3)]" />
        </div>

        {/* AFTER: Soft-green recommended phone mockup + Apple Blue button */}
        <div className="flex flex-col rounded-[18px] bg-[var(--apple-green-bg)] p-4">
          <div className="mb-3 flex items-center justify-between text-[12px] font-semibold text-[var(--apple-green)]">
            <span>{isZh ? '建议改版' : 'After · Proposed'}</span>
          </div>

          <div className="flex-1 rounded-[18px] border border-[var(--apple-hairline)] bg-[var(--apple-surface)] p-5 text-center shadow-sm">
            <div className="mb-4 flex items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1">
                {afterBadges.slice(0, 2).map((b, i) => (
                  <span
                    key={i}
                    className="rounded-full bg-[var(--apple-green-bg)] px-2 py-0.5 text-[12px] font-medium text-[var(--apple-green)]"
                  >
                    {b}
                  </span>
                ))}
              </div>
              <span className="shrink-0 text-[12px] font-medium text-[var(--apple-ink-2)]">
                {isZh ? '跳过' : 'Skip'}
              </span>
            </div>

            <div className="text-[15px] font-semibold text-[var(--apple-ink-1)]">
              {afterSide.headline}
            </div>
            <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--apple-ink-2)]">
              {afterSide.subtext}
            </p>

            <div className="my-4 rounded-[12px] bg-[var(--apple-green-bg)] px-3 py-2.5 text-[13px] font-medium text-[var(--apple-ink-1)] tabular-nums">
              {afterSide.price_line}
            </div>

            <div className="rounded-full bg-[var(--apple-blue)] py-2.5 text-[13px] font-semibold text-white">
              {afterSide.cta_label}
            </div>
          </div>

          <ul className="mt-3.5 space-y-1.5 text-[13px] leading-snug text-[var(--apple-ink-1)]">
            {afterNotes.map((n, i) => (
              <li key={i} className="flex items-start gap-2">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-[var(--apple-green)]" />
                <span>{n}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
