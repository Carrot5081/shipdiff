import { useState } from 'react';
import { X, Copy, Check, ExternalLink, ShieldCheck, AlertTriangle, Database } from 'lucide-react';
import type { CitationV3, MetricV3, V3ExpMode, V3Lang } from '../types';
import { splitLocalUtf16Highlight } from '../searchLite';

export function formatReplyStateLabel(state: CitationV3['reply_state'], lang: V3Lang): string {
  const isZh = lang === 'zh';
  switch (state) {
    case 'observed':
      return isZh ? '已见官方回复' : 'Reply observed';
    case 'not_seen_at_capture':
      return isZh ? '抓取时未见公开回复' : 'No public reply at capture';
    case 'unavailable':
      return isZh ? '该平台未采回复字段' : 'Reply unavailable on source';
    default:
      return isZh ? '回复状态未知' : 'Reply state unknown';
  }
}

export function formatSourceLabel(source: string): string {
  if (source === 'google_play') return 'Google Play';
  if (source === 'apple_rss') return 'App Store';
  if (source === 'github_api') return 'GitHub';
  return source;
}

export function CitationDetailDrawer({
  citation,
  lang,
  expMode,
  isPublicSafe,
  onClose,
}: {
  citation: CitationV3 | null;
  lang: V3Lang;
  expMode: V3ExpMode;
  isPublicSafe: boolean;
  onClose: () => void;
}) {
  const [copiedId, setCopiedId] = useState(false);
  if (!citation) return null;

  const isZh = lang === 'zh';
  const parts = splitLocalUtf16Highlight(
    citation.segment_text,
    citation.local_utf16_start,
    citation.local_utf16_end
  );
  const displayId = isPublicSafe ? citation.public_alias_id : citation.citation_id;
  const appLabel = isPublicSafe ? citation.app_name_public : citation.app_name_local;

  const handleCopyQuote = () => {
    navigator.clipboard?.writeText(citation.verbatim_quote).catch(() => {});
    setCopiedId(true);
    setTimeout(() => setCopiedId(false), 1600);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/25" onClick={onClose}>
      <aside
        role="dialog"
        aria-label={isZh ? '原文证据核验抽屉' : 'Evidence Verification Drawer'}
        onClick={(e) => e.stopPropagation()}
        className="apple-glass-drawer h-full w-full max-w-[460px] overflow-y-auto p-6 flex flex-col gap-5 border-l border-[var(--apple-hairline)]"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-1.5 text-xs text-[var(--apple-ink-2)]">
              <span className="px-2 py-0.5 rounded-full bg-[var(--apple-surface-subtle)] font-medium text-[var(--apple-ink-1)]">
                {formatSourceLabel(citation.source)}
              </span>
              <span>· {citation.market}</span>
              {citation.version && <span>· v{citation.version}</span>}
              {citation.rating !== null && <span>· {citation.rating}★</span>}
            </div>
            <h3 className="mt-1.5 text-base font-semibold text-[var(--apple-ink-1)]">
              {appLabel}
            </h3>
            <p className="text-xs text-[var(--apple-ink-3)] mt-0.5">
              {citation.created_at ? citation.created_at.slice(0, 10) : '—'} ·{' '}
              {formatReplyStateLabel(citation.reply_state, lang)}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={isZh ? '关闭' : 'Close'}
            className="p-2 rounded-full hover:bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* AI Translation block (NEVER wrapped in verbatim quotation marks) */}
        {citation.ai_translation_zh && citation.translation_status === 'verified_ai' ? (
          <div className="rounded-2xl bg-[var(--apple-surface)] p-4 border border-[var(--apple-hairline)] space-y-1.5">
            <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--apple-blue-link)]">
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>{isZh ? 'AI 译文（守恒核验通过 · 非逐字原文）' : 'AI Translation (Conservation Checked)'}</span>
            </div>
            <p className="text-[15px] leading-relaxed text-[var(--apple-ink-1)]">
              {citation.ai_translation_zh}
            </p>
          </div>
        ) : citation.ai_summary_zh ? (
          <div className="rounded-2xl bg-[var(--apple-surface)] p-4 border border-[var(--apple-hairline)] space-y-1.5">
            <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--apple-ink-2)]">
              <span>{isZh ? 'AI 概括（中文大意 · 核验请以原文为准）' : 'AI Summary (Refer to Verbatim Original)'}</span>
            </div>
            <p className="text-sm leading-relaxed text-[var(--apple-ink-1)]">
              {citation.ai_summary_zh}
            </p>
          </div>
        ) : null}

        {citation.translation_status === 'unverified_fallback' &&
          citation.translation_flags.some((f) => f !== 'empty_translation') && (
          <div className="rounded-xl px-3 py-2 bg-[var(--apple-amber-bg)] text-[var(--apple-amber)] text-xs flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>
              {isZh
                ? `译文未通过守恒核验（${citation.translation_flags.join(', ')}），已自动回退只展示逐字原文。`
                : `Translation failed conservation check (${citation.translation_flags.join(', ')}); showing verbatim original only.`}
            </span>
          </div>
        )}

        {/* Exact Verbatim Original Segment with UTF-16 Highlight */}
        <div className="rounded-2xl bg-[var(--apple-surface)] p-4 border border-[var(--apple-hairline)] space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-[var(--apple-green)] flex items-center gap-1">
              <ShieldCheck className="w-3.5 h-3.5" />
              {isZh ? `逐字原文（${citation.lang.toUpperCase()} · UTF-16 吻合）` : `Verbatim Original (${citation.lang.toUpperCase()} · UTF-16 Verified)`}
            </span>
            <button
              type="button"
              onClick={handleCopyQuote}
              className="inline-flex items-center gap-1 text-[var(--apple-blue-link)] hover:underline cursor-pointer"
            >
              {copiedId ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copiedId ? (isZh ? '已复制原文' : 'Copied') : isZh ? '复制原文' : 'Copy quote'}</span>
            </button>
          </div>
          <p className="text-sm leading-relaxed text-[var(--apple-ink-2)] whitespace-pre-wrap break-words">
            {parts.before}
            {parts.valid && (
              <mark className="v3-hl-mark font-medium">“{parts.highlight}”</mark>
            )}
            {parts.after}
          </p>
        </div>

        {/* Source Provenance & Honest Capability Boundary */}
        <div className="rounded-2xl bg-[var(--apple-surface-subtle)] p-4 space-y-2 text-xs text-[var(--apple-ink-2)]">
          <div className="font-semibold text-[var(--apple-ink-1)]">
            {isZh ? '出处与采集指纹' : 'Source & Capture Fingerprint'}
          </div>
          {citation.source_url && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <a
                href={citation.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-[var(--apple-blue-link)] hover:underline"
              >
                <span>
                  {citation.source_url_kind === 'direct_post'
                    ? isZh ? '打开 GitHub 原帖' : 'Open GitHub Issue'
                    : isZh ? '打开官方商店页（复制原文可 Ctrl+F 核对）' : 'Open Official Store Page'}
                </span>
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
              {citation.requires_intl_network && (
                <span className="px-2 py-0.5 rounded-full bg-[var(--apple-surface)] text-[var(--apple-ink-3)]">
                  {isZh ? '需国际网络' : 'Intl network'}
                </span>
              )}
            </div>
          )}
          {citation.source === 'apple_rss' && (
            <p className="text-[var(--apple-ink-3)]">
              {isZh
                ? '说明：Apple 不提供单条评论公开网址，本系统保留官方接口采集时的快照指纹。'
                : 'Note: Apple provides no public per-review URL; snapshot capture fingerprint is retained.'}
            </p>
          )}
          <div className="font-mono text-[12px] text-[var(--apple-ink-3)] space-y-1 pt-1 border-t border-[var(--apple-hairline)]">
            <div>id: {displayId}</div>
            <div>revision: {citation.record_revision} · fingerprint: {citation.capture_fingerprint}</div>
            {expMode === 'engineer' && (
              <>
                <div>
                  global_utf16: [{citation.global_utf16_start}, {citation.global_utf16_end}) · local_utf16: [
                  {citation.local_utf16_start}, {citation.local_utf16_end})
                </div>
                <div>
                  segment_id: {citation.segment_id} · scope: {citation.scope_id}
                </div>
                <div>
                  text_hash: {citation.text_hash} · audit: {citation.audit_status}
                </div>
              </>
            )}
          </div>
        </div>
      </aside>
    </div>
  );
}

export function SqlInspectorDrawer({
  metric,
  lang,
  onClose,
}: {
  metric: MetricV3 | null;
  lang: V3Lang;
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  if (!metric) return null;

  const isZh = lang === 'zh';
  const copyPayload = `-- ${metric.metric_id} (k=${metric.k}, n=${metric.n})\n${metric.sql_query}\n-- params: ${JSON.stringify(metric.sql_params)}`;

  const handleCopy = () => {
    if (!metric.copyable) return;
    navigator.clipboard?.writeText(copyPayload).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/25" onClick={onClose}>
      <aside
        role="dialog"
        aria-label={isZh ? '单条可执行 SQL 检查器' : 'Executable SQL Inspector'}
        onClick={(e) => e.stopPropagation()}
        className="apple-glass-drawer h-full w-full max-w-[460px] overflow-y-auto p-6 flex flex-col gap-4 border-l border-[var(--apple-hairline)]"
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--apple-blue-link)]">
              <Database className="w-3.5 h-3.5" />
              <span>{isZh ? '单条可复算 SQLite 查询（已实跑对数）' : 'Executable SQLite Query (Verified)'}</span>
            </div>
            <h3 className="mt-1 text-base font-semibold text-[var(--apple-ink-1)]">
              {isZh ? metric.group_label_zh : metric.group_label_en}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={isZh ? '关闭' : 'Close'}
            className="p-2 rounded-full hover:bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="grid grid-cols-3 gap-2 text-center">
          <div className="rounded-xl bg-[var(--apple-surface)] p-3 border border-[var(--apple-hairline)]">
            <div className="text-xs text-[var(--apple-ink-2)]">{isZh ? '命中 k' : 'Hits (k)'}</div>
            <div className="text-lg font-semibold tabular-nums text-[var(--apple-ink-1)]">{metric.k.toLocaleString()}</div>
          </div>
          <div className="rounded-xl bg-[var(--apple-surface)] p-3 border border-[var(--apple-hairline)]">
            <div className="text-xs text-[var(--apple-ink-2)]">{isZh ? '分母 n' : 'Total (n)'}</div>
            <div className="text-lg font-semibold tabular-nums text-[var(--apple-ink-1)]">{metric.n.toLocaleString()}</div>
          </div>
          <div className="rounded-xl bg-[var(--apple-surface)] p-3 border border-[var(--apple-hairline)]">
            <div className="text-xs text-[var(--apple-ink-2)]">{isZh ? '占比' : 'Rate'}</div>
            <div className="text-lg font-semibold tabular-nums text-[var(--apple-blue-link)]">
              {metric.rate !== null ? `${(metric.rate * 100).toFixed(1)}%` : '—'}
            </div>
          </div>
        </div>

        <p className="text-xs text-[var(--apple-ink-2)] leading-relaxed">
          {isZh ? metric.eligibility_note_zh : metric.eligibility_note_en}
        </p>

        <div className="rounded-2xl bg-[var(--apple-surface)] border border-[var(--apple-hairline)] overflow-hidden">
          <div className="flex items-center justify-between px-3.5 py-2 border-b border-[var(--apple-hairline)] text-xs">
            <span className="font-mono text-[var(--apple-ink-2)]">{metric.metric_id}</span>
            {metric.copyable ? (
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1 text-[var(--apple-blue-link)] font-medium cursor-pointer"
              >
                {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copied ? (isZh ? '已复制当前条' : 'Copied') : isZh ? '仅复制当前 SQL' : 'Copy this SQL'}</span>
              </button>
            ) : (
              <span className="text-[var(--apple-ink-3)]">{isZh ? '仅口径说明（不可复制）' : 'Spec note only'}</span>
            )}
          </div>
          <pre className="p-3.5 text-xs font-mono text-[var(--apple-ink-1)] whitespace-pre-wrap break-all leading-relaxed">
            {metric.sql_query}
          </pre>
          <div className="px-3.5 py-2.5 bg-[var(--apple-surface-subtle)] text-xs font-mono text-[var(--apple-ink-2)] break-all">
            params: {JSON.stringify(metric.sql_params)}
          </div>
        </div>

        <div className="text-xs font-mono text-[var(--apple-ink-3)]">
          scope_id: {metric.scope_id} · member_hash: {metric.member_hash}
        </div>
      </aside>
    </div>
  );
}
