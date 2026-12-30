import { describe, it, expect } from 'vitest';
import { filterAndSearchCitations, splitLocalUtf16Highlight } from '../v3/searchLite';
import type { CitationV3 } from '../v3/types';

function makeCit(overrides: Partial<CitationV3> = {}): CitationV3 {
  const seg = 'Prefix before 🎬 Export failed on v15.7.50 after paying. Suffix after.';
  const quote = 'Export failed on v15.7.50';
  const start = seg.indexOf(quote);
  return {
    citation_id: 'cit_1',
    public_alias_id: 'alias_1',
    scope_id: 'scope_filmora_late',
    record_id: 'rec_1',
    record_revision: 'rev_1',
    brand_id: 'filmora',
    app_name_local: 'Filmora',
    app_name_public: '某头部出海视频剪辑应用',
    source: 'google_play',
    market: 'US',
    lang: 'en',
    rating: 1,
    version: '15.7.50',
    created_at: '2026-10-12T17:55:29+00:00',
    reply_state: 'observed',
    segment_id: 'seg_0',
    segment_text: seg,
    text_hash: 'hash_1',
    global_utf16_start: 209,
    global_utf16_end: 209 + quote.length,
    local_utf16_start: start,
    local_utf16_end: start + quote.length,
    verbatim_quote: quote,
    occurrence_index: 0,
    context_before: '',
    context_after: '',
    ai_translation_zh: '在 15.7.50 版本付费后导出失败闪退。',
    ai_summary_zh: '付费后导出闪退',
    cohort: 'late',
    translation_status: 'verified_ai',
    translation_flags: [],
    category: 'pricing_paywall',
    sub_issue: 'watermark_export_block',
    l1_verified: true,
    audit_status: 'supported',
    source_url: 'https://play.google.com/store/apps/details?id=com.wondershare.filmorago',
    source_url_kind: 'store_page_search',
    requires_intl_network: true,
    capture_fingerprint: 'fp_1',
    ...overrides,
  };
}

describe('ShipDiff V3 Frontend Gates (G08, G10)', () => {
  it('G08: slices exact local UTF-16 highlight even with Emoji surrogate pairs', () => {
    const cit = makeCit();
    const res = splitLocalUtf16Highlight(
      cit.segment_text,
      cit.local_utf16_start,
      cit.local_utf16_end
    );
    expect(res.valid).toBe(true);
    expect(res.highlight).toBe('Export failed on v15.7.50');
  });

  it('G10: exact version filter rejects 15.7.5 against 15.7.50 and matches short CJK terms', () => {
    const target201 = makeCit({
      citation_id: 'cit_201',
      version: '15.7.50',
      ai_translation_zh: '升级后导出闪退严重',
    });
    const decoy = makeCit({
      citation_id: 'cit_decoy',
      version: '15.7.500',
      ai_translation_zh: '其他问题',
    });
    // Build 210 records where unique target sits past #200 (proves filter-before-paginate!)
    const pool: CitationV3[] = Array.from({ length: 205 }, (_, i) =>
      makeCit({
        citation_id: `cit_pad_${i}`,
        version: '14.4.25',
        cohort: 'early',
        segment_text: 'Ordinary padding review text without keyword.',
        ai_translation_zh: '普通填充评论',
        ai_summary_zh: '普通填充评论',
      })
    );
    pool.push(decoy, target201);

    // Exact version 15.7.5 must NOT match 15.7.50 or 15.7.500
    const noMatch = filterAndSearchCitations(pool, {
      cohort: 'all',
      market: 'all',
      ratingMax: null,
      version: '15.7.5',
      query: '',
    });
    expect(noMatch).toHaveLength(0);

    // Exact version + short 2-char CJK token "闪退" finds target #207 cleanly!
    const exactMatch = filterAndSearchCitations(pool, {
      cohort: 'all',
      market: 'all',
      ratingMax: null,
      version: '',
      query: 'v15.7.50 闪退',
    });
    expect(exactMatch).toHaveLength(1);
    expect(exactMatch[0].citation.citation_id).toBe('cit_201');
    expect(exactMatch[0].hitFields).toContain('version_exact');
    expect(exactMatch[0].hitFields).toContain('ai_zh');
  });
});
