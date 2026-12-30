import { useEffect, useMemo, useState } from 'react';
import {
  ChevronDown,
  Copy,
  Check,
  FileCode2,
  FileText,
  CheckSquare,
} from 'lucide-react';
import type {
  EvidenceBadge,
  ExperienceMode,
  StatEntry,
  TeamId,
  TicketItem,
  UiLang,
  ViewMode,
} from '../../types/shipdiff';
import { getMarketLabel, TEAM_LABELS, trimWordBoundary } from '../../lib/format';
import { pickBilingualText } from '../../lib/compliance';
import { copyTextWithFallback } from '../../lib/copy';
import { WireframePatchCard } from './WireframePatchCard';
import { InlineStatToken } from '../verdict/InlineStatToken';

interface TicketsViewProps {
  tickets: TicketItem[];
  statsRegistry?: Record<string, StatEntry>;
  mode: ViewMode;
  expMode: ExperienceMode;
  lang: UiLang;
  onSelectStat: (statId: string) => void;
  onOpenEvidenceId: (recordId: string) => void;
}

const TEAM_FILTER_ORDER: Array<'all' | TeamId> = [
  'all',
  'rd_qa',
  'conversion_paywall',
  'support_ops',
  'competitive_intel',
];

function formatTicketBadge(badge: EvidenceBadge, lang: UiLang): string {
  const market = pickBilingualText(lang, badge.market_zh, undefined, getMarketLabel(badge.market, lang));
  const rating = badge.rating !== null ? `${badge.rating}★` : 'GitHub';
  if (badge.quote_preview) {
    return `${market} · ${rating}「${trimWordBoundary(badge.quote_preview, 22)}」`;
  }
  return `${market} · ${rating}`;
}

export function TicketsView({
  tickets,
  statsRegistry = {},
  mode,
  expMode,
  lang,
  onSelectStat,
  onOpenEvidenceId,
}: TicketsViewProps) {
  const isZh = lang === 'zh';
  const isEngineer = expMode === 'engineer';

  const [teamFilter, setTeamFilter] = useState<'all' | TeamId>('all');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const sorted = useMemo(
    () => tickets.slice().sort((a, b) => b.priority_score - a.priority_score),
    [tickets]
  );

  const filtered = useMemo(
    () => (teamFilter === 'all' ? sorted : sorted.filter((t) => t.team === teamFilter)),
    [sorted, teamFilter]
  );

  // Default: ONLY P1 highest-priority ticket expanded
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => {
    const first = sorted[0]?.id;
    return first ? new Set([first]) : new Set();
  });

  useEffect(() => {
    const first = sorted[0]?.id;
    if (isEngineer) {
      setExpandedIds(new Set(sorted.map((t) => t.id)));
    } else if (first) {
      setExpandedIds(new Set([first]));
    }
  }, [sorted, isEngineer]);

  const toggleTicket = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleCopy = async (key: string, text: string) => {
    const ok = await copyTextWithFallback(text);
    if (ok) {
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 1600);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header + Team Filter Pills */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-[26px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
            {isZh ? '行动工单' : 'Actionable Tickets'}
          </h1>
          <p className="mt-1 text-[14px] text-[var(--apple-ink-2)]">
            {isZh
              ? '按优先级自动排序，默认展开最紧急的一项，可一键复制给研发、产品或客服团队。'
              : 'Ranked dynamically by real impact metrics. Expand any card to inspect actions, prototypes, or copy Markdown.'}
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {TEAM_FILTER_ORDER.map((id) => {
            const active = teamFilter === id;
            const meta = id === 'all' ? null : TEAM_LABELS[id];
            const label =
              id === 'all'
                ? isZh
                  ? '全部'
                  : 'All'
                : isZh
                ? meta?.shortZh ?? id
                : meta?.shortEn ?? id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setTeamFilter(id)}
                className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-colors ${
                  active
                    ? 'bg-[var(--apple-blue)] text-white'
                    : 'bg-[var(--apple-surface)] text-[var(--apple-ink-2)] shadow-sm hover:text-[var(--apple-ink-1)]'
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Collapsible Ticket Cards */}
      <div className="space-y-4">
        {filtered.map((ticket, idx) => {
          const rankIdx = sorted.findIndex((t) => t.id === ticket.id);
          const isOpen = expandedIds.has(ticket.id) || (teamFilter !== 'all' && idx === 0);
          const teamMeta = TEAM_LABELS[ticket.team];
          const teamLabel = isZh ? teamMeta?.labelZh ?? ticket.team : teamMeta?.labelEn ?? ticket.team;

          const title =
            mode === 'neutral'
              ? pickBilingualText(lang, ticket.title_neutral_zh, ticket.title_neutral_en, ticket.title_neutral)
              : pickBilingualText(lang, ticket.title_real_zh, ticket.title_real_en, ticket.title_real);
          const summary =
            mode === 'neutral'
              ? pickBilingualText(lang, ticket.summary_neutral_zh, ticket.summary_neutral_en, ticket.summary_neutral)
              : pickBilingualText(lang, ticket.summary_real_zh, ticket.summary_real_en, ticket.summary_real);

          const actionItems =
            (isZh ? ticket.action_items_zh : ticket.action_items_en) ?? ticket.action_items;
          const acceptanceCriteria =
            (isZh ? ticket.acceptance_criteria_zh : ticket.acceptance_criteria_en) ??
            ticket.acceptance_criteria;

          const markdown =
            mode === 'neutral'
              ? isZh && ticket.markdown_neutral_zh
                ? ticket.markdown_neutral_zh
                : ticket.markdown_neutral
              : isZh && ticket.markdown_real_zh
              ? ticket.markdown_real_zh
              : ticket.markdown_real;

          const rationale = pickBilingualText(
            lang,
            ticket.score_rationale_zh,
            ticket.score_rationale_en,
            ''
          );

          const jsonPayload = JSON.stringify(
            {
              id: ticket.id,
              team: ticket.team,
              title,
              priority_score: ticket.priority_score,
              odi_score: ticket.odi_score,
              severity_score: ticket.severity_score,
              pxl_score: ticket.pxl_score,
              score_rationale: rationale || undefined,
              stat_refs: ticket.stat_refs,
              evidence_ids: ticket.evidence_ids,
              summary,
              action_items: actionItems,
              acceptance_criteria: acceptanceCriteria,
            },
            null,
            2
          );

          const mdKey = `${ticket.id}-md`;
          const jsonKey = `${ticket.id}-json`;

          const badges = ticket.evidence_badges ?? [];

          return (
            <article key={ticket.id} className="apple-card overflow-hidden">
              {/* Single-row collapsible summary header */}
              <button
                type="button"
                onClick={() => toggleTicket(ticket.id)}
                aria-expanded={isOpen}
                className="flex w-full items-center justify-between gap-4 px-6 py-5 text-left transition-colors hover:bg-[var(--apple-surface-subtle)]/45 sm:px-7"
              >
                <div className="min-w-0 flex-1">
                  <div className="mb-1.5 flex flex-wrap items-center gap-2 text-[12px]">
                    <span className="rounded-full bg-[var(--apple-surface-subtle)] px-2.5 py-0.5 font-semibold text-[var(--apple-ink-1)] tabular-nums">
                      P{rankIdx + 1}
                    </span>
                    <span className="rounded-full bg-[var(--apple-blue-soft)] px-2.5 py-0.5 font-medium text-[var(--apple-blue-link)]">
                      {teamLabel}
                    </span>
                    <span
                      title={
                        rationale ||
                        `ODI ${ticket.odi_score.toFixed(1)} · Severity ${ticket.severity_score.toFixed(1)} · PXL ${ticket.pxl_score.toFixed(1)}`
                      }
                      className="rounded-full bg-[var(--apple-amber-bg)] px-2.5 py-0.5 font-medium text-[var(--apple-amber)] tabular-nums"
                    >
                      {isZh
                        ? `优先级 ${ticket.priority_score.toFixed(1)}`
                        : `Score ${ticket.priority_score.toFixed(1)}`}
                    </span>
                  </div>
                  <h2 className="text-[17px] font-semibold leading-snug tracking-tight text-[var(--apple-ink-1)]">
                    {title}
                  </h2>
                </div>

                <span
                  className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] transition-transform duration-200 ${
                    isOpen ? 'rotate-180' : ''
                  }`}
                >
                  <ChevronDown className="h-4 w-4" />
                </span>
              </button>

              {isOpen && (
                <div className="border-t border-[var(--apple-hairline)] px-6 pb-7 pt-5 sm:px-7">
                  {/* Engineer-only score breakdown */}
                  {isEngineer && (
                    <div className="mb-4 rounded-[14px] bg-[var(--apple-surface-subtle)] px-4 py-3 text-[12px] text-[var(--apple-ink-2)]">
                      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 font-mono tabular-nums">
                        <span>ODI: <strong className="text-[var(--apple-ink-1)]">{ticket.odi_score.toFixed(1)}</strong></span>
                        <span>Severity: <strong className="text-[var(--apple-ink-1)]">{ticket.severity_score.toFixed(1)}</strong></span>
                        <span>CXL PXL: <strong className="text-[var(--apple-ink-1)]">{ticket.pxl_score.toFixed(1)}</strong></span>
                        <span>id: {ticket.id}</span>
                      </div>
                      {rationale && (
                        <p className="mt-1.5 text-[12px] text-[var(--apple-ink-2)]">{rationale}</p>
                      )}
                    </div>
                  )}

                  {/* Summary */}
                  <p className="max-w-[68ch] text-[15px] leading-[1.7] text-[var(--apple-ink-2)]">
                    <InlineStatToken
                      text={summary}
                      statsRegistry={statsRegistry}
                      onSelectStat={onSelectStat}
                      expMode={expMode}
                      lang={lang}
                    />
                  </p>

                  {/* Action Items & Acceptance Criteria */}
                  <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div className="rounded-[18px] bg-[var(--apple-surface-subtle)] p-5">
                      <h3 className="mb-3 text-[13px] font-semibold text-[var(--apple-ink-1)]">
                        {isZh ? '建议执行动作' : 'Action Items'}
                      </h3>
                      <ul className="space-y-2 text-[14px] leading-relaxed text-[var(--apple-ink-1)]">
                        {actionItems.map((item, i) => (
                          <li key={i} className="flex items-start gap-2.5">
                            <span className="mt-0.5 text-[12px] font-semibold text-[var(--apple-blue-link)] tabular-nums">
                              {i + 1}
                            </span>
                            <span>
                              <InlineStatToken
                                text={item}
                                statsRegistry={statsRegistry}
                                onSelectStat={onSelectStat}
                                expMode={expMode}
                                lang={lang}
                              />
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div className="rounded-[18px] bg-[var(--apple-surface-subtle)] p-5">
                      <h3 className="mb-3 flex items-center gap-1.5 text-[13px] font-semibold text-[var(--apple-ink-1)]">
                        <CheckSquare className="h-4 w-4 text-[var(--apple-green)]" />
                        <span>{isZh ? '验收标准' : 'Acceptance Criteria'}</span>
                      </h3>
                      <ul className="space-y-2 text-[14px] leading-relaxed text-[var(--apple-ink-1)]">
                        {acceptanceCriteria.map((ac, i) => (
                          <li key={i} className="flex items-start gap-2.5">
                            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--apple-green)]" />
                            <span>
                              <InlineStatToken
                                text={ac}
                                statsRegistry={statsRegistry}
                                onSelectStat={onSelectStat}
                                expMode={expMode}
                                lang={lang}
                              />
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>

                  {/* Light Dual-Phone Wireframe Diff Card */}
                  {ticket.wireframe_patch && (
                    <WireframePatchCard patch={ticket.wireframe_patch} lang={lang} />
                  )}

                  {/* Footer: compact clickable human evidence pills + Copy Markdown/JSON */}
                  <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--apple-hairline)] pt-4">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {badges.length > 0
                        ? badges.slice(0, 4).map((b) => (
                            <button
                              key={b.record_id}
                              type="button"
                              onClick={() => onOpenEvidenceId(b.record_id)}
                              className="rounded-full bg-[var(--apple-surface-subtle)] px-3 py-1 text-[12px] text-[var(--apple-ink-2)] transition-colors hover:bg-[var(--apple-blue-soft)] hover:text-[var(--apple-blue-link)]"
                            >
                              {formatTicketBadge(b, lang)}
                            </button>
                          ))
                        : ticket.evidence_ids.slice(0, 4).map((eid, i) => (
                            <button
                              key={eid}
                              type="button"
                              onClick={() => onOpenEvidenceId(eid)}
                              className="rounded-full bg-[var(--apple-surface-subtle)] px-3 py-1 text-[12px] text-[var(--apple-ink-2)] transition-colors hover:bg-[var(--apple-blue-soft)] hover:text-[var(--apple-blue-link)]"
                            >
                              {isEngineer ? (
                                <span className="font-mono">{eid.slice(0, 14)}</span>
                              ) : isZh ? (
                                `原声依据 ${i + 1}`
                              ) : (
                                `Voice ${i + 1}`
                              )}
                            </button>
                          ))}

                      {isEngineer &&
                        ticket.stat_refs.map((sid) => (
                          <button
                            key={sid}
                            type="button"
                            onClick={() => onSelectStat(sid)}
                            className="rounded-full bg-[var(--apple-blue-soft)] px-2.5 py-1 font-mono text-[12px] text-[var(--apple-blue-link)] hover:opacity-80"
                          >
                            [#{sid}]
                          </button>
                        ))}
                    </div>

                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleCopy(mdKey, markdown)}
                        className="inline-flex h-9 items-center gap-1.5 rounded-full bg-[var(--apple-surface-subtle)] px-3.5 text-[12px] font-medium text-[var(--apple-ink-1)] transition-colors hover:opacity-85"
                      >
                        {copiedKey === mdKey ? (
                          <Check className="h-3.5 w-3.5 text-[var(--apple-green)]" />
                        ) : (
                          <FileText className="h-3.5 w-3.5 text-[var(--apple-ink-2)]" />
                        )}
                        <span>{copiedKey === mdKey ? (isZh ? '已复制 MD' : 'Copied MD') : 'Copy Markdown'}</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => handleCopy(jsonKey, jsonPayload)}
                        className="inline-flex h-9 items-center gap-1.5 rounded-full bg-[var(--apple-surface-subtle)] px-3.5 text-[12px] font-medium text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
                      >
                        {copiedKey === jsonKey ? (
                          <Check className="h-3.5 w-3.5 text-[var(--apple-green)]" />
                        ) : (
                          <FileCode2 className="h-3.5 w-3.5" />
                        )}
                        <span>{copiedKey === jsonKey ? (isZh ? '已复制 JSON' : 'Copied JSON') : 'Copy JSON'}</span>
                      </button>

                      {copiedKey && <Copy className="sr-only" />}
                    </div>
                  </div>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}
