import { useState } from 'react';
import { CheckCircle2, Copy, Check, Terminal } from 'lucide-react';
import type { DataHealthRow, EvalReport, ExperienceMode, ThemeMode, UiLang, ViewMode } from '../../types/shipdiff';
import {
  formatPct,
  getCategoryLabel,
  getComplianceTierLabel,
  getFallbackNeutralAppLabel,
  getMarketLabel,
  getSourceLabel,
  shortHash,
  trimWordBoundary,
} from '../../lib/format';
import { pickBilingualText, pickLocalizedLabel } from '../../lib/compliance';
import { copyTextWithFallback } from '../../lib/copy';
import { DisclosureSection } from '../DisclosureSection';
import { ConfusionMatrixChart } from './ConfusionMatrixChart';
import { RoiLedger } from './RoiLedger';

interface AuditViewProps {
  report: EvalReport;
  dataHealth: DataHealthRow[];
  knownLimitations: string[];
  knownLimitationsZh?: string[];
  knownLimitationsEn?: string[];
  mode: ViewMode;
  expMode: ExperienceMode;
  lang: UiLang;
  theme: ThemeMode;
}

const BYOD_CLI_CMD = 'shipdiff run --byod-csv your_tickets.csv --out ./data';

export function AuditView({
  report,
  dataHealth,
  knownLimitations,
  knownLimitationsZh,
  knownLimitationsEn,
  mode,
  expMode,
  lang,
  theme,
}: AuditViewProps) {
  const isZh = lang === 'zh';
  const isEngineer = expMode === 'engineer';
  const [copiedCli, setCopiedCli] = useState(false);

  const shipdiffSys = report.systems.find((s) => s.id === 'shipdiff_pipeline') ?? report.systems[report.systems.length - 1];
  const limits =
    isZh && knownLimitationsZh && knownLimitationsZh.length > 0
      ? knownLimitationsZh
      : !isZh && knownLimitationsEn && knownLimitationsEn.length > 0
      ? knownLimitationsEn
      : knownLimitations;

  const handleCopyCli = async () => {
    const ok = await copyTextWithFallback(BYOD_CLI_CMD);
    if (ok) {
      setCopiedCli(true);
      setTimeout(() => setCopiedCli(false), 1600);
    }
  };

  return (
    <div className="space-y-7">
      {/* Header */}
      <div>
        <h1 className="text-[26px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
          {isZh ? '可信度审计' : 'Trust & Evaluation'}
        </h1>
        <p className="mt-1.5 max-w-[65ch] text-[14px] leading-relaxed text-[var(--apple-ink-2)]">
          {isZh
            ? `基于 ${report.golden_set_size} 条人工复核黄金样本，将 ShipDiff 与 3 种常见基线做公平对比，所有误判与人工复核耗时均完整公开。`
            : `Fair ablation across ${report.systems.length} systems on ${report.golden_set_size} human-adjudicated samples, disclosing errors and audit time transparently.`}
        </p>
        {isEngineer && (
          <p className="mt-1 font-mono text-[12px] text-[var(--apple-ink-3)] tabular-nums">
            taxonomy: {report.taxonomy_version} · sha256: {shortHash(report.corpus_sha256, 12)}
          </p>
        )}
      </div>

      {/* Top 3 Plain-Language Trust Summary Cards */}
      {shipdiffSys && (
        <section className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="apple-card px-6 py-5">
            <div className="text-[13px] font-medium text-[var(--apple-ink-2)]">
              {isZh ? '综合分类准确率' : 'Macro-F1 Accuracy'}
            </div>
            <div className="mt-1.5 text-[28px] font-semibold tracking-tight text-[var(--apple-ink-1)] tabular-nums">
              {formatPct(shipdiffSys.macro_f1)}
            </div>
            <div className="mt-1 text-[12px] text-[var(--apple-ink-3)] tabular-nums">
              {isZh ? `黄金测试集 ${report.golden_set_size} 条` : `${report.golden_set_size}-item golden set`}
            </div>
          </div>

          <div className="apple-card px-6 py-5">
            <div className="text-[13px] font-medium text-[var(--apple-ink-2)]">
              {isZh ? '原话可核验率' : 'Quote Grounding Rate'}
            </div>
            <div className="mt-1.5 text-[28px] font-semibold tracking-tight text-[var(--apple-green)] tabular-nums">
              {formatPct(shipdiffSys.l1_quote_grounding_rate)}
            </div>
            <div className="mt-1 text-[12px] text-[var(--apple-ink-3)]">
              {isZh ? '逐字对齐用户原文字符偏移' : 'Exact UTF-16 character span'}
            </div>
          </div>

          <div className="apple-card px-6 py-5">
            <div className="text-[13px] font-medium text-[var(--apple-ink-2)]">
              {isZh ? '主题跑偏率' : 'Topic Drift Rate'}
            </div>
            <div className="mt-1.5 text-[28px] font-semibold tracking-tight text-[var(--apple-blue)] tabular-nums">
              {formatPct(shipdiffSys.topic_drift_rate)}
            </div>
            <div className="mt-1 text-[12px] text-[var(--apple-ink-3)] tabular-nums">
              {isZh
                ? `存疑自动拒答 ${formatPct(shipdiffSys.abstain_rate)}`
                : `Safe abstain ${formatPct(shipdiffSys.abstain_rate)}`}
            </div>
          </div>
        </section>
      )}

      {/* 120-item 4-Baseline Fair Ablation Table */}
      <section className="apple-card overflow-hidden p-6 sm:p-8">
        <div className="mb-5">
          <h2 className="text-[20px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
            {isZh
              ? `${report.systems.length} 基线公平消融对比（${report.golden_set_size} 题）`
              : `${report.systems.length}-Baseline Fair Ablation (${report.golden_set_size} items)`}
          </h2>
          <p className="mt-1 text-[14px] text-[var(--apple-ink-2)]">
            {isEngineer
              ? isZh
                ? '工程师模式已展开全部 8 项评估指标（含加权 F1、反讽召回、拒答率与 Cohen’s κ）。'
                : 'Engineer Mode shows all 8 metrics including Weighted-F1, Irony Recall, ABSTAIN, and Cohen’s κ.'
              : isZh
              ? '默认显示 4 个最核心指标；切换顶栏「工程师模式」可展开全部 8 列统计。'
              : 'Showing 4 core metrics. Switch to Engineer Mode in the top bar for all 8 columns.'}
          </p>
        </div>

        <div className="overflow-x-auto">
          <table
            className={`w-full border-collapse text-left text-[13px] ${
              isEngineer ? 'min-w-[780px]' : 'min-w-[480px]'
            }`}
          >
            <thead className="border-b border-[var(--apple-hairline)] text-[12px] text-[var(--apple-ink-3)]">
              <tr>
                <th className="py-3 pr-4 font-medium">{isZh ? '方法对比' : 'System'}</th>
                <th className="px-3 py-3 text-right font-medium">{isZh ? '综合准确率' : 'Macro-F1'}</th>
                {isEngineer && (
                  <>
                    <th className="px-3 py-3 text-right font-medium">Weighted-F1</th>
                    <th className="px-3 py-3 text-right font-medium">{isZh ? '反讽召回' : 'Irony Recall'}</th>
                  </>
                )}
                <th className="px-3 py-3 text-right font-medium">{isZh ? '主题跑偏率' : 'Topic Drift'}</th>
                <th className="px-3 py-3 text-right font-medium">{isZh ? '原话可核验' : 'L1 Grounding'}</th>
                {isEngineer && (
                  <>
                    <th className="px-3 py-3 text-right font-medium">ABSTAIN</th>
                    <th className="pl-3 py-3 text-right font-medium">Cohen&apos;s κ</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--apple-hairline)]">
              {report.systems.map((sys) => {
                const isShipDiff = sys.id === 'shipdiff_pipeline';
                const sysLabel = pickBilingualText(lang, sys.label_zh, sys.label_en, sys.label);
                const sysNote = pickBilingualText(lang, sys.notes_zh, sys.notes_en, sys.notes);

                return (
                  <tr
                    key={sys.id}
                    className={isShipDiff ? 'bg-[var(--apple-blue-soft)]/55' : ''}
                  >
                    <td className="py-4 pr-4">
                      <div className="flex items-center gap-1.5 font-semibold text-[var(--apple-ink-1)]">
                        {isShipDiff && (
                          <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--apple-green)]" />
                        )}
                        <span>{sysLabel}</span>
                      </div>
                      {sysNote && (
                        <div className="mt-0.5 max-w-[300px] text-[12px] leading-snug text-[var(--apple-ink-2)]">
                          {sysNote}
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-4 text-right font-semibold text-[var(--apple-ink-1)] tabular-nums">
                      {formatPct(sys.macro_f1)}
                    </td>
                    {isEngineer && (
                      <>
                        <td className="px-3 py-4 text-right font-mono text-[var(--apple-ink-2)] tabular-nums">
                          {formatPct(sys.weighted_f1)}
                        </td>
                        <td className="px-3 py-4 text-right font-mono text-[var(--apple-ink-2)] tabular-nums">
                          {formatPct(sys.implicit_irony_recall)}
                        </td>
                      </>
                    )}
                    <td
                      className={`px-3 py-4 text-right font-medium tabular-nums ${
                        sys.topic_drift_rate === 0
                          ? 'text-[var(--apple-green)]'
                          : 'text-[var(--apple-red)]'
                      }`}
                    >
                      {formatPct(sys.topic_drift_rate)}
                    </td>
                    <td
                      className={`px-3 py-4 text-right font-medium tabular-nums ${
                        sys.l1_quote_grounding_rate >= 0.99
                          ? 'text-[var(--apple-green)]'
                          : 'text-[var(--apple-amber)]'
                      }`}
                    >
                      {formatPct(sys.l1_quote_grounding_rate)}
                    </td>
                    {isEngineer && (
                      <>
                        <td className="px-3 py-4 text-right font-mono text-[var(--apple-amber)] tabular-nums">
                          {formatPct(sys.abstain_rate)}
                        </td>
                        <td className="pl-3 py-4 text-right font-mono font-semibold text-[var(--apple-blue-link)] tabular-nums">
                          {sys.cohens_kappa.toFixed(3)}
                        </td>
                      </>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Honest 2026 Horizontal-Bar ROI Ledger */}
      <RoiLedger
        columns={report.roi_ledger.columns}
        coldStartFootnote={report.roi_ledger.cold_start_footnote}
        coldStartFootnoteZh={report.roi_ledger.cold_start_footnote_zh}
        coldStartFootnoteEn={report.roi_ledger.cold_start_footnote_en}
        lang={lang}
      />

      {/* 3 Disclosure Accordions (auto-expanded in Engineer Mode) */}
      <div className="space-y-4">
        {/* 1. Confusion Matrix */}
        <DisclosureSection
          title={isZh ? '分类混淆矩阵' : 'Confusion Matrix'}
          subtitle={
            isZh
              ? '直观查看哪类用户反馈最容易混淆，验证管线稳定性。'
              : 'Inspect where predicted categories agree or disagree with human labels.'
          }
          forceOpen={isEngineer}
        >
          <ConfusionMatrixChart
            labels={report.confusion_matrix.labels}
            matrix={report.confusion_matrix.matrix}
            systemId={report.confusion_matrix.system_id}
            theme={theme}
            lang={lang}
          />
        </DisclosureSection>

        {/* 2. Honest Failure Cases */}
        <DisclosureSection
          title={isZh ? '诚实误判复盘' : 'Honest Failure Cases'}
          subtitle={
            isZh
              ? '公开列出管线在黄金测试集上的典型误判与边界原因，按完整词边界截断展示。'
              : 'Typical misclassifications surfaced honestly with complete word-boundary excerpts.'
          }
          badge={`${report.failure_cases.length}`}
          forceOpen={isEngineer}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {report.failure_cases.map((fc, i) => {
              const goldLabel = pickBilingualText(
                lang,
                fc.gold_category_zh,
                fc.gold_category_en,
                getCategoryLabel(fc.gold_category, lang)
              );
              const predLabel = pickBilingualText(
                lang,
                fc.pred_category_zh,
                fc.pred_category_en,
                getCategoryLabel(fc.pred_category, lang)
              );
              const reason = pickBilingualText(lang, fc.reason_zh, fc.reason_en, fc.reason);

              return (
                <div
                  key={`${fc.record_id}-${i}`}
                  className="rounded-[18px] bg-[var(--apple-surface-subtle)] p-4 text-[13px]"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-[var(--apple-ink-2)]">
                    <span>
                      {getMarketLabel(fc.market, lang)} ·{' '}
                      {fc.rating !== null ? `${fc.rating}★` : 'GitHub'}
                    </span>
                    {isEngineer && (
                      <span className="font-mono text-[var(--apple-ink-3)]">
                        {fc.record_id.slice(0, 14)}
                      </span>
                    )}
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[12px]">
                    <span className="rounded-full bg-[var(--apple-green-bg)] px-2.5 py-0.5 font-medium text-[var(--apple-green)]">
                      {isZh ? `标准：${goldLabel}` : `Gold: ${goldLabel}`}
                    </span>
                    <span className="text-[var(--apple-ink-3)]">→</span>
                    <span className="rounded-full bg-[var(--apple-red-bg)] px-2.5 py-0.5 font-medium text-[var(--apple-red)]">
                      {isZh ? `预测：${predLabel}` : `Pred: ${predLabel}`}
                    </span>
                  </div>
                  <p className="mt-2.5 text-[14px] leading-relaxed text-[var(--apple-ink-1)]">
                    「{trimWordBoundary(fc.excerpt, 120)}」
                  </p>
                  <p className="mt-1.5 text-[12px] leading-relaxed text-[var(--apple-ink-2)]">
                    {reason}
                  </p>
                </div>
              );
            })}
          </div>
        </DisclosureSection>

        {/* 3. Data Compliance & Local BYOD CLI (ZERO upload forms!) */}
        <DisclosureSection
          title={isZh ? '数据合规与本地导入 CLI' : 'Compliance & Local BYOD CLI'}
          subtitle={
            isZh
              ? '公网静态站点不接收任何用户上传文件；企业内网工单请通过本地开源命令行脱敏编译。'
              : 'This read-only static site accepts zero file uploads. Run internal tickets locally via the open-source CLI.'
          }
          forceOpen={isEngineer}
        >
          <div className="space-y-5">
            {/* Copyable Local CLI Box */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-[16px] bg-[var(--apple-surface-subtle)] p-4">
              <div className="flex min-w-0 items-center gap-2.5">
                <Terminal className="h-4 w-4 shrink-0 text-[var(--apple-blue)]" />
                <code className="overflow-x-auto font-mono text-[13px] text-[var(--apple-ink-1)] whitespace-nowrap">
                  {BYOD_CLI_CMD}
                </code>
              </div>
              <button
                type="button"
                onClick={handleCopyCli}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[var(--apple-surface)] px-3.5 py-1.5 text-[12px] font-medium text-[var(--apple-ink-1)] shadow-sm transition-opacity hover:opacity-85"
              >
                {copiedCli ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-[var(--apple-green)]" />
                    <span>{isZh ? '已复制命令' : 'Copied'}</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" />
                    <span>{isZh ? '复制命令' : 'Copy CLI'}</span>
                  </>
                )}
              </button>
            </div>

            {limits.length > 0 && (
              <ul className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                {limits.map((lim, i) => (
                  <li
                    key={i}
                    className="rounded-[14px] bg-[var(--apple-surface-subtle)] px-4 py-3 text-[13px] leading-relaxed text-[var(--apple-ink-2)]"
                  >
                    {lim}
                  </li>
                ))}
              </ul>
            )}

            <div className="overflow-x-auto">
              <table className="w-full min-w-[540px] border-collapse text-left text-[13px]">
                <thead className="border-b border-[var(--apple-hairline)] text-[12px] text-[var(--apple-ink-3)]">
                  <tr>
                    <th className="py-2.5 pr-3 font-medium">{isZh ? '应用 / 切片' : 'App / Slice'}</th>
                    <th className="px-3 py-2.5 font-medium">{isZh ? '渠道' : 'Source'}</th>
                    <th className="px-3 py-2.5 font-medium">{isZh ? '地区' : 'Market'}</th>
                    <th className="px-3 py-2.5 font-medium">{isZh ? '合规层级' : 'Compliance Tier'}</th>
                    <th className="pl-3 py-2.5 font-medium">{isZh ? '版本对比' : 'Cohort Eligible'}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--apple-hairline)]">
                  {dataHealth.map((row, idx) => {
                    const tier = getComplianceTierLabel(row.source_compliance_tier, lang);
                    const neutralLabel = pickBilingualText(
                      lang,
                      row.brand_label_neutral_zh,
                      row.brand_label_neutral_en,
                      getFallbackNeutralAppLabel(row.app_name, row.brand_id, 'neutral', lang)
                    );
                    const realLabel = pickBilingualText(
                      lang,
                      row.brand_label_real_zh,
                      row.brand_label_real_en,
                      row.brand_label_real || row.app_name
                    );
                    return (
                      <tr key={`${row.brand_id}-${row.source}-${row.market}-${idx}`}>
                        <td className="py-2.5 pr-3 font-medium text-[var(--apple-ink-1)]">
                          {pickLocalizedLabel(mode, neutralLabel, realLabel)}
                        </td>
                        <td className="px-3 py-2.5 text-[var(--apple-ink-2)]">
                          {pickBilingualText(lang, row.source_zh, row.source_en, getSourceLabel(row.source, lang))}
                        </td>
                        <td className="px-3 py-2.5 text-[var(--apple-ink-2)]">
                          {pickBilingualText(lang, row.market_zh, row.market_en, getMarketLabel(row.market, lang))}
                        </td>
                        <td className="px-3 py-2.5 text-[var(--apple-ink-2)]">{tier.label}</td>
                        <td className="pl-3 py-2.5">
                          {row.can_run_version_diff ? (
                            <span className="text-[var(--apple-green)]">
                              {isZh ? '支持' : 'Yes'}
                            </span>
                          ) : (
                            <span className="text-[var(--apple-ink-3)]">
                              {isZh ? '仅快照' : 'Snapshot'}
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </DisclosureSection>
      </div>
    </div>
  );
}
