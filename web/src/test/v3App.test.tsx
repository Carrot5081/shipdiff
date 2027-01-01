import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { probeLiveHealth } from '../v3/liveClient';
import { BusinessReportView } from '../v3/components/BusinessReportView';
import { LaunchpadStage } from '../v3/components/LaunchpadStage';
import { buildFrozenBattles } from '../v3/battles';
import { FORBIDDEN_BUSINESS_JARGON } from '../v3/verifiers';
import type { LoadedV3Bundle } from '../v3/types';

function makeMinimalBundle(): LoadedV3Bundle {
  const seg = 'Paid Pro user logged in yet blocked from exporting my 4K timeline without upgrading.';
  const quote = 'blocked from exporting my 4K timeline without upgrading';
  const start = seg.indexOf(quote);
  const showcase = {
    citation_id: 'cit_test_1',
    public_alias_id: 'case_late_us_01',
    scope_id: 'scope_filmora_late',
    record_id: 'case_late_us_01',
    record_revision: 'rev_1',
    brand_id: 'filmora',
    app_name_local: 'Filmora',
    app_name_public: '某视频应用',
    source: 'google_play',
    market: 'US',
    lang: 'en',
    rating: 1,
    version: '15.7.50',
    created_at: '2026-10-12T17:55:29+00:00',
    reply_state: 'observed' as const,
    segment_id: 'seg_0',
    segment_text: seg,
    text_hash: 'h1',
    global_utf16_start: 100,
    global_utf16_end: 100 + quote.length,
    local_utf16_start: start,
    local_utf16_end: start + quote.length,
    verbatim_quote: quote,
    occurrence_index: 0,
    context_before: '',
    context_after: '',
    ai_translation_zh: '已付费且登录账号，导出 4K 时间线时仍被要求升级。',
    cohort: 'late' as const,
    translation_status: 'verified_ai' as const,
    translation_source: 'human_verified_translation',
    translation_flags: [],
    category: 'pricing_paywall',
    sub_issue: 'watermark_export_block',
    l1_verified: true,
    audit_status: 'supported',
    source_url: null,
    source_url_kind: 'store_page_search' as const,
    requires_intl_network: true,
    capture_fingerprint: 'fp',
  };

  return {
    manifest: {
      schema_version: '3.0.0',
      release_id: 'rel_test',
      case_id: 'filmora_version_cohort_audit',
      snapshot_id: 'snap_test',
      report_revision: 'rev_v3_1',
      visibility: 'local_interview',
      cutoff_utc: '2026-12-30T10:30:00Z',
      real_duration_ms: 200,
      replay_duration_ms: 35000,
      measured_compute_ms: 200,
      allowed_features: [],
      files: {
        primary_report: { file: 'p.json', sha256: 'abc', bytes: 1 },
        replay_events: { file: 'r.json', sha256: 'abc', bytes: 1 },
        review_presets: { file: 'rp.json', sha256: 'abc', bytes: 1 },
        historical_audit: { file: 'h.json', sha256: 'abc', bytes: 1 },
        canary_test_run: { file: 'c.json', sha256: 'abc', bytes: 1 },
        eval_v3: { file: 'e.json', sha256: 'abc', bytes: 1 },
        cohort_atoms: { file: 'ca.json', sha256: 'abc', bytes: 1 },
        capture_windows: { file: 'cw.json', sha256: 'abc', bytes: 1 },
        mcp_transcript: { file: 'm.json', sha256: 'abc', bytes: 1 },
        tool_golden_cases: { file: 'tg.json', sha256: 'abc', bytes: 1 },
        card_flight_samples: { file: 'cf.json', sha256: 'abc', bytes: 1 },
        gates_report: { file: 'g.json', sha256: 'abc', bytes: 1 },
        corpus_stats: { file: 'cs.json', sha256: 'abc', bytes: 1 },
      },
    },
    primaryReport: {
      case_id: 'filmora_version_cohort_audit',
      brand_display_local: 'Filmora',
      brand_display_public: '某视频应用',
      brand_display_local_en: 'Filmora',
      brand_display_public_en: 'App',
      snapshot: {
        snapshot_id: 'snap_test',
        run_id: 'run_test',
        source_manifest_hash: 'h',
        record_revision_count: 1,
        schema_version: '3.0.0',
        taxonomy_version: '3.0.0',
        report_revision: 'rev_v3_1',
        cutoff_utc: '2026-12-30T10:30:00Z',
      },
      aggregate: {
        early: { k: 174, n: 380, rate: 0.458, versions: ['14.4.25'] },
        late: { k: 362, n: 1081, rate: 0.335, versions: ['15.7.50'] },
        raw_delta_pp: -12.3,
        display_delta_pp: -12.3,
        in_cohort_total: 1461,
        total_app_play_records: 3339,
        excluded_records: 1878,
      },
      markets: [],
      scopes: {},
      metrics: {},
      claims: [],
      showcase_citation: showcase,
      evidence_samples: [showcase],
      redesign_card: {
        card_id: 'rd_1',
        status: 'untested_hypothesis',
        status_label_zh: '待验证设计假设',
        status_label_en: 'Untested',
        title_zh: '导出权益诊断弹窗',
        title_en: 'Export diagnosis',
        trigger_citation_id: showcase.citation_id,
        hypotheses_zh: ['权益状态同步延迟', '误用超套餐素材未提示具体项'],
        hypotheses_en: [],
        states: [
          {
            id: 's1',
            badge_zh: '状态一',
            badge_en: 'S1',
            headline_zh: '为什么已付费还不能导出？',
            headline_en: 'Why blocked?',
            account_summary_zh: '已登录账号，正在核对订阅状态。',
            blocker_items_zh: ['工程含 1 个高阶特效'],
          },
          {
            id: 's2',
            badge_zh: '状态二',
            badge_en: 'S2',
            headline_zh: '3 条不逼你重复付费的安全出口',
            headline_en: '3 safe exits',
            actions_zh: [
              { id: 'restore', label: '恢复购买', when: '刚订阅未同步', kind: 'primary' },
              { id: 'strip', label: '移除受限特效导出', when: '误用高阶素材', kind: 'secondary' },
            ],
          },
        ],
        verification_plan: {
          tasks_zh: ['任务 A'],
          tasks_en: [],
          success_metrics_zh: ['导出完成率'],
          guardrail_metrics_zh: ['误触重复付费率'],
          success_metrics_en: [],
          guardrail_metrics_en: [],
        },
      },
    },
    replayEvents: [],
    reviewPresets: [
      {
        id: 'q_update_better',
        question: '晚组低星少了 12.3 个百分点，能证明改版有效吗？',
        execution_mode: 'auto_recompute',
        execution_label_zh: '确定性自动复算',
        execution_label_en: 'Auto',
        verdict: 'insufficient_retract',
        verdict_label_zh: '现有证据不足，撤回判断',
        verdict_label_en: 'Retracted',
        summary_zh: '美国区样本占比剧变，德国区反涨 5.1 个百分点，不能归功于改版。',
        summary_en: '',
        limitation_codes: [],
        verified_citation_ids: ['cit_test_1'],
        trace: [],
        turns_used: 0,
        tool_calls_used: 0,
        elapsed_ms: 0,
        guardrails_triggered: [],
      },
    ],
    historicalAudit: {
      capcut_vs_filmora: {
        primary_brands: ['capcut', 'filmora'],
        reference_only: ['wink_benchmark'],
        capcut_visible_reply: { k: 66, n: 3582, rate: 0.0184 },
        filmora_visible_reply: { k: 2659, n: 3339, rate: 0.7963 },
        primary_unreplied_low_star: 1756,
        reference_wink_unreplied_low_star: 131,
        sla_latency_suspended: true,
        reversed_play_reply_timestamps: 620,
        sql_query: '',
        sql_params: [],
      },
      dji_vs_insta360: {
        insta360_play_unreplied_low_total: 132,
        insta360_play_total: 2889,
        insta360_play_unreplied_low_extracted: 15,
        extracted_citations: [],
        github_issues_count: 577,
        github_releases_count: 30,
        sql_query: '',
        sql_params: [],
      },
      anker_vs_ecoflow: { headline_status: 'withdrawn', note_zh: '', note_en: '' },
      l2_quarantine: { mislabeled_quarantined_count: 42, note_zh: '', note_en: '' },
      honest_fix_log: [],
    },
    canaryTestRun: {
      test_run_id: 'c1',
      is_test_run: true,
      counts_toward_business_stats: false,
      passed_count: 2,
      total_count: 2,
      cases: [],
    },
    evalV3: {
      schema_version: '3.0.0',
      preregistration_hash: '24d3616c10b859d5',
      human_blind_eval: {
        status: 'preregistered',
        status_label_zh: '',
        status_label_en: '',
        dev_count: 20,
        dev_en: 12,
        dev_zh: 8,
        blind_count: 40,
        blind_en: 24,
        blind_zh: 16,
        excluded_sources: [],
        policy_note_zh: '',
        policy_note_en: '',
      },
      legacy_v2_retirement: {
        status: 'retired',
        old_reported_macro_f1: 0.7917,
        old_reported_zsc_macro_f1: 0,
        honest_audit_findings_zh: [],
        honest_audit_findings_en: [],
      },
      failure_gate_suite: { total_gates: 16, code_gates_range: 'G01-G16', note_zh: '', note_en: '' },
    },
    cohortAtoms: {
      schema_version: '3.0.0',
      snapshot_id: 'snap_test',
      date_granularity: 'day',
      total: 1,
      counts: { total: 1, early: 0, late: 1, excluded: 0, no_version: 0, outside_cohort_list: 0 },
      atoms: [
        {
          aid: 'a1',
          cohort: 'late',
          exclusion_reason: null,
          market: 'US',
          version: '15.7.50',
          rating: 1,
          created_day: '2026-10-12',
          has_reply: true,
          citation_id: 'cit_test_1',
        },
      ],
    },
    captureWindows: {
      schema_version: '3.0.0',
      snapshot_id: 'snap_test',
      cutoff_utc: '2026-12-30T10:30:00Z',
      limitation_code: 'capture_window_mismatch',
      date_granularity: 'day',
      windows: [
        {
          market: 'US',
          locale: 'en_us',
          target: 'us',
          fetched_count: 1592,
          stopped_reason: 'max_pages_reached',
          started_at: '2026-12-30T09:47:21+00:00',
          finished_at: '2026-12-30T09:47:57+00:00',
          earliest_created_at: '2026-09-21',
          latest_created_at: '2026-12-29',
          lookback_days: 100,
          span_days: 99,
          early_n: 4,
          late_n: 997,
          excluded_n: 591,
        },
      ],
      by_market: {},
      root_cause_note_zh: '',
      root_cause_note_en: '',
    },
    mcpTranscript: {
      schema_version: '3.0.0',
      server_name: 'shipdiff-v3-evidence',
      protocol: 'jsonrpc-2.0',
      transport: 'in_memory',
      snapshot_id: 'snap_test',
      cli_command: 'uv run shipdiff mcp-v3',
      client_config: {},
      measured_capture_ms: 40,
      tools: [],
      roundtrips: [],
      messages: [],
    },
    toolGoldenCases: {
      schema_version: '3.0.0',
      snapshot_id: 'snap_test',
      search_domain: 'static',
      search_pool_size: 80,
      case_count: 13,
      cases: [],
    },
    cardFlightSamples: {
      schema_version: '3.0.0',
      seed: 20261231,
      per_platform_target: 12,
      date_granularity: 'day',
      total: 0,
      platforms: ['google_play'],
      cards: [],
    },
    gatesReport: {
      schema_version: '3.0.0',
      status: 'measured_pytest_run',
      is_measured_run: true,
      all_passed: true,
      pytest_exit_code: 0,
      git_commit: '483b4b3',
      executed_at_utc: '2026-12-31T06:43:32Z',
      total_tests: 52,
      passed_tests: 52,
      failed_tests: 0,
      skipped_tests: 0,
      total_duration_ms: 4496,
      note_zh: '',
      note_en: '',
      cases: [],
    },
    corpusStats: {
      schema_version: '3.0.0',
      total_archive_records: 25045,
      public_non_byod_records: 24445,
      synthetic_byod_demo_records: 600,
      by_source: {},
      public_by_source: {},
      extractions_total: 5100,
      l1_verified_total: 5100,
      l2_audited_total: 826,
      l2_unaudited_total: 4274,
      l2_verdict_breakdown: { SUPPORTED: 746, MISLABELED: 42 },
    },
    integrity: [],
  };
}

describe('ShipDiff V3 Dual-Layer UX & Offline Degradation', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('View A (Business Report) is 100% plain Chinese with zero forbidden jargon and interactive iOS prototype', () => {
    const bundle = makeMinimalBundle();
    const { container } = render(
      <BusinessReportView
        battleId="filmora"
        bundle={bundle}
        liveHealth={null}
        liveStream={null}
        onOpenTechHood={vi.fn()}
        onSwitchToFilmora={vi.fn()}
      />
    );

    const text = container.textContent ?? '';
    expect(text).toContain('先别急着庆功');
    expect(text).toContain('已逐字核验原评');
    expect(text).toContain('待验证设计假设');
    expect(text).toContain('确定性自动复算 · 零模型费用');

    for (const term of FORBIDDEN_BUSINESS_JARGON) {
      expect(text, `Forbidden jargon found in Business Report: ${term}`).not.toContain(term);
    }

    // Flip interactive iOS export sheet from State 1 -> State 2
    fireEvent.click(screen.getByText(/查看 3 条安全解决出口/));
    expect(screen.getByText('3 条不逼你重复付费的安全出口')).toBeInTheDocument();
    fireEvent.click(screen.getByText('恢复购买'));
    expect(screen.getByText(/已模拟点击「恢复购买」/)).toBeInTheDocument();
  });

  it('silently degrades to offline portfolio mode when 127.0.0.1:8787 is unreachable', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'));
    const health = await probeLiveHealth(200);
    expect(health).toBeNull();

    const bundle = makeMinimalBundle();
    render(
      <LaunchpadStage
        battles={buildFrozenBattles(bundle)}
        liveHealth={null}
        onStartOffline={vi.fn()}
        onStartLive={vi.fn()}
        onOpenSheet={vi.fn()}
      />
    );

    expect(screen.getByText('离线作品集模式 · 零费用')).toBeInTheDocument();
    expect(screen.getByText('Filmora 版本口碑复盘')).toBeInTheDocument();
    expect(screen.getByText('CapCut vs Filmora')).toBeInTheDocument();
    expect(screen.getByText('DJI vs Insta360')).toBeInTheDocument();
  });
});
