import type { BattleId, DashLayer, LoadedV3Bundle } from '../types';
import { AppleIcon, ChevronLeftIcon, GitHubIcon, MonitorIcon } from './Icons';

interface DashboardShellProps {
  battleId: BattleId;
  title: string;
  subtitle: string;
  layer: DashLayer;
  presentMode: boolean;
  bundle: LoadedV3Bundle;
  onChangeLayer: (layer: DashLayer) => void;
  onTogglePresent: () => void;
  onNewRun: () => void;
  onOpenLocal: () => void;
  children: React.ReactNode;
}

export function DashboardShell({
  battleId,
  title,
  subtitle,
  layer,
  presentMode,
  bundle,
  onChangeLayer,
  onTogglePresent,
  onNewRun,
  onOpenLocal,
  children,
}: DashboardShellProps) {
  const modeClass = layer === 'tech' ? 'is-tech' : 'is-business';

  return (
    <main className={`sd-view view-dashboard ${modeClass}`}>
      <header className={`dash-header ${modeClass}`}>
        <div className="dash-header-left">
          <button type="button" className="dash-back" onClick={onNewRun}>
            <ChevronLeftIcon size={16} />
            <span>新调研</span>
          </button>
          <div className="dash-title-wrap">
            <div className="dash-title">{title}</div>
            <div className="dash-meta">{subtitle}</div>
          </div>
        </div>

        {/* Center Dual-Layer Switch */}
        <div className="layer-switch" role="tablist" aria-label="视图切换">
          <button
            type="button"
            role="tab"
            aria-selected={layer === 'business'}
            className={`layer-switch-btn${layer === 'business' ? ' is-active' : ''}`}
            onClick={() => onChangeLayer('business')}
          >
            <span>📊 商业报告</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={layer === 'tech'}
            className={`layer-switch-btn${layer === 'tech' ? ' is-active' : ''}`}
            onClick={() => onChangeLayer('tech')}
          >
            <span>⚙️ 技术引擎盖</span>
          </button>
        </div>

        <div className="dash-header-right">
          {layer === 'tech' && battleId === 'filmora' && (
            <div
              className="dash-apple-pill"
              title="App Store 侧翼数据不混入 Google Play 版本切片主口径"
            >
              <AppleIcon size={13} />
              <span>418</span>
              <span className="pill-note">
                侧翼已隔离 · {bundle.manifest.measured_compute_ms ?? bundle.manifest.real_duration_ms}ms
              </span>
            </div>
          )}

          <button
            type="button"
            className={`dash-pill-btn${presentMode ? ' is-on' : ''}`}
            title="720p 屏幕共享大字高对比演示模式"
            onClick={onTogglePresent}
          >
            <MonitorIcon size={14} />
            <span>{presentMode ? '大字中' : '720p 演示'}</span>
          </button>

          <button
            type="button"
            className={`dash-pill-btn ${layer === 'tech' ? 'is-accent-tech' : 'is-accent-biz'}`}
            onClick={onOpenLocal}
          >
            <GitHubIcon size={14} />
            <span>GitHub 开源</span>
          </button>
        </div>
      </header>

      {children}
    </main>
  );
}
