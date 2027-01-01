import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type {
  AppStage,
  BattleId,
  CategoryId,
  DashLayer,
  FrozenBattleId,
  LiveHealth,
  LiveTargetSpec,
  LoadedV3Bundle,
  PlatformId,
  RunModeId,
  TechTileId,
} from './v3/types';
import { loadV3Bundle } from './v3/dataLoaderV3';
import { buildFrozenBattles } from './v3/battles';
import {
  applyGuardedError,
  applyGuardedSuccess,
  CaseRequestGuard,
  type GuardedLoadState,
} from './v3/guards';
import { probeLiveHealth, startLiveRun, subscribeLiveRunEvents } from './v3/liveClient';
import {
  createInitialStreamState,
  reduceStreamEvent,
  type LiveStreamState,
} from './v3/streamState';
import { LaunchpadStage } from './v3/components/LaunchpadStage';
import { CollectorPodStage } from './v3/components/CollectorPodStage';
import { DashboardShell } from './v3/components/DashboardShell';
import { BusinessReportView } from './v3/components/BusinessReportView';
import { TechHoodView } from './v3/components/TechHoodView';
import { TechChapterModal } from './v3/components/TechChapterModal';
import { InfoSheets } from './v3/components/InfoSheets';

export default function App() {
  const [stage, setStage] = useState<AppStage>('launchpad');
  const [dashLayer, setDashLayer] = useState<DashLayer>('business');
  const [presentMode, setPresentMode] = useState<boolean>(false);
  const [activeSheet, setActiveSheet] = useState<'about' | 'local' | null>(null);
  const [activeTile, setActiveTile] = useState<{ id: TechTileId; rect: DOMRect | null } | null>(
    null
  );

  // Silent loopback health probe (<= 1.4s, never throws or logs errors when offline)
  const [liveHealth, setLiveHealth] = useState<LiveHealth | null>(null);

  // G09 anti-bleed guarded static bundle load
  const guardRef = useRef(new CaseRequestGuard());
  const [bundleState, setBundleState] = useState<GuardedLoadState<LoadedV3Bundle>>({
    status: 'loading',
    data: null,
    error: null,
    activeCaseId: 'filmora_version_cohort_audit',
  });

  // Active battle / capture session
  const [activeBattleId, setActiveBattleId] = useState<BattleId>('filmora');
  const [captureFromRect, setCaptureFromRect] = useState<DOMRect | null>(null);
  const [offlinePlatforms, setOfflinePlatforms] = useState<PlatformId[]>([
    'google_play',
    'apple_rss',
  ]);

  // Live SSE run state
  const [liveTargets, setLiveTargets] = useState<LiveTargetSpec[]>([]);
  const [liveStream, setLiveStream] = useState<LiveStreamState | null>(null);
  const sseCleanupRef = useRef<(() => void) | null>(null);

  const loadBundle = useCallback(() => {
    const token = guardRef.current.begin({
      caseId: 'filmora_version_cohort_audit',
      snapshotId: 'snap_filmora_9af9f357c082',
      revision: 'rev_v3_1',
    });
    const controller = new AbortController();
    setBundleState((prev) => ({ ...prev, status: 'loading', error: null }));

    loadV3Bundle(controller.signal)
      .then((loaded) => {
        setBundleState((prev) =>
          applyGuardedSuccess(prev, guardRef.current, token, loaded, {
            caseId: loaded.manifest.case_id,
            snapshotId: loaded.manifest.snapshot_id,
            revision: loaded.manifest.report_revision,
          })
        );
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        const msg = err instanceof Error ? err.message : String(err);
        setBundleState((prev) => applyGuardedError(prev, guardRef.current, token, msg));
      });

    return () => controller.abort();
  }, []);

  useEffect(() => {
    const cancel = loadBundle();
    return cancel;
  }, [loadBundle]);

  useEffect(() => {
    let alive = true;
    probeLiveHealth(1400).then((health) => {
      if (alive) setLiveHealth(health);
    });
    return () => {
      alive = false;
    };
  }, []);

  // Synchronize lights-down theme class strictly with stage & layer
  useEffect(() => {
    const lightsDown = stage === 'capture' || (stage === 'dashboard' && dashLayer === 'tech');
    document.body.classList.toggle('lights-down', lightsDown);
  }, [stage, dashLayer]);

  useEffect(() => {
    document.documentElement.classList.toggle('present-mode', presentMode);
  }, [presentMode]);

  // Global ESC key closes modals/sheets cleanly
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (activeSheet) setActiveSheet(null);
        else if (activeTile) setActiveTile(null);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [activeSheet, activeTile]);

  // Pointer radial spotlight on deep-space glass cards
  useEffect(() => {
    let pending = 0;
    const onMove = (e: PointerEvent) => {
      if (!document.body.classList.contains('lights-down')) return;
      if (pending) return;
      pending = requestAnimationFrame(() => {
        pending = 0;
        const el = (e.target as HTMLElement | null)?.closest('.glass') as HTMLElement | null;
        if (el) {
          const r = el.getBoundingClientRect();
          el.style.setProperty('--mx', `${(e.clientX - r.left).toFixed(0)}px`);
          el.style.setProperty('--my', `${(e.clientY - r.top).toFixed(0)}px`);
        }
      });
    };
    document.addEventListener('pointermove', onMove, { passive: true });
    return () => {
      document.removeEventListener('pointermove', onMove);
      if (pending) cancelAnimationFrame(pending);
    };
  }, []);

  // Cleanup SSE subscription on unmount
  useEffect(() => {
    return () => {
      sseCleanupRef.current?.();
      sseCleanupRef.current = null;
    };
  }, []);

  const frozenBattles = useMemo(
    () => (bundleState.data ? buildFrozenBattles(bundleState.data) : []),
    [bundleState.data]
  );

  const activeFrozenBattle = useMemo(
    () =>
      frozenBattles.find((b) => b.id === activeBattleId) ??
      frozenBattles[0] ??
      null,
    [frozenBattles, activeBattleId]
  );

  const handleStartOffline = (
    battleId: FrozenBattleId,
    platforms: PlatformId[],
    _category: CategoryId,
    fromRect: DOMRect | null
  ) => {
    sseCleanupRef.current?.();
    sseCleanupRef.current = null;
    setActiveBattleId(battleId);
    setOfflinePlatforms(platforms);
    setCaptureFromRect(fromRect);
    setActiveTile(null);
    setDashLayer('business'); // Always enter Business Report first!
    setStage('capture');
  };

  const handleStartLive = async (params: {
    companyQuery: string;
    targets: LiveTargetSpec[];
    focusTopic: string;
    mode: RunModeId;
    category: CategoryId;
    fromRect: DOMRect | null;
  }) => {
    sseCleanupRef.current?.();
    sseCleanupRef.current = null;

    const resp = await startLiveRun({
      company_query: params.companyQuery,
      targets: params.targets,
      focus_topic: params.focusTopic,
      mode: params.mode,
      use_fixture: false,
    });

    const initial = createInitialStreamState({
      runId: resp.run_id,
      companyQuery: params.companyQuery,
      mode: resp.mode,
      sampleCap: resp.sample_cap,
      caveatZh: resp.caveat_zh,
    });

    setActiveBattleId('live_run');
    setLiveTargets(params.targets);
    setLiveStream(initial);
    setCaptureFromRect(params.fromRect);
    setActiveTile(null);
    setDashLayer('business');
    setStage('capture');

    sseCleanupRef.current = subscribeLiveRunEvents(
      resp.run_id,
      (ev) => {
        setLiveStream((prev) => (prev ? reduceStreamEvent(prev, ev) : prev));
      },
      () => {
        setLiveStream((prev) => {
          if (!prev || prev.status === 'completed' || prev.status === 'failed') return prev;
          return {
            ...prev,
            status: 'failed',
            error: '与本机实时事件流断开连接，请确认 127.0.0.1:8787 正在运行。',
          };
        });
      }
    );
  };

  const handleNewRun = () => {
    sseCleanupRef.current?.();
    sseCleanupRef.current = null;
    setActiveTile(null);
    setStage('launchpad');
  };

  const handleCaptureFinish = (targetId: FrozenBattleId | 'live_run') => {
    setActiveBattleId(targetId);
    setDashLayer('business'); // Default to 100% plain-Chinese Business Report!
    setStage('dashboard');
  };

  const dashboardTitle =
    activeBattleId === 'live_run' && liveStream
      ? `${liveStream.companyQuery} · 实时调研`
      : activeBattleId === 'capcut_vs_filmora'
        ? 'CapCut vs Filmora · 口碑与回复率对比'
        : activeBattleId === 'dji_vs_insta360'
          ? 'DJI vs Insta360 · 三平台隔离复盘'
          : 'Filmora 版本口碑复盘';

  const dashboardSubtitle =
    dashLayer === 'business'
      ? activeBattleId === 'live_run' && liveStream
        ? liveStream.mode === 'fast_demo'
          ? '现场快速 Demo · 趋势探测参考'
          : '本机深度审计实时快照'
        : '商业报告视图 · 全程无专业术语，2026-12-30 真实快照'
      : bundleState.data
        ? `技术引擎盖视图 · 快照 ${bundleState.data.manifest.snapshot_id} · 计算耗时 ${bundleState.data.manifest.measured_compute_ms ?? bundleState.data.manifest.real_duration_ms} ms`
        : '技术引擎盖视图';

  return (
    <>
      {/* Subtle static ambient light visible in Lights-Down stages */}
      <div className="ambient" aria-hidden="true">
        <span className="amb-orb amb-a" />
        <span className="amb-orb amb-b" />
        <span className="amb-orb amb-c" />
      </div>

      {bundleState.status === 'error' ? (
        <main className="sd-view view-launcher" style={{ alignItems: 'center', justifyContent: 'center', padding: 24 }}>
          <div className="biz-card" style={{ maxWidth: 500, textAlign: 'center' }}>
            <h2 className="biz-h2" style={{ color: '#b42318' }}>快照加载或完整性校验失败</h2>
            <p className="biz-lead" style={{ fontSize: 14 }}>{bundleState.error}</p>
            <button
              type="button"
              className="btn-primary-pill"
              style={{ marginTop: 16 }}
              onClick={() => loadBundle()}
            >
              重新加载快照
            </button>
          </div>
        </main>
      ) : !bundleState.data ? (
        <main className="sd-view view-launcher" style={{ alignItems: 'center', justifyContent: 'center' }}>
          <div style={{ fontSize: 14.5, color: '#6e6e73' }}>正在核验静态快照完整性…</div>
        </main>
      ) : (
        <>
          {stage === 'launchpad' && (
            <LaunchpadStage
              battles={frozenBattles}
              liveHealth={liveHealth}
              onStartOffline={handleStartOffline}
              onStartLive={handleStartLive}
              onOpenSheet={(s) => setActiveSheet(s)}
            />
          )}

          {stage === 'capture' && activeFrozenBattle && (
            <CollectorPodStage
              source={
                activeBattleId === 'live_run' && liveStream
                  ? {
                      kind: 'live',
                      companyQuery: liveStream.companyQuery,
                      mode: liveStream.mode,
                      targets: liveTargets,
                      streamState: liveStream,
                    }
                  : {
                      kind: 'offline',
                      battle: activeFrozenBattle,
                      platforms: offlinePlatforms,
                      bundle: bundleState.data,
                    }
              }
              fromRect={captureFromRect}
              onFinish={handleCaptureFinish}
              onBackHome={handleNewRun}
            />
          )}

          {stage === 'dashboard' && (
            <DashboardShell
              battleId={activeBattleId}
              title={dashboardTitle}
              subtitle={dashboardSubtitle}
              layer={dashLayer}
              presentMode={presentMode}
              bundle={bundleState.data}
              onChangeLayer={(next) => {
                setActiveTile(null);
                setDashLayer(next);
              }}
              onTogglePresent={() => setPresentMode((v) => !v)}
              onNewRun={handleNewRun}
              onOpenLocal={() => setActiveSheet('local')}
            >
              {dashLayer === 'business' ? (
                <BusinessReportView
                  battleId={activeBattleId}
                  bundle={bundleState.data}
                  liveHealth={liveHealth}
                  liveStream={liveStream}
                  onOpenTechHood={() => setDashLayer('tech')}
                  onSwitchToFilmora={() => setActiveBattleId('filmora')}
                />
              ) : (
                <TechHoodView
                  battleId={activeBattleId}
                  bundle={bundleState.data}
                  liveStream={liveStream}
                  modalOpen={Boolean(activeTile)}
                  onOpenTile={(id, el) =>
                    setActiveTile({ id, rect: el?.getBoundingClientRect() ?? null })
                  }
                />
              )}
            </DashboardShell>
          )}

          {dashLayer === 'tech' && activeTile && (
            <TechChapterModal
              tileId={activeTile.id}
              bundle={bundleState.data}
              liveStream={liveStream}
              fromRect={activeTile.rect}
              onClose={() => setActiveTile(null)}
            />
          )}
        </>
      )}

      <InfoSheets
        sheet={activeSheet}
        bundle={bundleState.data}
        onClose={() => setActiveSheet(null)}
      />
    </>
  );
}
