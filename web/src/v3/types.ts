export type V3TabId = 'story' | 'review' | 'evidence' | 'audit';
export type V3Lang = 'zh' | 'en';
export type V3Theme = 'light' | 'dark';
export type V3ExpMode = 'reader' | 'engineer';
export type V3Visibility = 'private' | 'local_interview' | 'public_safe';
export type ReplyState = 'observed' | 'not_seen_at_capture' | 'unavailable' | 'unknown';
export type SupportStatus = 'supported' | 'narrow_scope' | 'insufficient_retract' | 'unverified';

export interface V3Manifest {
  schema_version: string;
  release_id: string;
  case_id: string;
  snapshot_id: string;
  report_revision: string;
  visibility: V3Visibility;
  cutoff_utc: string;
  real_duration_ms: number;
  replay_duration_ms: number;
  allowed_features: string[];
  files: Record<string, { file: string; sha256: string; bytes: number }>;
}

export interface SnapshotV3 {
  snapshot_id: string;
  run_id: string;
  source_manifest_hash: string;
  record_revision_count: number;
  schema_version: string;
  taxonomy_version: string;
  report_revision: string;
  cutoff_utc: string;
}

export interface MetricV3 {
  metric_id: string;
  kind: string;
  scope_id: string;
  group_label_zh: string;
  group_label_en: string;
  k: number;
  n: number;
  unknown: number;
  rate: number | null;
  unit: string;
  eligibility_note_zh: string;
  eligibility_note_en: string;
  query_id: string;
  sql_query: string;
  sql_params: unknown[];
  sql_executable: boolean;
  copyable: boolean;
  member_hash: string;
}

export interface MarketCohortSlice {
  k: number;
  n: number;
  low_star_rate: number | null;
  composition_share: number;
  metric_id: string;
  sparse: boolean;
}

export interface MarketBreakdownV3 {
  market: string;
  early: MarketCohortSlice;
  late: MarketCohortSlice;
  note_zh: string;
  note_en: string;
}

export interface CitationV3 {
  citation_id: string;
  public_alias_id: string;
  scope_id: string;
  record_id: string;
  record_revision: string;
  brand_id: string;
  app_name_local: string;
  app_name_public: string;
  source: string;
  market: string;
  lang: string;
  rating: number | null;
  version: string | null;
  created_at: string | null;
  reply_state: ReplyState;
  segment_id: string;
  segment_text: string;
  text_hash: string;
  global_utf16_start: number;
  global_utf16_end: number;
  local_utf16_start: number;
  local_utf16_end: number;
  verbatim_quote: string;
  occurrence_index: number;
  context_before: string;
  context_after: string;
  ai_translation_zh: string | null;
  ai_summary_zh?: string | null;
  cohort?: 'early' | 'late';
  translation_status: 'verified_ai' | 'unverified_fallback' | 'not_needed' | 'stale_invalidated';
  translation_flags: string[];
  category: string | null;
  sub_issue: string | null;
  l1_verified: boolean;
  audit_status: string;
  source_url: string | null;
  source_url_kind: 'direct_post' | 'store_page_search' | 'store_page_receipt' | 'synthetic';
  requires_intl_network: boolean;
  capture_fingerprint: string;
}

export interface ClaimV3 {
  claim_id: string;
  metric_refs: string[];
  comparison_kind: string;
  citation_refs: string[];
  limitation_codes: string[];
  support_status: SupportStatus;
  rendered_title_zh: string;
  rendered_title_en: string;
  rendered_body_zh: string;
  rendered_body_en: string;
}

export interface RedesignCardV3 {
  card_id: string;
  status: string;
  status_label_zh: string;
  status_label_en: string;
  title_zh: string;
  title_en: string;
  trigger_citation_id: string;
  hypotheses_zh: string[];
  hypotheses_en: string[];
  states: {
    id: string;
    badge_zh: string;
    badge_en: string;
    headline_zh: string;
    headline_en: string;
    account_summary_zh?: string;
    account_summary_en?: string;
    blocker_items_zh?: string[];
    blocker_items_en?: string[];
    actions_zh?: { id: string; label: string; when: string; kind: string }[];
    actions_en?: { id: string; label: string; when: string; kind: string }[];
  }[];
  verification_plan: {
    tasks_zh: string[];
    tasks_en: string[];
    success_metrics_zh: string[];
    guardrail_metrics_zh: string[];
    success_metrics_en: string[];
    guardrail_metrics_en: string[];
  };
}

export interface PrimaryReportV3 {
  case_id: string;
  brand_display_local: string;
  brand_display_public: string;
  brand_display_local_en: string;
  brand_display_public_en: string;
  snapshot: SnapshotV3;
  aggregate: {
    early: { k: number; n: number; rate: number; versions: string[] };
    late: { k: number; n: number; rate: number; versions: string[] };
    raw_delta_pp: number;
    display_delta_pp: number;
    in_cohort_total: number;
    total_app_play_records: number;
    excluded_records: number;
  };
  markets: MarketBreakdownV3[];
  scopes: Record<string, { scope_id: string; excluded_count: number; excluded_reason_zh: string; excluded_reason_en: string; versions: string[] }>;
  metrics: Record<string, MetricV3>;
  claims: ClaimV3[];
  showcase_citation: CitationV3;
  evidence_samples: CitationV3[];
  redesign_card: RedesignCardV3;
}

export interface ReplayEventV3 {
  schema_version: string;
  run_id: string;
  seq: number;
  elapsed_ms: number;
  real_elapsed_ms: number;
  compressed_wait_ms: number;
  type: string;
  payload: Record<string, unknown>;
}

export interface ReviewPresetV3 {
  id: string;
  question: string;
  execution_mode: 'agent_live' | 'auto_recompute';
  execution_label_zh: string;
  execution_label_en: string;
  verdict: SupportStatus;
  verdict_label_zh: string;
  verdict_label_en: string;
  summary_zh: string;
  summary_en: string;
  limitation_codes: string[];
  verified_citation_ids: string[];
  trace: {
    step: number;
    tool: string;
    args: Record<string, unknown>;
    summary_zh: string;
    summary_en: string;
    ok: boolean;
  }[];
  turns_used: number;
  tool_calls_used: number;
  elapsed_ms: number;
  guardrails_triggered: string[];
}

export interface HistoricalAuditV3 {
  capcut_vs_filmora: {
    primary_brands: string[];
    reference_only: string[];
    capcut_visible_reply: { k: number; n: number; rate: number };
    filmora_visible_reply: { k: number; n: number; rate: number };
    primary_unreplied_low_star: number;
    reference_wink_unreplied_low_star: number;
    sla_latency_suspended: boolean;
    reversed_play_reply_timestamps: number;
    sql_query: string;
    sql_params: unknown[];
  };
  dji_vs_insta360: {
    insta360_play_unreplied_low_total: number;
    insta360_play_total: number;
    insta360_play_unreplied_low_extracted: number;
    extracted_citations: CitationV3[];
    github_issues_count: number;
    github_releases_count: number;
    sql_query: string;
    sql_params: unknown[];
  };
  anker_vs_ecoflow: {
    headline_status: string;
    note_zh: string;
    note_en: string;
  };
  l2_quarantine: {
    mislabeled_quarantined_count: number;
    note_zh: string;
    note_en: string;
  };
  honest_fix_log: {
    id: string;
    severity: string;
    title_zh: string;
    title_en: string;
    before_zh: string;
    after_zh: string;
    before_en: string;
    after_en: string;
  }[];
}

export interface CanaryTestRunV3 {
  test_run_id: string;
  is_test_run: boolean;
  counts_toward_business_stats: boolean;
  passed_count: number;
  total_count: number;
  cases: {
    id: string;
    badge_zh: string;
    badge_en: string;
    source_text: string;
    attempted_quote: string;
    expected_action: string;
    observed_action: string;
    gate_error?: string;
    injection_detected?: boolean;
    resolved_category?: string;
    explanation_zh: string;
    explanation_en: string;
  }[];
}

export interface EvalV3 {
  schema_version: string;
  preregistration_hash: string;
  human_blind_eval: {
    status: string;
    status_label_zh: string;
    status_label_en: string;
    dev_count: number;
    dev_en: number;
    dev_zh: number;
    blind_count: number;
    blind_en: number;
    blind_zh: number;
    excluded_sources: string[];
    policy_note_zh: string;
    policy_note_en: string;
  };
  legacy_v2_retirement: {
    status: string;
    old_reported_macro_f1: number;
    old_reported_zsc_macro_f1: number;
    honest_audit_findings_zh: string[];
    honest_audit_findings_en: string[];
  };
  failure_gate_suite: {
    total_gates: number;
    code_gates_range: string;
    note_zh: string;
    note_en: string;
  };
}

export interface LoadedV3Bundle {
  manifest: V3Manifest;
  primaryReport: PrimaryReportV3;
  replayEvents: ReplayEventV3[];
  reviewPresets: ReviewPresetV3[];
  historicalAudit: HistoricalAuditV3;
  canaryTestRun: CanaryTestRunV3;
  evalV3: EvalV3;
}
