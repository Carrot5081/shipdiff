import { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronRight } from 'lucide-react';
import type {
  EvalReport,
  EvidenceRecord,
  ExperienceMode,
  Manifest,
  MatchupEvidence,
  MatchupSummary,
  TabId,
  ThemeMode,
  UiLang,
  ViewMode,
} from './types/shipdiff';
import {
  fetchEvalReport,
  fetchManifest,
  fetchMatchupEvidence,
  fetchMatchupSummary,
} from './lib/dataLoader';
import {
  applyTheme,
  getInitialExperienceMode,
  getInitialLang,
  getInitialTheme,
  getInitialViewMode,
  persistLang,
  syncExperienceModeToUrl,
  syncViewModeToUrl,
} from './lib/compliance';
import { formatInt, getMatchupShortLabel, shortHash } from './lib/format';
import { TopBar } from './components/TopBar';
import { EmptyState } from './components/EmptyState';
import { CommandPalette } from './components/CommandPalette';
import { EvidenceDrawer } from './components/EvidenceDrawer';
import { InspectorDrawer } from './components/InspectorDrawer';
import { DataScopeModal } from './components/DataScopeModal';
import { VerdictView } from './components/verdict/VerdictView';
import { EvidenceView } from './components/evidence/EvidenceView';
import { TicketsView } from './components/tickets/TicketsView';
import { AuditView } from './components/audit/AuditView';

export default function App() {
  const [mode, setMode] = useState<ViewMode>(() => getInitialViewMode());
  const [expMode, setExpMode] = useState<ExperienceMode>(() => getInitialExperienceMode());
  const [lang, setLang] = useState<UiLang>(() => getInitialLang());
  const [theme, setTheme] = useState<ThemeMode>(() => getInitialTheme());
  const [activeTab, setActiveTab] = useState<TabId>('verdict');

  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [manifestState, setManifestState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [manifestError, setManifestError] = useState<string>('');

  const [activeMatchupId, setActiveMatchupId] = useState<string>('');
  const [summary, setSummary] = useState<MatchupSummary | null>(null);
  const [evidence, setEvidence] = useState<MatchupEvidence | null>(null);
  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);
  const [matchupState, setMatchupState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [matchupError, setMatchupError] = useState<string>('');

  const [searchOpen, setSearchOpen] = useState(false);
  const [scopeOpen, setScopeOpen] = useState(false);
  const [selectedRecord, setSelectedRecord] = useState<EvidenceRecord | null>(null);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [focusedStatId, setFocusedStatId] = useState<string | null>(null);
  const [evidenceFilterHint, setEvidenceFilterHint] = useState<{
    category?: string;
    rationalPain?: boolean;
    unreplied?: boolean;
  }>({});

  const isZh = lang === 'zh';

  // Ensure initial theme class matches stored preference
  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  const loadManifest = useCallback(() => {
    const controller = new AbortController();
    setManifestState('loading');
    fetchManifest(controller.signal)
      .then((data) => {
        setManifest(data);
        if (data.matchups.length > 0) {
          setActiveMatchupId((prev) =>
            prev && data.matchups.some((m) => m.id === prev) ? prev : data.matchups[0].id
          );
        }
        setManifestState('ready');
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setManifestError(err instanceof Error ? err.message : String(err));
        setManifestState('error');
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const cleanup = loadManifest();
    const evalController = new AbortController();
    fetchEvalReport(evalController.signal)
      .then((rep) => setEvalReport(rep))
      .catch(() => setEvalReport(null));
    return () => {
      cleanup();
      evalController.abort();
    };
  }, [loadManifest]);

  const loadMatchup = useCallback((id: string) => {
    if (!id) return () => {};
    const controller = new AbortController();
    setMatchupState('loading');
    setSelectedRecord(null);
    setFocusedStatId(null);

    Promise.all([
      fetchMatchupSummary(id, controller.signal),
      fetchMatchupEvidence(id, controller.signal),
    ])
      .then(([sum, ev]) => {
        setSummary(sum);
        setEvidence(ev);
        setMatchupState('ready');
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setMatchupError(err instanceof Error ? err.message : String(err));
        setMatchupState('error');
      });

    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!activeMatchupId) return;
    return loadMatchup(activeMatchupId);
  }, [activeMatchupId, loadMatchup]);

  // Global keyboard shortcuts: ⌘K / Ctrl+K for search, ~ / ` for Engineer Mode + Inspector toggle
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isEditable =
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable);

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen((v) => !v);
        return;
      }
      if (!isEditable && (e.key === '`' || e.key === '~')) {
        e.preventDefault();
        setExpMode((prev) => {
          const next: ExperienceMode = prev === 'reader' ? 'engineer' : 'reader';
          syncExperienceModeToUrl(next);
          return next;
        });
        setInspectorOpen((v) => !v);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const handleSetViewMode = (next: ViewMode) => {
    setMode(next);
    syncViewModeToUrl(next);
  };

  const handleSetExpMode = (next: ExperienceMode) => {
    setExpMode(next);
    syncExperienceModeToUrl(next);
  };

  const handleToggleLang = () => {
    setLang((prev) => {
      const next: UiLang = prev === 'zh' ? 'en' : 'zh';
      persistLang(next);
      return next;
    });
  };

  const handleToggleTheme = () => {
    setTheme((prev) => {
      const next: ThemeMode = prev === 'light' ? 'dark' : 'light';
      applyTheme(next);
      return next;
    });
  };

  const evidenceById = useMemo(() => {
    const map = new Map<string, EvidenceRecord>();
    if (evidence) {
      for (const r of evidence.records) map.set(r.record_id, r);
    }
    return map;
  }, [evidence]);

  const handleOpenEvidenceId = (recordId: string) => {
    const found = evidenceById.get(recordId);
    if (found) setSelectedRecord(found);
  };

  const handleSelectStat = (statId: string) => {
    if (statId) setFocusedStatId(statId);
    setInspectorOpen(true);
  };

  const handleNavigateEvidenceFilter = (filter: {
    category?: string;
    rationalPain?: boolean;
    unreplied?: boolean;
  }) => {
    setEvidenceFilterHint({ ...filter });
    setActiveTab('evidence');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const taxonomyVersion = summary?.taxonomy_version ?? manifest?.taxonomy_version ?? 'v1.0.0';

  return (
    <div className="flex min-h-[100dvh] flex-col bg-[var(--apple-canvas)] text-[var(--apple-ink-1)]">
      <TopBar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        expMode={expMode}
        onSetExpMode={handleSetExpMode}
        lang={lang}
        onToggleLang={handleToggleLang}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        onOpenSearch={() => setSearchOpen(true)}
      />

      <main className="mx-auto w-full max-w-[1120px] flex-1 px-4 pb-16 pt-6 sm:px-6 sm:pt-8">
        {/* Canvas Scene Bar: 1 short line + 4 horizontal scene pills + Data Scope link */}
        {manifest && manifest.matchups.length > 0 && (
          <div className="mb-7 space-y-3 sm:mb-8">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[14px] font-medium text-[var(--apple-ink-2)]">
                {isZh
                  ? '用真实用户原话，还原版本与竞品差异'
                  : 'Real user voices behind release and competitive shifts'}
              </p>

              <button
                type="button"
                onClick={() => setScopeOpen(true)}
                className="inline-flex items-center gap-0.5 whitespace-nowrap text-[13px] font-medium text-[var(--apple-blue-link)] transition-opacity hover:opacity-80"
              >
                <span>{isZh ? '数据口径与视角说明' : 'Data scope & perspective'}</span>
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>

            <div
              role="tablist"
              aria-label={isZh ? '切换分析案例' : 'Select case matchup'}
              className="flex flex-wrap items-center gap-2"
            >
              {manifest.matchups.map((m) => {
                const active = activeMatchupId === m.id;
                const label = getMatchupShortLabel(m, mode, lang);
                return (
                  <button
                    key={m.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => {
                      setActiveMatchupId(m.id);
                      setEvidenceFilterHint({});
                    }}
                    className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full px-4 py-2 text-[13px] font-medium transition-all ${
                      active
                        ? 'bg-[var(--apple-ink-1)] text-[var(--apple-surface)] shadow-sm'
                        : 'bg-[var(--apple-surface)] text-[var(--apple-ink-2)] shadow-[var(--apple-shadow-card)] hover:text-[var(--apple-ink-1)]'
                    }`}
                  >
                    <span>{label}</span>
                    <span
                      className={`text-[12px] tabular-nums ${
                        active ? 'opacity-75' : 'text-[var(--apple-ink-3)]'
                      }`}
                    >
                      {formatInt(m.total_raw)}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Active View */}
        {manifestState === 'loading' ? (
          <EmptyState mode="loading" lang={lang} />
        ) : manifestState === 'error' ? (
          <EmptyState
            mode="error"
            lang={lang}
            message={
              isZh
                ? `无法读取 ./data/manifest.json（${manifestError}）。`
                : `Failed to load ./data/manifest.json (${manifestError}).`
            }
            onRetry={loadManifest}
          />
        ) : !manifest || manifest.matchups.length === 0 ? (
          <EmptyState mode="empty" lang={lang} />
        ) : matchupState === 'loading' || !summary || !evidence ? (
          matchupState === 'error' ? (
            <EmptyState
              mode="error"
              lang={lang}
              message={
                isZh
                  ? `案例「${activeMatchupId}」加载失败（${matchupError}）。`
                  : `Failed to load matchup "${activeMatchupId}" (${matchupError}).`
              }
              onRetry={() => loadMatchup(activeMatchupId)}
            />
          ) : (
            <EmptyState mode="loading" lang={lang} />
          )
        ) : (
          <>
            {activeTab === 'verdict' && (
              <VerdictView
                summary={summary}
                mode={mode}
                expMode={expMode}
                lang={lang}
                theme={theme}
                onSelectStat={handleSelectStat}
                onOpenEvidenceId={handleOpenEvidenceId}
                onNavigateEvidenceFilter={handleNavigateEvidenceFilter}
                onEnableEngineerMode={() => handleSetExpMode('engineer')}
              />
            )}

            {activeTab === 'evidence' && (
              <EvidenceView
                evidence={evidence}
                mode={mode}
                expMode={expMode}
                lang={lang}
                theme={theme}
                selectedRecordId={selectedRecord?.record_id ?? null}
                initialCategory={evidenceFilterHint.category}
                initialRationalPain={evidenceFilterHint.rationalPain}
                initialUnreplied={evidenceFilterHint.unreplied}
                onSelectRecord={(rec) => setSelectedRecord(rec)}
              />
            )}

            {activeTab === 'tickets' && (
              <TicketsView
                tickets={summary.tickets}
                statsRegistry={summary.stats_registry}
                mode={mode}
                expMode={expMode}
                lang={lang}
                onSelectStat={handleSelectStat}
                onOpenEvidenceId={handleOpenEvidenceId}
              />
            )}

            {activeTab === 'audit' &&
              (evalReport ? (
                <AuditView
                  report={evalReport}
                  dataHealth={summary.data_health}
                  knownLimitations={summary.known_limitations}
                  knownLimitationsZh={summary.known_limitations_zh}
                  knownLimitationsEn={summary.known_limitations_en}
                  mode={mode}
                  expMode={expMode}
                  lang={lang}
                  theme={theme}
                />
              ) : (
                <EmptyState
                  mode="empty"
                  lang={lang}
                  message={
                    isZh
                      ? '尚未生成 eval_report.json，运行本地评测脚本后即可查看消融对比与混淆矩阵。'
                      : 'eval_report.json has not been compiled yet.'
                  }
                />
              ))}
          </>
        )}
      </main>

      {/* Quiet Footer */}
      <footer className="border-t border-[var(--apple-hairline)]">
        <div className="mx-auto flex max-w-[1120px] flex-wrap items-center justify-between gap-3 px-4 py-6 text-[12px] text-[var(--apple-ink-3)] sm:px-6">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="font-semibold text-[var(--apple-ink-2)]">ShipDiff</span>
            <span>
              {isZh
                ? '只读静态研究工作台 · 默认脱敏学术视角'
                : 'Read-only static workbench · Neutral by default'}
            </span>
            {expMode === 'engineer' && summary && (
              <span className="font-mono tabular-nums">
                corpus:{shortHash(summary.corpus_sha256, 10)} · {summary.taxonomy_version}
              </span>
            )}
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setScopeOpen(true)}
              className="text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]"
            >
              {isZh ? '数据口径与视角' : 'Scope & perspective'}
            </button>
            <button
              type="button"
              onClick={() => setInspectorOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full bg-[var(--apple-surface)] px-3 py-1 text-[12px] font-medium text-[var(--apple-ink-2)] shadow-sm transition-colors hover:text-[var(--apple-ink-1)]"
            >
              <span>{isZh ? 'SQL 溯源' : 'SQL Inspector'}</span>
              <span className="desktop-shortcut text-[var(--apple-ink-3)]">~</span>
            </button>
          </div>
        </div>
      </footer>

      {/* Floating Overlays */}
      <CommandPalette
        open={searchOpen}
        onOpenChange={setSearchOpen}
        records={evidence?.records ?? []}
        mode={mode}
        lang={lang}
        expMode={expMode}
        onSelectRecord={(rec) => setSelectedRecord(rec)}
      />

      <DataScopeModal
        open={scopeOpen}
        onClose={() => setScopeOpen(false)}
        rows={summary?.data_health ?? []}
        knownLimitations={summary?.known_limitations ?? []}
        knownLimitationsZh={summary?.known_limitations_zh}
        knownLimitationsEn={summary?.known_limitations_en}
        mode={mode}
        onSetMode={handleSetViewMode}
        lang={lang}
        expMode={expMode}
        taxonomyVersion={taxonomyVersion}
      />

      <EvidenceDrawer
        record={selectedRecord}
        onClose={() => setSelectedRecord(null)}
        mode={mode}
        lang={lang}
        expMode={expMode}
      />

      <InspectorDrawer
        open={inspectorOpen}
        onClose={() => setInspectorOpen(false)}
        summary={summary}
        focusedStatId={focusedStatId}
        sqlSamples={evalReport?.sql_provenance_samples}
        lang={lang}
        mode={mode}
      />
    </div>
  );
}
