import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';

vi.mock('../lib/echarts', async () => {
  const actual = await vi.importActual<typeof import('../lib/echarts')>('../lib/echarts');
  return {
    ...actual,
    echarts: {
      ...actual.echarts,
      init: () => ({
        setOption: vi.fn(),
        on: vi.fn(),
        resize: vi.fn(),
        dispose: vi.fn(),
      }),
    },
  };
});
import {
  applyTheme,
  getInitialExperienceMode,
  getInitialLang,
  getInitialTheme,
  getInitialViewMode,
  persistLang,
} from '../lib/compliance';
import { InlineStatToken } from '../components/verdict/InlineStatToken';
import { VerdictView } from '../components/verdict/VerdictView';
import { TicketsView } from '../components/tickets/TicketsView';
import { AuditView } from '../components/audit/AuditView';
import { InspectorDrawer } from '../components/InspectorDrawer';
import type { EvalReport, MatchupSummary, StatEntry } from '../types/shipdiff';

const mockStats: Record<string, StatEntry> = {
  'STAT-REP-001': {
    stat_id: 'STAT-REP-001',
    metric: 'support_reply_rate',
    label_zh: '官方回复率对比',
    label_en: 'Official Reply Rate',
    plain_explainer_zh: '对比两款应用在公开商店的官方回复比例。',
    plain_explainer_en: 'Compares official developer reply share across both apps.',
    group_a: 'editor_a',
    group_b: 'editor_b',
    group_a_neutral_zh: '剪辑应用 A',
    group_b_neutral_zh: '剪辑应用 B',
    n_a: 500,
    n_b: 500,
    rate_a: 0.018,
    ci_a: [0.009, 0.034],
    rate_b: 0.796,
    ci_b: [0.758, 0.829],
    delta_pp: -77.8,
    z_stat: -24.1,
    p_value: 0.0001,
    q_value: 0.0001,
    is_significant: true,
    underpowered: false,
    sql_provenance: 'SELECT brand, AVG(replied) FROM reviews GROUP BY brand;',
  },
};

const mockSummary: MatchupSummary = {
  matchup_id: 'capcut_vs_filmora',
  display_name_neutral: 'Editor A vs Editor B',
  display_name_real: 'CapCut vs Filmora',
  diff_strategy: 'longitudinal_play_versions_and_paywall_cohort',
  is_byod_demo: false,
  generated_at: '2026-12-30T10:00:00Z',
  taxonomy_version: 'v2.0.0',
  corpus_sha256: 'abcdef1234567890abcdef',
  data_health: [
    {
      brand_id: 'editor_a',
      brand_label_neutral: 'Editor A',
      brand_label_real: 'CapCut',
      brand_label_neutral_zh: '剪辑应用 A',
      brand_label_real_zh: 'CapCut',
      app_name: 'CapCut',
      source: 'google_play',
      source_compliance_tier: 'public_store_unofficial_research',
      market: 'us',
      min_date: '2025-01-01',
      max_date: '2026-12-29',
      count: 500,
      unique_versions: 8,
      can_run_version_diff: true,
    },
  ],
  known_limitations: ['Snapshot depth varies by market.'],
  known_limitations_zh: ['不同市场采样深度存在差异。'],
  kpis: {
    total_raw: 9881,
    total_routed: 2400,
    total_extracted: 1500,
    l1_verified_count: 1500,
    l1_verified_rate: 1.0,
    l2_audited_count: 240,
    l2_faithfulness_rate: 0.946,
    abstain_count: 47,
    abstain_rate: 0.031,
    net_hours: 2.5,
    human_audit_hours: 2.0,
    significant_diffs_count: 8,
  },
  verdicts: [
    {
      id: 'v-hero',
      is_hero: true,
      title_neutral: 'Reply rate gap',
      title_real: 'CapCut reply rate gap',
      title_neutral_zh: '官方客服回复率差距显著',
      title_real_zh: 'CapCut 官方回复率显著落后',
      body_neutral: 'Editor A replies less often [#STAT-REP-001].',
      body_real: 'CapCut replies less often [#STAT-REP-001].',
      body_neutral_zh: '剪辑应用 A 的官方回复率远低于对照应用 [#STAT-REP-001]，差评难获闭环。',
      body_real_zh: 'CapCut 的官方回复率远低于 Filmora [#STAT-REP-001]。',
      kicker_zh: '核心发现',
      direction_zh: '剪辑应用 A 低 77.8 个百分点',
      severity: 'high',
      stat_refs: ['STAT-REP-001'],
      evidence_badges: [
        {
          record_id: 'R-001',
          label: 'us · 1★',
          rating: 1,
          market: 'us',
          market_zh: '美区',
          quote_preview: '反馈很久没人回复',
        },
      ],
    },
  ],
  stats_registry: mockStats,
  category_diffs: [
    {
      ...mockStats['STAT-REP-001'],
      stat_id: 'STAT-CAT-001',
      category: 'pricing_paywall',
      category_label_zh: '定价与付费墙',
      category_label_en: 'Pricing & Paywall',
      is_actionable: true,
      direction_zh: '高出 4.2 个百分点',
    },
  ],
  secondary_diffs: {
    type: 'version_cohort',
    title_neutral: 'Version trend',
    title_real: 'Version trend',
    title_neutral_zh: '版本变化拆解',
    rows: [
      {
        app_label_neutral_zh: '剪辑应用 A',
        market: 'us',
        low_1_2_share: 0.42,
      },
    ],
  },
  j_curve: {
    overall: [
      { rating: 1, count: 400, share: 0.4 },
      { rating: 2, count: 150, share: 0.15 },
      { rating: 3, count: 120, share: 0.12 },
      { rating: 4, count: 130, share: 0.13 },
      { rating: 5, count: 200, share: 0.2 },
    ],
    by_brand: {},
    rational_pain_2_3_count: 270,
    rational_pain_2_3_share: 0.27,
  },
  support_reply_audit: {
    available: true,
    overall_reply_rate: 0.407,
    overall_ci: [0.37, 0.44],
    median_latency_hours: 18,
    p90_latency_hours: 72,
    unreplied_1_2_count: 312,
    by_brand: [
      {
        brand_id: 'editor_a',
        brand_label_neutral: 'Editor A',
        brand_label_neutral_zh: '剪辑应用 A',
        brand_label_real: 'CapCut',
        total_play: 500,
        replied_count: 9,
        reply_rate: 0.018,
        ci: [0.009, 0.034],
        median_latency_hours: 24,
        p90_latency_hours: 96,
        unreplied_1_2_count: 312,
      },
    ],
  },
  tickets: [
    {
      id: 'TK-1',
      team: 'rd_qa',
      title_neutral: 'Stability fix',
      title_real: 'Export crash fix',
      title_neutral_zh: '修复导出阶段崩溃问题',
      title_real_zh: '修复导出阶段崩溃问题',
      priority_score: 74.2,
      odi_score: 8.8,
      severity_score: 9.0,
      pxl_score: 9.3,
      score_rationale_zh: '根据高危崩溃占比与样本集中度计算。',
      stat_refs: ['STAT-REP-001'],
      evidence_ids: ['R-001'],
      evidence_badges: [
        {
          record_id: 'R-001',
          label: 'us · 1★',
          rating: 1,
          market: 'us',
          market_zh: '美区',
          quote_preview: '导出时直接闪退',
        },
      ],
      summary_neutral: 'Fix export crash.',
      summary_real: 'Fix export crash.',
      summary_neutral_zh: '集中治理导出中断问题，统计锚点：[#STAT-REP-001]。',
      summary_real_zh: '集中治理导出中断问题。',
      action_items: ['Add retry'],
      action_items_zh: ['增加断点重试与内存保护'],
      acceptance_criteria: ['Crash < 0.2%'],
      acceptance_criteria_zh: ['导出崩溃率降至 0.2% 以下'],
      markdown_neutral: '# Ticket',
      markdown_real: '# Ticket',
    },
    {
      id: 'TK-2',
      team: 'support_ops',
      title_neutral: 'Support SLA',
      title_real: 'Support SLA',
      title_neutral_zh: '建立低星评论 24 小时回复机制',
      title_real_zh: '建立低星评论 24 小时回复机制',
      priority_score: 61.5,
      odi_score: 7.5,
      severity_score: 8.2,
      pxl_score: 10.0,
      stat_refs: [],
      evidence_ids: [],
      summary_neutral: 'Reply faster.',
      summary_real: 'Reply faster.',
      summary_neutral_zh: '优先触达未回复的一二星反馈。',
      summary_real_zh: '优先触达未回复的一二星反馈。',
      action_items: ['Route alerts'],
      action_items_zh: ['接入低星预警队列'],
      acceptance_criteria: ['SLA 80%'],
      acceptance_criteria_zh: ['24 小时回复率达到 80%'],
      markdown_neutral: '# Ticket 2',
      markdown_real: '# Ticket 2',
    },
  ],
};

const mockEval: EvalReport = {
  generated_at: '2026-12-30T10:00:00Z',
  golden_set_size: 120,
  taxonomy_version: 'v2.0.0',
  corpus_sha256: 'abcdef1234567890abcdef',
  strata_summary: {},
  systems: [
    {
      id: 'regex_tfidf',
      label: 'Regex / TF-IDF',
      label_zh: '关键词正则基线',
      macro_f1: 0.42,
      weighted_f1: 0.48,
      implicit_irony_recall: 0.08,
      topic_drift_rate: 0.0,
      l1_quote_grounding_rate: 1.0,
      abstain_rate: 0.0,
      cohens_kappa: 0.35,
      notes: 'Fast but misses implicit phrasing.',
      notes_zh: '无法识别隐含抱怨与反讽。',
    },
    {
      id: 'zeroshot_llm',
      label: 'Zero-Shot Unconstrained',
      label_zh: '大模型无约束直出',
      macro_f1: 0.51,
      weighted_f1: 0.54,
      implicit_irony_recall: 0.55,
      topic_drift_rate: 0.92,
      l1_quote_grounding_rate: 0.875,
      abstain_rate: 0.0,
      cohens_kappa: 0.44,
      notes: 'High label drift.',
      notes_zh: '自由生成大量不一致标签。',
    },
    {
      id: 'zeroshot_constrained',
      label: 'Zero-Shot 8-Class Single-Pass',
      label_zh: '大模型限定 8 类单次',
      macro_f1: 0.69,
      weighted_f1: 0.72,
      implicit_irony_recall: 0.62,
      topic_drift_rate: 0.0,
      l1_quote_grounding_rate: 0.91,
      abstain_rate: 0.0,
      cohens_kappa: 0.64,
      notes: 'Fair baseline.',
      notes_zh: '同样限定 8 类但不走多级核验。',
    },
    {
      id: 'shipdiff_pipeline',
      label: 'ShipDiff Pipeline',
      label_zh: 'ShipDiff 完整管线',
      macro_f1: 0.81,
      weighted_f1: 0.83,
      implicit_irony_recall: 0.78,
      topic_drift_rate: 0.0,
      l1_quote_grounding_rate: 1.0,
      abstain_rate: 0.035,
      cohens_kappa: 0.79,
      notes: 'Micro-batch + L1/L2 + ABSTAIN.',
      notes_zh: '微批抽取加双层原文核验。',
    },
  ],
  confusion_matrix: {
    labels: ['pricing_paywall', 'stability_performance'],
    matrix: [
      [18, 2],
      [1, 19],
    ],
    system_id: 'shipdiff_pipeline',
  },
  failure_cases: [
    {
      record_id: 'FC-01',
      matchup_id: 'capcut_vs_filmora',
      market: 'de',
      lang: 'de',
      rating: 3,
      gold_category: 'pricing_paywall',
      gold_category_zh: '定价与付费墙',
      pred_category: 'feature_gap',
      pred_category_zh: '功能缺口',
      excerpt: 'Zu viel Datenvolumen verbraucht und dann kommt ein Abo',
      reason: 'Mixed quota and paywall phrasing.',
      reason_zh: '同时提及流量消耗与订阅弹窗。',
    },
  ],
  roi_ledger: {
    columns: [
      {
        id: 'manual_2019',
        label: '2019 Manual',
        label_zh: '传统纯人工整理',
        total_hours: 48,
        breakdown: [{ label: 'Reading', label_zh: '逐条阅读打标', hours: 48 }],
        risk_note: 'Slow.',
        risk_note_zh: '耗时高且口径易漂移。',
      },
      {
        id: 'shipdiff_2026',
        label: 'ShipDiff',
        label_zh: 'ShipDiff 管线',
        total_hours: 2.5,
        breakdown: [
          { label: 'Compile', label_zh: '自动采集编译', hours: 0.5 },
          { label: 'Human audit tax', label_zh: '人工复核税', hours: 2.0 },
        ],
        risk_note: 'Auditable.',
        risk_note_zh: '每条关键结论可回溯原文。',
      },
    ],
    cold_start_footnote: 'Initial taxonomy setup is one-time.',
    cold_start_footnote_zh: '分类体系搭建属于一次性投入。',
  },
  sql_provenance_samples: [
    {
      matchup_id: 'capcut_vs_filmora',
      matchup_label_neutral_zh: '剪辑应用对比',
      stat_id: 'STAT-REP-001',
      summary_zh: '统计官方回复率差异',
      sql: 'SELECT 1;',
    },
  ],
};

// Mock ResizeObserver for ECharts in jsdom
class MockResizeObserver {
  observe() {}
  disconnect() {}
  unobserve() {}
}
if (typeof globalThis.ResizeObserver === 'undefined') {
  globalThis.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver;
}

describe('V2 Apple HIG progressive disclosure', () => {
  it('defaults to light theme, zh language, reader mode, and neutral perspective', () => {
    localStorage.clear();
    expect(getInitialTheme()).toBe('light');
    expect(getInitialLang()).toBe('zh');
    expect(getInitialExperienceMode('')).toBe('reader');
    expect(getInitialViewMode('')).toBe('neutral');

    expect(getInitialExperienceMode('?mode=engineer')).toBe('engineer');
    expect(getInitialViewMode('?view=full')).toBe('real');

    applyTheme('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(getInitialTheme()).toBe('dark');
    applyTheme('light');
    expect(document.documentElement.classList.contains('dark')).toBe(false);

    persistLang('en');
    expect(getInitialLang()).toBe('en');
    persistLang('zh');
  });

  it('renders Perplexity [1] superscript in Reader Mode and [#STAT-...] in Engineer Mode', () => {
    const onSelect = vi.fn();
    const { rerender } = render(
      <InlineStatToken
        text="差距显著 [#STAT-REP-001]。"
        statsRegistry={mockStats}
        onSelectStat={onSelect}
        expMode="reader"
        lang="zh"
      />
    );

    const supBtn = screen.getByRole('button', { name: '查看统计依据 1' });
    expect(supBtn.textContent).toBe('1');
    fireEvent.click(supBtn);
    expect(onSelect).toHaveBeenCalledWith('STAT-REP-001');

    rerender(
      <InlineStatToken
        text="差距显著 [#STAT-REP-001]。"
        statsRegistry={mockStats}
        onSelectStat={onSelect}
        expMode="engineer"
        lang="zh"
      />
    );
    expect(screen.getByRole('button', { name: '[#STAT-REP-001]' })).toBeInTheDocument();
  });

  it('keeps Reader Mode VerdictView free of raw snake_case and em-dashes', () => {
    const onSelectStat = vi.fn();
    const { container } = render(
      <VerdictView
        summary={mockSummary}
        mode="neutral"
        expMode="reader"
        lang="zh"
        theme="light"
        onSelectStat={onSelectStat}
        onOpenEvidenceId={() => {}}
        onNavigateEvidenceFilter={() => {}}
        onEnableEngineerMode={() => {}}
      />
    );

    const text = container.textContent ?? '';
    expect(text).toContain('官方客服回复率差距显著');
    expect(text).not.toContain('stability_performance');
    expect(text).not.toContain('low_1_2_share');
    expect(text).not.toContain('pricing_paywall');
    expect(text).not.toContain('—');

    fireEvent.click(screen.getByRole('button', { name: '查看统计依据 1' }));
    expect(onSelectStat).toHaveBeenCalledWith('STAT-REP-001');
  });

  it('expands only P1 ticket by default in TicketsView Reader Mode and converts [#STAT-...] to [1]', () => {
    const onSelectStat = vi.fn();
    const { container } = render(
      <TicketsView
        tickets={mockSummary.tickets}
        statsRegistry={mockSummary.stats_registry}
        mode="neutral"
        expMode="reader"
        lang="zh"
        onSelectStat={onSelectStat}
        onOpenEvidenceId={() => {}}
      />
    );

    expect(screen.getByText('建议执行动作')).toBeInTheDocument();
    expect(screen.queryByText('接入低星预警队列')).not.toBeInTheDocument();
    expect(container.textContent).not.toContain('rd_qa');
    expect(container.textContent).not.toContain('[#STAT-REP-001]');
    expect(container.textContent).not.toContain('—');
    fireEvent.click(screen.getByRole('button', { name: '查看统计依据 1' }));
    expect(onSelectStat).toHaveBeenCalledWith('STAT-REP-001');
  });

  it('renders 4-baseline table (4 cols Reader, 8 cols Engineer) with zero file upload inputs', () => {
    const { container, rerender } = render(
      <AuditView
        report={mockEval}
        dataHealth={mockSummary.data_health}
        knownLimitations={mockSummary.known_limitations}
        knownLimitationsZh={mockSummary.known_limitations_zh}
        mode="neutral"
        expMode="reader"
        lang="zh"
        theme="light"
      />
    );

    expect(container.querySelector('input[type="file"]')).toBeNull();
    expect(screen.getByText('大模型限定 8 类单次')).toBeInTheDocument();
    expect(screen.queryByText('Weighted-F1')).not.toBeInTheDocument();
    expect(container.textContent).not.toContain('—');

    rerender(
      <AuditView
        report={mockEval}
        dataHealth={mockSummary.data_health}
        knownLimitations={mockSummary.known_limitations}
        knownLimitationsZh={mockSummary.known_limitations_zh}
        mode="neutral"
        expMode="engineer"
        lang="zh"
        theme="light"
      />
    );

    expect(screen.getByRole('columnheader', { name: 'Weighted-F1' })).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: /Cohen/ })).toBeInTheDocument();
    expect(screen.getByText(/shipdiff run --byod-csv/)).toBeInTheDocument();
  });

  it('opens right Apple InspectorDrawer displaying plain explanation and DuckDB SQL', () => {
    render(
      <InspectorDrawer
        open={true}
        onClose={() => {}}
        summary={mockSummary}
        focusedStatId="STAT-REP-001"
        lang="zh"
        mode="neutral"
      />
    );

    expect(screen.getByText('对比两款应用在公开商店的官方回复比例。')).toBeInTheDocument();
    expect(screen.getByText(/SELECT brand, AVG\(replied\)/)).toBeInTheDocument();
  });
});
