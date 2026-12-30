import { describe, expect, it } from 'vitest';
import {
  buildEvidenceSearchIndex,
  searchEvidenceIds,
  tokenizeBilingual,
} from '../lib/chineseSearch';
import { TEST_EVIDENCE_RECORDS } from './fixtures';

describe('chineseSearch (MiniSearch + Intl.Segmenter + CJK Bigram)', () => {
  it('tokenizes bilingual Chinese + English text preserving CJK compounds', () => {
    const tokens = tokenizeBilingual('导出突然弹出付费墙 export crash 断连');
    expect(tokens).toContain('付费墙');
    expect(tokens).toContain('付费');
    expect(tokens).toContain('费墙');
    expect(tokens).toContain('断连');
    expect(tokens).toContain('crash');
  });

  it('matches "付费墙", "断连", and "crash" to their exact target records', () => {
    const index = buildEvidenceSearchIndex(TEST_EVIDENCE_RECORDS, 'neutral');

    const paywallHits = searchEvidenceIds(index, '付费墙');
    expect(paywallHits).toContain('E-TEST-001');

    const disconnectHits = searchEvidenceIds(index, '断连');
    expect(disconnectHits).toContain('E-TEST-002');

    const crashHits = searchEvidenceIds(index, 'crash');
    expect(crashHits).toContain('E-TEST-003');
  });
});
