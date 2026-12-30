export interface HighlightSegments {
  before: string;
  match: string;
  after: string;
  valid: boolean;
}

/**
 * Exact UTF-16 code-unit slicer matching Python's
 * `len(text[:idx].encode("utf-16-le")) // 2` coordinates.
 * JavaScript String.prototype.slice operates natively on UTF-16 code units,
 * preventing Emoji surrogate-pair drift (e.g. 😡🔥💀).
 */
export function sliceHighlightUtf16(
  fullText: string,
  startUtf16: number,
  endUtf16: number,
  expectedQuote?: string
): HighlightSegments {
  if (
    !fullText ||
    !Number.isInteger(startUtf16) ||
    !Number.isInteger(endUtf16) ||
    startUtf16 < 0 ||
    endUtf16 <= startUtf16 ||
    endUtf16 > fullText.length
  ) {
    if (expectedQuote && fullText) {
      const idx = fullText.indexOf(expectedQuote);
      if (idx !== -1) {
        return {
          before: fullText.slice(0, idx),
          match: fullText.slice(idx, idx + expectedQuote.length),
          after: fullText.slice(idx + expectedQuote.length),
          valid: true,
        };
      }
    }
    return {
      before: fullText,
      match: '',
      after: '',
      valid: false,
    };
  }

  const candidate = fullText.slice(startUtf16, endUtf16);
  const matchesExpected = expectedQuote ? candidate === expectedQuote : true;

  if (!matchesExpected && expectedQuote) {
    const idx = fullText.indexOf(expectedQuote);
    if (idx !== -1) {
      return {
        before: fullText.slice(0, idx),
        match: fullText.slice(idx, idx + expectedQuote.length),
        after: fullText.slice(idx + expectedQuote.length),
        valid: false,
      };
    }
  }

  return {
    before: fullText.slice(0, startUtf16),
    match: candidate,
    after: fullText.slice(endUtf16),
    valid: matchesExpected,
  };
}
