import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { resolveGroupLabel } from '../components/verdict/CategoryDiffTable';
import { InlineStatToken } from '../components/verdict/InlineStatToken';
import type { DataHealthRow, StatEntry } from '../types/shipdiff';

const mockHealth: DataHealthRow[] = [
  {
    brand_id: 'anker',
    brand_label_neutral: 'Hardware Brand A',
    brand_label_real: 'Anker (Power / soundcore / eufy)',
    app_name: 'Anker Power',
    source: 'google_play',
    source_compliance_tier: 'public_store_unofficial_research',
    market: 'us',
    min_date: '2024-01-01',
    max_date: '2026-12-29',
    count: 500,
    unique_versions: 12,
    can_run_version_diff: true,
  },
  {
    brand_id: 'ecoflow',
    brand_label_neutral: 'Hardware Brand B',
    brand_label_real: 'EcoFlow',
    app_name: 'EcoFlow',
    source: 'google_play',
    source_compliance_tier: 'public_store_unofficial_research',
    market: 'us',
    min_date: '2024-01-01',
    max_date: '2026-12-29',
    count: 500,
    unique_versions: 10,
    can_run_version_diff: true,
  },
];

const mockStats: Record<string, StatEntry> = {
  'STAT-BRD-CAT-001': {
    stat_id: 'STAT-BRD-CAT-001',
    metric: 'connectivity_hardware',
    group_a: 'anker',
    group_b: 'ecoflow',
    n_a: 736,
    n_b: 764,
    rate_a: 0.201,
    ci_a: [0.17, 0.23],
    rate_b: 0.272,
    ci_b: [0.24, 0.3],
    delta_pp: -7.1,
    z_stat: -3.2,
    p_value: 0.001,
    q_value: 0.005,
    is_significant: true,
    underpowered: false,
    sql_provenance: 'SELECT 1;',
  },
};

describe('QA regression fixes', () => {
  it('resolveGroupLabel masks brand IDs in neutral mode and preserves sprint versions', () => {
    expect(resolveGroupLabel('anker', 'Group A', mockHealth, 'neutral')).toBe('Hardware Brand A');
    expect(resolveGroupLabel('ecoflow', 'Group B', mockHealth, 'neutral')).toBe('Hardware Brand B');
    expect(resolveGroupLabel('unknown_rival', 'Group B', mockHealth, 'neutral')).toBe('Group B');
    expect(resolveGroupLabel('anker', 'Group A', mockHealth, 'real')).toBe('Anker (Power / soundcore / eufy)');
    expect(resolveGroupLabel('v4.2.0', 'Group A', mockHealth, 'neutral')).toBe('v4.2.0');
    expect(resolveGroupLabel('v4.1.0', 'Group B', mockHealth, 'neutral')).toBe('v4.1.0');
  });

  it('InlineStatToken renders hyphenated [#STAT-...] tokens as buttons and backticks as code', () => {
    const onSelect = vi.fn();
    render(
      <InlineStatToken
        text="Across `connectivity_hardware`, [#STAT-BRD-CAT-001] and [#STAT_CAT_01] are tracked."
        statsRegistry={mockStats}
        onSelectStat={onSelect}
      />
    );

    const code = screen.getByText('connectivity_hardware');
    expect(code.tagName).toBe('CODE');

    const hyphenBtn = screen.getByRole('button', { name: '[#STAT-BRD-CAT-001]' });
    fireEvent.click(hyphenBtn);
    expect(onSelect).toHaveBeenCalledWith('STAT-BRD-CAT-001');

    const underscoreBtn = screen.getByRole('button', { name: '[#STAT_CAT_01]' });
    expect(underscoreBtn).toBeInTheDocument();
  });
});
