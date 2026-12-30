import type { ExperienceMode, ThemeMode, UiLang, ViewMode } from '../types/shipdiff';

export const FORBIDDEN_ATTACK_SLANG = [
  '崩盘',
  '背刺',
  '挖角',
  '吊打',
  '割韭菜',
  '垃圾软件',
  '骗子',
  '完蛋',
  '血亏',
  '暴雷',
] as const;

export function getInitialViewMode(search?: string): ViewMode {
  const raw = search ?? (typeof window !== 'undefined' ? window.location.search : '');
  const params = new URLSearchParams(raw);
  const view = params.get('view');
  if (view === 'full' || view === 'real') return 'real';
  return 'neutral';
}

export function syncViewModeToUrl(mode: ViewMode): void {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  if (mode === 'real') {
    url.searchParams.set('view', 'full');
  } else {
    url.searchParams.delete('view');
  }
  window.history.replaceState({}, '', url.toString());
}

export function getInitialExperienceMode(search?: string): ExperienceMode {
  const raw = search ?? (typeof window !== 'undefined' ? window.location.search : '');
  const params = new URLSearchParams(raw);
  if (params.get('mode') === 'engineer') return 'engineer';
  return 'reader';
}

export function syncExperienceModeToUrl(expMode: ExperienceMode): void {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  if (expMode === 'engineer') {
    url.searchParams.set('mode', 'engineer');
  } else {
    url.searchParams.delete('mode');
  }
  window.history.replaceState({}, '', url.toString());
}

export function getInitialLang(): UiLang {
  if (typeof window === 'undefined') return 'zh';
  try {
    const saved = window.localStorage.getItem('shipdiff_lang');
    if (saved === 'en' || saved === 'zh') return saved;
  } catch {
    // ignore storage access errors
  }
  return 'zh';
}

export function persistLang(lang: UiLang): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem('shipdiff_lang', lang);
  } catch {
    // ignore storage access errors
  }
}

export function getInitialTheme(): ThemeMode {
  if (typeof window === 'undefined') return 'light';
  try {
    const saved = window.localStorage.getItem('shipdiff_theme');
    if (saved === 'dark' || saved === 'light') return saved;
  } catch {
    // ignore storage access errors
  }
  return 'light';
}

export function applyTheme(theme: ThemeMode): void {
  if (typeof document === 'undefined') return;
  document.documentElement.classList.toggle('dark', theme === 'dark');
  try {
    window.localStorage.setItem('shipdiff_theme', theme);
  } catch {
    // ignore storage access errors
  }
}

export function pickLocalizedLabel(
  mode: ViewMode,
  neutralText: string,
  realText: string
): string {
  return mode === 'real' ? realText : neutralText;
}

export function pickBilingualText(
  lang: UiLang,
  zh?: string | null,
  en?: string | null,
  fallback = ''
): string {
  if (lang === 'zh') return zh || en || fallback;
  return en || zh || fallback;
}

export function findAttackSlang(text: string): string[] {
  return FORBIDDEN_ATTACK_SLANG.filter((term) => text.includes(term));
}
