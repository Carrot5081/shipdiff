import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { sliceHighlightUtf16 } from '../lib/highlightUtf16';
import { EvidenceDrawer } from '../components/EvidenceDrawer';
import { TEST_EVIDENCE_RECORDS } from './fixtures';

/**
 * Simulates Python's exact UTF-16 offset calculation:
 * `len(text[:py_idx].encode('utf-16-le')) // 2`
 * In JS, Array.from iterates Unicode code points (like Python),
 * while string.length counts UTF-16 code units.
 */
function pythonUtf16Offsets(fullText: string, quote: string): { start: number; end: number } {
  const codePoints = Array.from(fullText);
  const quotePoints = Array.from(quote);
  let pyStart = -1;
  for (let i = 0; i <= codePoints.length - quotePoints.length; i++) {
    if (codePoints.slice(i, i + quotePoints.length).join('') === quote) {
      pyStart = i;
      break;
    }
  }
  if (pyStart === -1) throw new Error('Quote not found');
  const prefixUtf16 = codePoints.slice(0, pyStart).join('').length;
  const quoteUtf16 = quotePoints.join('').length;
  return { start: prefixUtf16, end: prefixUtf16 + quoteUtf16 };
}

describe('highlightUtf16', () => {
  it('handles leading Emoji surrogate pairs (😡🔥💀) with zero off-by-one shift', () => {
    const full = '😡🔥💀升级后导出直接闪退，完全没法剪辑！';
    const quote = '导出直接闪退';
    const { start, end } = pythonUtf16Offsets(full, quote);

    // Sanity check: Python code-point index is 6 (3 emojis + 升级后), whereas UTF-16 index is 9 (6 + 3)!
    expect(Array.from('😡🔥💀升级后').length).toBe(6);
    expect(start).toBe(9);

    const seg = sliceHighlightUtf16(full, start, end, quote);
    expect(seg.valid).toBe(true);
    expect(seg.before).toBe('😡🔥💀升级后');
    expect(seg.match).toBe('导出直接闪退');
    expect(seg.after).toBe('，完全没法剪辑！');
    expect(seg.before + seg.match + seg.after).toBe(full);
  });

  it('handles middle and trailing Emoji inside mixed Chinese + English text', () => {
    const full = 'Day-0 付费墙😡太离谱🔥Export failed💀三次';
    const quote = '😡太离谱🔥Export failed💀';
    const { start, end } = pythonUtf16Offsets(full, quote);

    const seg = sliceHighlightUtf16(full, start, end, quote);
    expect(seg.valid).toBe(true);
    expect(seg.match).toBe(quote);
    expect(seg.before).toBe('Day-0 付费墙');
    expect(seg.after).toBe('三次');
  });

  it('renders exact highlighted text inside EvidenceDrawer', () => {
    const rec = TEST_EVIDENCE_RECORDS[0]; // leading 😡🔥 + trailing 💀
    render(<EvidenceDrawer record={rec} onClose={() => {}} mode="neutral" />);
    const mark = screen.getByTestId('utf16-highlight');
    expect(mark.textContent).toBe('付费墙太突然了💀');
  });

  it('handles Japanese bowing & thumbs-up emojis (🙇👍) cleanly without offset drift', () => {
    const full = '🙇ご対応ありがとうございます。書き出しもスムーズで助かります👍本当に最高！';
    const quote = '書き出しもスムーズで助かります👍';
    const { start, end } = pythonUtf16Offsets(full, quote);

    const seg = sliceHighlightUtf16(full, start, end, quote);
    expect(seg.valid).toBe(true);
    expect(seg.before).toBe('🙇ご対応ありがとうございます。');
    expect(seg.match).toBe(quote);
    expect(seg.after).toBe('本当に最高！');
  });
});
