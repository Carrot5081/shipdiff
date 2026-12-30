import { Search, Sun, Moon } from 'lucide-react';
import type { ExperienceMode, TabId, ThemeMode, UiLang } from '../types/shipdiff';

interface TopBarProps {
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
  expMode: ExperienceMode;
  onSetExpMode: (mode: ExperienceMode) => void;
  lang: UiLang;
  onToggleLang: () => void;
  theme: ThemeMode;
  onToggleTheme: () => void;
  onOpenSearch: () => void;
}

const TABS: Array<{ id: TabId; zh: string; en: string }> = [
  { id: 'verdict', zh: '核心发现', en: 'Findings' },
  { id: 'evidence', zh: '用户原声', en: 'Voices' },
  { id: 'tickets', zh: '行动工单', en: 'Actions' },
  { id: 'audit', zh: '可信度审计', en: 'Trust & Eval' },
];

export function TopBar({
  activeTab,
  onSelectTab,
  expMode,
  onSetExpMode,
  lang,
  onToggleLang,
  theme,
  onToggleTheme,
  onOpenSearch,
}: TopBarProps) {
  const isZh = lang === 'zh';

  return (
    <header className="apple-glass-nav sticky top-0 z-40">
      <div className="mx-auto flex max-w-[1120px] flex-wrap items-center justify-between gap-x-3 gap-y-2 px-4 py-2.5 sm:px-6 lg:h-14 lg:flex-nowrap lg:py-0">
        {/* Left: Minimal ShipDiff mark + wordmark */}
        <button
          type="button"
          onClick={() => onSelectTab('verdict')}
          className="flex shrink-0 items-center gap-2 rounded-full py-1 pr-2 text-left transition-opacity hover:opacity-80"
        >
          <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
            className="shrink-0"
          >
            <rect width="24" height="24" rx="6" fill="var(--apple-blue)" />
            <line
              x1="6"
              y1="8.5"
              x2="13.5"
              y2="8.5"
              stroke="#FFFFFF"
              strokeOpacity="0.72"
              strokeWidth="2"
              strokeLinecap="round"
            />
            <line
              x1="6"
              y1="15.5"
              x2="18"
              y2="15.5"
              stroke="#FFFFFF"
              strokeWidth="2"
              strokeLinecap="round"
            />
            <circle cx="17.5" cy="8.5" r="2" fill="#FFFFFF" />
          </svg>
          <span className="text-[15px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
            ShipDiff
          </span>
        </button>

        {/* Center: Apple Capsule Segmented Nav */}
        <nav
          aria-label={isZh ? '主导航' : 'Primary navigation'}
          className="no-scrollbar order-3 flex w-full items-center gap-0.5 overflow-x-auto rounded-full bg-[var(--apple-surface-subtle)] p-1 lg:order-2 lg:w-auto"
        >
          {TABS.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onSelectTab(tab.id)}
                className={`min-h-[32px] flex-1 shrink-0 whitespace-nowrap rounded-full px-3.5 py-1 text-[13px] font-medium transition-all lg:flex-none ${
                  active
                    ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-sm'
                    : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
                }`}
              >
                {isZh ? tab.zh : tab.en}
              </button>
            );
          })}
        </nav>

        {/* Right: Search, Reader/Engineer Switch, Lang, Theme */}
        <div className="order-2 flex shrink-0 items-center gap-1.5 sm:gap-2 lg:order-3">
          <button
            type="button"
            onClick={onOpenSearch}
            aria-label={isZh ? '搜索用户原声' : 'Search voices'}
            className="inline-flex h-8 items-center gap-1.5 rounded-full bg-[var(--apple-surface-subtle)] px-2.5 text-[12px] font-medium text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
          >
            <Search className="h-3.5 w-3.5" />
            <span className="desktop-shortcut rounded bg-[var(--apple-surface)] px-1.5 py-0.5 text-[12px] leading-none text-[var(--apple-ink-3)]">
              ⌘K
            </span>
          </button>

          {/* Core Dual-Track Segmented Switch */}
          <div
            role="group"
            aria-label={isZh ? '切换阅读与工程师模式' : 'Toggle Reader or Engineer mode'}
            className="inline-flex items-center rounded-full bg-[var(--apple-surface-subtle)] p-0.5"
          >
            <button
              type="button"
              onClick={() => onSetExpMode('reader')}
              aria-pressed={expMode === 'reader'}
              className={`min-h-[28px] whitespace-nowrap rounded-full px-2.5 text-[12px] font-medium transition-all sm:px-3 ${
                expMode === 'reader'
                  ? 'bg-[var(--apple-surface)] text-[var(--apple-ink-1)] shadow-sm'
                  : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
              }`}
            >
              {isZh ? '简洁阅读' : 'Reader'}
            </button>
            <button
              type="button"
              onClick={() => onSetExpMode('engineer')}
              aria-pressed={expMode === 'engineer'}
              className={`min-h-[28px] whitespace-nowrap rounded-full px-2.5 text-[12px] font-medium transition-all sm:px-3 ${
                expMode === 'engineer'
                  ? 'bg-[var(--apple-blue)] text-white shadow-sm'
                  : 'text-[var(--apple-ink-2)] hover:text-[var(--apple-ink-1)]'
              }`}
            >
              {isZh ? '工程师模式' : 'Engineer'}
            </button>
          </div>

          <button
            type="button"
            onClick={onToggleLang}
            aria-label={isZh ? 'Switch to English' : '切换为中文'}
            className="inline-flex h-8 min-w-[40px] items-center justify-center rounded-full bg-[var(--apple-surface-subtle)] px-2.5 text-[12px] font-medium text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
          >
            {isZh ? 'EN' : '中'}
          </button>

          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={
              theme === 'light'
                ? isZh
                  ? '切换到深色模式'
                  : 'Switch to dark mode'
                : isZh
                ? '切换到浅色模式'
                : 'Switch to light mode'
            }
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] transition-colors hover:text-[var(--apple-ink-1)]"
          >
            {theme === 'light' ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
          </button>
        </div>
      </div>
    </header>
  );
}
