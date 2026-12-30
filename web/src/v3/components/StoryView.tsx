import { useEffect, useState } from 'react';
import {
  Play,
  Pause,
  RotateCcw,
  FastForward,
  ChevronDown,
  ShieldAlert,
  ShieldCheck,
  Database,
  ArrowRight,
  CheckCircle2,
  Sparkles,
  ExternalLink,
} from 'lucide-react';
import type {
  CitationV3,
  MetricV3,
  PrimaryReportV3,
  ReplayEventV3,
  V3ExpMode,
  V3Lang,
} from '../types';
import { splitLocalUtf16Highlight } from '../searchLite';
import { formatReplyStateLabel } from './DrawersV3';

interface StoryViewProps {
  report: PrimaryReportV3;
  replayEvents: ReplayEventV3[];
  lang: V3Lang;
  expMode: V3ExpMode;
  isPublicSafe: boolean;
  onInspectMetric: (m: MetricV3) => void;
  onSelectCitation: (c: CitationV3) => void;
  onGoToReview: () => void;
}

/**
 * Stage index:
 * 0 = Aggregate surface headline (0-3s): 45.8% -> 33.5% (-12.3pp)
 * 1 = Market split & retraction (3-14s): US 1.1%->92.2%, DE 48.6%->53.7%, retract causal credit
 * 2 = Verified late-cohort evidence (14-23s): US 15.7.50 1★ UTF-16 highlighter sweep + AI translation
 * 3 = Original 2-state interactive redesign card (23-35s): "Why am I blocked when I already paid?"
 */
export function StoryView({
  report,
  replayEvents,
  lang,
  expMode,
  isPublicSafe,
  onInspectMetric,
  onSelectCitation,
  onGoToReview,
}: StoryViewProps) {
  const isZh = lang === 'zh';
  const isEngineer = expMode === 'engineer';

  // Default to Stage 0 ("static readable hero" per Codex D17), click "拆开看" or "播放 35s" to unfold!
  const [revealedStage, setRevealedStage] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [splitChartTab, setSplitChartTab] = useState<'both' | 'composition' | 'rate'>('both');
  const [protoStateIdx, setProtoStateIdx] = useState<0 | 1>(0);
  const [chosenActionId, setChosenActionId] = useState<string | null>(null);
  const [hlAnimKey, setHlAnimKey] = useState(0);

  // Director 35s replay driver (honest real_duration=41.2s vs replay=35s, instant skip, reduced-motion safe)
  useEffect(() => {
    if (!isPlaying) return;
    if (revealedStage >= 3) {
      setIsPlaying(false);
      return;
    }
    const delays = [3200, 5200, 6200];
    const timer = window.setTimeout(() => {
      setRevealedStage((prev) => {
        const next = Math.min(3, prev + 1);
        if (next === 2) setHlAnimKey((k) => k + 1);
        if (next >= 3) setIsPlaying(false);
        return next;
      });
    }, delays[revealedStage] ?? 4500);
    return () => window.clearTimeout(timer);
  }, [isPlaying, revealedStage]);

  const handleStartReplay = () => {
    setRevealedStage(0);
    setHlAnimKey((k) => k + 1);
    setIsPlaying(true);
  };

  const handleSkipToAll = () => {
    setIsPlaying(false);
    setRevealedStage(3);
    setHlAnimKey((k) => k + 1);
  };

  const handleSplitOpen = () => {
    setIsPlaying(false);
    setRevealedStage((prev) => Math.max(prev, 1));
  };

  const agg = report.aggregate;
  const sc = report.showcase_citation;
  const scParts = splitLocalUtf16Highlight(sc.segment_text, sc.local_utf16_start, sc.local_utf16_end);
  const redesign = report.redesign_card;
  const brandTitle = isPublicSafe
    ? isZh ? report.brand_display_public : report.brand_display_public_en
    : isZh ? report.brand_display_local : report.brand_display_local_en;

  const activeEventNarration =
    replayEvents[Math.min(replayEvents.length - 1, revealedStage + 1)]?.payload;

  const openMetric = (metricId: string) => {
    const m = report.metrics[metricId];
    if (m) onInspectMetric(m);
  };

  return (
    <div className="space-y-8">
      {/* Compact Honest Snapshot & Director Replay Bar */}
      <div className="v3-context-bar flex flex-wrap items-center justify-between gap-2.5 rounded-2xl bg-[var(--apple-surface)] px-4 py-2.5 shadow-[var(--apple-shadow-card)]">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-[var(--apple-ink-2)]">
          <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--apple-ink-1)]">
            <span className="w-2 h-2 rounded-full bg-[var(--apple-blue)]" />
            {brandTitle}
          </span>
          <span className="hidden sm:inline text-[var(--apple-ink-3)]">·</span>
          <span>
            {isZh
              ? `历史快照 ${report.snapshot.cutoff_utc.slice(0, 10)} · 入组 ${agg.in_cohort_total.toLocaleString()} 条（26 版本）`
              : `Frozen snapshot ${report.snapshot.cutoff_utc.slice(0, 10)} · ${agg.in_cohort_total.toLocaleString()} rows (26 versions)`}
          </span>
          <span className="v3-hide-present hidden lg:inline px-2 py-0.5 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-3)]">
            {isZh ? '真实复算 41.2s · 剪辑 35s · 跳过等待 6.2s' : 'Real 41.2s · Edit 35s · Compressed 6.2s'}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!isPlaying ? (
            <button
              type="button"
              onClick={handleStartReplay}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium bg-[var(--apple-blue-soft)] text-[var(--apple-blue-link)] hover:brightness-95 cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              <span>{isZh ? '播放 35s 故事' : 'Play 35s Story'}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setIsPlaying(false)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium bg-[var(--apple-amber-bg)] text-[var(--apple-amber)] cursor-pointer"
            >
              <Pause className="w-3.5 h-3.5" />
              <span>{isZh ? '暂停' : 'Pause'}</span>
            </button>
          )}

          {revealedStage < 3 ? (
            <button
              type="button"
              onClick={handleSkipToAll}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-medium bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-1)] hover:brightness-95 cursor-pointer"
            >
              <FastForward className="w-3.5 h-3.5" />
              <span>{isZh ? '直接看全貌' : 'Show Full Story'}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => {
                setIsPlaying(false);
                setRevealedStage(0);
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-medium bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)] cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>{isZh ? '收起重看' : 'Reset'}</span>
            </button>
          )}
        </div>
      </div>

      {/* Live narration strip when playing */}
      {isPlaying && activeEventNarration && (
        <div
          aria-live="polite"
          className="rounded-2xl px-4 py-2.5 bg-[var(--apple-blue-soft)] text-[var(--apple-blue-link)] text-sm font-medium flex items-center justify-between gap-2"
        >
          <span>
            {isZh
              ? String(activeEventNarration.title_zh ?? '')
              : String(activeEventNarration.title_en ?? '')}
          </span>
          <span className="text-xs font-mono tabular-nums">
            {revealedStage + 1} / 4
          </span>
        </div>
      )}

      {/* ACT 1 (0-3s): Surface Headline + Aggregate Bars */}
      <section className="apple-card-hero p-7 sm:p-9 space-y-6">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="px-2.5 py-1 rounded-full bg-[var(--apple-surface-subtle)] font-medium text-[var(--apple-ink-2)]">
            {isZh ? '历史样本 · 两组版本 · 1–2★ 低星占比' : 'Frozen Snapshot · 2 Version Cohorts · 1–2★ Share'}
          </span>
          <span className="px-2.5 py-1 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-3)]">
            {isZh
              ? `组外排除 ${agg.excluded_records.toLocaleString()} 条（空版本或 <20 条版本，含 14.3.61）`
              : `${agg.excluded_records.toLocaleString()} excluded (empty or <20/version, incl. 14.3.61)`}
          </span>
        </div>

        <div className="space-y-2 max-w-[44ch]">
          <h1 className="text-2xl sm:text-4xl font-semibold tracking-tight leading-tight text-[var(--apple-ink-1)]">
            {isZh
              ? `低星占比降了 ${Math.abs(agg.display_delta_pp).toFixed(1)} 个百分点，能归功于新版吗？`
              : `Low-star share fell ${Math.abs(agg.display_delta_pp).toFixed(1)} pp — can we credit the update?`}
          </h1>
          <p className="text-sm sm:text-base text-[var(--apple-ink-2)] leading-relaxed">
            {isZh
              ? '如果你是产品负责人，看到这张「早组 13 版本 vs 晚组 13 版本」的下降图表，敢直接写进发版庆功汇报吗？'
              : 'If you owned this release, would you put this early-vs-late drop straight into an executive celebration deck?'}
          </p>
        </div>

        {/* Two crisp minimal aggregate bars */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-1">
          {[
            {
              key: 'early',
              metricId: 'filmora_early_low_star',
              label: isZh ? '早组版本（前 13 个合资格版本）' : 'Early Cohort (13 eligible versions)',
              k: agg.early.k,
              n: agg.early.n,
              pct: agg.early.rate * 100,
              color: 'bg-[var(--apple-ink-2)]',
            },
            {
              key: 'late',
              metricId: 'filmora_late_low_star',
              label: isZh ? '晚组版本（后 13 个合资格版本）' : 'Late Cohort (13 eligible versions)',
              k: agg.late.k,
              n: agg.late.n,
              pct: agg.late.rate * 100,
              color: 'bg-[var(--apple-blue)]',
            },
          ].map((b) => (
            <div
              key={b.key}
              className="rounded-2xl bg-[var(--apple-surface-subtle)] p-5 space-y-3"
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-xs font-medium text-[var(--apple-ink-2)]">{b.label}</span>
                <span className="text-2xl font-semibold tabular-nums text-[var(--apple-ink-1)]">
                  {b.pct.toFixed(1)}%
                </span>
              </div>
              <div className="h-3 w-full rounded-full bg-black/5 dark:bg-white/10 overflow-hidden">
                <div
                  className={`h-full rounded-full ${b.color} origin-left transition-transform duration-500`}
                  style={{ width: `${Math.min(100, b.pct * 1.65)}%` }}
                />
              </div>
              <div className="flex items-center justify-between text-xs text-[var(--apple-ink-2)] tabular-nums">
                <span>
                  {isZh
                    ? `1–2★ ${b.k.toLocaleString()} / 有效评分 ${b.n.toLocaleString()}`
                    : `1–2★ ${b.k.toLocaleString()} / ${b.n.toLocaleString()} rated`}
                </span>
                {isEngineer && (
                  <button
                    type="button"
                    onClick={() => openMetric(b.metricId)}
                    className="inline-flex items-center gap-1 text-[var(--apple-blue-link)] hover:underline cursor-pointer"
                  >
                    <Database className="w-3 h-3" />
                    <span>SQL</span>
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            type="button"
            onClick={handleSplitOpen}
            className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-full text-sm font-medium bg-[var(--apple-blue)] text-white hover:bg-[var(--apple-blue-hover)] cursor-pointer transition-colors"
          >
            <span>{revealedStage >= 1 ? (isZh ? '已按地区拆开 ↓' : 'Split Revealed ↓') : isZh ? '拆开看' : 'Split by Storefront'}</span>
            <ChevronDown className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={onGoToReview}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-full text-sm font-medium bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-1)] hover:brightness-95 cursor-pointer"
          >
            <span>{isZh ? '让复查 Agent 核实这句结论' : 'Run Conclusion Reviewer'}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </section>

      {/* ACT 2 (3-14s): Market Composition vs Per-Market Low-Star Rate + Voluntary Retraction */}
      {revealedStage >= 1 && (
        <section className="apple-card p-7 sm:p-9 space-y-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--apple-amber-bg)] text-[var(--apple-amber)] text-xs font-semibold">
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>{isZh ? '主动撤回过度推断 · 样本构成剧变' : 'Retracting Premature Credit · Composition Shift'}</span>
              </div>
              <h2 className="text-xl sm:text-2xl font-semibold text-[var(--apple-ink-1)]">
                {isZh
                  ? '两组评论的地区构成剧变，现有样本不足以归功于新版'
                  : 'Storefront composition shifted drastically; current evidence cannot credit the update'}
              </h2>
              <p className="text-sm text-[var(--apple-ink-2)] max-w-[66ch] leading-relaxed">
                {isZh
                  ? '把两根汇总柱按商店请求地区（US / DE / JP）拆开后可以看到：晚组 92.2% 是美区样本（早组仅 4 条），而样本较充分的德区（DE）反而从 48.6% 升至 53.7%。'
                  : 'Splitting by requested storefront (US / DE / JP) shows late cohort is 92.2% US (only 4 rows in early), while DE moved in the opposite direction (48.6% -> 53.7%).'}
              </p>
            </div>

            <div className="inline-flex rounded-full p-1 bg-[var(--apple-surface-subtle)] text-xs">
              {(
                [
                  ['both', isZh ? '双图对照' : 'Both'],
                  ['composition', isZh ? '样本构成' : 'Composition'],
                  ['rate', isZh ? '各区低星率' : 'Low-Star Rate'],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setSplitChartTab(id)}
                  className={`px-3 py-1 rounded-full font-medium cursor-pointer transition-colors ${
                    splitChartTab === id
                      ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-xs'
                      : 'text-[var(--apple-ink-2)]'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* Two clearly separated axis-labeled charts (Composition NEVER conflated with Rate) */}
          <div className={`grid gap-5 ${splitChartTab === 'both' ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1'}`}>
            {(splitChartTab === 'both' || splitChartTab === 'composition') && (
              <div className="rounded-2xl bg-[var(--apple-surface-subtle)] p-5 space-y-4">
                <div>
                  <h3 className="text-sm font-semibold text-[var(--apple-ink-1)]">
                    {isZh ? '图 A · 样本地区构成（分母：各组总条数）' : 'Chart A · Storefront Composition (Share of Cohort N)'}
                  </h3>
                  <p className="text-xs text-[var(--apple-ink-3)] mt-0.5">
                    {isZh ? '纵轴为商店请求切片，非用户国籍；美区占比从 1.1% 跃升至 92.2%' : 'Requested storefront slice, not user nationality; US surged 1.1% -> 92.2%'}
                  </p>
                </div>
                <div className="space-y-4">
                  {report.markets.map((m) => (
                    <div key={m.market} className="space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-[var(--apple-ink-1)]">{m.market}</span>
                        <span className="tabular-nums text-[var(--apple-ink-2)]">
                          {isZh ? '早组' : 'Early'} {(m.early.composition_share * 100).toFixed(1)}% ({m.early.n}) →{' '}
                          <strong className="text-[var(--apple-ink-1)]">
                            {isZh ? '晚组' : 'Late'} {(m.late.composition_share * 100).toFixed(1)}% ({m.late.n})
                          </strong>
                        </span>
                      </div>
                      <div className="space-y-1">
                        <div className="h-2 rounded-full bg-black/5 dark:bg-white/10 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[var(--apple-ink-2)]"
                            style={{ width: `${Math.max(1.5, m.early.composition_share * 100)}%` }}
                          />
                        </div>
                        <div className="h-2 rounded-full bg-black/5 dark:bg-white/10 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[var(--apple-blue)]"
                            style={{ width: `${Math.max(1.5, m.late.composition_share * 100)}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {(splitChartTab === 'both' || splitChartTab === 'rate') && (
              <div className="rounded-2xl bg-[var(--apple-surface-subtle)] p-5 space-y-4">
                <div>
                  <h3 className="text-sm font-semibold text-[var(--apple-ink-1)]">
                    {isZh ? '图 B · 各地区 1–2★ 低星占比（分母：该区该组有效评分）' : 'Chart B · Per-Storefront 1–2★ Rate (k / n per slice)'}
                  </h3>
                  <p className="text-xs text-[var(--apple-ink-3)] mt-0.5">
                    {isZh ? '德区 DE 方向与汇总相反；US 早组(4)与 JP 晚组(17)标注样本稀少' : 'DE moves opposite to aggregate; sparse slices explicitly flagged'}
                  </p>
                </div>
                <div className="space-y-4">
                  {report.markets.map((m) => {
                    const eRate = (m.early.low_star_rate ?? 0) * 100;
                    const lRate = (m.late.low_star_rate ?? 0) * 100;
                    const reversed = m.market === 'DE';
                    return (
                      <div key={m.market} className="space-y-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                          <div className="flex items-center gap-1.5">
                            <span className="font-semibold text-[var(--apple-ink-1)]">{m.market}</span>
                            {reversed && (
                              <span className="px-2 py-0.5 rounded-full bg-[var(--apple-red-bg)] text-[var(--apple-red)] font-medium">
                                {isZh ? '与汇总反向' : 'Opposite direction'}
                              </span>
                            )}
                            {(m.early.sparse || m.late.sparse) && (
                              <span className="px-2 py-0.5 rounded-full bg-[var(--apple-amber-bg)] text-[var(--apple-amber)]">
                                {isZh ? '单侧样本稀少' : 'Sparse slice'}
                              </span>
                            )}
                          </div>
                          <span className="tabular-nums text-[var(--apple-ink-2)]">
                            {eRate.toFixed(1)}% ({m.early.k}/{m.early.n}) →{' '}
                            <strong className={reversed ? 'text-[var(--apple-red)]' : 'text-[var(--apple-ink-1)]'}>
                              {lRate.toFixed(1)}% ({m.late.k}/{m.late.n})
                            </strong>
                          </span>
                        </div>
                        <div className="space-y-1">
                          <div className="h-2 rounded-full bg-black/5 dark:bg-white/10 overflow-hidden">
                            <div
                              className="h-full rounded-full bg-[var(--apple-ink-2)]"
                              style={{ width: `${eRate}%` }}
                            />
                          </div>
                          <div className="h-2 rounded-full bg-black/5 dark:bg-white/10 overflow-hidden">
                            <div
                              className={`h-full rounded-full ${reversed ? 'bg-[var(--apple-red)]' : 'bg-[var(--apple-blue)]'}`}
                              style={{ width: `${lRate}%` }}
                            />
                          </div>
                        </div>
                        {isEngineer && (
                          <div className="flex items-center gap-3 text-xs pt-0.5">
                            <button
                              type="button"
                              onClick={() => openMetric(m.early.metric_id)}
                              className="text-[var(--apple-blue-link)] hover:underline cursor-pointer"
                            >
                              {isZh ? `查早组 ${m.market} SQL` : `Early ${m.market} SQL`}
                            </button>
                            <button
                              type="button"
                              onClick={() => openMetric(m.late.metric_id)}
                              className="text-[var(--apple-blue-link)] hover:underline cursor-pointer"
                            >
                              {isZh ? `查晚组 ${m.market} SQL` : `Late ${m.market} SQL`}
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {/* Honest boundary note + next step CTA */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[var(--apple-hairline)]">
            <p className="text-xs text-[var(--apple-ink-3)] max-w-[68ch]">
              {isZh
                ? '严谨边界：本拆解足以撤回“更新改善口碑”的草率结论，但不能据此断言德区一定变差或地区解释了全部差距；下一步应在同地区、同时间窗复测。'
                : 'Methodological boundary: sufficient to retract attributing the drop to the update, without claiming DE definitively worsened or market explains 100% of variance.'}
            </p>
            {revealedStage < 2 && (
              <button
                type="button"
                onClick={() => {
                  setRevealedStage(2);
                  setHlAnimKey((k) => k + 1);
                }}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium bg-[var(--apple-blue)] text-white hover:bg-[var(--apple-blue-hover)] cursor-pointer"
              >
                <span>{isZh ? '看晚组的一条真实反馈 →' : 'Inspect a Late-Cohort Review →'}</span>
              </button>
            )}
          </div>
        </section>
      )}

      {/* ACT 3 (14-23s): Verified Late-Cohort Case with GPU Highlighter Sweep & Separate AI Translation */}
      {revealedStage >= 2 && (
        <section className="apple-card p-7 sm:p-9 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="px-2.5 py-1 rounded-full bg-[var(--apple-green-bg)] text-[var(--apple-green)] font-semibold inline-flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5" />
                {isZh ? '晚组真实反馈 · UTF-16 逐字核验通过' : 'Late-Cohort Review · UTF-16 Verified'}
              </span>
              <span className="px-2.5 py-1 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)]">
                Google Play · {sc.market} · v{sc.version} · {sc.rating}★ · {sc.created_at?.slice(0, 10)}
              </span>
              <span className="px-2.5 py-1 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)]">
                {formatReplyStateLabel(sc.reply_state, lang)}
              </span>
            </div>
            <button
              type="button"
              onClick={() => onSelectCitation(sc)}
              className="text-xs font-medium text-[var(--apple-blue-link)] hover:underline cursor-pointer"
            >
              {isZh ? '查看完整上下文与指纹 ›' : 'Full Context & Fingerprint ›'}
            </button>
          </div>

          {/* AI Translation FIRST for readability, clearly labeled AI Translation WITHOUT quotation marks */}
          {sc.ai_translation_zh && (
            <div className="rounded-2xl bg-[var(--apple-surface-subtle)] p-5 space-y-1.5">
              <div className="text-xs font-medium text-[var(--apple-blue-link)]">
                {isZh ? 'AI 译文（守恒核验通过 · 原话请核对下方逐字英文）' : 'AI Chinese Translation (Conservation Checked)'}
              </div>
              <p className="text-base sm:text-lg font-medium leading-relaxed text-[var(--apple-ink-1)]">
                {sc.ai_translation_zh}
              </p>
            </div>
          )}

          {/* Verbatim Original with left-to-right GPU-composited highlighter sweep */}
          <div className="rounded-2xl border border-[var(--apple-hairline-strong)] bg-[var(--apple-surface)] p-5 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--apple-ink-2)]">
              <span className="font-medium text-[var(--apple-ink-1)]">
                {isZh ? '逐字原文片段（居中裁切，修复 160 字后截断问题）' : 'Verbatim Original Segment (Quote-Centered Slice)'}
              </span>
              <span className="font-mono text-[var(--apple-ink-3)]">
                UTF-16 [{sc.global_utf16_start}, {sc.global_utf16_end}) · rev {sc.record_revision}
              </span>
            </div>
            <p className="text-sm leading-relaxed text-[var(--apple-ink-2)]">
              {scParts.before}
              {scParts.valid && (
                <mark key={hlAnimKey} className="v3-hl-mark v3-hl-sweep font-medium">
                  “{scParts.highlight}”
                </mark>
              )}
              {scParts.after}
            </p>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 text-xs text-[var(--apple-ink-3)]">
              <span>
                {isZh
                  ? '说明：本条作为设计线索单独选取，不声称代表全部 362 条低星，也不解释整体版本变化。'
                  : 'Note: Selected as a concrete UX cue; does not represent all 362 low-star reviews or explain overall cohort change.'}
              </span>
              {sc.source_url && (
                <a
                  href={sc.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-[var(--apple-blue-link)] hover:underline"
                >
                  <span>{isZh ? 'Google Play 商店页（需国际网络）' : 'Google Play Store'}</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
          </div>

          {revealedStage < 3 && (
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setRevealedStage(3)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium bg-[var(--apple-blue)] text-white hover:bg-[var(--apple-blue-hover)] cursor-pointer"
              >
                <span>{isZh ? '查看原创两态交互改版方案 →' : 'Open 2-State Redesign Card →'}</span>
              </button>
            </div>
          )}
        </section>
      )}

      {/* ACT 4 (23-35s): Original Commercial Product Design Card (A-type Flagship!) */}
      {revealedStage >= 3 && (
        <section className="apple-card p-7 sm:p-9 space-y-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--apple-blue-soft)] text-[var(--apple-blue-link)] text-xs font-semibold">
                <Sparkles className="w-3.5 h-3.5" />
                <span>{isZh ? redesign.status_label_zh : redesign.status_label_en}</span>
              </div>
              <h2 className="text-xl sm:text-2xl font-semibold text-[var(--apple-ink-1)]">
                {isZh ? redesign.title_zh : redesign.title_en}
              </h2>
              <p className="text-sm text-[var(--apple-ink-2)] max-w-[66ch]">
                {isZh
                  ? '基于上述真实晚组反馈，先列出 3 个待排查假设，再给出可交互验证的两态导出拦截改版原型。'
                  : 'Translates the verified late-cohort review into 3 testable root-cause hypotheses and an interactive 2-state export prompt redesign.'}
              </p>
            </div>

            <div className="inline-flex rounded-full p-1 bg-[var(--apple-surface-subtle)] text-xs">
              {redesign.states.map((st, idx) => (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => {
                    setProtoStateIdx(idx as 0 | 1);
                    setChosenActionId(null);
                  }}
                  className={`px-3 py-1.5 rounded-full font-medium cursor-pointer transition-colors ${
                    protoStateIdx === idx
                      ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-xs'
                      : 'text-[var(--apple-ink-2)]'
                  }`}
                >
                  {isZh ? st.badge_zh : st.badge_en}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left: Interactive 2-state Apple Mobile Sheet Prototype */}
            <div className="lg:col-span-6 rounded-3xl bg-[var(--apple-surface-subtle)] p-5 border border-[var(--apple-hairline)]">
              <div className="mx-auto max-w-[360px] rounded-[26px] bg-[var(--apple-surface)] p-5 shadow-[var(--apple-shadow-popover)] border border-[var(--apple-hairline)] space-y-4">
                <div className="flex items-center justify-between text-xs text-[var(--apple-ink-3)]">
                  <span className="font-semibold text-[var(--apple-ink-1)]">
                    {isZh ? '导出权益核对（原创原型）' : 'Export Entitlement Sheet (Original)'}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-[var(--apple-green-bg)] text-[var(--apple-green)] font-medium">
                    {isZh ? '草稿已保护' : 'Draft Safe'}
                  </span>
                </div>

                {protoStateIdx === 0 ? (
                  <div className="space-y-3">
                    <h3 className="text-base font-semibold text-[var(--apple-ink-1)]">
                      {isZh ? redesign.states[0].headline_zh : redesign.states[0].headline_en}
                    </h3>
                    <div className="rounded-xl bg-[var(--apple-surface-subtle)] p-3 text-xs text-[var(--apple-ink-1)] font-medium">
                      {isZh ? redesign.states[0].account_summary_zh : redesign.states[0].account_summary_en}
                    </div>
                    <ul className="space-y-2 text-xs text-[var(--apple-ink-2)]">
                      {(isZh ? redesign.states[0].blocker_items_zh : redesign.states[0].blocker_items_en)?.map(
                        (item, i) => (
                          <li key={i} className="flex items-start gap-2">
                            <CheckCircle2 className="w-4 h-4 shrink-0 text-[var(--apple-blue)] mt-0.5" />
                            <span>{item}</span>
                          </li>
                        )
                      )}
                    </ul>
                    <button
                      type="button"
                      onClick={() => setProtoStateIdx(1)}
                      className="w-full py-2.5 rounded-xl text-sm font-medium bg-[var(--apple-blue)] text-white hover:bg-[var(--apple-blue-hover)] cursor-pointer"
                    >
                      {isZh ? '进入状态二：选择安全出口 →' : 'Go to State 2: Safe Exits →'}
                    </button>
                  </div>
                ) : (
                  <div className="space-y-3">
                    <h3 className="text-base font-semibold text-[var(--apple-ink-1)]">
                      {isZh ? redesign.states[1].headline_zh : redesign.states[1].headline_en}
                    </h3>
                    <div className="space-y-2">
                      {(isZh ? redesign.states[1].actions_zh : redesign.states[1].actions_en)?.map((act) => {
                        const selected = chosenActionId === act.id;
                        return (
                          <button
                            key={act.id}
                            type="button"
                            onClick={() => setChosenActionId(act.id)}
                            className={`w-full text-left rounded-xl p-3 border transition-colors cursor-pointer ${
                              selected
                                ? 'border-[var(--apple-blue)] bg-[var(--apple-blue-soft)]'
                                : act.kind === 'primary'
                                ? 'border-[var(--apple-blue)]/40 bg-[var(--apple-surface)]'
                                : 'border-[var(--apple-hairline-strong)] bg-[var(--apple-surface)]'
                            }`}
                          >
                            <div className="text-xs font-semibold text-[var(--apple-ink-1)]">{act.label}</div>
                            <div className="text-xs text-[var(--apple-ink-2)] mt-0.5">{act.when}</div>
                          </button>
                        );
                      })}
                    </div>
                    {chosenActionId && (
                      <div className="rounded-xl px-3 py-2 bg-[var(--apple-green-bg)] text-[var(--apple-green)] text-xs font-medium">
                        {isZh
                          ? '原型响应：已记录选择路径，保留当前工程进度不丢失，未触发重复扣费弹窗。'
                          : 'Prototype response: path recorded with draft protected and zero accidental repurchase.'}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* Right: 3 Hypotheses + 3 Usability Tasks + Success & Guardrail Metrics */}
            <div className="lg:col-span-6 space-y-4">
              <div className="rounded-2xl bg-[var(--apple-surface-subtle)] p-4 space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--apple-ink-2)]">
                  {isZh ? '待排查产品假设（非已证实原因）' : 'Root-Cause Hypotheses (To Verify)'}
                </h3>
                <ul className="space-y-1.5 text-xs text-[var(--apple-ink-1)] leading-relaxed">
                  {(isZh ? redesign.hypotheses_zh : redesign.hypotheses_en).map((h, i) => (
                    <li key={i}>• {h}</li>
                  ))}
                </ul>
              </div>

              <div className="rounded-2xl bg-[var(--apple-surface-subtle)] p-4 space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--apple-ink-2)]">
                  {isZh ? '上线前可用性验证任务（3 项）' : 'Pre-Launch Usability Tasks (3)'}
                </h3>
                <ul className="space-y-1.5 text-xs text-[var(--apple-ink-1)] leading-relaxed">
                  {(isZh ? redesign.verification_plan.tasks_zh : redesign.verification_plan.tasks_en).map((t, i) => (
                    <li key={i}>{t}</li>
                  ))}
                </ul>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="rounded-2xl border border-[var(--apple-hairline)] p-3.5 space-y-1.5">
                  <div className="font-semibold text-[var(--apple-green)]">
                    {isZh ? '核心成功指标' : 'Success Metrics'}
                  </div>
                  {(isZh ? redesign.verification_plan.success_metrics_zh : redesign.verification_plan.success_metrics_en).map((m, i) => (
                    <div key={i} className="text-[var(--apple-ink-2)]">· {m}</div>
                  ))}
                </div>
                <div className="rounded-2xl border border-[var(--apple-hairline)] p-3.5 space-y-1.5">
                  <div className="font-semibold text-[var(--apple-amber)]">
                    {isZh ? '反向护栏指标' : 'Guardrail Metrics'}
                  </div>
                  {(isZh ? redesign.verification_plan.guardrail_metrics_zh : redesign.verification_plan.guardrail_metrics_en).map((m, i) => (
                    <div key={i} className="text-[var(--apple-ink-2)]">· {m}</div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
