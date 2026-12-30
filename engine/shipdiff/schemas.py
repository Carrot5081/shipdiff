"""Shared Pydantic schemas, PII redaction, text normalization, and UTF-16 offset helpers."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from shipdiff.taxonomy import TAXONOMY_VERSION, validate_taxonomy_values

# --- Compiled PII redaction patterns ---
_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
)

# Order IDs: ORD-123456, SO-2026-8831, ORDER#123456, 订单号: 20261230123456, 单号：AB123456
_ORDER_CN_RE = re.compile(
    r"(?:订单号|交易单号|工单号|单号)\s*[:：#]?\s*[A-Za-z0-9][A-Za-z0-9\-_]{5,}"
)
_ORDER_PREFIX_RE = re.compile(
    r"\b(?:ORD|ORDER|SO|INV|TXN|TKT)[-_#][A-Za-z0-9][A-Za-z0-9\-_]{3,}\b",
    re.IGNORECASE,
)

# Phone numbers (CN mobile, 400 hotline, US/intl E.164 & grouped formats).
# Guarded with lookarounds so version strings (4.2.0) and ISO dates (2026-12-30) stay untouched.
_PHONE_CN_MOBILE_RE = re.compile(
    r"(?<!\d)(?:\+?86[\s\-]?)?1[3-9]\d[\s\-]?\d{4}[\s\-]?\d{4}(?!\d)"
)
_PHONE_CN_HOTLINE_RE = re.compile(
    r"(?<!\d)[48]00[\s\-]?\d{3}[\s\-]?\d{4}(?!\d)"
)
_PHONE_INTL_OR_US_RE = re.compile(
    r"(?<![\d.])(?:\+\d{1,3}[\s\-]?)?(?:\(\d{3}\)[\s\-]?|\d{3}[\s\-])\d{3}[\s\-]\d{4}(?![\d.])"
)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_full_text(title: str | None, body: str | None) -> str:
    """Normalize title + body into canonical full_text without duplicating title."""
    t = (title or "").strip()
    b = (body or "").strip()
    if t and b:
        if t in b:
            return b
        return f"{t}\n{b}".strip()
    return b or t


def hash_pii(raw: str) -> str:
    """One-way salted SHA-256 truncation for author identifiers."""
    value = str(raw or "anonymous")
    return hashlib.sha256(f"shipdiff-pii-v1:{value}".encode("utf-8")).hexdigest()[:16]


def redact_pii_text(text: str) -> str:
    """Redact emails, order IDs, and CN/US/intl phone numbers in free text."""
    if not text:
        return ""
    out = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    out = _ORDER_CN_RE.sub("[REDACTED_ORDER]", out)
    out = _ORDER_PREFIX_RE.sub("[REDACTED_ORDER]", out)
    out = _PHONE_CN_MOBILE_RE.sub("[REDACTED_PHONE]", out)
    out = _PHONE_CN_HOTLINE_RE.sub("[REDACTED_PHONE]", out)
    out = _PHONE_INTL_OR_US_RE.sub("[REDACTED_PHONE]", out)
    return out


def compute_utf16_offsets(
    full_text: str, verbatim_quote: str
) -> tuple[int, int, int, int] | None:
    """Find exact substring match and return (py_start, py_end, utf16_start, utf16_end).

    Asserts exact UTF-16-LE roundtrip so JavaScript String.prototype.slice()
    highlights emoji surrogate pairs without offset drift.
    """
    if not full_text or not verbatim_quote:
        return None
    idx = full_text.find(verbatim_quote)
    if idx == -1:
        return None
    py_start = idx
    py_end = idx + len(verbatim_quote)
    utf16_start = len(full_text[:py_start].encode("utf-16-le")) // 2
    utf16_end = len(full_text[:py_end].encode("utf-16-le")) // 2

    raw_u16 = full_text.encode("utf-16-le")
    roundtrip = raw_u16[utf16_start * 2 : utf16_end * 2].decode("utf-16-le")
    assert roundtrip == verbatim_quote, (
        f"UTF-16 roundtrip mismatch: expected {verbatim_quote!r}, got {roundtrip!r}"
    )
    return (py_start, py_end, utf16_start, utf16_end)


def compute_reply_latency_hours(
    created_at: str | None, replied_at: str | None
) -> float | None:
    """Compute non-negative reply latency in hours from ISO-8601 strings."""
    if not created_at or not replied_at:
        return None
    try:
        dt_created = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
        dt_replied = datetime.fromisoformat(str(replied_at).replace("Z", "+00:00"))
        if dt_created.tzinfo is None:
            dt_created = dt_created.replace(tzinfo=timezone.utc)
        if dt_replied.tzinfo is None:
            dt_replied = dt_replied.replace(tzinfo=timezone.utc)
        delta_hours = (dt_replied - dt_created).total_seconds() / 3600.0
        if delta_hours < 0:
            return None
        return round(delta_hours, 2)
    except ValueError:
        return None


class UnifiedRecord(BaseModel):
    """Canonical record ingested from Apple RSS, Google Play, GitHub, or BYOD CSV."""

    model_config = ConfigDict(extra="ignore")

    record_id: str
    matchup_id: str
    brand_id: str
    app_name: str
    source: str
    source_compliance_tier: str
    source_record_id: str
    market: str
    lang: str
    rating: int | None = None
    version: str | None = None
    created_at: str | None = None
    author_hash: str
    title: str | None = None
    body: str = ""
    full_text: str = ""
    thumbs_up: int = 0
    reply_content: str | None = None
    replied_at: str | None = None
    reply_latency_hours: float | None = None
    extra_json: str = "{}"
    ingested_at: str = Field(default_factory=utc_now_iso)


class ExtractionResult(BaseModel):
    """Structured LLM/rule extraction bound to a single record with L1/L2 audit fields."""

    model_config = ConfigDict(extra="ignore")

    record_id: str
    matchup_id: str
    model_backend: str
    taxonomy_version: str = TAXONOMY_VERSION
    category: str
    sub_issue: str
    severity: str
    lifecycle_stage: str
    sentiment: str
    verbatim_quote: str
    quote_start_py: int | None = None
    quote_end_py: int | None = None
    quote_start_utf16: int | None = None
    quote_end_utf16: int | None = None
    summary_zh: str = ""
    summary_en: str = ""
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    is_ironic_or_implicit: int = 0
    l1_verified: int = 0
    l1_error: str | None = None
    l2_audited: int = 0
    l2_verdict: str | None = None
    l2_note: str | None = None
    raw_json: str = "{}"
    extracted_at: str = Field(default_factory=utc_now_iso)


class L1CheckResult(BaseModel):
    """Deterministic L1 compiler gate result for a single extraction."""

    record_id: str
    passed: bool
    error: str | None = None
    quote_start_py: int | None = None
    quote_end_py: int | None = None
    quote_start_utf16: int | None = None
    quote_end_utf16: int | None = None


class StatEntry(BaseModel):
    """Deterministic DuckDB statistical entry bound to a unique [#STAT_ID]."""

    stat_id: str
    matchup_id: str
    metric_group: str
    dimension: str
    label_zh: str
    label_en: str
    k_a: int = 0
    n_a: int = 0
    rate_a: float = 0.0
    ci_a_low: float = 0.0
    ci_a_high: float = 0.0
    k_b: int = 0
    n_b: int = 0
    rate_b: float = 0.0
    ci_b_low: float = 0.0
    ci_b_high: float = 0.0
    delta_pp: float = 0.0
    z_stat: float | None = None
    p_value: float | None = None
    q_value: float | None = None
    significant: bool = False
    underpowered: bool = False
    underpowered_reason: str | None = None
    sql_provenance: str = ""
    extra: dict[str, Any] = Field(default_factory=dict)


class DataHealthRow(BaseModel):
    """Honest coverage and longitudinal diff eligibility per app/source/market."""

    matchup_id: str
    brand_id: str
    app_name: str
    source: str
    source_compliance_tier: str
    market: str
    count: int
    min_date: str | None = None
    max_date: str | None = None
    unique_versions: int = 0
    versions_ge_20: int = 0
    can_run_version_diff: bool = False
    cap_warning: str | None = None


def verify_extraction_l1(full_text: str, extraction: ExtractionResult) -> L1CheckResult:
    """Validate taxonomy membership, exact quote grounding, and UTF-16 offset roundtrip."""
    tax_errors = validate_taxonomy_values(
        category=extraction.category,
        sub_issue=extraction.sub_issue,
        severity=extraction.severity,
        lifecycle_stage=extraction.lifecycle_stage,
        sentiment=extraction.sentiment,
    )
    if tax_errors:
        return L1CheckResult(
            record_id=extraction.record_id,
            passed=False,
            error="; ".join(tax_errors),
        )

    if extraction.taxonomy_version != TAXONOMY_VERSION:
        return L1CheckResult(
            record_id=extraction.record_id,
            passed=False,
            error=f"taxonomy_version mismatch: {extraction.taxonomy_version!r} != {TAXONOMY_VERSION!r}",
        )

    quote = extraction.verbatim_quote or ""
    if not quote.strip():
        return L1CheckResult(
            record_id=extraction.record_id,
            passed=False,
            error="empty verbatim_quote",
        )

    offsets = compute_utf16_offsets(full_text, quote)
    if offsets is None:
        return L1CheckResult(
            record_id=extraction.record_id,
            passed=False,
            error="ghost_quote: verbatim_quote not found as exact substring of full_text",
        )

    py_start, py_end, u16_start, u16_end = offsets
    return L1CheckResult(
        record_id=extraction.record_id,
        passed=True,
        error=None,
        quote_start_py=py_start,
        quote_end_py=py_end,
        quote_start_utf16=u16_start,
        quote_end_utf16=u16_end,
    )
