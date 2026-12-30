import { useEffect } from 'react';
import { X, Shield, Eye, Info, CheckCircle2 } from 'lucide-react';
import type { DataHealthRow, ExperienceMode, UiLang, ViewMode } from '../types/shipdiff';
import {
  formatDateShort,
  formatInt,
  getComplianceTierLabel,
  getFallbackNeutralAppLabel,
  getMarketLabel,
  getSourceLabel,
} from '../lib/format';
import { pickBilingualText, pickLocalizedLabel } from '../lib/compliance';

interface DataScopeModalProps {
  open: boolean;
  onClose: () => void;
  rows: DataHealthRow[];
  knownLimitations: string[];
  knownLimitationsZh?: string[];
  knownLimitationsEn?: string[];
  mode: ViewMode;
  onSetMode: (next: ViewMode) => void;
  lang: UiLang;
  expMode: ExperienceMode;
  taxonomyVersion: string;
}

export function DataScopeModal({
  open,
  onClose,
  rows,
  knownLimitations,
  knownLimitationsZh,
  knownLimitationsEn,
  mode,
  onSetMode,
  lang,
  expMode,
  taxonomyVersion,
}: DataScopeModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const isZh = lang === 'zh';
  const limits =
    isZh && knownLimitationsZh && knownLimitationsZh.length > 0
      ? knownLimitationsZh
      : !isZh && knownLimitationsEn && knownLimitationsEn.length > 0
      ? knownLimitationsEn
      : knownLimitations;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4 backdrop-blur-[2px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={isZh ? '数据口径与视角说明' : 'Data Scope and Perspective'}
    >
      <div
        className="apple-glass-drawer flex max-h-[86dvh] w-full max-w-[760px] flex-col overflow-hidden rounded-[24px] border border-[var(--apple-hairline)]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-[var(--apple-hairline)] px-6 py-5">
          <div>
            <h2 className="text-[19px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
              {isZh ? '数据口径与视角说明' : 'Data Scope & Perspective'}
            </h2>
            <p className="mt-1 text-[13px] text-[var(--apple-ink-2)]">
              {isZh
                ? '所有结论均基于实采公开数据与确定性统计，未满足版本深度的市场自动禁用纵向检验。'
                : 'Every claim comes from real captured public records and deterministic statistics. Shallow markets are excluded from version Z-tests.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={isZh ? '关闭说明窗口' : 'Close dialog'}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">
          {/* Calm Perspective Switcher */}
          <div className="rounded-[18px] bg-[var(--apple-surface-subtle)] p-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="text-[14px] font-semibold text-[var(--apple-ink-1)]">
                  {isZh ? '品牌展示视角' : 'Brand Labeling Perspective'}
                </div>
                <p className="mt-0.5 text-[12px] leading-relaxed text-[var(--apple-ink-2)]">
                  {isZh
                    ? '公网默认脱敏学术视角（A / B），保护客观研究口径；面试或内部演示可切换完整案例视角。'
                    : 'Neutral academic labels (A / B) by default. Switch to Named Case view for live walkthroughs (?view=full).'}
                </p>
              </div>
              <div
                role="group"
                aria-label={isZh ? '切换展示视角' : 'Switch perspective'}
                className="inline-flex shrink-0 rounded-full bg-[var(--apple-surface)] p-1 shadow-sm"
              >
                <button
                  type="button"
                  onClick={() => onSetMode('neutral')}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12px] font-medium transition-colors ${
                    mode === 'neutral'
                      ? 'bg-[var(--apple-blue)] text-white'
                      : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
                  }`}
                >
                  <Shield className="h-3.5 w-3.5" />
                  <span>{isZh ? '脱敏学术' : 'Neutral'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => onSetMode('real')}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12px] font-medium transition-colors ${
                    mode === 'real'
                      ? 'bg-[var(--apple-blue)] text-white'
                      : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
                  }`}
                >
                  <Eye className="h-3.5 w-3.5" />
                  <span>{isZh ? '完整案例' : 'Named'}</span>
                </button>
              </div>
            </div>
          </div>

          {/* Market Coverage Table */}
          <div>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-[14px] font-semibold text-[var(--apple-ink-1)]">
                {isZh ? '各市场采集覆盖与合规层级' : 'Market Coverage & Compliance Tiers'}
              </h3>
              {expMode === 'engineer' && (
                <span className="rounded-full bg-[var(--apple-surface-subtle)] px-2.5 py-0.5 font-mono text-[12px] text-[var(--apple-ink-2)] tabular-nums">
                  {taxonomyVersion}
                </span>
              )}
            </div>
            <div className="overflow-x-auto rounded-[16px] border border-[var(--apple-hairline)] bg-[var(--apple-surface)]">
              <table className="w-full min-w-[560px] border-collapse text-left text-[13px]">
                <thead className="border-b border-[var(--apple-hairline)] text-[12px] text-[var(--apple-ink-2)]">
                  <tr>
                    <th className="px-4 py-3 font-medium">{isZh ? '对象' : 'App / Slice'}</th>
                    <th className="px-3 py-3 font-medium">{isZh ? '渠道与地区' : 'Channel · Market'}</th>
                    <th className="px-3 py-3 font-medium">{isZh ? '日期范围' : 'Date Span'}</th>
                    <th className="px-3 py-3 text-right font-medium">{isZh ? '样本数' : 'Samples'}</th>
                    <th className="px-4 py-3 font-medium">{isZh ? '口径状态' : 'Tier / Status'}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--apple-hairline)]">
                  {rows.map((r, idx) => {
                    const tier = getComplianceTierLabel(r.source_compliance_tier, lang);
                    const neutralLabel = pickBilingualText(
                      lang,
                      r.brand_label_neutral_zh,
                      r.brand_label_neutral_en,
                      getFallbackNeutralAppLabel(r.app_name, r.brand_id, 'neutral', lang)
                    );
                    const realLabel = pickBilingualText(
                      lang,
                      r.brand_label_real_zh,
                      r.brand_label_real_en,
                      r.brand_label_real || r.app_name
                    );
                    const label = pickLocalizedLabel(mode, neutralLabel, realLabel);
                    const tierStyle =
                      tier.tone === 'green'
                        ? 'bg-[var(--apple-green-bg)] text-[var(--apple-green)]'
                        : tier.tone === 'blue'
                        ? 'bg-[var(--apple-blue-soft)] text-[var(--apple-blue-link)]'
                        : 'bg-[var(--apple-amber-bg)] text-[var(--apple-amber)]';

                    return (
                      <tr key={`${r.brand_id}-${r.source}-${r.market}-${idx}`}>
                        <td className="px-4 py-3 font-medium text-[var(--apple-ink-1)]">
                          {label}
                        </td>
                        <td className="px-3 py-3 text-[var(--apple-ink-2)]">
                          {pickBilingualText(lang, r.source_zh, r.source_en, getSourceLabel(r.source, lang))} ·{' '}
                          {pickBilingualText(lang, r.market_zh, r.market_en, getMarketLabel(r.market, lang))}
                        </td>
                        <td className="px-3 py-3 text-[12px] text-[var(--apple-ink-2)] tabular-nums whitespace-nowrap">
                          {formatDateShort(r.min_date)} – {formatDateShort(r.max_date)}
                        </td>
                        <td className="px-3 py-3 text-right font-medium text-[var(--apple-ink-1)] tabular-nums">
                          {formatInt(r.count)}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className={`rounded-full px-2 py-0.5 text-[12px] font-medium ${tierStyle}`}>
                              {tier.shortLabel}
                            </span>
                            {r.can_run_version_diff ? (
                              <span className="inline-flex items-center gap-1 text-[12px] text-[var(--apple-green)]">
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                {isZh ? '支持版本对比' : 'Cohort ready'}
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 text-[12px] text-[var(--apple-ink-3)]">
                                <Info className="h-3.5 w-3.5" />
                                {isZh ? '仅快照' : 'Snapshot'}
                              </span>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Known Limitations */}
          {limits.length > 0 && (
            <div className="rounded-[18px] bg-[var(--apple-amber-bg)] p-4">
              <div className="mb-2 text-[13px] font-semibold text-[var(--apple-amber)]">
                {isZh ? '已知数据边界与局限' : 'Known Data Limitations'}
              </div>
              <ul className="space-y-1.5 text-[13px] leading-relaxed text-[var(--apple-ink-1)]">
                {limits.map((lim, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--apple-amber)]" />
                    <span>{lim}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
