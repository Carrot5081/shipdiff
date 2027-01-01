/**
 * Frozen battle configurations built strictly from real exported V3 bundle assets.
 * Also provides the honest documented metadata for the existing fresh-16 Fixture contract drill.
 */

import type { FrozenBattleId, LoadedV3Bundle, PlatformId } from './types';

export interface FrozenBattlePlatformMeta {
  available: boolean;
  fetched: number;
  durationS: number;
  noteZh: string;
}

export interface FrozenBattleConfig {
  id: FrozenBattleId;
  title: string;
  subtitle: string;
  keywords: string[];
  hasFullStory: boolean;
  platforms: Record<PlatformId, FrozenBattlePlatformMeta>;
  totalFetched: number;
}

export function buildFrozenBattles(bundle: LoadedV3Bundle): FrozenBattleConfig[] {
  const playTotal = bundle.primaryReport.aggregate.total_app_play_records; // 3339
  const winDur = bundle.captureWindows.windows.reduce((acc, w) => {
    const s = Date.parse(w.started_at);
    const f = Date.parse(w.finished_at);
    if (Number.isFinite(s) && Number.isFinite(f) && f >= s) return acc + (f - s) / 1000;
    return acc;
  }, 0);

  const cvf = bundle.historicalAudit.capcut_vs_filmora;
  const cvfPlayTotal = cvf.capcut_visible_reply.n + cvf.filmora_visible_reply.n; // 6921

  const dji = bundle.historicalAudit.dji_vs_insta360;
  const djiGithubTotal = dji.github_issues_count + dji.github_releases_count; // 607

  return [
    {
      id: 'filmora',
      title: 'Filmora 版本口碑复盘',
      subtitle: `Google Play ${playTotal.toLocaleString('en-US')} 条 · App Store 418 条侧翼`,
      keywords: ['filmora', 'wondershare', '万兴', '喵影', '剪辑', 'export', '导出', '15.7'],
      hasFullStory: true,
      platforms: {
        google_play: {
          available: true,
          fetched: playTotal,
          durationS: Math.max(15, Math.round(winDur)),
          noteZh: '美国 1,592 / 德国 995 / 日本 752（可比版本 1,461 条）',
        },
        apple_rss: {
          available: true,
          fetched: 418,
          durationS: 28,
          noteZh: '美英德日中多区侧翼数据（已独立隔离，不混入安卓主口径）',
        },
        github_api: {
          available: false,
          fetched: 0,
          durationS: 0,
          noteZh: '闭源商业应用，当前快照无 GitHub 仓库数据',
        },
      },
      totalFetched: playTotal + 418,
    },
    {
      id: 'capcut_vs_filmora',
      title: 'CapCut vs Filmora',
      subtitle: `双品牌回复率对比 · ${cvf.reversed_play_reply_timestamps} 条时间倒挂熔断`,
      keywords: ['capcut', '剪映', '对决', '回复', 'reply', 'wink'],
      hasFullStory: false,
      platforms: {
        google_play: {
          available: true,
          fetched: cvfPlayTotal,
          durationS: 148,
          noteZh: `CapCut 3,582 + Filmora 3,339（另隔离参考 Wink ${cvf.reference_wink_unreplied_low_star} 条）`,
        },
        apple_rss: {
          available: true,
          fetched: 1168,
          durationS: 46,
          noteZh: 'CapCut / 剪映 750 + Filmora / 万兴喵影 418',
        },
        github_api: {
          available: false,
          fetched: 0,
          durationS: 0,
          noteZh: '闭源视频剪辑应用，无公开 GitHub SDK 仓库',
        },
      },
      totalFetched: cvfPlayTotal + 1168,
    },
    {
      id: 'dji_vs_insta360',
      title: 'DJI vs Insta360',
      subtitle: `三平台全通 · GitHub ${djiGithubTotal} 条 + 商店 ${dji.insta360_play_total.toLocaleString('en-US')}`,
      keywords: ['dji', '大疆', 'insta360', '影石', 'mimo', 'cloud-api', 'sdk', 'github'],
      hasFullStory: false,
      platforms: {
        google_play: {
          available: true,
          fetched: dji.insta360_play_total,
          durationS: 68,
          noteZh: 'Insta360 美/德/日公开商店评论（未回复低星 132 条）',
        },
        apple_rss: {
          available: true,
          fetched: 1320,
          durationS: 42,
          noteZh: 'DJI Fly/Mimo 与 Insta360 多区公开评论',
        },
        github_api: {
          available: true,
          fetched: djiGithubTotal,
          durationS: 24,
          noteZh: `${dji.github_issues_count} Issues + ${dji.github_releases_count} Releases（开发者独立轨道）`,
        },
      },
      totalFetched: dji.insta360_play_total + 1320 + djiGithubTotal,
    },
  ];
}

// Honest documented Fixture contract drill record (from commit 13b655e / fresh_run_summary.json)
export const FRESH16_FIXTURE_METADATA = {
  runId: 'run_v3_fresh16_fixture_20261230T175704Z_60feef',
  isLiveModel: false,
  isLiveAuditor: false,
  recordCount: 16,
  apiCallsUsed: 5,
  totalTokens: 5462,
  usdSpent: 0.0,
  wallClockMs: 9,
  primaryProvider: 'fixture_primary_stub',
  primaryModel: 'deterministic-contract-stub-v3',
  auditorProvider: 'fixture_auditor_stub',
  auditorModel: 'deterministic-auditor-stub-v3',
  conservation: { N: 16, A: 16, U: 0, D: 0, E: 0 },
  audit: {
    reviewedCount: 4,
    unreviewedCount: 12,
    supportedCount: 4,
    disagreedCount: 0,
    auditCoverageRate: 0.25,
    queueCounts: { citedCandidates: 0, highRisk: 0, randomControl: 4 },
  },
  probe: {
    primary: { connectivityOk: true, strictJsonOk: true, truncationClean: true, latencyMs: 1 },
    auditor: { connectivityOk: true, strictJsonOk: true, truncationClean: true, latencyMs: 1 },
  },
} as const;
