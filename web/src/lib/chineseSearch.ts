import MiniSearch from 'minisearch';
import type { EvidenceRecord } from '../types/shipdiff';

const CJK_REGEX = /[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]/;
const CJK_RUN_REGEX = /[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]+/g;
const WORD_SPLIT_REGEX = /[^\p{L}\p{N}_#.-]+/u;

interface IntlSegment {
  segment: string;
  isWordLike?: boolean;
}

interface IntlSegmenterLike {
  segment(input: string): Iterable<IntlSegment>;
}

interface IntlWithSegmenter {
  Segmenter?: new (
    locales: string,
    options?: { granularity: 'grapheme' | 'word' | 'sentence' }
  ) => IntlSegmenterLike;
}

let cachedSegmenter: IntlSegmenterLike | null | undefined;

function getZhSegmenter(): IntlSegmenterLike | null {
  if (cachedSegmenter !== undefined) return cachedSegmenter;
  const intlObj = Intl as unknown as IntlWithSegmenter;
  if (typeof intlObj.Segmenter === 'function') {
    try {
      cachedSegmenter = new intlObj.Segmenter('zh', { granularity: 'word' });
      return cachedSegmenter;
    } catch {
      cachedSegmenter = null;
      return null;
    }
  }
  cachedSegmenter = null;
  return null;
}

/**
 * Custom bilingual tokenizer:
 * 1) Uses native Intl.Segmenter('zh', { granularity: 'word' }) when available
 * 2) Adds CJK bigrams/trigrams (for compound words like 付费墙 -> 付费, 费墙, 付费墙)
 * 3) Preserves ASCII / English / record_id tokens lowercased
 */
export function tokenizeBilingual(text: string): string[] {
  if (!text) return [];
  const lower = text.toLowerCase();
  const tokens = new Set<string>();

  const segmenter = getZhSegmenter();
  if (segmenter) {
    for (const seg of segmenter.segment(lower)) {
      const cleaned = seg.segment.trim();
      if (!cleaned) continue;
      if (seg.isWordLike || CJK_REGEX.test(cleaned)) {
        tokens.add(cleaned);
        // Ensure compound CJK tokens also emit bigrams for substring recall
        if (CJK_REGEX.test(cleaned) && cleaned.length >= 2) {
          for (let i = 0; i < cleaned.length - 1; i++) {
            tokens.add(cleaned.slice(i, i + 2));
          }
          if (cleaned.length >= 3) {
            tokens.add(cleaned);
          }
        }
      }
    }
  }

  // Fallback & ASCII/code token extraction
  for (const part of lower.split(WORD_SPLIT_REGEX)) {
    const p = part.trim();
    if (!p) continue;
    tokens.add(p);
  }

  // Always add CJK bigrams on contiguous CJK runs (guarantees recall even without Intl.Segmenter)
  const cjkRuns = lower.match(CJK_RUN_REGEX);
  if (cjkRuns) {
    for (const run of cjkRuns) {
      if (run.length === 1) {
        tokens.add(run);
      } else {
        for (let i = 0; i < run.length - 1; i++) {
          tokens.add(run.slice(i, i + 2));
        }
        for (let i = 0; i < run.length - 2; i++) {
          tokens.add(run.slice(i, i + 3));
        }
        if (run.length <= 6) {
          tokens.add(run);
        }
      }
    }
  }

  return Array.from(tokens);
}

export interface SearchableEvidenceDoc {
  record_id: string;
  brand_label: string;
  category: string;
  sub_issue: string;
  market: string;
  version: string;
  full_text: string;
  verbatim_quote: string;
  summary_zh: string;
  summary_en: string;
}

export function buildEvidenceSearchIndex(
  records: EvidenceRecord[],
  mode: 'neutral' | 'real'
): MiniSearch<SearchableEvidenceDoc> {
  const index = new MiniSearch<SearchableEvidenceDoc>({
    idField: 'record_id',
    fields: [
      'record_id',
      'brand_label',
      'category',
      'sub_issue',
      'market',
      'version',
      'full_text',
      'verbatim_quote',
      'summary_zh',
      'summary_en',
    ],
    storeFields: ['record_id'],
    tokenize: tokenizeBilingual,
    processTerm: (term) => term.toLowerCase(),
    searchOptions: {
      prefix: true,
      fuzzy: (term) => (CJK_REGEX.test(term) || term.length <= 3 ? false : 0.2),
      boost: {
        verbatim_quote: 3,
        summary_zh: 2.5,
        summary_en: 2.5,
        sub_issue: 2,
        category: 1.8,
        record_id: 4,
      },
      combineWith: 'AND',
    },
  });

  const docs: SearchableEvidenceDoc[] = records.map((r) => ({
    record_id: r.record_id,
    brand_label: mode === 'real' ? r.brand_label_real : r.brand_label_neutral,
    category: r.category,
    sub_issue: r.sub_issue,
    market: r.market,
    version: r.version ?? '',
    full_text: r.full_text,
    verbatim_quote: r.verbatim_quote,
    summary_zh: r.summary_zh,
    summary_en: r.summary_en,
  }));

  index.addAll(docs);
  return index;
}

export function searchEvidenceIds(
  index: MiniSearch<SearchableEvidenceDoc>,
  query: string,
  limit = 30
): string[] {
  const trimmed = query.trim();
  if (!trimmed) return [];
  const results = index.search(trimmed, {
    combineWith: CJK_REGEX.test(trimmed) ? 'AND' : 'OR',
    prefix: true,
    fuzzy: (term) => (CJK_REGEX.test(term) || term.length <= 3 ? false : 0.2),
  });
  return results.slice(0, limit).map((r) => String(r.id));
}
