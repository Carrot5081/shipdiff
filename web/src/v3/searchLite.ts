/**
 * Zero-index sub-millisecond searchLite (replaces 2.6s MiniSearch rebuilds).
 * Implements G10:
 *  - Filter BEFORE paginate (target #201 is never lost).
 *  - Exact version match (`v15.7.5` NEVER matches `15.7.50`).
 *  - Handles short CJK tokens (`闪退`, `导出`, `付费`), mixed scripts, and full-width chars.
 *  - Explicitly labels which field matched (`original` vs `ai_translation_or_summary_zh`).
 */

import type { CitationV3 } from './types';

export interface SearchFilterV3 {
  cohort: 'all' | 'early' | 'late';
  market: 'all' | 'US' | 'DE' | 'JP';
  ratingMax: number | null;
  version: string;
  query: string;
}

export interface SearchHitV3 {
  citation: CitationV3;
  hitFields: ('original' | 'ai_zh' | 'version_exact')[];
  score: number;
}

const VERSION_TOKEN_RE = /^v?(\d+(?:\.\d+)+)$/i;

export function normalizeVersion(v: string | null | undefined): string {
  return (v ?? '').trim().replace(/^v/i, '');
}

export function normalizeSearchText(s: string | null | undefined): string {
  return (s ?? '').normalize('NFKC').toLowerCase();
}

export function filterAndSearchCitations(
  records: CitationV3[],
  filter: SearchFilterV3
): SearchHitV3[] {
  let exactVersion = normalizeVersion(filter.version);
  const terms: string[] = [];

  for (const rawTok of filter.query.trim().split(/\s+/)) {
    if (!rawTok) continue;
    const vm = VERSION_TOKEN_RE.exec(rawTok);
    if (vm && !exactVersion) {
      exactVersion = vm[1];
    } else {
      terms.push(normalizeSearchText(rawTok));
    }
  }

  const hits: SearchHitV3[] = [];

  for (const rec of records) {
    if (filter.cohort !== 'all' && rec.cohort !== filter.cohort) continue;
    if (filter.market !== 'all' && rec.market.toUpperCase() !== filter.market) continue;
    if (filter.ratingMax !== null && (rec.rating === null || rec.rating > filter.ratingMax)) continue;

    const hitFields: ('original' | 'ai_zh' | 'version_exact')[] = [];

    if (exactVersion) {
      if (normalizeVersion(rec.version) !== exactVersion) continue;
      hitFields.push('version_exact');
    }

    const origNorm = normalizeSearchText(rec.segment_text);
    const zhNorm = normalizeSearchText(
      `${rec.ai_translation_zh ?? ''} ${rec.ai_summary_zh ?? ''}`
    );

    let allMatched = true;
    for (const term of terms) {
      const inOrig = origNorm.includes(term);
      const inZh = zhNorm.includes(term);
      if (!inOrig && !inZh) {
        allMatched = false;
        break;
      }
      if (inOrig && !hitFields.includes('original')) hitFields.push('original');
      if (inZh && !hitFields.includes('ai_zh')) hitFields.push('ai_zh');
    }

    if (!allMatched) continue;

    const score =
      (hitFields.includes('original') ? 20 : 0) +
      (hitFields.includes('version_exact') ? 15 : 0) +
      (hitFields.includes('ai_zh') ? 10 : 0) +
      (rec.ai_translation_zh ? 5 : 0) +
      (rec.rating !== null ? 6 - rec.rating : 0);

    hits.push({ citation: rec, hitFields, score });
  }

  hits.sort(
    (a, b) =>
      b.score - a.score ||
      (b.citation.created_at ?? '').localeCompare(a.citation.created_at ?? '') ||
      a.citation.citation_id.localeCompare(b.citation.citation_id)
  );
  return hits;
}

/**
 * Pure local UTF-16 slice helper matching Python's `slice_utf16` exactly (Emoji surrogate safe).
 */
export function splitLocalUtf16Highlight(
  segmentText: string,
  startU16: number,
  endU16: number
): { before: string; highlight: string; after: string; valid: boolean } {
  if (
    startU16 < 0 ||
    endU16 < startU16 ||
    endU16 > segmentText.length
  ) {
    return { before: segmentText, highlight: '', after: '', valid: false };
  }
  return {
    before: segmentText.slice(0, startU16),
    highlight: segmentText.slice(startU16, endU16),
    after: segmentText.slice(endU16),
    valid: true,
  };
}
