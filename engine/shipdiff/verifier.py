"""L1 Code-Level Verification Gate and [#STAT_ID] Binding Gate.

Zero hallucinated quotes, zero invalid taxonomy labels, zero UTF-16 Emoji offset
drift, and zero dangling statistical references.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any

from shipdiff import schemas, taxonomy

STAT_REF_PATTERN = re.compile(r"\[#(STAT[-_][A-Z0-9_-]+)\]")


@dataclass
class VerificationOutcome:
    ok: bool
    record_id: str
    error: str | None = None
    quote_start_py: int | None = None
    quote_end_py: int | None = None
    quote_start_utf16: int | None = None
    quote_end_utf16: int | None = None
    repair_hint: str | None = None


def extract_stat_refs(text: str) -> list[str]:
    """Return unique `[#STAT_...]` IDs referenced in `text`, preserving order."""
    seen: set[str] = set()
    ordered: list[str] = []
    for match in STAT_REF_PATTERN.finditer(text or ""):
        stat_id = match.group(1)
        if stat_id not in seen:
            seen.add(stat_id)
            ordered.append(stat_id)
    return ordered


def verify_stat_bindings(text: str, stats_registry: dict[str, Any]) -> list[str]:
    """Return any `[#STAT_...]` references missing from `stats_registry`."""
    return [sid for sid in extract_stat_refs(text) if sid not in stats_registry]


def assert_utf16_roundtrip(
    full_text: str,
    verbatim_quote: str,
    quote_start_utf16: int,
    quote_end_utf16: int,
) -> None:
    """Verify exact JS-compatible UTF-16 code-unit slicing matches `verbatim_quote`."""
    if quote_start_utf16 < 0 or quote_end_utf16 < quote_start_utf16:
        raise ValueError(
            f"Invalid UTF-16 range [{quote_start_utf16}, {quote_end_utf16}]"
        )
    encoded = full_text.encode("utf-16-le")
    if quote_end_utf16 * 2 > len(encoded):
        raise ValueError(
            f"UTF-16 end {quote_end_utf16} exceeds text length {len(encoded) // 2}"
        )
    sliced = encoded[quote_start_utf16 * 2 : quote_end_utf16 * 2].decode("utf-16-le")
    if sliced != verbatim_quote:
        raise ValueError(
            f"UTF-16 roundtrip mismatch: got {sliced!r}, expected {verbatim_quote!r}"
        )


def build_repair_hint(full_text: str, bad_quote: str) -> str:
    """Generate an actionable hint when a quote fails exact substring verification."""
    text = full_text or ""
    quote = (bad_quote or "").strip()
    if not quote:
        return (
            "verbatim_quote was empty. Copy an exact contiguous substring from full_text "
            "(for short/uninformative text, pick the key token or set category='ABSTAIN')."
        )

    # Check case-insensitive match
    idx_ci = text.lower().find(quote.lower())
    if idx_ci != -1:
        exact = text[idx_ci : idx_ci + len(quote)]
        return f"Case mismatch. Replace with exact substring from full_text: {exact!r}"

    # Check collapsed-whitespace match
    compact_text = " ".join(text.split())
    compact_quote = " ".join(quote.split())
    if compact_quote and compact_quote in compact_text:
        return (
            "Whitespace/newline mismatch. Preserve original line breaks and spacing "
            "directly from full_text without normalizing spaces."
        )

    # Check longest matching block via SequenceMatcher
    matcher = difflib.SequenceMatcher(None, text, quote)
    block = matcher.find_longest_match(0, len(text), 0, len(quote))
    if block.size >= 4:
        lo = max(0, block.a - 12)
        hi = min(len(text), block.a + block.size + 24)
        snippet = text[lo:hi]
        return (
            f"Quote paraphrased or altered (longest exact match: {block.size} chars). "
            f"Nearby exact source snippet: {snippet!r}"
        )

    preview = text[:160]
    return (
        "Quote not found verbatim in full_text. Copy strictly from full_text "
        f"(first 160 chars): {preview!r}"
    )


def verify_extraction(full_text: str, payload: dict[str, Any]) -> VerificationOutcome:
    """Run full L1 deterministic gate on one extracted record."""
    rid = str(payload.get("record_id") or "")
    if not rid:
        return VerificationOutcome(ok=False, record_id="", error="missing_record_id")

    required = (
        "category",
        "sub_issue",
        "severity",
        "lifecycle_stage",
        "sentiment",
        "verbatim_quote",
        "summary_zh",
        "summary_en",
        "confidence",
        "is_ironic_or_implicit",
    )
    missing = [k for k in required if k not in payload or payload[k] is None]
    if missing:
        return VerificationOutcome(
            ok=False,
            record_id=rid,
            error=f"missing_fields: {missing}",
        )

    # Enum checks against fixed taxonomy v1.0.0
    enum_checks = [
        ("category", payload["category"], taxonomy.CATEGORIES),
        ("sub_issue", payload["sub_issue"], taxonomy.SUB_ISSUES),
        ("severity", payload["severity"], taxonomy.SEVERITIES),
        ("lifecycle_stage", payload["lifecycle_stage"], taxonomy.LIFECYCLE_STAGES),
        ("sentiment", payload["sentiment"], taxonomy.SENTIMENTS),
    ]
    for field_name, val, allowed in enum_checks:
        if val not in allowed:
            return VerificationOutcome(
                ok=False,
                record_id=rid,
                error=f"invalid_{field_name}: {val!r} not in taxonomy {taxonomy.TAXONOMY_VERSION}",
            )

    # Confidence bounds
    try:
        conf = float(payload["confidence"])
    except (TypeError, ValueError):
        return VerificationOutcome(
            ok=False,
            record_id=rid,
            error=f"invalid_confidence: {payload['confidence']!r}",
        )
    if not (0.0 <= conf <= 1.0):
        return VerificationOutcome(
            ok=False,
            record_id=rid,
            error=f"confidence_out_of_range: {conf}",
        )

    # Verbatim quote exact substring + UTF-16 offset roundtrip
    quote = str(payload["verbatim_quote"])
    if not quote.strip():
        return VerificationOutcome(
            ok=False,
            record_id=rid,
            error="empty_verbatim_quote",
            repair_hint=build_repair_hint(full_text, quote),
        )

    offsets = schemas.compute_utf16_offsets(full_text, quote)
    if offsets is None:
        return VerificationOutcome(
            ok=False,
            record_id=rid,
            error=f"quote_not_exact_substring: {quote[:80]!r}",
            repair_hint=build_repair_hint(full_text, quote),
        )

    py_start, py_end, utf16_start, utf16_end = offsets
    try:
        assert_utf16_roundtrip(full_text, quote, utf16_start, utf16_end)
    except ValueError as exc:
        return VerificationOutcome(
            ok=False,
            record_id=rid,
            error=f"utf16_roundtrip_failed: {exc}",
            repair_hint=build_repair_hint(full_text, quote),
        )

    return VerificationOutcome(
        ok=True,
        record_id=rid,
        quote_start_py=py_start,
        quote_end_py=py_end,
        quote_start_utf16=utf16_start,
        quote_end_utf16=utf16_end,
    )
