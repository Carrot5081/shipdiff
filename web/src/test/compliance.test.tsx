import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import {
  findAttackSlang,
  getInitialViewMode,
  pickLocalizedLabel,
} from '../lib/compliance';
import { EvidenceDrawer } from '../components/EvidenceDrawer';
import { TEST_EVIDENCE_RECORDS } from './fixtures';

describe('ICP compliance & neutral-by-default mode', () => {
  it('defaults to neutral mode when ?view=full is absent', () => {
    expect(getInitialViewMode('')).toBe('neutral');
    expect(getInitialViewMode('?tab=verdict')).toBe('neutral');
    expect(getInitialViewMode('?view=academic')).toBe('neutral');
  });

  it('switches to real named mode when ?view=full is present', () => {
    expect(getInitialViewMode('?view=full')).toBe('real');
    expect(getInitialViewMode('?matchup=dji_vs_insta360&view=full')).toBe('real');
  });

  it('renders neutral labels without brand names or attack slang in neutral mode', () => {
    const rec = TEST_EVIDENCE_RECORDS[1];
    expect(pickLocalizedLabel('neutral', rec.brand_label_neutral, rec.brand_label_real)).toBe(
      'Aerial App A'
    );
    expect(pickLocalizedLabel('real', rec.brand_label_neutral, rec.brand_label_real)).toBe(
      'DJI Fly'
    );

    const { container } = render(
      <EvidenceDrawer record={rec} onClose={() => {}} mode="neutral" />
    );
    const renderedText = container.textContent ?? '';
    expect(renderedText).toContain('Aerial App A');
    expect(renderedText).not.toContain('DJI Fly');
    expect(findAttackSlang(renderedText)).toEqual([]);
  });

  it('detects forbidden attack slang phrases', () => {
    expect(findAttackSlang('客观统计对比，差异显著')).toEqual([]);
    expect(findAttackSlang('版本更新后彻底崩盘背刺老用户')).toEqual(['崩盘', '背刺']);
  });
});
