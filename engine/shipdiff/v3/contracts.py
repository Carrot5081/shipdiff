"""Frozen V3 data contracts (RunSpec, Snapshot, Scope, Metric, Prediction, Citation, Claim, Event, Manifest)."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "3.0.0"
TAXONOMY_VERSION_V3 = "v1.1.0"

ReplyState = Literal["observed", "not_seen_at_capture", "unavailable", "unknown"]
DecisionKind = Literal["classified", "abstain", "disputed", "technical_failure"]
RatingTextMismatch = Literal["none", "praise_in_low", "complaint_in_high"]
RunMode = Literal["history_recompute", "fresh_inference", "live_fetch"]
PlayMode = Literal["live", "replay"]
InputOrigin = Literal["captured", "cached", "imported", "history_recompute", "fresh_inference", "live_fetch"]
Visibility = Literal["private", "local_interview", "public_safe"]
ComparisonKind = Literal["descriptive_rate", "cohort_diff", "market_split", "reply_visibility", "insufficient"]
SupportStatus = Literal["supported", "narrow_scope", "insufficient_retract", "unverified"]
TranslationStatus = Literal["verified_ai", "unverified_fallback", "not_needed", "stale_invalidated"]
TranslationSource = Literal["human_verified_translation", "ai_generated", "none"]

BUSINESS_CATEGORIES_V3: tuple[str, ...] = (
    "connectivity_hardware",
    "stability_performance",
    "pricing_paywall",
    "ux_workflow",
    "feature_gap",
    "customer_support_trust",
    "praise_strength",
    "other_non_actionable",
)

SUB_ISSUES_V3: tuple[str, ...] = (
    "firmware_pairing_fail",
    "export_crash",
    "free_to_pro_paywall",
    "subscription_billing_trap",
    "post_update_bug",
    "bluetooth_disconnect",
    "battery_drain_overheat",
    "sdk_api_breaking",
    "support_unresponsive",
    "watermark_export_block",
    "login_forced_friction",
    "privacy_cloud_concern",
    "ui_regression",
    "device_incompatibility",
    "slow_rendering",
    "refund_denied",
    "ai_quality_poor",
    "missing_feature_request",
    "merchant_settlement_delay",
    "pos_sync_timeout",
    "ticket_sla_breach",
    "positive_workflow",
    "positive_hardware",
    "unactionable_noise",
    "abstain_ambiguous",
)

# Explicit multi-parent allowed mapping (v1.1.0) preserving valid cross-category semantics without silent drift
ALLOWED_PARENTS_V3: dict[str, tuple[str, ...]] = {
    "firmware_pairing_fail": ("connectivity_hardware", "stability_performance"),
    "bluetooth_disconnect": ("connectivity_hardware",),
    "battery_drain_overheat": ("connectivity_hardware", "stability_performance"),
    "device_incompatibility": ("connectivity_hardware", "feature_gap"),
    "pos_sync_timeout": ("connectivity_hardware", "stability_performance"),
    "export_crash": ("stability_performance",),
    "post_update_bug": ("stability_performance", "ux_workflow"),
    "sdk_api_breaking": ("stability_performance", "feature_gap"),
    "slow_rendering": ("stability_performance",),
    "free_to_pro_paywall": ("pricing_paywall",),
    "subscription_billing_trap": ("pricing_paywall",),
    "watermark_export_block": ("pricing_paywall", "feature_gap"),
    "refund_denied": ("pricing_paywall", "customer_support_trust"),
    "login_forced_friction": ("ux_workflow",),
    "ui_regression": ("ux_workflow", "feature_gap"),
    "ai_quality_poor": ("feature_gap",),
    "missing_feature_request": ("feature_gap",),
    "support_unresponsive": ("customer_support_trust",),
    "privacy_cloud_concern": ("customer_support_trust",),
    "merchant_settlement_delay": ("customer_support_trust",),
    "ticket_sla_breach": ("customer_support_trust",),
    "positive_workflow": ("praise_strength",),
    "positive_hardware": ("praise_strength",),
    "unactionable_noise": ("other_non_actionable",),
    "abstain_ambiguous": (),
}

assert set(ALLOWED_PARENTS_V3.keys()) == set(SUB_ISSUES_V3)


def sha256_short(data: Any, length: int = 16) -> str:
    raw = data if isinstance(data, str) else json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:length]


class RunSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    case_id: str
    dataset_id: str
    mode: RunMode
    play_mode: PlayMode = "replay"
    input_origin: InputOrigin = "captured"
    primary_ids: list[str]
    reference_ids: list[str] = Field(default_factory=list)
    sources: list[str]
    markets: list[str]
    cutoff_utc: str
    version_cohorts: dict[str, list[str]] = Field(default_factory=dict)
    selection_rule: str
    seed: int = 20261231
    budget_max_calls: int = 20
    budget_max_usd: float = 0.50
    visibility: Visibility = "local_interview"


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_id: str
    run_id: str
    source_manifest_hash: str
    record_revision_count: int
    schema_version: str = SCHEMA_VERSION
    taxonomy_version: str = TAXONOMY_VERSION_V3
    report_revision: str
    cutoff_utc: str


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope_id: str
    snapshot_id: str
    brand_ids: list[str]
    reference_only_excluded: list[str] = Field(default_factory=list)
    sources: list[str]
    markets: list[str] = Field(default_factory=list)
    versions: list[str] = Field(default_factory=list)
    rating_min: int | None = None
    rating_max: int | None = None
    reply_state_filter: ReplyState | None = None
    dedup_unit: str = "source_app_external_id"
    member_query_sql: str
    member_query_params: list[Any] = Field(default_factory=list)
    excluded_count: int = 0
    excluded_reason_zh: str = ""
    excluded_reason_en: str = ""


class Metric(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric_id: str
    kind: str
    scope_id: str
    group_label_zh: str
    group_label_en: str
    k: int
    n: int
    unknown: int = 0
    rate: float | None = None
    unit: str = "share"
    eligibility_note_zh: str = ""
    eligibility_note_en: str = ""
    query_id: str
    sql_query: str
    sql_params: list[Any] = Field(default_factory=list)
    sql_executable: bool = True
    copyable: bool = True
    member_hash: str = ""

    @model_validator(mode="after")
    def _compute_rate(self) -> "Metric":
        if self.n <= 0:
            self.rate = None
        elif self.rate is None:
            self.rate = round(self.k / self.n, 6)
        return self


class PredictionV3(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_id: str
    record_revision: str
    attempt: int = 1
    model_revision: str
    prompt_hash: str
    taxonomy_version: str = TAXONOMY_VERSION_V3
    decision: DecisionKind
    category: str | None = None
    sub_issue: str | None = None
    rating_text_mismatch: RatingTextMismatch = "none"
    is_sarcastic: bool | None = None
    segment_id: str = "seg_0"
    verbatim_quote: str | None = None
    quote_zh: str | None = None
    translation_status: TranslationStatus = "not_needed"
    translation_source: TranslationSource = "none"
    first_pass_l1_verified: bool | None = None
    l1_verified: bool = False
    l1_error: str | None = None
    audit_status: Literal[
        "not_audited",
        "supported",
        "disputed",
        "mislabeled",
        "unavailable",
        "second_model_unavailable",
    ] = "not_audited"
    confidence: float | None = None
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0

    @field_validator("is_sarcastic", mode="before")
    @classmethod
    def _strict_bool(cls, v: Any) -> bool | None:
        if v is None:
            return None
        if not isinstance(v, bool):
            raise ValueError(f"is_sarcastic must be strict bool or None, got {type(v).__name__}: {v!r}")
        return v

    @field_validator("confidence", mode="before")
    @classmethod
    def _strict_finite_confidence(cls, v: Any) -> float | None:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"confidence must be numeric (not bool), got {type(v).__name__}: {v!r}")
        val = float(v)
        if not math.isfinite(val) or not (0.0 <= val <= 1.0):
            raise ValueError(f"confidence must be finite in [0,1], got {val!r}")
        return val


class CitationV3(BaseModel):
    model_config = ConfigDict(extra="forbid")
    citation_id: str
    public_alias_id: str
    scope_id: str
    record_id: str
    record_revision: str
    brand_id: str
    app_name_local: str
    app_name_public: str
    source: str
    market: str
    lang: str
    rating: int | None
    version: str | None
    created_at: str | None
    reply_state: ReplyState
    segment_id: str
    segment_text: str
    text_hash: str
    global_utf16_start: int
    global_utf16_end: int
    local_utf16_start: int
    local_utf16_end: int
    verbatim_quote: str
    occurrence_index: int = 0
    context_before: str = ""
    context_after: str = ""
    ai_translation_zh: str | None = None
    translation_status: TranslationStatus = "not_needed"
    translation_source: TranslationSource = "none"
    translation_provenance: str = "none"
    translation_flags: list[str] = Field(default_factory=list)
    category: str | None = None
    sub_issue: str | None = None
    l1_verified: bool = True
    audit_status: str = "not_audited"
    source_url: str | None = None
    source_url_kind: Literal["direct_post", "store_page_search", "store_page_receipt", "synthetic"] = "store_page_search"
    requires_intl_network: bool = True
    capture_fingerprint: str = ""


class ClaimV3(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_id: str
    metric_refs: list[str]
    comparison_kind: ComparisonKind
    citation_refs: list[str] = Field(default_factory=list)
    limitation_codes: list[str] = Field(default_factory=list)
    support_status: SupportStatus
    rendered_title_zh: str
    rendered_title_en: str
    rendered_body_zh: str
    rendered_body_en: str


class EventV3(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = SCHEMA_VERSION
    run_id: str
    seq: int
    elapsed_ms: int
    real_elapsed_ms: int
    compressed_wait_ms: int = 0
    type: str
    payload: dict[str, Any]


class PublicManifestV3(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = SCHEMA_VERSION
    release_id: str
    case_id: str
    snapshot_id: str
    report_revision: str
    visibility: Visibility
    cutoff_utc: str
    real_duration_ms: int
    replay_duration_ms: int
    measured_compute_ms: int = 0
    measured_story_compute_ms: int = 0
    choreographed_replay_duration_ms: int = 35000
    allowed_features: list[str]
    files: dict[str, dict[str, Any]]
