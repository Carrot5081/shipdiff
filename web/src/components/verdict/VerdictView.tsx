import { ArrowRight, ChevronRight, Terminal } from 'lucide-react';
import type { EvidenceBadge, ExperienceMode, MatchupSummary, ThemeMode, UiLang, ViewMode } from '../../types/shipdiff';
import {
  formatInt,
  formatPct,
  getMarketLabel,
  trimWordBoundary,
} from '../../lib/format';
import { pickBilingualText, pickLocalizedLabel } from '../../lib/compliance';
import { InlineStatToken } from './InlineStatToken';
import { CategoryDiffTable } from './CategoryDiffTable';
import { JCurveChart } from './JCurveChart';
import { SecondaryDiffPanel } from './SecondaryDiffPanel';

interface VerdictViewProps {
  summary: MatchupSummary;
  mode: ViewMode;
  expMode: ExperienceMode;
  lang: UiLang;
  theme: ThemeMode;
  onSelectStat: (statId: string) => void;
  onOpenEvidenceId: (recordId: string) => void;
  onNavigateEvidenceFilter: (filter: {
    category?: string;
    rationalPain?: boolean;
    unreplied?: boolean;
  }) => void;
  onEnableEngineerMode: () => void;
}

function renderBadgeLabel(badge: EvidenceBadge, mode: ViewMode, lang: UiLang): string {
  const market = pickBilingualText(lang, badge.market_zh, undefined, getMarketLabel(badge.market, lang));
  const ratingStr = badge.rating !== null ? `${badge.rating}★` : 'GitHub';
  if (badge.quote_preview) {
    return `${market} · ${ratingStr}「${trimWordBoundary(badge.quote_preview, 24)}」`;
  }
  const brand = mode === 'neutral'
    ? pickBilingualText(lang, badge.brand_label_neutral_zh, badge.brand_label_neutral_en, '')
    : pickBilingualText(lang, badge.brand_label_real_zh, badge.brand_label_real_en, '');
  if (brand) {
    return `${brand} · ${market} · ${ratingStr}`;
  }
  // Fallback: avoid showing raw hex hashes like #6699dd in Reader Mode
  const cleaned = badge.label.replace(/GH★/g, 'GitHub').replace(/#[0-9a-f]{4,}/gi, '').trim();
  if (cleaned && cleaned.includes('·')) return cleaned;
  return `${market} · ${ratingStr}`;
}

export function VerdictView({
  summary,
  mode,
  expMode,
  lang,
  theme,
  onSelectStat,
  onOpenEvidenceId,
  onNavigateEvidenceFilter,
  onEnableEngineerMode,
}: VerdictViewProps) {
  const isZh = lang === 'zh';
  const isEngineer = expMode === 'engineer';
  const { kpis } = summary;

  // Prefer backend-flagged hero verdict, else index 0
  const heroIdx = Math.max(
    0,
    summary.verdicts.findIndex((v) => v.is_hero)
  );
  const heroVerdict = summary.verdicts[heroIdx];
  const secondaryVerdicts = summary.verdicts.filter((_, i) => i !== heroIdx);

  const heroTitle = heroVerdict
    ? mode === 'neutral'
      ? pickBilingualText(lang, heroVerdict.title_neutral_zh, heroVerdict.title_neutral_en, heroVerdict.title_neutral)
      : pickBilingualText(lang, heroVerdict.title_real_zh, heroVerdict.title_real_en, heroVerdict.title_real)
    : '';
  const heroBody = heroVerdict
    ? mode === 'neutral'
      ? pickBilingualText(lang, heroVerdict.body_neutral_zh, heroVerdict.body_neutral_en, heroVerdict.body_neutral)
      : pickBilingualText(lang, heroVerdict.body_real_zh, heroVerdict.body_real_en, heroVerdict.body_real)
    : '';
  const heroKicker = heroVerdict
    ? pickBilingualText(
        lang,
        heroVerdict.kicker_zh,
        heroVerdict.kicker_en,
        isZh ? '核心发现' : 'Key Finding'
      )
    : isZh
    ? '核心发现'
    : 'Key Finding';

  const heroDirection = heroVerdict
    ? pickBilingualText(lang, heroVerdict.direction_zh, heroVerdict.direction_en, '')
    : '';

  return (
    <div className="space-y-8 sm:space-y-10">
      {/* 1. Full-Width Hero Bento Card (Single Visual Anchor) */}
      {heroVerdict && (
        <section className="apple-card-hero p-7 sm:p-10">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="inline-flex items-center rounded-full bg-[var(--apple-surface-subtle)] px-3 py-1 text-[12px] font-medium text-[var(--apple-ink-2)]">
              {heroKicker}
            </span>
            {heroDirection && (
              <span className="inline-flex items-center rounded-full bg-[var(--apple-blue-soft)] px-3 py-1 text-[12px] font-medium text-[var(--apple-blue-link)]">
                {heroDirection}
              </span>
            )}
            {summary.is_byod_demo && (
              <span className="inline-flex items-center rounded-full bg-[var(--apple-green-bg)] px-3 py-1 text-[12px] font-medium text-[var(--apple-green)]">
                {isZh ? '脱敏工单示例' : 'BYOD Demo'}
              </span>
            )}
          </div>

          <h1 className="mt-4 max-w-[34ch] text-[26px] font-semibold leading-[1.22] tracking-tight text-[var(--apple-ink-1)] sm:text-[32px]">
            {heroTitle}
          </h1>

          <p className="mt-4 max-w-[65ch] text-[15px] leading-[1.75] text-[var(--apple-ink-2)] sm:text-[16px]">
            <InlineStatToken
              text={heroBody}
              statsRegistry={summary.stats_registry}
              onSelectStat={onSelectStat}
              expMode={expMode}
              lang={lang}
            />
          </p>

          {/* Human Quote Preview Chips (NO hex hashes) */}
          {heroVerdict.evidence_badges.length > 0 && (
            <div className="mt-6 flex flex-wrap gap-2">
              {heroVerdict.evidence_badges.slice(0, 3).map((b) => (
                <button
                  key={b.record_id}
                  type="button"
                  onClick={() => onOpenEvidenceId(b.record_id)}
                  className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-[var(--apple-surface-subtle)] px-3.5 py-2 text-left text-[13px] text-[var(--apple-ink-1)] transition-colors hover:bg-[var(--apple-blue-soft)] hover:text-[var(--apple-blue-link)]"
                >
                  <span className="truncate">{renderBadgeLabel(b, mode, lang)}</span>
                </button>
              ))}
            </div>
          )}

          {/* Hero CTAs */}
          <div className="mt-7 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => onNavigateEvidenceFilter({})}
              className="inline-flex h-11 items-center gap-1.5 whitespace-nowrap rounded-full bg-[var(--apple-blue)] px-6 text-[14px] font-medium text-white transition-colors hover:bg-[var(--apple-blue-hover)] active:scale-[0.98]"
            >
              <span>{isZh ? '查看真实用户原声' : 'Explore real voices'}</span>
              <ChevronRight className="h-4 w-4" />
            </button>

            {isEngineer ? (
              <button
                type="button"
                onClick={() => onSelectStat(heroVerdict.stat_refs[0] ?? Object.keys(summary.stats_registry)[0] ?? '')}
                className="inline-flex h-11 items-center gap-2 whitespace-nowrap rounded-full bg-[var(--apple-surface-subtle)] px-5 text-[14px] font-medium text-[var(--apple-ink-1)] transition-colors hover:opacity-85 active:scale-[0.98]"
              >
                <Terminal className="h-4 w-4 text-[var(--apple-blue-link)]" />
                <span>{isZh ? '打开 DuckDB SQL 验真' : 'Inspect DuckDB SQL'}</span>
                <span className="desktop-shortcut rounded bg-[var(--apple-surface)] px-1.5 py-0.5 text-[12px] text-[var(--apple-ink-3)]">
                  ~
                </span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onEnableEngineerMode}
                className="inline-flex h-11 items-center gap-1.5 whitespace-nowrap rounded-full bg-[var(--apple-surface-subtle)] px-5 text-[14px] font-medium text-[var(--apple-ink-1)] transition-colors hover:opacity-85 active:scale-[0.98]"
              >
                <span>{isZh ? '开启工程师模式验真' : 'Switch to Engineer Mode'}</span>
                <ArrowRight className="h-4 w-4 text-[var(--apple-ink-2)]" />
              </button>
            )}
          </div>
        </section>
      )}

      {/* 2. Secondary Verdicts (Calm 2-col row below Hero) */}
      {secondaryVerdicts.length > 0 && (
        <section className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {secondaryVerdicts.map((v) => {
            const title =
              mode === 'neutral'
                ? pickBilingualText(lang, v.title_neutral_zh, v.title_neutral_en, v.title_neutral)
                : pickBilingualText(lang, v.title_real_zh, v.title_real_en, v.title_real);
            const body =
              mode === 'neutral'
                ? pickBilingualText(lang, v.body_neutral_zh, v.body_neutral_en, v.body_neutral)
                : pickBilingualText(lang, v.body_real_zh, v.body_real_en, v.body_real);
            const kicker = pickBilingualText(
              lang,
              v.kicker_zh,
              v.kicker_en,
              isZh ? '延伸发现' : 'Supporting Finding'
            );

            return (
              <article key={v.id} className="apple-card flex flex-col p-6 sm:p-7">
                <div className="mb-2 flex items-center gap-2">
                  <span className="rounded-full bg-[var(--apple-surface-subtle)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--apple-ink-2)]">
                    {kicker}
                  </span>
                </div>
                <h2 className="text-[18px] font-semibold leading-snug tracking-tight text-[var(--apple-ink-1)]">
                  {title}
                </h2>
                <p className="mt-2.5 flex-1 text-[14px] leading-[1.7] text-[var(--apple-ink-2)]">
                  <InlineStatToken
                    text={body}
                    statsRegistry={summary.stats_registry}
                    onSelectStat={onSelectStat}
                    expMode={expMode}
                    lang={lang}
                  />
                </p>
                {v.evidence_badges.length > 0 && (
                  <div className="mt-4 flex flex-wrap gap-1.5">
                    {v.evidence_badges.slice(0, 2).map((b) => (
                      <button
                        key={b.record_id}
                        type="button"
                        onClick={() => onOpenEvidenceId(b.record_id)}
                        className="rounded-full bg-[var(--apple-surface-subtle)] px-3 py-1 text-[12px] text-[var(--apple-ink-2)] transition-colors hover:bg-[var(--apple-blue-soft)] hover:text-[var(--apple-blue-link)]"
                      >
                        {renderBadgeLabel(b, mode, lang)}
                      </button>
                    ))}
                  </div>
                )}
              </article>
            );
          })}
        </section>
      )}

      {/* 3. 3-Tile Apple Health Trust Strip */}
      <section className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="apple-card px-6 py-5">
          <div className="text-[13px] font-medium text-[var(--apple-ink-2)]">
            {isZh ? '实采公开反馈' : 'Real Captured Feedback'}
          </div>
          <div className="mt-1.5 text-[28px] font-semibold tracking-tight text-[var(--apple-ink-1)] tabular-nums">
            {formatInt(kpis.total_extracted)}
            <span className="ml-1.5 text-[14px] font-normal text-[var(--apple-ink-2)]">
              {isZh ? '条精析' : 'extracted'}
            </span>
          </div>
          {isEngineer && (
            <div className="mt-1 font-mono text-[12px] text-[var(--apple-ink-3)] tabular-nums">
              {formatInt(kpis.total_routed)} routed / {formatInt(kpis.total_raw)} raw
            </div>
          )}
        </div>

        <div className="apple-card px-6 py-5">
          <div className="text-[13px] font-medium text-[var(--apple-ink-2)]">
            {isZh ? '每句可点回原文' : 'Verbatim Grounding'}
          </div>
          <div className="mt-1.5 text-[28px] font-semibold tracking-tight text-[var(--apple-green)] tabular-nums">
            {formatPct(kpis.l1_verified_rate, 0)}
            <span className="ml-1.5 text-[14px] font-normal text-[var(--apple-ink-2)]">
              {isZh ? '字符级锚定' : 'UTF-16 anchored'}
            </span>
          </div>
          {isEngineer && (
            <div className="mt-1 font-mono text-[12px] text-[var(--apple-ink-3)] tabular-nums">
              L2: {formatInt(kpis.l2_audited_count)} ({formatPct(kpis.l2_faithfulness_rate, 1)}) · ABSTAIN {formatPct(kpis.abstain_rate)}
            </div>
          )}
        </div>

        <div className="apple-card px-6 py-5">
          <div className="text-[13px] font-medium text-[var(--apple-ink-2)]">
            {isZh ? '净分析工时' : 'Net Analyst Time'}
          </div>
          <div className="mt-1.5 text-[28px] font-semibold tracking-tight text-[var(--apple-ink-1)] tabular-nums">
            {kpis.net_hours.toFixed(1)}h
            <span className="ml-1.5 text-[14px] font-normal text-[var(--apple-ink-2)]">
              {isZh ? '省约 7×' : '~7× faster'}
            </span>
          </div>
          <div className="mt-1 text-[12px] text-[var(--apple-amber)] tabular-nums">
            {isZh
              ? `已含 ${kpis.human_audit_hours.toFixed(1)}h 人工复核税`
              : `incl. ${kpis.human_audit_hours.toFixed(1)}h human audit tax`}
          </div>
        </div>
      </section>

      {/* 4. Dumbbell Category Diff */}
      <CategoryDiffTable
        rows={summary.category_diffs}
        dataHealth={summary.data_health}
        mode={mode}
        expMode={expMode}
        lang={lang}
        onInspectStat={onSelectStat}
        onFilterCategory={(category) => onNavigateEvidenceFilter({ category })}
      />

      {/* 5. J-Curve Rational Goldmine + Official Reply Audit / Secondary Diff */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <JCurveChart
            data={summary.j_curve}
            theme={theme}
            lang={lang}
            onSelectRationalPain={() => onNavigateEvidenceFilter({ rationalPain: true })}
          />
        </div>
        <div className="lg:col-span-7">
          <SecondaryDiffPanel
            secondary={summary.secondary_diffs}
            supportAudit={summary.support_reply_audit}
            mode={mode}
            expMode={expMode}
            lang={lang}
            onFilterUnreplied={() => onNavigateEvidenceFilter({ unreplied: true })}
          />
        </div>
      </div>

      {/* Engineer-only subtle display name line */}
      {isEngineer && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-2 text-[12px] text-[var(--apple-ink-3)]">
          <span>
            {pickLocalizedLabel(mode, summary.display_name_neutral, summary.display_name_real)}
          </span>
          <span className="font-mono tabular-nums">
            {summary.taxonomy_version} · {kpis.significant_diffs_count} sig. diffs
          </span>
        </div>
      )}
    </div>
  );
}
