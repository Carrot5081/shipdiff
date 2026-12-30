import { useCallback, useEffect, useRef, useState } from 'react';
import { MonitorPlay, Moon, Sun, AlertCircle, RotateCcw } from 'lucide-react';
import type {
  CitationV3,
  LoadedV3Bundle,
  MetricV3,
  V3ExpMode,
  V3Lang,
  V3TabId,
  V3Theme,
} from './v3/types';
import { loadV3Bundle } from './v3/dataLoaderV3';
import { StoryView } from './v3/components/StoryView';
import { ReviewConclusionView } from './v3/components/ReviewConclusionView';
import { EvidenceExplorerV3 } from './v3/components/EvidenceExplorerV3';
import { AuditArchiveView } from './v3/components/AuditArchiveView';
import { CitationDetailDrawer, SqlInspectorDrawer } from './v3/components/DrawersV3';

function getInitialParam(key: string): string | null {
  try {
    return new URLSearchParams(window.location.search).get(key);
  } catch {
    return null;
  }
}

export default function App() {
  const [activeTab, setActiveTab] = useState<V3TabId>('story');
  const [lang, setLang] = useState<V3Lang>(() => (getInitialParam('lang') === 'en' ? 'en' : 'zh'));
  const [expMode, setExpMode] = useState<V3ExpMode>(() =>
    getInitialParam('mode') === 'engineer' ? 'engineer' : 'reader'
  );
  const [presentMode, setPresentMode] = useState<boolean>(() => getInitialParam('present') === '1');
  const [theme, setTheme] = useState<V3Theme>(() => {
    try {
      return localStorage.getItem('shipdiff_theme') === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });

  // Anti-bleed request generation guard (G09): errors take precedence, stale responses NEVER land!
  const requestGenRef = useRef(0);
  const [loadState, setLoadState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [loadError, setLoadError] = useState<string>('');
  const [bundle, setBundle] = useState<LoadedV3Bundle | null>(null);

  const [selectedCitation, setSelectedCitation] = useState<CitationV3 | null>(null);
  const [inspectedMetric, setInspectedMetric] = useState<MetricV3 | null>(null);

  const isZh = lang === 'zh';

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    try {
      localStorage.setItem('shipdiff_theme', theme);
    } catch {
      // ignore
    }
  }, [theme]);

  useEffect(() => {
    document.documentElement.classList.toggle('present-mode', presentMode);
  }, [presentMode]);

  const fetchAll = useCallback(() => {
    const gen = ++requestGenRef.current;
    const controller = new AbortController();
    setLoadState('loading');
    setLoadError('');
    setSelectedCitation(null);
    setInspectedMetric(null);

    loadV3Bundle(controller.signal)
      .then((loaded) => {
        if (gen !== requestGenRef.current) return;
        setBundle(loaded);
        setLoadState('ready');
      })
      .catch((err: unknown) => {
        if (gen !== requestGenRef.current) return;
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setBundle(null); // Clear stale data strictly on error (G09)
        setLoadError(err instanceof Error ? err.message : String(err));
        setLoadState('error');
      });

    return () => controller.abort();
  }, []);

  useEffect(() => {
    return fetchAll();
  }, [fetchAll]);

  // Keyboard shortcut `~` toggles Engineer Mode on desktop
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)) return;
      if (e.key === '`' || e.key === '~') {
        e.preventDefault();
        setExpMode((m) => (m === 'reader' ? 'engineer' : 'reader'));
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const isPublicSafe = bundle?.manifest.visibility === 'public_safe';

  const tabs: { id: V3TabId; zh: string; en: string }[] = [
    { id: 'story', zh: '版本复盘', en: 'Version Story' },
    { id: 'review', zh: '复查结论', en: 'Review Agent' },
    { id: 'evidence', zh: '证据原声', en: 'Evidence' },
    { id: 'audit', zh: '审计排雷', en: 'Audit & Canary' },
  ];

  return (
    <div className="min-h-[100dvh] flex flex-col bg-[var(--apple-canvas)] text-[var(--apple-ink-1)]">
      {/* 56px Sticky Apple Frosted-Glass TopBar */}
      <header className="apple-glass-nav sticky top-0 z-40">
        <div className="max-w-[1120px] mx-auto px-4 sm:px-6 min-h-[56px] py-2 flex flex-wrap items-center justify-between gap-3">
          {/* Brand Mark */}
          <div className="flex items-center gap-2.5 shrink-0">
            <span className="w-7 h-7 rounded-lg bg-[var(--apple-blue)] text-white inline-flex items-center justify-center font-bold text-xs shadow-xs">
              SD
            </span>
            <span className="font-semibold tracking-tight text-sm text-[var(--apple-ink-1)]">
              ShipDiff
            </span>
            <span className="hidden sm:inline text-xs px-2 py-0.5 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)]">
              V3
            </span>
          </div>

          {/* Center Apple Segmented Navigation */}
          <nav
            aria-label={isZh ? '主导航' : 'Primary Navigation'}
            className="flex items-center gap-1 p-1 rounded-full bg-[var(--apple-surface-subtle)] overflow-x-auto no-scrollbar max-w-full"
          >
            {tabs.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-3 py-1 rounded-full text-xs font-medium whitespace-nowrap cursor-pointer transition-colors ${
                    active
                      ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-xs'
                      : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
                  }`}
                >
                  {isZh ? tab.zh : tab.en}
                </button>
              );
            })}
          </nav>

          {/* Right Controls: Reader/Engineer + 720p Present Mode + Lang + Theme */}
          <div className="flex items-center gap-1.5 shrink-0">
            <div className="inline-flex rounded-full p-0.5 bg-[var(--apple-surface-subtle)] text-xs">
              <button
                type="button"
                onClick={() => setExpMode('reader')}
                className={`px-2.5 py-1 rounded-full font-medium cursor-pointer ${
                  expMode === 'reader'
                    ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-xs'
                    : 'text-[var(--apple-ink-2)]'
                }`}
              >
                {isZh ? '简洁阅读' : 'Reader'}
              </button>
              <button
                type="button"
                onClick={() => setExpMode('engineer')}
                className={`px-2.5 py-1 rounded-full font-medium cursor-pointer ${
                  expMode === 'engineer'
                    ? 'bg-[var(--apple-blue)] text-white'
                    : 'text-[var(--apple-ink-2)]'
                }`}
              >
                {isZh ? '工程师模式' : 'Engineer'}
              </button>
            </div>

            <button
              type="button"
              onClick={() => setPresentMode((v) => !v)}
              title={isZh ? '720p 视频面试演示模式（放大字号、高对比、去毛玻璃）' : '720p Screen-Share Presentation Mode'}
              className={`hidden md:inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full text-xs font-medium cursor-pointer ${
                presentMode
                  ? 'bg-[var(--apple-blue)] text-white'
                  : 'bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
              }`}
            >
              <MonitorPlay className="w-3.5 h-3.5" />
              <span>{isZh ? '演示模式' : 'Present'}</span>
            </button>

            <button
              type="button"
              onClick={() => setLang((l) => (l === 'zh' ? 'en' : 'zh'))}
              className="px-2.5 py-1.5 rounded-full text-xs font-medium bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)] cursor-pointer"
            >
              {isZh ? 'EN' : '中'}
            </button>

            <button
              type="button"
              onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
              aria-label={isZh ? '切换深浅色' : 'Toggle theme'}
              className="p-1.5 rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)] cursor-pointer"
            >
              {theme === 'light' ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
            </button>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="flex-1 w-full max-w-[1120px] mx-auto px-4 sm:px-6 py-7 sm:py-9">
        {loadState === 'error' ? (
          <div className="apple-card p-10 text-center space-y-4 max-w-lg mx-auto">
            <AlertCircle className="w-8 h-8 mx-auto text-[var(--apple-red)]" />
            <h2 className="text-lg font-semibold text-[var(--apple-ink-1)]">
              {isZh ? '快照加载失败（已清空旧数据防串案）' : 'Failed to Load Snapshot (Stale State Cleared)'}
            </h2>
            <p className="text-xs font-mono text-[var(--apple-ink-2)]">{loadError}</p>
            <button
              type="button"
              onClick={() => fetchAll()}
              className="inline-flex items-center gap-1.5 px-5 py-2 rounded-full text-sm font-medium bg-[var(--apple-blue)] text-white cursor-pointer"
            >
              <RotateCcw className="w-4 h-4" />
              <span>{isZh ? '重试加载' : 'Retry'}</span>
            </button>
          </div>
        ) : loadState === 'loading' || !bundle ? (
          <div className="apple-card p-12 text-center text-sm text-[var(--apple-ink-2)]">
            {isZh ? '正在校验快照摘要与版本清单…' : 'Verifying snapshot manifest…'}
          </div>
        ) : (
          <>
            {/* Preserve tab state via CSS visibility (zero unmount/rebuild lag!) */}
            <div className={activeTab === 'story' ? 'block' : 'hidden'}>
              <StoryView
                report={bundle.primaryReport}
                replayEvents={bundle.replayEvents}
                lang={lang}
                expMode={expMode}
                isPublicSafe={isPublicSafe}
                onInspectMetric={(m) => setInspectedMetric(m)}
                onSelectCitation={(c) => setSelectedCitation(c)}
                onGoToReview={() => setActiveTab('review')}
              />
            </div>

            <div className={activeTab === 'review' ? 'block' : 'hidden'}>
              <ReviewConclusionView
                report={bundle.primaryReport}
                presets={bundle.reviewPresets}
                lang={lang}
                onSelectCitation={(c) => setSelectedCitation(c)}
              />
            </div>

            <div className={activeTab === 'evidence' ? 'block' : 'hidden'}>
              <EvidenceExplorerV3
                report={bundle.primaryReport}
                lang={lang}
                isPublicSafe={isPublicSafe}
                onSelectCitation={(c) => setSelectedCitation(c)}
              />
            </div>

            <div className={activeTab === 'audit' ? 'block' : 'hidden'}>
              <AuditArchiveView
                canary={bundle.canaryTestRun}
                audit={bundle.historicalAudit}
                evalV3={bundle.evalV3}
                lang={lang}
                onSelectCitation={(c) => setSelectedCitation(c)}
              />
            </div>
          </>
        )}
      </main>

      {/* Honest Neutral Footer */}
      <footer className="max-w-[1120px] w-full mx-auto px-4 sm:px-6 py-6 border-t border-[var(--apple-hairline)] flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--apple-ink-3)]">
        <span>
          {isZh
            ? 'ShipDiff V3 · 个人公开数据研究演示，非官方观点 · 访客播放静态包时模型请求数为 0'
            : 'ShipDiff V3 · Personal public-data research demo (unofficial) · Zero visitor LLM requests'}
        </span>
        {bundle && (
          <span className="font-mono">
            {bundle.manifest.release_id} · {bundle.manifest.snapshot_id} · {bundle.manifest.visibility}
          </span>
        )}
      </footer>

      {/* Floating Drawers */}
      <CitationDetailDrawer
        citation={selectedCitation}
        lang={lang}
        expMode={expMode}
        isPublicSafe={isPublicSafe}
        onClose={() => setSelectedCitation(null)}
      />
      <SqlInspectorDrawer
        metric={inspectedMetric}
        lang={lang}
        onClose={() => setInspectedMetric(null)}
      />
    </div>
  );
}
