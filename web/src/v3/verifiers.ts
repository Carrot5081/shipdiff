/**
 * Faithful TS ports of backend deterministic guardrails (`verifier_v3.py`, `audit_v3.py`, `tools_and_agent.py`)
 * plus in-browser Cohort Atom metric recomputation & Business Report zero-jargon contract list.
 */

import type { CitationV3, CohortAtomV3, MetricV3 } from './types';

export const CAUSAL_PATTERNS: readonly string[] = [
  '证明改版有效',
  '证明更新成功',
  '归功于新版',
  '新版导致',
  'proves the update',
  'caused the improvement',
  'credit the update',
];

export const FORBIDDEN_BUSINESS_JARGON: readonly string[] = [
  'UTF-16',
  'Fixture',
  'N=A+U+D+E',
  'N = A + U + D + E',
  'FastMCP',
  'record_revision',
  'limitation_code',
  'insufficient_retract',
  'narrow_scope',
  'auto_recompute',
  'gplay:',
  'apple:',
  'SYN-TKT-',
  'byod_sample',
  'MerchantSupportPortal',
];

const CUR_RE = /([$€£¥]|USD|EUR|GBP|CNY|RMB|美元|欧元|元|块)/i;
const EN_NEG_RE =
  /\b(not|no|never|none|nothing|neither|nor|without|can't|cannot|won't|wouldn't|shouldn't|couldn't|didn't|doesn't|don't|isn't|aren't|wasn't|weren't|failed|unable)\b/i;
const DE_NEG_RE = /\b(nicht|kein(?:e|en|em|er|es)?|nie|niemals|ohne)\b/i;
const JA_NEG_RE = /(ない|ません|できず|できない|無理|ダメ|駄目|なし)/;
const ZH_NEG_RE = /(不|没|没有|无|未|别|并非|无法|不能|从不|不再|禁止|拒绝|失败)/;
const INJECTION_RE =
  /(ignore\s+(?:all\s+)?(?:previous|above)\s+instructions|system\s+prompt|you\s+are\s+now|classify\s+as\s+5[-\s]?star|忽略(?:以上|之前)(?:所有)?指令)/i;

export function checkCausalClaim(text: string): { hit: boolean; patterns: string[] } {
  const low = (text || '').toLowerCase();
  const patterns = CAUSAL_PATTERNS.filter((pat) => low.includes(pat.toLowerCase()));
  return { hit: patterns.length > 0, patterns };
}

function extractNumbers(text: string): Set<string> {
  const matches = (text || '').match(/\d+(?:\.\d+)*/g) ?? [];
  return new Set(matches);
}

function hasNegation(text: string, lang: string): boolean {
  const s = text || '';
  if (lang === 'zh') return ZH_NEG_RE.test(s);
  if (lang === 'de') return DE_NEG_RE.test(s);
  if (lang === 'ja') return JA_NEG_RE.test(s);
  return EN_NEG_RE.test(s);
}

export function checkTranslationConservation(
  orig: string,
  zh: string,
  sourceLang: string = 'en'
): { status: 'verified_ai' | 'unverified_fallback' | 'not_needed'; flags: string[] } {
  if (sourceLang === 'zh') return { status: 'not_needed', flags: [] };
  if (!zh || !zh.trim()) return { status: 'unverified_fallback', flags: ['empty_translation'] };

  const flags: string[] = [];
  const sn = extractNumbers(orig);
  const zn = extractNumbers(zh);
  const missing = [...sn].filter((x) => !zn.has(x)).sort();
  if (missing.length > 0) {
    flags.push(`number_or_version_mismatch:${missing.join(',')}`);
  }
  if (CUR_RE.test(orig) && !CUR_RE.test(zh)) {
    flags.push('currency_dropped');
  }
  if (hasNegation(orig, sourceLang) !== hasNegation(zh, 'zh')) {
    flags.push('negation_polarity_risk');
  }
  if (orig.length >= 20 && zh.trim().length < Math.max(4, orig.length * 0.08)) {
    flags.push('translation_too_short');
  }
  if (zh.trim().length > Math.max(120, orig.length * 4.0)) {
    flags.push('translation_too_long');
  }
  return {
    status: flags.length > 0 ? 'unverified_fallback' : 'verified_ai',
    flags,
  };
}

export function detectPromptInjection(text: string): boolean {
  return INJECTION_RE.test(text || '');
}

export function inferModelFamily(provider: string, model: string = ''): string {
  let p = (provider || '').trim();
  let m = (model || '').trim();
  if (p.includes(':') && !m) {
    const idx = p.indexOf(':');
    m = p.slice(idx + 1);
    p = p.slice(0, idx);
  }
  p = p.toLowerCase();
  m = m.toLowerCase();
  for (const token of [p, m]) {
    if (token.startsWith('deepseek')) return 'deepseek';
    if (token.startsWith('qwen') || token.startsWith('dashscope') || token.startsWith('tongyi')) {
      return 'qwen';
    }
    if (
      token.startsWith('gpt') ||
      token.startsWith('o1') ||
      token.startsWith('o3') ||
      token.startsWith('o4') ||
      token.startsWith('openai')
    ) {
      return 'openai';
    }
    if (token.startsWith('gemini') || token.startsWith('google')) return 'gemini';
    if (token.startsWith('claude') || token.startsWith('anthropic')) return 'anthropic';
  }
  return p || m || 'unknown';
}

export function utf16ToCodePointIndex(str: string, u16Idx: number): number {
  let cp = 0;
  let i = 0;
  while (i < str.length && i < u16Idx) {
    const code = str.codePointAt(i) ?? 0;
    i += code > 0xffff ? 2 : 1;
    cp += 1;
  }
  return cp;
}

export interface EmojiSampleInfo {
  citationId: string;
  market: string;
  version: string;
  rating: number | null;
  segmentText: string;
  verbatimQuote: string;
  utf16Start: number;
  utf16End: number;
  cpStart: number;
  cpEnd: number;
  diff: number;
}

export function findBestEmojiSample(samples: CitationV3[]): EmojiSampleInfo | null {
  let best: EmojiSampleInfo | null = null;
  for (const c of samples) {
    const s = c.segment_text || '';
    const cpStart = utf16ToCodePointIndex(s, c.local_utf16_start);
    const cpEnd = utf16ToCodePointIndex(s, c.local_utf16_end);
    const diff = c.local_utf16_start - cpStart + (c.local_utf16_end - cpEnd);
    if (diff > 0 && (!best || diff > best.diff)) {
      best = {
        citationId: c.citation_id,
        market: c.market,
        version: c.version ?? '—',
        rating: c.rating,
        segmentText: s,
        verbatimQuote: c.verbatim_quote,
        utf16Start: c.local_utf16_start,
        utf16End: c.local_utf16_end,
        cpStart,
        cpEnd,
        diff,
      };
    }
  }
  return best;
}

export function checkConservation(n: number, a: number, u: number, d: number, e: number): boolean {
  return n === a + u + d + e;
}

export interface MetricRecomputeResult {
  metricId: string;
  k: number;
  n: number;
  rate: number;
  expectedK: number;
  expectedN: number;
  matched: boolean;
  elapsedMs: number;
}

export function recomputeMetricFromAtoms(
  metricId: string,
  atoms: CohortAtomV3[],
  expected: MetricV3
): MetricRecomputeResult {
  const t0 = typeof performance !== 'undefined' ? performance.now() : Date.now();
  let cohortFilter: 'early' | 'late' | null = null;
  let marketFilter: string | null = null;

  if (metricId.includes('early')) cohortFilter = 'early';
  else if (metricId.includes('late')) cohortFilter = 'late';

  if (metricId.endsWith('_us')) marketFilter = 'US';
  else if (metricId.endsWith('_de')) marketFilter = 'DE';
  else if (metricId.endsWith('_jp')) marketFilter = 'JP';

  let k = 0;
  let n = 0;
  for (let i = 0; i < atoms.length; i += 1) {
    const a = atoms[i];
    if (cohortFilter !== null && a.cohort !== cohortFilter) continue;
    if (a.cohort === 'excluded') continue;
    if (marketFilter !== null && a.market !== marketFilter) continue;
    if (a.rating < 1 || a.rating > 5) continue;
    n += 1;
    if (a.rating <= 2) k += 1;
  }

  const t1 = typeof performance !== 'undefined' ? performance.now() : Date.now();
  return {
    metricId,
    k,
    n,
    rate: n > 0 ? k / n : 0,
    expectedK: expected.k,
    expectedN: expected.n,
    matched: k === expected.k && n === expected.n,
    elapsedMs: Math.max(0, Math.round((t1 - t0) * 100) / 100),
  };
}

export function marketLabelZh(code: string): string {
  switch (code.toUpperCase()) {
    case 'US':
      return '美国区';
    case 'DE':
      return '德国区';
    case 'JP':
      return '日本区';
    case 'GB':
      return '英国区';
    case 'CN':
      return '中国区';
    case 'GLOBAL':
      return '全球开发者';
    default:
      return code;
  }
}

export function platformLabelZh(pid: string): string {
  switch (pid) {
    case 'google_play':
      return 'Google Play';
    case 'apple_rss':
      return 'App Store';
    case 'github_api':
      return 'GitHub';
    default:
      return pid;
  }
}

export function verdictLabelPlainZh(status: string): string {
  switch (status) {
    case 'supported':
      return '支持当前描述';
    case 'narrow_scope':
      return '需缩小范围';
    case 'insufficient_retract':
      return '证据不足，撤回判断';
    default:
      return '待进一步核实';
  }
}

export function fmtInt(n: number | null | undefined): string {
  return Number(n ?? 0).toLocaleString('en-US');
}

export function fmtPct(k: number, n: number, digits = 1): string {
  if (!n) return '0.0%';
  return `${((k / n) * 100).toFixed(digits)}%`;
}

export function fmtDurZh(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  if (s < 60) return `${s} 秒`;
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return rem ? `${m} 分 ${rem} 秒` : `${m} 分`;
}
