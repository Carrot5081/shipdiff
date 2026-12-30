import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import type { RoiColumn, UiLang } from '../../types/shipdiff';
import { pickBilingualText } from '../../lib/compliance';

interface RoiLedgerProps {
  columns: RoiColumn[];
  coldStartFootnote: string;
  coldStartFootnoteZh?: string;
  coldStartFootnoteEn?: string;
  lang: UiLang;
}

export function RoiLedger({
  columns,
  coldStartFootnote,
  coldStartFootnoteZh,
  coldStartFootnoteEn,
  lang,
}: RoiLedgerProps) {
  const isZh = lang === 'zh';
  const maxHours = Math.max(1, ...columns.map((c) => c.total_hours));
  const footnote = pickBilingualText(
    lang,
    coldStartFootnoteZh,
    coldStartFootnoteEn,
    coldStartFootnote
  );

  return (
    <section className="apple-card p-6 sm:p-8">
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-[20px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
            {isZh ? '诚实 2026 工时账本（含人工复核税）' : 'Honest 2026 Time & ROI Ledger'}
          </h2>
          <p className="mt-1 text-[14px] text-[var(--apple-ink-2)]">
            {isZh
              ? '同时对比传统纯人工与临时 AI 抽检流程，明确把 2.0 小时人工复核计入成本。'
              : 'Benchmarked against manual workflows and ad-hoc AI prompting, explicitly accounting for human review time.'}
          </p>
        </div>

        <span className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-full bg-[var(--apple-green-bg)] px-3.5 py-1.5 text-[12px] font-semibold text-[var(--apple-green)] sm:self-auto">
          <CheckCircle2 className="h-3.5 w-3.5" />
          <span>{isZh ? '较临时 AI 流程净省约 7×' : '~7× faster net vs ad-hoc AI'}</span>
        </span>
      </div>

      {/* Horizontal Proportional Bars */}
      <div className="space-y-5">
        {columns.map((col) => {
          const isShipDiff = col.id.includes('shipdiff');
          const colLabel = pickBilingualText(lang, col.label_zh, col.label_en, col.label);
          const riskNote = pickBilingualText(lang, col.risk_note_zh, col.risk_note_en, col.risk_note);
          const barWidth = Math.max(6, (col.total_hours / maxHours) * 100);

          const auditItem = col.breakdown.find(
            (b) =>
              b.label.toLowerCase().includes('audit') ||
              b.label.includes('核查') ||
              (b.label_zh ?? '').includes('复核') ||
              (b.label_zh ?? '').includes('核查')
          );
          const auditHours = auditItem?.hours ?? 0;
          const auditSharePct =
            col.total_hours > 0 ? Math.min(100, Math.round((auditHours / col.total_hours) * 100)) : 0;

          return (
            <div
              key={col.id}
              className={`rounded-[18px] p-5 ${
                isShipDiff
                  ? 'bg-[var(--apple-blue-soft)]'
                  : 'bg-[var(--apple-surface-subtle)]'
              }`}
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div className="text-[15px] font-semibold text-[var(--apple-ink-1)]">
                  {colLabel}
                </div>
                <div className="text-[20px] font-semibold tracking-tight text-[var(--apple-ink-1)] tabular-nums">
                  {col.total_hours.toFixed(1)}
                  <span className="ml-1 text-[13px] font-normal text-[var(--apple-ink-2)]">
                    {isZh ? '净小时' : 'net hrs'}
                  </span>
                </div>
              </div>

              {/* Track */}
              <div className="mt-3 h-3.5 w-full overflow-hidden rounded-full bg-[var(--apple-surface)]/80">
                {isShipDiff && auditHours > 0 ? (
                  <div className="flex h-full overflow-hidden rounded-full" style={{ width: `${barWidth}%` }}>
                    <div
                      className="h-full bg-[var(--apple-blue)]"
                      style={{ width: `${100 - auditSharePct}%` }}
                      title={isZh ? '自动采集与统计编译' : 'Automated pipeline'}
                    />
                    <div
                      className="h-full bg-[var(--apple-amber)]"
                      style={{ width: `${auditSharePct}%` }}
                      title={isZh ? '显式人工复核税' : 'Explicit human audit tax'}
                    />
                  </div>
                ) : (
                  <div
                    className={`h-full rounded-full ${
                      col.id.includes('2019')
                        ? 'bg-[var(--apple-ink-3)]'
                        : 'bg-[var(--apple-red)]/70'
                    }`}
                    style={{ width: `${barWidth}%` }}
                  />
                )}
              </div>

              {/* Breakdown chips */}
              <div className="mt-3 flex flex-wrap gap-2">
                {col.breakdown.map((b, i) => {
                  const bLabel = pickBilingualText(lang, b.label_zh, b.label_en, b.label);
                  const isTax =
                    bLabel.toLowerCase().includes('audit') ||
                    bLabel.includes('复核') ||
                    bLabel.includes('核查');
                  return (
                    <span
                      key={i}
                      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[12px] tabular-nums ${
                        isTax
                          ? 'bg-[var(--apple-amber-bg)] font-medium text-[var(--apple-amber)]'
                          : 'bg-[var(--apple-surface)] text-[var(--apple-ink-2)]'
                      }`}
                    >
                      <span>{bLabel}</span>
                      <strong>{b.hours.toFixed(1)}h</strong>
                    </span>
                  );
                })}
              </div>

              <p className="mt-2.5 text-[13px] leading-relaxed text-[var(--apple-ink-2)]">
                {riskNote}
              </p>
            </div>
          );
        })}
      </div>

      {/* Cold-start footnote */}
      {footnote && (
        <div className="mt-5 flex items-start gap-2.5 rounded-[16px] bg-[var(--apple-amber-bg)] px-4 py-3.5 text-[13px] leading-relaxed text-[var(--apple-ink-1)]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--apple-amber)]" />
          <span>
            <strong className="font-semibold text-[var(--apple-amber)]">
              {isZh ? '一次性冷启动说明：' : 'One-time cold-start note: '}
            </strong>
            {footnote}
          </span>
        </div>
      )}
    </section>
  );
}
