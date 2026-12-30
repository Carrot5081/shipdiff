import type { EvidenceRecord } from '../types/shipdiff';

function utf16Span(fullText: string, quote: string): { start: number; end: number } {
  const start = fullText.indexOf(quote);
  if (start === -1) throw new Error(`Quote not found in test fixture: ${quote}`);
  return { start, end: start + quote.length };
}

const rec1Text = '😡🔥刚更新完就直接提示升级Pro才能导出，付费墙太突然了💀！';
const rec1Quote = '付费墙太突然了💀';
const rec1Span = utf16Span(rec1Text, rec1Quote);

const rec2Text = '✈️无人机起飞两分钟就图传断连，差点炸机😡，体验太不稳定。';
const rec2Quote = '图传断连，差点炸机😡';
const rec2Span = utf16Span(rec2Text, rec2Quote);

const rec3Text = '🔥💀 Export crash at 84% every single time on iOS 18 after update v5.2.0 😡';
const rec3Quote = 'Export crash at 84% every single time';
const rec3Span = utf16Span(rec3Text, rec3Quote);

/**
 * TEST-ONLY fixture data for Vitest unit tests.
 * Never imported by production application code.
 */
export const TEST_EVIDENCE_RECORDS: EvidenceRecord[] = [
  {
    record_id: 'E-TEST-001',
    brand_id: 'brand_a',
    brand_label_neutral: 'Editor App A',
    brand_label_real: 'CapCut',
    app_name: 'CapCut',
    source: 'apple_rss',
    source_compliance_tier: 'public_store_unofficial_research',
    market: 'cn',
    lang: 'zh',
    rating: 2,
    version: '5.2.0',
    created_at: '2026-12-20T08:00:00Z',
    thumbs_up: 14,
    full_text: rec1Text,
    reply_content: null,
    replied_at: null,
    reply_latency_hours: null,
    category: 'pricing_paywall',
    sub_issue: 'free_to_pro_paywall',
    severity: 'high',
    lifecycle_stage: 'paywall_checkout',
    sentiment: 'negative',
    verbatim_quote: rec1Quote,
    quote_start_utf16: rec1Span.start,
    quote_end_utf16: rec1Span.end,
    summary_zh: '导出环节突然弹出Pro付费墙',
    summary_en: 'Unexpected Pro paywall triggered on export.',
    confidence: 0.94,
    is_ironic_or_implicit: false,
    l1_verified: true,
    l2_audited: true,
    l2_verdict: 'SUPPORTED',
    l2_note: 'Exact quote matches export paywall complaint.',
    beeswarm_x: 0.1,
    beeswarm_y: 0.2,
    lane_id: 'lane_0',
  },
  {
    record_id: 'E-TEST-002',
    brand_id: 'brand_a',
    brand_label_neutral: 'Aerial App A',
    brand_label_real: 'DJI Fly',
    app_name: 'DJI Fly',
    source: 'apple_rss',
    source_compliance_tier: 'public_store_unofficial_research',
    market: 'cn',
    lang: 'zh',
    rating: 1,
    version: '1.15.0',
    created_at: '2026-12-22T10:30:00Z',
    thumbs_up: 27,
    full_text: rec2Text,
    reply_content: null,
    replied_at: null,
    reply_latency_hours: null,
    category: 'connectivity_hardware',
    sub_issue: 'bluetooth_disconnect',
    severity: 'critical',
    lifecycle_stage: 'core_usage',
    sentiment: 'negative',
    verbatim_quote: rec2Quote,
    quote_start_utf16: rec2Span.start,
    quote_end_utf16: rec2Span.end,
    summary_zh: '飞行途中图传频繁断连导致失控风险',
    summary_en: 'Video link disconnects shortly after takeoff.',
    confidence: 0.96,
    is_ironic_or_implicit: false,
    l1_verified: true,
    l2_audited: false,
    l2_verdict: null,
    l2_note: null,
    beeswarm_x: 0.9,
    beeswarm_y: -0.3,
    lane_id: 'lane_1',
  },
  {
    record_id: 'E-TEST-003',
    brand_id: 'brand_b',
    brand_label_neutral: 'Editor App B',
    brand_label_real: 'Filmora',
    app_name: 'Filmora',
    source: 'google_play',
    source_compliance_tier: 'public_store_unofficial_research',
    market: 'us',
    lang: 'en',
    rating: 2,
    version: '5.2.0',
    created_at: '2026-12-25T15:00:00Z',
    thumbs_up: 9,
    full_text: rec3Text,
    reply_content: 'Please update to 5.2.1 and clear export cache.',
    replied_at: '2026-12-26T03:00:00Z',
    reply_latency_hours: 12,
    category: 'stability_performance',
    sub_issue: 'export_crash',
    severity: 'high',
    lifecycle_stage: 'post_update_regression',
    sentiment: 'negative',
    verbatim_quote: rec3Quote,
    quote_start_utf16: rec3Span.start,
    quote_end_utf16: rec3Span.end,
    summary_zh: '更新后导出至84%必然崩溃',
    summary_en: 'Repeatable export crash at 84% after v5.2.0 update.',
    confidence: 0.97,
    is_ironic_or_implicit: false,
    l1_verified: true,
    l2_audited: true,
    l2_verdict: 'SUPPORTED',
    l2_note: 'Verified export crash quote.',
    beeswarm_x: 1.8,
    beeswarm_y: 0.1,
    lane_id: 'lane_2',
  },
];
