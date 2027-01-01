export type PlatformId = 'google_play' | 'apple_rss' | 'github_api';
export type BattleId = 'filmora' | 'capcut_vs_filmora' | 'dji_vs_insta360' | 'live_run';
export type FrozenBattleId = 'filmora' | 'capcut_vs_filmora' | 'dji_vs_insta360';
export type CategoryId = 'cohort' | 'paywall' | 'stability' | 'all_low';
export type RunModeId = 'fast_demo' | 'deep_audit';
export type DashLayer = 'business' | 'tech';
export type AppStage = 'launchpad' | 'capture' | 'dashboard';
export type ReplyState = 'observed' | 'not_seen_at_capture' | 'unavailable' | 'unknown';
export type SupportStatus = 'supported' | 'narrow_scope' | 'insufficient_retract' | 'unverified';
export type V3Visibility = 'private' | 'local_interview' | 'public_safe';

export type TechTileId =
  | 'hero'
  | 'window'
  | 'gate'
  | 'proof'
  | 'audit'
  | 'agent'
  | 'sql'
  | 'redesign'
  | 'ledger';

export interface ManifestFileEntry {
  file: string;
  sha256: string;
  bytes: number;
}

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
  measured_compute_ms?: number;
  measured_story_compute_ms?: number;
  choreographed_replay_duration_ms?: number;
  allowed_features: string[];
  files: {
    primary_report: ManifestFileEntry;
    replay_events: ManifestFileEntry;
    review_presets: ManifestFileEntry;
    historical_audit: ManifestFileEntry;
    canary_test_run: ManifestFileEntry;
    eval_v3: ManifestFileEntry;
    cohort_atoms: ManifestFileEntry;
    capture_windows: ManifestFileEntry;
    mcp_transcript: ManifestFileEntry;
    tool_golden_cases: ManifestFileEntry;
    card_flight_samples: ManifestFileEntry;
    gates_report: ManifestFileEntry;
    corpus_stats: ManifestFileEntry;
    sql_projection?: ManifestFileEntry;
    [key: string]: ManifestFileEntry | undefined;
  };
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
  rating_bucket?: string;
  translation_status: 'verified_ai' | 'unverified_fallback' | 'not_needed' | 'stale_invalidated';
  translation_source?: string;
  translation_provenance?: string;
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

export interface RedesignCardStateV3 {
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
  states: RedesignCardStateV3[];
  verification_plan: {
    tasks_zh: string[];
    tasks_en: string[];
    success_metrics_zh: string[];
    guardrail_metrics_zh: string[];
    success_metrics_en: string[];
    guardrail_metrics_en: string[];
  };
}

export interface SamplingRuleV3 {
  method: string;
  seed: number;
  target_total: number;
  actual_total: number;
  strata_axes: string[];
  rating_buckets: string[];
  excludes_l2_mislabeled: boolean;
  by_rating_bucket: Record<string, number>;
  by_cohort: Record<string, number>;
  by_market: Record<string, number>;
  note_zh: string;
  note_en: string;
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
  scopes: Record<
    string,
    {
      scope_id: string;
      excluded_count: number;
      excluded_reason_zh: string;
      excluded_reason_en: string;
      versions: string[];
    }
  >;
  metrics: Record<string, MetricV3>;
  claims: ClaimV3[];
  showcase_citation: CitationV3;
  evidence_sampling_rule?: SamplingRuleV3;
  evidence_samples: CitationV3[];
  redesign_card: RedesignCardV3;
  stage_compute_ms?: number[];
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

export interface ReviewTraceStepV3 {
  step: number;
  tool: string;
  args: Record<string, unknown>;
  summary_zh: string;
  summary_en: string;
  ok: boolean;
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
  trace: ReviewTraceStepV3[];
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

export interface CohortAtomV3 {
  aid: string;
  cohort: 'early' | 'late' | 'excluded';
  exclusion_reason: string | null;
  market: 'US' | 'DE' | 'JP' | string;
  version: string | null;
  rating: number;
  created_day: string;
  has_reply: boolean;
  citation_id: string | null;
}

export interface CohortAtomsFileV3 {
  schema_version: string;
  snapshot_id: string;
  date_granularity: string;
  total: number;
  counts: {
    total: number;
    early: number;
    late: number;
    excluded: number;
    no_version: number;
    outside_cohort_list: number;
  };
  atoms: CohortAtomV3[];
}

export interface CaptureWindowEntryV3 {
  market: string;
  locale: string;
  target: string;
  fetched_count: number;
  stopped_reason: string;
  started_at: string;
  finished_at: string;
  earliest_created_at: string;
  latest_created_at: string;
  lookback_days: number;
  span_days: number;
  early_n: number;
  late_n: number;
  excluded_n: number;
}

export interface CaptureWindowsFileV3 {
  schema_version: string;
  snapshot_id: string;
  cutoff_utc: string;
  limitation_code: string;
  date_granularity: string;
  windows: CaptureWindowEntryV3[];
  by_market: Record<string, CaptureWindowEntryV3>;
  root_cause_note_zh: string;
  root_cause_note_en: string;
}

export interface CardFlightSampleV3 {
  aid: string;
  platform: PlatformId;
  market: string;
  rating: number | null;
  version: string | null;
  created_day: string | null;
  has_reply: boolean;
  excerpt: string;
}

export interface CardFlightSamplesFileV3 {
  schema_version: string;
  seed: number;
  per_platform_target: number;
  date_granularity: string;
  total: number;
  platforms: PlatformId[];
  cards: CardFlightSampleV3[];
}

export interface McpToolDefV3 {
  name: string;
  description: string;
  inputSchema?: Record<string, unknown>;
  outputSchema?: Record<string, unknown>;
  annotations?: Record<string, unknown>;
}

export interface McpRoundtripV3 {
  step: number;
  label: string;
  method: string;
  tool_name?: string | null;
  request?: Record<string, unknown>;
  response?: Record<string, unknown>;
  parsed_tool_output?: Record<string, unknown>;
}

export interface McpTranscriptV3 {
  schema_version: string;
  server_name: string;
  protocol: string;
  transport: string;
  snapshot_id: string;
  cli_command: string;
  client_config: Record<string, unknown>;
  measured_capture_ms: number;
  tools: McpToolDefV3[];
  roundtrips: McpRoundtripV3[];
  messages: { seq: number; direction: string; message: Record<string, unknown> }[];
}

export interface ToolGoldenCasesV3 {
  schema_version: string;
  snapshot_id: string;
  search_domain: string;
  search_pool_size: number;
  case_count: number;
  cases: {
    id: string;
    tool: string;
    args: Record<string, unknown>;
    expected_result: Record<string, unknown>;
  }[];
}

export interface GateTestCaseV3 {
  name: string;
  classname: string;
  status: string;
  duration_ms: number;
  gate_id: string;
  gate_ids: string[];
}

export interface GatesReportV3 {
  schema_version: string;
  status: string;
  is_measured_run: boolean;
  all_passed: boolean;
  pytest_exit_code: number;
  git_commit: string;
  executed_at_utc: string;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  skipped_tests: number;
  total_duration_ms: number;
  note_zh: string;
  note_en: string;
  cases: GateTestCaseV3[];
}

export interface CorpusStatsV3 {
  schema_version: string;
  total_archive_records: number;
  public_non_byod_records: number;
  synthetic_byod_demo_records: number;
  by_source: Record<string, number>;
  public_by_source: Record<string, number>;
  extractions_total: number;
  l1_verified_total: number;
  l2_audited_total: number;
  l2_unaudited_total: number;
  l2_verdict_breakdown: Record<string, number>;
}

export interface IntegrityRecordV3 {
  key: string;
  file: string;
  expectedSha256: string;
  actualSha256Prefix: string | null;
  bytes: number;
  verified: boolean | 'unavailable';
  elapsedMs: number;
}

export interface LoadedV3Bundle {
  manifest: V3Manifest;
  primaryReport: PrimaryReportV3;
  replayEvents: ReplayEventV3[];
  reviewPresets: ReviewPresetV3[];
  historicalAudit: HistoricalAuditV3;
  canaryTestRun: CanaryTestRunV3;
  evalV3: EvalV3;
  cohortAtoms: CohortAtomsFileV3;
  captureWindows: CaptureWindowsFileV3;
  mcpTranscript: McpTranscriptV3;
  toolGoldenCases: ToolGoldenCasesV3;
  cardFlightSamples: CardFlightSamplesFileV3;
  gatesReport: GatesReportV3;
  corpusStats: CorpusStatsV3;
  integrity: IntegrityRecordV3[];
}

// --- Live Server (`127.0.0.1:8787`) contracts ---

export interface LiveHealth {
  ok: boolean;
  service: string;
  bind_policy: string;
  archive_sqlite_ready: boolean;
  llm_keys_configured: {
    deepseek: boolean;
    qwen_dashscope: boolean;
    any_live_llm: boolean;
  };
  platforms: PlatformId[];
  modes: RunModeId[];
}

export interface DiscoverCandidate {
  platform: PlatformId;
  target_id: string;
  name: string;
  developer?: string;
  rating?: number | null;
  rating_count?: number | null;
  stars?: number | null;
  description?: string | null;
  url?: string;
  country?: string;
  lang?: string;
}

export interface DiscoverResponse {
  ok: boolean;
  query: string;
  requires_user_confirmation: boolean;
  candidates: DiscoverCandidate[];
  platform_status: Record<
    string,
    { ok: boolean; count: number; error: string | null; elapsed_ms: number }
  >;
}

export interface LiveTargetSpec {
  platform: PlatformId;
  target_id: string;
  name: string;
  country?: string;
  lang?: string;
}

export interface StartLiveRunRequest {
  company_query: string;
  targets: LiveTargetSpec[];
  focus_topic: string;
  mode: RunModeId;
  use_fixture?: boolean;
}

export interface StartLiveRunResponse {
  ok: boolean;
  run_id: string;
  status: string;
  mode: RunModeId;
  is_fast_demo: boolean;
  sample_cap: number;
  extract_cap: number;
  use_fixture: boolean;
  input_origin: string;
  caveat_zh: string;
  caveat_en: string;
  events_url: string;
  review_url: string;
}

export interface StreamEventV3 {
  schema_version?: string;
  run_id?: string;
  seq: number;
  elapsed_ms?: number;
  real_elapsed_ms?: number;
  compressed_wait_ms?: number;
  type: string;
  payload: Record<string, unknown>;
}

export interface LiveCardEvent {
  aid: string;
  platform: PlatformId;
  target_id: string;
  market: string;
  rating: number | null;
  version: string | null;
  created_day: string | null;
  has_reply: boolean;
  excerpt: string;
  ingested_so_far: number;
  sample_cap: number;
}

export interface LiveStatsChecked {
  total_ingested: number;
  rated_count: number;
  low_star_k: number;
  low_star_rate: number | null;
  by_platform: Record<
    string,
    { count: number; rated_count: number; low_star_k: number; low_star_rate: number | null }
  >;
  by_market: Record<
    string,
    { count: number; rated_count: number; low_star_k: number; low_star_rate: number | null }
  >;
  capture_windows: {
    platform: string;
    market: string;
    target: string;
    count: number;
    earliest_created_at: string | null;
    latest_created_at: string | null;
    lookback_days: number | null;
    stopped_reason: string;
  }[];
  window_warnings: string[];
  target_errors?: { platform: string; target_id: string; error: string }[];
}

export interface LiveExtractionItem {
  aid: string;
  platform: string;
  market: string;
  rating: number | null;
  version: string | null;
  decision: string;
  category: string | null;
  sub_issue: string | null;
  verbatim_quote: string | null;
  segment_text: string | null;
  local_utf16_range: [number, number] | null;
  l1_verified: boolean;
  l1_error: string | null;
  is_live_model: boolean;
  extraction_mode: string;
  honest_degradation_note_zh?: string;
}

export interface LiveReviewResponse {
  ok: boolean;
  run_id: string;
  snapshot_id: string;
  question?: string;
  execution_mode?: 'agent_live' | 'auto_recompute';
  execution_label_zh?: string;
  verdict: SupportStatus;
  verdict_label_zh: string;
  summary_zh: string;
  limitation_codes?: string[];
  verified_citation_ids?: string[];
  trace?: ReviewTraceStepV3[];
  turns_used?: number;
  tool_calls_used?: number;
  elapsed_ms?: number;
  guardrails_triggered?: string[];
  outcome?: Record<string, unknown>;
}
