export type ViewMode = 'neutral' | 'real';
export type UiLang = 'zh' | 'en';
export type ExperienceMode = 'reader' | 'engineer';
export type ThemeMode = 'light' | 'dark';
export type TabId = 'verdict' | 'evidence' | 'tickets' | 'audit';
export type Severity = 'critical' | 'high' | 'medium' | 'low';
export type TeamId = 'rd_qa' | 'conversion_paywall' | 'support_ops' | 'competitive_intel';

export interface ManifestMatchup {
  id: string;
  display_name_neutral: string;
  display_name_real: string;
  display_name_neutral_zh?: string;
  display_name_neutral_en?: string;
  display_name_real_zh?: string;
  display_name_real_en?: string;
  short_label_neutral_zh?: string;
  short_label_neutral_en?: string;
  short_label_real_zh?: string;
  short_label_real_en?: string;
  hero_hook_zh?: string;
  hero_hook_en?: string;
  diff_strategy: string;
  total_raw: number;
  total_extracted: number;
  l1_verified_rate: number;
  l2_faithfulness_rate: number;
  abstain_rate: number;
  significant_diffs_count: number;
  is_byod_demo: boolean;
}

export interface Manifest {
  generated_at: string;
  taxonomy_version: string;
  corpus_sha256: string;
  matchups: ManifestMatchup[];
}

export interface DataHealthRow {
  brand_id: string;
  brand_label_neutral: string;
  brand_label_real: string;
  brand_label_neutral_zh?: string;
  brand_label_neutral_en?: string;
  brand_label_real_zh?: string;
  brand_label_real_en?: string;
  app_name: string;
  source: string;
  source_zh?: string;
  source_en?: string;
  source_compliance_tier: string;
  market: string;
  market_zh?: string;
  market_en?: string;
  min_date: string | null;
  max_date: string | null;
  count: number;
  unique_versions: number;
  can_run_version_diff: boolean;
  note?: string;
  note_zh?: string;
  note_en?: string;
}

export interface SummaryKpis {
  total_raw: number;
  total_routed: number;
  total_extracted: number;
  l1_verified_count: number;
  l1_verified_rate: number;
  l2_audited_count: number;
  l2_faithfulness_rate: number;
  abstain_count: number;
  abstain_rate: number;
  net_hours: number;
  human_audit_hours: number;
  significant_diffs_count: number;
}

export interface EvidenceBadge {
  record_id: string;
  label: string;
  rating: number | null;
  market: string;
  market_zh?: string;
  brand_label_neutral_zh?: string;
  brand_label_neutral_en?: string;
  brand_label_real_zh?: string;
  brand_label_real_en?: string;
  quote_preview?: string;
}

export interface VerdictItem {
  id: string;
  is_hero?: boolean;
  title_neutral: string;
  title_real: string;
  title_neutral_zh?: string;
  title_neutral_en?: string;
  title_real_zh?: string;
  title_real_en?: string;
  body_neutral: string;
  body_real: string;
  body_neutral_zh?: string;
  body_neutral_en?: string;
  body_real_zh?: string;
  body_real_en?: string;
  kicker_zh?: string;
  kicker_en?: string;
  direction_zh?: string;
  direction_en?: string;
  severity: Severity;
  stat_refs: string[];
  evidence_badges: EvidenceBadge[];
}

export interface StatEntry {
  stat_id: string;
  metric: string;
  label_zh?: string;
  label_en?: string;
  plain_explainer_zh?: string;
  plain_explainer_en?: string;
  group_a: string;
  group_b: string;
  group_a_neutral_zh?: string;
  group_a_neutral_en?: string;
  group_a_real_zh?: string;
  group_a_real_en?: string;
  group_b_neutral_zh?: string;
  group_b_neutral_en?: string;
  group_b_real_zh?: string;
  group_b_real_en?: string;
  n_a: number;
  n_b: number;
  rate_a: number;
  ci_a: [number, number];
  rate_b: number;
  ci_b: [number, number];
  delta_pp: number;
  z_stat: number | null;
  p_value: number | null;
  q_value: number | null;
  is_significant: boolean;
  underpowered: boolean;
  sql_provenance: string;
}

export interface CategoryDiffRow extends StatEntry {
  category: string;
  category_label_zh: string;
  category_label_en: string;
  is_actionable?: boolean;
  direction_zh?: string;
  direction_en?: string;
}

export interface SecondaryDiffs {
  type: 'region_scissors' | 'version_cohort' | 'sub_brand_audit' | 'sprint_diff' | string;
  title_neutral: string;
  title_real: string;
  title_neutral_zh?: string;
  title_neutral_en?: string;
  title_real_zh?: string;
  title_real_en?: string;
  rows: Array<Record<string, unknown>>;
  note?: string;
  note_zh?: string;
  note_en?: string;
}

export interface JCurveBucket {
  rating: number;
  count: number;
  share: number;
}

export interface JCurveData {
  overall: JCurveBucket[];
  by_brand: Record<string, JCurveBucket[]>;
  rational_pain_2_3_count: number;
  rational_pain_2_3_share: number;
}

export interface SupportReplyBrandRow {
  brand_id: string;
  brand_label_neutral: string;
  brand_label_real: string;
  brand_label_neutral_zh?: string;
  brand_label_neutral_en?: string;
  brand_label_real_zh?: string;
  brand_label_real_en?: string;
  total_play: number;
  replied_count: number;
  reply_rate: number;
  ci: [number, number];
  median_latency_hours: number | null;
  p90_latency_hours: number | null;
  unreplied_1_2_count: number;
}

export interface SupportReplyAudit {
  available: boolean;
  overall_reply_rate: number | null;
  overall_ci: [number, number] | null;
  median_latency_hours: number | null;
  p90_latency_hours: number | null;
  unreplied_1_2_count: number;
  by_brand: SupportReplyBrandRow[];
}

export interface WireframeSide {
  headline: string;
  subtext: string;
  price_line: string;
  cta_label: string;
  badges?: string[];
  friction_notes?: string[];
  gain_notes?: string[];
}

export interface WireframePatch {
  principle: string;
  principle_zh?: string;
  principle_en?: string;
  citation: string;
  citation_zh?: string;
  citation_en?: string;
  before: {
    headline: string;
    subtext: string;
    price_line: string;
    cta_label: string;
    friction_notes: string[];
  };
  after: {
    headline: string;
    subtext: string;
    price_line: string;
    cta_label: string;
    badges: string[];
    gain_notes: string[];
  };
  before_zh?: WireframeSide;
  before_en?: WireframeSide;
  after_zh?: WireframeSide;
  after_en?: WireframeSide;
}

export interface TicketItem {
  id: string;
  team: TeamId;
  title_neutral: string;
  title_real: string;
  title_neutral_zh?: string;
  title_neutral_en?: string;
  title_real_zh?: string;
  title_real_en?: string;
  priority_score: number;
  odi_score: number;
  severity_score: number;
  pxl_score: number;
  score_rationale_zh?: string;
  score_rationale_en?: string;
  stat_refs: string[];
  evidence_ids: string[];
  evidence_badges?: EvidenceBadge[];
  summary_neutral: string;
  summary_real: string;
  summary_neutral_zh?: string;
  summary_neutral_en?: string;
  summary_real_zh?: string;
  summary_real_en?: string;
  action_items: string[];
  action_items_zh?: string[];
  action_items_en?: string[];
  acceptance_criteria: string[];
  acceptance_criteria_zh?: string[];
  acceptance_criteria_en?: string[];
  markdown_neutral: string;
  markdown_real: string;
  markdown_neutral_zh?: string;
  markdown_real_zh?: string;
  wireframe_patch?: WireframePatch;
}

export interface MatchupSummary {
  matchup_id: string;
  display_name_neutral: string;
  display_name_real: string;
  display_name_neutral_zh?: string;
  display_name_neutral_en?: string;
  display_name_real_zh?: string;
  display_name_real_en?: string;
  diff_strategy: string;
  is_byod_demo: boolean;
  generated_at: string;
  taxonomy_version: string;
  corpus_sha256: string;
  data_health: DataHealthRow[];
  known_limitations: string[];
  known_limitations_zh?: string[];
  known_limitations_en?: string[];
  kpis: SummaryKpis;
  verdicts: VerdictItem[];
  stats_registry: Record<string, StatEntry>;
  category_diffs: CategoryDiffRow[];
  secondary_diffs: SecondaryDiffs;
  j_curve: JCurveData;
  support_reply_audit: SupportReplyAudit;
  tickets: TicketItem[];
}

export interface BeeswarmLane {
  id: string;
  label_neutral: string;
  label_real: string;
  label_neutral_zh?: string;
  label_neutral_en?: string;
  label_real_zh?: string;
  label_real_en?: string;
  count: number;
  min_date?: string;
  max_date?: string;
}

export interface EvidenceRecord {
  record_id: string;
  brand_id: string;
  brand_label_neutral: string;
  brand_label_real: string;
  brand_label_neutral_zh?: string;
  brand_label_real_zh?: string;
  app_name: string;
  source: string;
  source_compliance_tier: string;
  market: string;
  lang: string;
  rating: number | null;
  version: string | null;
  created_at: string;
  thumbs_up: number;
  full_text: string;
  reply_content: string | null;
  replied_at: string | null;
  reply_latency_hours: number | null;
  category: string;
  category_label_zh?: string;
  category_label_en?: string;
  sub_issue: string;
  sub_issue_label_zh?: string;
  sub_issue_label_en?: string;
  severity: string;
  lifecycle_stage: string;
  sentiment: string;
  verbatim_quote: string;
  quote_start_utf16: number;
  quote_end_utf16: number;
  summary_zh: string;
  summary_en: string;
  confidence: number;
  is_ironic_or_implicit: boolean;
  l1_verified: boolean;
  l2_audited: boolean;
  l2_verdict: string | null;
  l2_note: string | null;
  beeswarm_x: number;
  beeswarm_y: number;
  lane_id: string;
}

export interface MatchupEvidence {
  matchup_id: string;
  beeswarm_meta: {
    lanes: BeeswarmLane[];
    x_min: number;
    x_max: number;
    y_min: number;
    y_max: number;
  };
  records: EvidenceRecord[];
}

export interface EvalSystemRow {
  id: 'regex_tfidf' | 'zeroshot_llm' | 'zeroshot_constrained' | 'shipdiff_pipeline' | string;
  label: string;
  label_zh?: string;
  label_en?: string;
  macro_f1: number;
  weighted_f1: number;
  implicit_irony_recall: number;
  topic_drift_rate: number;
  l1_quote_grounding_rate: number;
  abstain_rate: number;
  cohens_kappa: number;
  notes: string;
  notes_zh?: string;
  notes_en?: string;
}

export interface EvalFailureCase {
  record_id: string;
  matchup_id: string;
  market: string;
  lang: string;
  rating: number | null;
  gold_category: string;
  gold_category_zh?: string;
  gold_category_en?: string;
  pred_category: string;
  pred_category_zh?: string;
  pred_category_en?: string;
  excerpt: string;
  reason: string;
  reason_zh?: string;
  reason_en?: string;
}

export interface RoiBreakdownItem {
  label: string;
  label_zh?: string;
  label_en?: string;
  hours: number;
}

export interface RoiColumn {
  id: string;
  label: string;
  label_zh?: string;
  label_en?: string;
  total_hours: number;
  breakdown: RoiBreakdownItem[];
  risk_note: string;
  risk_note_zh?: string;
  risk_note_en?: string;
}

export interface SqlProvenanceSample {
  matchup_id: string;
  matchup_label_neutral_zh?: string;
  matchup_label_neutral_en?: string;
  matchup_label_real_zh?: string;
  matchup_label_real_en?: string;
  stat_id: string;
  summary_zh?: string;
  summary_en?: string;
  sql: string;
}

export interface EvalReport {
  generated_at: string;
  golden_set_size: number;
  taxonomy_version: string;
  corpus_sha256: string;
  strata_summary: Record<string, number>;
  systems: EvalSystemRow[];
  confusion_matrix: {
    labels: string[];
    matrix: number[][];
    system_id: string;
  };
  failure_cases: EvalFailureCase[];
  roi_ledger: {
    columns: RoiColumn[];
    cold_start_footnote: string;
    cold_start_footnote_zh?: string;
    cold_start_footnote_en?: string;
  };
  sql_provenance_samples: SqlProvenanceSample[];
}
