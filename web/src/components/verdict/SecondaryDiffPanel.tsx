import { ChevronRight, MessageSquareReply } from 'lucide-react';
import type {
  ExperienceMode,
  SecondaryDiffs,
  SupportReplyAudit,
  UiLang,
  ViewMode,
} from '../../types/shipdiff';
import {
  formatCi,
  formatDeltaPp,
  formatHours,
  formatInt,
  formatPValue,
  formatPct,
  getCategoryLabel,
  getFallbackNeutralAppLabel,
  getMarketLabel,
  getSourceLabel,
} from '../../lib/format';
import { pickBilingualText, pickLocalizedLabel } from '../../lib/compliance';

interface SecondaryDiffPanelProps {
  secondary: SecondaryDiffs;
  supportAudit: SupportReplyAudit;
  mode: ViewMode;
  expMode: ExperienceMode;
  lang: UiLang;
  onFilterUnreplied?: () => void;
}

const COLUMN_LABEL_MAP: Record<string, { zh: string; en: string }> = {
  app: { zh: '应用', en: 'App' },
  app_label_neutral: { zh: '应用切片', en: 'App Slice' },
  app_label_real: { zh: '应用名称', en: 'App' },
  app_label: { zh: '应用', en: 'App' },
  brand: { zh: '品牌', en: 'Brand' },
  brand_neutral: { zh: '应用 / 品牌', en: 'App / Brand' },
  brand_real: { zh: '应用 / 品牌', en: 'App / Brand' },
  source: { zh: '渠道', en: 'Source' },
  market: { zh: '地区', en: 'Market' },
  category: { zh: '维度', en: 'Category' },
  version: { zh: '版本', en: 'Version' },
  cohort: { zh: '队列', en: 'Cohort' },
  sprint: { zh: '迭代', en: 'Sprint' },
  count: { zh: '样本数', en: 'Count' },
  n: { zh: '样本数', en: 'N' },
  n_v42: { zh: 'v4.2 样本', en: 'v4.2 N' },
  n_v41: { zh: 'v4.1 样本', en: 'v4.1 N' },
  total: { zh: '总数', en: 'Total' },
  mean_rating: { zh: '平均星级', en: 'Avg Rating' },
  low_1_2_share: { zh: '1–2★ 占比', en: '1–2★ Share' },
  low_share: { zh: '低星占比', en: 'Low-Star Share' },
  rate: { zh: '占比', en: 'Rate' },
  rate_v42: { zh: 'v4.2 占比', en: 'v4.2 Share' },
  rate_v41: { zh: 'v4.1 占比', en: 'v4.1 Share' },
  share: { zh: '占比', en: 'Share' },
  reply_rate: { zh: '官方回复率', en: 'Reply Rate' },
  median_latency_hours: { zh: '中位响应', en: 'Median Reply' },
  delta_pp: { zh: '变化幅度', en: 'Delta' },
  ci_95: { zh: '95% 区间', en: '95% CI' },
  significant: { zh: '显著性', en: 'Sig.' },
  q_value: { zh: 'FDR q', en: 'FDR q' },
  date_window: { zh: '日期范围', en: 'Date Window' },
};

function humanizeColumnHeader(key: string, lang: UiLang): string {
  const clean = key.replace(/_zh$|_en$/, '');
  const hit = COLUMN_LABEL_MAP[clean] ?? COLUMN_LABEL_MAP[key];
  if (hit) return lang === 'zh' ? hit.zh : hit.en;
  if (clean.includes('rate') || clean.includes('share')) return lang === 'zh' ? '占比' : 'Share';
  if (clean.includes('count') || clean.includes('num')) return lang === 'zh' ? '数量' : 'Count';
  if (clean.includes('delta') || clean.includes('pp')) return lang === 'zh' ? '变化幅度' : 'Delta';
  if (clean.includes('latency') || clean.includes('hours')) return lang === 'zh' ? '响应时长' : 'Latency';
  if (clean.includes('market')) return lang === 'zh' ? '地区' : 'Market';
  if (clean.includes('category')) return lang === 'zh' ? '维度' : 'Category';
  return clean.replace(/_/g, ' ');
}

function formatCellValue(
  key: string,
  val: unknown,
  row: Record<string, unknown>,
  mode: ViewMode,
  lang: UiLang
): string {
  if (val === null || val === undefined) return '–';
  if (key === 'brand_neutral' || key === 'brand_real') {
    const loc =
      mode === 'neutral'
        ? lang === 'zh'
          ? row.brand_neutral_zh
          : row.brand_neutral_en
        : lang === 'zh'
        ? row.brand_real_zh
        : row.brand_real_en;
    if (typeof loc === 'string' && loc) return loc;
    return String(val);
  }
  if (key.includes('app_label') || key === 'app_name' || key === 'app') {
    if (mode === 'neutral') {
      const neu =
        (lang === 'zh' ? row.app_label_neutral_zh : row.app_label_neutral_en) ??
        row.app_label_neutral;
      if (typeof neu === 'string' && neu) return neu;
      return getFallbackNeutralAppLabel(String(val), String(row.brand_id ?? ''), mode, lang);
    }
    return String(row.app_label_real ?? val);
  }
  if (key === 'market' || key.startsWith('market_')) {
    const loc = lang === 'zh' ? row.market_zh : row.market_en;
    if (typeof loc === 'string' && loc) return loc;
    return getMarketLabel(String(val), lang);
  }
  if (key === 'source' || key.startsWith('source_')) {
    const loc = lang === 'zh' ? row.source_zh : row.source_en;
    if (typeof loc === 'string' && loc) return loc;
    return getSourceLabel(String(val), lang);
  }
  if (key === 'category' || key.startsWith('category_')) {
    const loc = lang === 'zh' ? row.category_zh : row.category_en;
    if (typeof loc === 'string' && loc) return loc;
    return getCategoryLabel(String(val), lang);
  }
  if (typeof val === 'boolean') return val ? (lang === 'zh' ? '是' : 'Yes') : lang === 'zh' ? '否' : 'No';
  if (typeof val === 'number') {
    if (key.includes('rate') || key.includes('share')) {
      return val <= 1 ? formatPct(val) : `${val.toFixed(1)}%`;
    }
    if (key.includes('delta') || key.includes('pp')) {
      return formatDeltaPp(val);
    }
    if (key.includes('hours') || key.includes('latency')) {
      return formatHours(val, 1, lang);
    }
    if (key.includes('q_value') || key.includes('p_value')) {
      return formatPValue(val);
    }
    if (Number.isInteger(val)) return formatInt(val);
    return val.toFixed(2);
  }
  if (
    Array.isArray(val) &&
    val.length === 2 &&
    typeof val[0] === 'number' &&
    typeof val[1] === 'number'
  ) {
    return formatCi([val[0], val[1]]);
  }
  return String(val);
}

export function SecondaryDiffPanel({
  secondary,
  supportAudit,
  mode,
  expMode,
  lang,
  onFilterUnreplied,
}: SecondaryDiffPanelProps) {
  const isZh = lang === 'zh';
  const isEngineer = expMode === 'engineer';
  const rows = secondary.rows ?? [];

  // Select clean, non-redundant display columns
  const rawKeys = rows.length > 0 ? Object.keys(rows[0]) : [];
  const hiddenKeys = new Set([
    'sql_provenance',
    'brand_id',
    'category_id',
    'app_label_real',
    'brand_label_neutral',
    'brand_label_real',
    'label_neutral',
    'label_real',
    'app_label_neutral_zh',
    'app_label_neutral_en',
    'brand_neutral_zh',
    'brand_neutral_en',
    'brand_real_zh',
    'brand_real_en',
    'market_zh',
    'market_en',
    'source_zh',
    'source_en',
    'category_zh',
    'category_en',
  ]);
  const displayKeys = rawKeys
    .filter((k) => {
      if (hiddenKeys.has(k)) return false;
      if (k.endsWith('_zh') || k.endsWith('_en')) return false;
      if (!isEngineer && (k === 'q_value' || k === 'p_value' || k === 'z_stat' || k === 'stat_id' || k === 'ci_95')) {
        return false;
      }
      if (mode === 'neutral' && (k.includes('_real') || k === 'app_name')) return false;
      if (mode === 'real' && k.includes('_neutral')) return false;
      return true;
    })
    .slice(0, isEngineer ? 6 : 5);

  const secTitle =
    mode === 'neutral'
      ? pickBilingualText(lang, secondary.title_neutral_zh, secondary.title_neutral_en, secondary.title_neutral)
      : pickBilingualText(lang, secondary.title_real_zh, secondary.title_real_en, secondary.title_real);

  const secNote = pickBilingualText(lang, secondary.note_zh, secondary.note_en, secondary.note ?? '');

  return (
    <div className="flex h-full flex-col gap-4">
      {/* Official Reply Rate Dual Horizontal Bar Card */}
      {supportAudit.available && supportAudit.by_brand.length > 0 && (
        <section className="apple-card p-6 sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="inline-flex items-center gap-1.5 rounded-full bg-[var(--apple-green-bg)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--apple-green)]">
                <MessageSquareReply className="h-3.5 w-3.5" />
                <span>{isZh ? '官方客服响应审计' : 'Official Support Reply Audit'}</span>
              </div>
              <h3 className="mt-2.5 text-[19px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
                {isZh ? 'Google Play 官方回复率对比' : 'Google Play Official Reply Rate'}
              </h3>
            </div>

            {supportAudit.unreplied_1_2_count > 0 && onFilterUnreplied && (
              <button
                type="button"
                onClick={onFilterUnreplied}
                className="inline-flex items-center gap-1 rounded-full bg-[var(--apple-red-bg)] px-3.5 py-1.5 text-[12px] font-medium text-[var(--apple-red)] tabular-nums transition-opacity hover:opacity-85"
              >
                <span>
                  {isZh
                    ? `${formatInt(supportAudit.unreplied_1_2_count)} 条 1–2★ 未回复`
                    : `${formatInt(supportAudit.unreplied_1_2_count)} unreplied 1–2★`}
                </span>
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          <div className="mt-5 space-y-4">
            {supportAudit.by_brand.map((b) => {
              const neutralLabel = pickBilingualText(
                lang,
                b.brand_label_neutral_zh,
                b.brand_label_neutral_en,
                b.brand_label_neutral
              );
              const realLabel = pickBilingualText(
                lang,
                b.brand_label_real_zh,
                b.brand_label_real_en,
                b.brand_label_real
              );
              const label = pickLocalizedLabel(mode, neutralLabel, realLabel);
              const pctWidth = Math.max(2, b.reply_rate * 100);
              const barColor =
                b.reply_rate >= 0.4 ? 'bg-[var(--apple-green)]' : 'bg-[var(--apple-amber)]';

              return (
                <div key={b.brand_id} className="space-y-1.5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 text-[13px]">
                    <span className="font-medium text-[var(--apple-ink-1)]">{label}</span>
                    <span className="tabular-nums text-[var(--apple-ink-2)]">
                      <strong className="text-[15px] font-semibold text-[var(--apple-ink-1)]">
                        {formatPct(b.reply_rate)}
                      </strong>
                      {b.median_latency_hours !== null && (
                        <span className="ml-2 text-[12px]">
                          {isZh
                            ? `中位 ${formatHours(b.median_latency_hours, 1, lang)}`
                            : `med ${formatHours(b.median_latency_hours, 1, lang)}`}
                        </span>
                      )}
                      {isEngineer && (
                        <span className="ml-2 font-mono text-[12px] text-[var(--apple-ink-3)]">
                          n={formatInt(b.total_play)} · {formatCi(b.ci)}
                        </span>
                      )}
                    </span>
                  </div>
                  <div className="h-3 w-full overflow-hidden rounded-full bg-[var(--apple-surface-subtle)]">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${barColor}`}
                      style={{ width: `${pctWidth}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Secondary Breakdown Card */}
      <section className="apple-card flex flex-1 flex-col p-6 sm:p-7">
        <h3 className="text-[18px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
          {secTitle}
        </h3>
        {secNote && (
          <p className="mt-1 text-[13px] leading-relaxed text-[var(--apple-ink-2)]">{secNote}</p>
        )}

        {rows.length > 0 && displayKeys.length > 0 ? (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[400px] border-collapse text-left text-[13px]">
              <thead className="border-b border-[var(--apple-hairline)] text-[12px] text-[var(--apple-ink-3)]">
                <tr>
                  {displayKeys.map((k) => (
                    <th key={k} className="py-2.5 pr-4 font-medium whitespace-nowrap">
                      {humanizeColumnHeader(k, lang)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--apple-hairline)]">
                {rows.map((row, idx) => (
                  <tr key={idx}>
                    {displayKeys.map((k) => {
                      const val = row[k];
                      const isNum = typeof val === 'number';
                      return (
                        <td
                          key={k}
                          className={`py-3 pr-4 whitespace-nowrap ${
                            isNum
                              ? 'font-medium text-[var(--apple-ink-1)] tabular-nums'
                              : 'text-[var(--apple-ink-2)]'
                          }`}
                        >
                          {formatCellValue(k, val, row, mode, lang)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="mt-4 text-[13px] text-[var(--apple-ink-3)]">
            {isZh ? '该案例暂无附加拆解行。' : 'No secondary breakdown rows for this matchup.'}
          </p>
        )}
      </section>
    </div>
  );
}
