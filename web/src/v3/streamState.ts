/**
 * G11 Event Stream State Machine (out-of-order / duplicate / missing-seq / post-terminal safe).
 * Consumes events emitted by `engine/shipdiff/v3/live_server.py`.
 */

import type {
  LiveCardEvent,
  LiveExtractionItem,
  LiveStatsChecked,
  PlatformId,
  RunModeId,
  StreamEventV3,
} from './types';

export type StreamRunStatus = 'idle' | 'connecting' | 'running' | 'completed' | 'failed' | 'cancelled';

export interface LiveStreamState {
  runId: string;
  companyQuery: string;
  mode: RunModeId;
  status: StreamRunStatus;
  seenSeqs: number[];
  highestSeq: number;
  missingSeqCount: number;
  outOfOrderCount: number;
  duplicateSeqCount: number;
  ignoredUnknownCount: number;
  sampleCap: number;
  extractCap: number;
  ingestedSoFar: number;
  perPlatformCounts: Record<string, number>;
  perPlatformWarnings: Record<string, string>;
  ingestedCards: LiveCardEvent[];
  verifiedItems: LiveExtractionItem[];
  rejectedItems: LiveExtractionItem[];
  stats: LiveStatsChecked | null;
  auditSummary: Record<string, unknown> | null;
  caveatZh: string;
  honestDegradationNoteZh: string | null;
  extractionMode: string | null;
  isLiveModel: boolean;
  wallClockMs: number | null;
  error: string | null;
}

export function createInitialStreamState(init: {
  runId: string;
  companyQuery: string;
  mode: RunModeId;
  sampleCap?: number;
  caveatZh?: string;
}): LiveStreamState {
  const defaultCap = init.mode === 'fast_demo' ? 100 : 1200;
  return {
    runId: init.runId,
    companyQuery: init.companyQuery,
    mode: init.mode,
    status: 'connecting',
    seenSeqs: [],
    highestSeq: 0,
    missingSeqCount: 0,
    outOfOrderCount: 0,
    duplicateSeqCount: 0,
    ignoredUnknownCount: 0,
    sampleCap: init.sampleCap ?? defaultCap,
    extractCap: init.mode === 'fast_demo' ? 16 : 64,
    ingestedSoFar: 0,
    perPlatformCounts: {},
    perPlatformWarnings: {},
    ingestedCards: [],
    verifiedItems: [],
    rejectedItems: [],
    stats: null,
    auditSummary: null,
    caveatZh:
      init.caveatZh ??
      (init.mode === 'fast_demo'
        ? '现场快速 Demo · 约 100 条采样，仅作趋势探测与流程演示'
        : '深度全量审计（受公开商店抓取时间窗限制，不作因果推断）'),
    honestDegradationNoteZh: null,
    extractionMode: null,
    isLiveModel: false,
    wallClockMs: null,
    error: null,
  };
}

function isTerminal(status: StreamRunStatus): boolean {
  return status === 'completed' || status === 'failed' || status === 'cancelled';
}

function countGaps(sortedSeqs: number[]): number {
  if (sortedSeqs.length === 0) return 0;
  const maxSeq = sortedSeqs[sortedSeqs.length - 1];
  return Math.max(0, maxSeq - sortedSeqs.length);
}

export function reduceStreamEvent(state: LiveStreamState, ev: StreamEventV3): LiveStreamState {
  const seq = typeof ev.seq === 'number' && Number.isFinite(ev.seq) ? Math.floor(ev.seq) : -1;

  // Deduplicate by seq — duplicate event is strictly a no-op
  if (seq > 0 && state.seenSeqs.includes(seq)) {
    return {
      ...state,
      duplicateSeqCount: state.duplicateSeqCount + 1,
    };
  }

  let nextSeen = state.seenSeqs;
  let highestSeq = state.highestSeq;
  let outOfOrderCount = state.outOfOrderCount;
  if (seq > 0) {
    if (seq < state.highestSeq) {
      outOfOrderCount += 1;
    } else {
      highestSeq = seq;
    }
    nextSeen = [...state.seenSeqs, seq].sort((a, b) => a - b);
  }
  const missingSeqCount = countGaps(nextSeen);

  const p = (ev.payload ?? {}) as Record<string, unknown>;
  const base: LiveStreamState = {
    ...state,
    seenSeqs: nextSeen,
    highestSeq,
    outOfOrderCount,
    missingSeqCount,
  };

  switch (ev.type) {
    case 'run.started': {
      return {
        ...base,
        status: isTerminal(base.status) ? base.status : 'running',
        sampleCap: typeof p.sample_cap === 'number' ? p.sample_cap : base.sampleCap,
        extractCap: typeof p.extract_cap === 'number' ? p.extract_cap : base.extractCap,
        caveatZh: typeof p.caveat_zh === 'string' ? p.caveat_zh : base.caveatZh,
      };
    }

    case 'card.ingested': {
      const cardRaw = (p.card && typeof p.card === 'object' ? p.card : p) as Record<string, unknown>;
      const platform = String(cardRaw.platform ?? p.platform ?? 'google_play') as PlatformId;
      const card: LiveCardEvent = {
        aid: String(cardRaw.aid ?? p.aid ?? `card_${seq}`),
        platform,
        target_id: String(cardRaw.target_id ?? p.target_id ?? ''),
        market: String(cardRaw.market ?? 'US'),
        rating: typeof cardRaw.rating === 'number' ? cardRaw.rating : null,
        version: typeof cardRaw.version === 'string' ? cardRaw.version : null,
        created_day: typeof cardRaw.created_day === 'string' ? cardRaw.created_day : null,
        has_reply: Boolean(cardRaw.has_reply),
        excerpt: String(cardRaw.excerpt ?? ''),
        ingested_so_far:
          typeof cardRaw.ingested_so_far === 'number'
            ? cardRaw.ingested_so_far
            : base.ingestedCards.length + 1,
        sample_cap: typeof cardRaw.sample_cap === 'number' ? cardRaw.sample_cap : base.sampleCap,
      };

      const nextPlatCounts = {
        ...base.perPlatformCounts,
        [platform]: (base.perPlatformCounts[platform] ?? 0) + 1,
      };
      const nextIngested = Math.max(
        base.ingestedSoFar,
        card.ingested_so_far,
        base.ingestedCards.length + 1
      );

      return {
        ...base,
        status: isTerminal(base.status) ? base.status : 'running',
        sampleCap: Math.max(base.sampleCap, card.sample_cap),
        ingestedSoFar: nextIngested,
        perPlatformCounts: nextPlatCounts,
        ingestedCards: [...base.ingestedCards, card],
      };
    }

    case 'target.fetch_warning': {
      const plat = String(p.platform ?? 'unknown');
      const err = String(p.error ?? '抓取异常');
      return {
        ...base,
        status: isTerminal(base.status) ? base.status : 'running',
        perPlatformWarnings: {
          ...base.perPlatformWarnings,
          [plat]: err,
        },
      };
    }

    case 'stats.checked': {
      const stats = p as unknown as LiveStatsChecked;
      return {
        ...base,
        status: isTerminal(base.status) ? base.status : 'running',
        stats,
        ingestedSoFar: Math.max(
          base.ingestedSoFar,
          typeof stats.total_ingested === 'number' ? stats.total_ingested : 0
        ),
      };
    }

    case 'extraction.verified': {
      const item = p as unknown as LiveExtractionItem;
      return {
        ...base,
        status: isTerminal(base.status) ? base.status : 'running',
        verifiedItems: [...base.verifiedItems, item],
        extractionMode: item.extraction_mode || base.extractionMode,
        isLiveModel: base.isLiveModel || Boolean(item.is_live_model),
        honestDegradationNoteZh:
          item.honest_degradation_note_zh ?? base.honestDegradationNoteZh,
      };
    }

    case 'extraction.rejected': {
      const item = p as unknown as LiveExtractionItem;
      return {
        ...base,
        status: isTerminal(base.status) ? base.status : 'running',
        rejectedItems: [...base.rejectedItems, item],
        extractionMode: item.extraction_mode || base.extractionMode,
        isLiveModel: base.isLiveModel || Boolean(item.is_live_model),
        honestDegradationNoteZh:
          item.honest_degradation_note_zh ?? base.honestDegradationNoteZh,
      };
    }

    case 'audit.completed': {
      return {
        ...base,
        status: isTerminal(base.status) ? base.status : 'running',
        auditSummary: p,
      };
    }

    case 'run.completed': {
      return {
        ...base,
        status: 'completed',
        ingestedSoFar: Math.max(
          base.ingestedSoFar,
          typeof p.total_ingested === 'number' ? p.total_ingested : 0
        ),
        wallClockMs: typeof p.wall_clock_ms === 'number' ? p.wall_clock_ms : base.wallClockMs,
        extractionMode:
          typeof p.extraction_mode === 'string' ? p.extraction_mode : base.extractionMode,
        isLiveModel: Boolean(p.is_live_model ?? base.isLiveModel),
        caveatZh: typeof p.caveat_zh === 'string' ? p.caveat_zh : base.caveatZh,
        honestDegradationNoteZh:
          typeof p.honest_degradation_note_zh === 'string'
            ? p.honest_degradation_note_zh
            : base.honestDegradationNoteZh,
        auditSummary:
          p.audit_summary && typeof p.audit_summary === 'object'
            ? (p.audit_summary as Record<string, unknown>)
            : base.auditSummary,
      };
    }

    case 'run.failed': {
      return {
        ...base,
        status: isTerminal(base.status) && base.status === 'completed' ? base.status : 'failed',
        error: typeof p.error === 'string' ? p.error : '实时运行失败',
        wallClockMs: typeof p.wall_clock_ms === 'number' ? p.wall_clock_ms : base.wallClockMs,
      };
    }

    case 'run.cancelled': {
      return {
        ...base,
        status: isTerminal(base.status) ? base.status : 'cancelled',
      };
    }

    default: {
      return {
        ...base,
        ignoredUnknownCount: base.ignoredUnknownCount + 1,
      };
    }
  }
}
