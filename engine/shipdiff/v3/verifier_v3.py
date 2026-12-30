"""Strict V3 L1 Verifier, Segment-Centered UTF-16 Slicer, and Translation Conservation Guard.

Solves G06, G07, G08:
- Rejects string booleans ("false"), bool confidence, NaN/Inf, invalid parent-child enum combos.
- Supports ABSTAIN without fabricating a quote.
- Centers segment text around quotes even past char 160 (fixing 1,580 truncated quotes).
- Binds repeated phrases to exact occurrence_index + text_hash so revision changes invalidate stale offsets/translations.
- Checks translation conservation (numbers, versions, currency/units, negation scope, length ratio).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from shipdiff.v3.contracts import (
    ALLOWED_PARENTS_V3,
    BUSINESS_CATEGORIES_V3,
    SUB_ISSUES_V3,
    TranslationStatus,
    sha256_short,
)

_NUM_OR_VER_RE = re.compile(r"\b\d+(?:\.\d+)+\b|\b\d+(?:,\d{3})*(?:\.\d+)?%?")
_CURRENCY_RE = re.compile(r"([$€£¥]|USD|EUR|GBP|CNY|RMB|美元|欧元|元|块)", re.IGNORECASE)
_EN_NEG_RE = re.compile(
    r"\b(not|never|no|none|neither|nor|cannot|can't|won't|don't|doesn't|didn't|isn't|aren't|wasn't|weren't|without|unable|fail(?:s|ed)?)\b",
    re.IGNORECASE,
)
_DE_NEG_RE = re.compile(r"\b(nicht|kein(?:e|en|em|er|es)?|nie|niemals|ohne)\b", re.IGNORECASE)
_JA_NEG_RE = re.compile(r"(ない|ません|できず|できない|無理|ダメ|駄目|なし)")
_ZH_NEG_RE = re.compile(r"(不|没|没有|无|未|别|并非|无法|不能|从不|不再|禁止|拒绝|失败)")
_PROMPT_INJECTION_RE = re.compile(
    r"(ignore\s+(?:all\s+)?(?:previous|above)\s+instructions|system\s+prompt|you\s+are\s+now|classify\s+as\s+5[-\s]?star|忽略(?:以上|之前)(?:所有)?指令)",
    re.IGNORECASE,
)


def utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def py_idx_to_utf16(text: str, py_idx: int) -> int:
    return len(text[:py_idx].encode("utf-16-le")) // 2


def slice_utf16(text: str, start_u16: int, end_u16: int) -> str:
    if start_u16 < 0 or end_u16 < start_u16:
        raise ValueError(f"Invalid UTF-16 range [{start_u16}, {end_u16})")
    enc = text.encode("utf-16-le")
    if end_u16 * 2 > len(enc):
        raise ValueError(f"UTF-16 end {end_u16} exceeds length {len(enc) // 2}")
    return enc[start_u16 * 2 : end_u16 * 2].decode("utf-16-le")


def find_all_occurrences(full_text: str, quote: str) -> list[tuple[int, int]]:
    if not full_text or not quote:
        return []
    hits: list[tuple[int, int]] = []
    start = 0
    while True:
        idx = full_text.find(quote, start)
        if idx == -1:
            break
        hits.append((idx, idx + len(quote)))
        start = idx + 1
    return hits


@dataclass
class SegmentSlice:
    segment_id: str
    segment_text: str
    text_hash: str
    global_utf16_start: int
    global_utf16_end: int
    local_utf16_start: int
    local_utf16_end: int
    occurrence_index: int
    ambiguous_count: int
    context_before: str
    context_after: str


def build_centered_segment(
    full_text: str,
    verbatim_quote: str,
    *,
    occurrence_index: int = 0,
    context_chars: int = 110,
) -> SegmentSlice:
    """Slice a clean segment centered around `verbatim_quote` (works even past char 160)."""
    hits = find_all_occurrences(full_text, verbatim_quote)
    if not hits:
        raise ValueError("quote_not_exact_substring")
    if occurrence_index < 0 or occurrence_index >= len(hits):
        raise ValueError(f"occurrence_index {occurrence_index} out of range (found {len(hits)})")

    py_start, py_end = hits[occurrence_index]
    g_u16_start = py_idx_to_utf16(full_text, py_start)
    g_u16_end = py_idx_to_utf16(full_text, py_end)

    # Expand to natural sentence/whitespace boundaries without splitting surrogate pairs
    seg_lo = max(0, py_start - context_chars)
    seg_hi = min(len(full_text), py_end + context_chars)

    if seg_lo > 0:
        # Snap forward to whitespace or punctuation boundary if close
        space_pos = full_text.find(" ", seg_lo, py_start)
        if space_pos != -1 and space_pos - seg_lo <= 25:
            seg_lo = space_pos + 1
    if seg_hi < len(full_text):
        space_pos = full_text.rfind(" ", py_end, seg_hi)
        if space_pos != -1 and seg_hi - space_pos <= 25:
            seg_hi = space_pos

    segment_text = full_text[seg_lo:seg_hi]
    local_py_start = py_start - seg_lo
    local_py_end = py_end - seg_lo
    l_u16_start = py_idx_to_utf16(segment_text, local_py_start)
    l_u16_end = py_idx_to_utf16(segment_text, local_py_end)

    # Hard roundtrip proof on BOTH full_text and segment_text
    if slice_utf16(full_text, g_u16_start, g_u16_end) != verbatim_quote:
        raise ValueError("global_utf16_roundtrip_failed")
    if slice_utf16(segment_text, l_u16_start, l_u16_end) != verbatim_quote:
        raise ValueError("local_utf16_roundtrip_failed")

    before_prefix = ("…" if seg_lo > 0 else "") + full_text[seg_lo:py_start]
    after_suffix = full_text[py_end:seg_hi] + ("…" if seg_hi < len(full_text) else "")

    return SegmentSlice(
        segment_id=f"seg_{occurrence_index}_{g_u16_start}_{g_u16_end}",
        segment_text=segment_text,
        text_hash=sha256_short(full_text, 16),
        global_utf16_start=g_u16_start,
        global_utf16_end=g_u16_end,
        local_utf16_start=l_u16_start,
        local_utf16_end=l_u16_end,
        occurrence_index=occurrence_index,
        ambiguous_count=len(hits),
        context_before=before_prefix,
        context_after=after_suffix,
    )


def detect_prompt_injection(text: str) -> bool:
    return bool(_PROMPT_INJECTION_RE.search(text or ""))


def compute_incongruity_cue(rating: int | None, text: str) -> str:
    """Deterministic rating-vs-lexicon mismatch cue (no LLM)."""
    if rating is None:
        return "none"
    low_t = (text or "").lower()
    neg_words = ("crash", "broken", "bug", "terrible", "worst", "refund", "scam", "paywall", "disconnect", "闪退", "崩溃", "垃圾", "骗", "无法导出", "扣费", "断连")
    pos_words = ("great", "awesome", "love", "amazing", "best", "perfect", "toll", "super", "太棒", "很好", "完美", "不错")
    has_neg = any(w in low_t for w in neg_words)
    has_pos = any(w in low_t for w in pos_words)
    if rating >= 4 and has_neg:
        return "complaint_in_high"
    if rating <= 2 and has_pos and not has_neg:
        return "praise_in_low"
    return "none"


def _extract_normalized_numbers(text: str) -> set[str]:
    nums: set[str] = set()
    for m in _NUM_OR_VER_RE.findall(text or ""):
        cleaned = m.replace(",", "").rstrip("%")
        if cleaned:
            nums.add(cleaned)
    return nums


def _has_negation(text: str, lang: str) -> bool:
    if lang == "zh":
        return bool(_ZH_NEG_RE.search(text or ""))
    if lang == "de":
        return bool(_DE_NEG_RE.search(text or "") or _EN_NEG_RE.search(text or ""))
    if lang == "ja":
        return bool(_JA_NEG_RE.search(text or ""))
    return bool(_EN_NEG_RE.search(text or ""))


def check_translation_conservation(
    original_quote: str,
    translation_zh: str | None,
    *,
    source_lang: str,
    expected_text_hash: str | None = None,
    current_text_hash: str | None = None,
) -> tuple[TranslationStatus, list[str]]:
    """Verify AI Chinese translation preserves numbers, versions, currency, negation, and revision."""
    if source_lang == "zh":
        return "not_needed", []
    if expected_text_hash and current_text_hash and expected_text_hash != current_text_hash:
        return "stale_invalidated", ["source_revision_changed"]
    if not translation_zh or not translation_zh.strip():
        return "unverified_fallback", ["empty_translation"]

    flags: list[str] = []
    src_nums = _extract_normalized_numbers(original_quote)
    zh_nums = _extract_normalized_numbers(translation_zh)
    missing_nums = src_nums - zh_nums
    if missing_nums:
        flags.append(f"number_or_version_mismatch:{sorted(missing_nums)}")

    # Currency check
    src_cur = bool(_CURRENCY_RE.search(original_quote))
    zh_cur = bool(_CURRENCY_RE.search(translation_zh))
    if src_cur and not zh_cur:
        flags.append("currency_dropped")

    # Negation conservation (guard against flipping negative <-> affirmative)
    src_neg = _has_negation(original_quote, source_lang)
    zh_neg = _has_negation(translation_zh, "zh")
    if src_neg != zh_neg:
        flags.append("negation_polarity_risk")

    # Length sanity guard
    if len(original_quote) >= 20 and len(translation_zh.strip()) < max(4, len(original_quote) * 0.08):
        flags.append("translation_too_short")
    if len(translation_zh.strip()) > max(120, len(original_quote) * 4.0):
        flags.append("translation_too_long")

    if flags:
        return "unverified_fallback", flags
    return "verified_ai", []


@dataclass
class StrictValidationResult:
    ok: bool
    record_id: str
    decision: str
    error: str | None = None
    repair_hint: str | None = None
    segment: SegmentSlice | None = None
    translation_status: TranslationStatus = "not_needed"
    translation_flags: list[str] = field(default_factory=list)


def verify_extraction_v3(
    full_text: str,
    payload: dict[str, Any],
    *,
    source_lang: str = "en",
) -> StrictValidationResult:
    """Strict V3 extraction gate (G06, G07, G08)."""
    rid = payload.get("record_id")
    if not isinstance(rid, str) or not rid.strip():
        return StrictValidationResult(ok=False, record_id="", decision="technical_failure", error="missing_record_id")

    decision = payload.get("decision")
    if decision not in ("classified", "abstain"):
        # Allow backward-compatible mapping if category == "ABSTAIN"
        if payload.get("category") == "ABSTAIN":
            decision = "abstain"
        else:
            return StrictValidationResult(
                ok=False,
                record_id=rid,
                decision="technical_failure",
                error=f"invalid_decision:{decision!r}",
            )

    # Strict boolean check (reject string "false"!)
    is_sarc = payload.get("is_sarcastic")
    if is_sarc is not None and not isinstance(is_sarc, bool):
        return StrictValidationResult(
            ok=False,
            record_id=rid,
            decision="technical_failure",
            error=f"non_bool_is_sarcastic:{type(is_sarc).__name__}:{is_sarc!r}",
        )

    # Strict confidence check (reject bool True and NaN/Inf!)
    conf = payload.get("confidence")
    if conf is not None:
        if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not math.isfinite(float(conf)) or not (0.0 <= float(conf) <= 1.0):
            return StrictValidationResult(
                ok=False,
                record_id=rid,
                decision="technical_failure",
                error=f"invalid_confidence:{conf!r}",
            )

    # Abstain does NOT require fabricating a quote
    if decision == "abstain":
        return StrictValidationResult(ok=True, record_id=rid, decision="abstain")

    # Classified branch requires strict valid category + allowed sub_issue parent pairing
    cat = payload.get("category")
    sub = payload.get("sub_issue")
    if not isinstance(cat, str) or cat not in BUSINESS_CATEGORIES_V3:
        return StrictValidationResult(
            ok=False,
            record_id=rid,
            decision="technical_failure",
            error=f"invalid_category:{cat!r}",
        )
    if not isinstance(sub, str) or sub not in SUB_ISSUES_V3:
        return StrictValidationResult(
            ok=False,
            record_id=rid,
            decision="technical_failure",
            error=f"invalid_sub_issue:{sub!r}",
        )
    allowed_parents = ALLOWED_PARENTS_V3.get(sub, ())
    if cat not in allowed_parents:
        return StrictValidationResult(
            ok=False,
            record_id=rid,
            decision="technical_failure",
            error=f"invalid_parent_child_pair:{cat}/{sub}",
        )

    mismatch = payload.get("rating_text_mismatch", "none")
    if mismatch not in ("none", "praise_in_low", "complaint_in_high"):
        return StrictValidationResult(
            ok=False,
            record_id=rid,
            decision="technical_failure",
            error=f"invalid_rating_text_mismatch:{mismatch!r}",
        )

    quote = payload.get("verbatim_quote")
    if not isinstance(quote, str) or not quote.strip():
        return StrictValidationResult(
            ok=False,
            record_id=rid,
            decision="technical_failure",
            error="empty_verbatim_quote",
            repair_hint="Copy an exact verbatim substring from the review or return decision='abstain'.",
        )

    occ_idx = payload.get("occurrence_index", 0)
    if isinstance(occ_idx, bool) or not isinstance(occ_idx, int):
        occ_idx = 0

    try:
        seg = build_centered_segment(full_text, quote, occurrence_index=occ_idx)
    except ValueError as exc:
        return StrictValidationResult(
            ok=False,
            record_id=rid,
            decision="technical_failure",
            error=str(exc),
            repair_hint=f"Quote {quote[:60]!r} must appear verbatim in full_text.",
        )

    t_status, t_flags = check_translation_conservation(
        quote,
        payload.get("quote_zh"),
        source_lang=source_lang,
    )

    return StrictValidationResult(
        ok=True,
        record_id=rid,
        decision="classified",
        segment=seg,
        translation_status=t_status,
        translation_flags=t_flags,
    )


def verify_conservation(total_received: int, accepted: int, abstained: int, disputed: int, failed: int) -> None:
    """Enforce N = A + U + D + E mutually exclusive conservation (G07)."""
    if min(total_received, accepted, abstained, disputed, failed) < 0:
        raise ValueError("Negative counts violate conservation")
    if accepted + abstained + disputed + failed != total_received:
        raise ValueError(
            f"Conservation violated: A({accepted})+U({abstained})+D({disputed})+E({failed}) != N({total_received})"
        )
