import { Database, RefreshCw } from 'lucide-react';
import type { UiLang } from '../types/shipdiff';

interface EmptyStateProps {
  mode: 'loading' | 'error' | 'empty';
  message?: string;
  onRetry?: () => void;
  lang?: UiLang;
}

export function EmptyState({ mode, message, onRetry, lang = 'zh' }: EmptyStateProps) {
  const isZh = lang === 'zh';

  if (mode === 'loading') {
    return (
      <div className="space-y-6 py-4" aria-busy="true" aria-label={isZh ? '正在加载数据' : 'Loading data'}>
        <div className="apple-card-hero h-[260px] w-full animate-pulse" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="apple-card h-[108px] animate-pulse" />
          <div className="apple-card h-[108px] animate-pulse" />
          <div className="apple-card h-[108px] animate-pulse" />
        </div>
        <div className="apple-card h-[240px] w-full animate-pulse" />
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-[560px] flex-col items-center justify-center px-6 py-20 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-[var(--apple-surface)] shadow-[var(--apple-shadow-card)]">
        <Database className="h-6 w-6 text-[var(--apple-ink-2)]" />
      </div>
      <h2 className="text-[19px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
        {mode === 'error'
          ? isZh
            ? '暂时无法读取数据包'
            : 'Data bundle unavailable'
          : isZh
          ? '尚未找到已编译的案例数据'
          : 'No compiled matchups found'}
      </h2>
      <p className="mt-2 text-[14px] leading-relaxed text-[var(--apple-ink-2)]">
        {message ||
          (isZh
            ? 'ShipDiff 仅展示真实编译生成的本地静态数据，不包含任何演示假数据。'
            : 'ShipDiff renders strictly from compiled real datasets in ./data/manifest.json with zero synthetic fallbacks.')}
      </p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-6 inline-flex h-10 items-center gap-2 rounded-full bg-[var(--apple-blue)] px-5 text-[14px] font-medium text-white transition-colors hover:bg-[var(--apple-blue-hover)]"
        >
          <RefreshCw className="h-4 w-4" />
          <span>{isZh ? '重新加载' : 'Retry'}</span>
        </button>
      )}
    </div>
  );
}
