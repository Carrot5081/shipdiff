import { useState } from 'react';
import type { RedesignCardV3 } from '../types';

interface IosRedesignPrototypeProps {
  card: RedesignCardV3;
  theme?: 'light' | 'dark';
}

export function IosRedesignPrototype({ card, theme = 'light' }: IosRedesignPrototypeProps) {
  const [stateIdx, setStateIdx] = useState<0 | 1>(0);
  const [toast, setToast] = useState<string>('');

  const s1 = card.states[0];
  const s2 = card.states[1];

  const handleSwitch = (idx: 0 | 1) => {
    setStateIdx(idx);
    setToast('');
  };

  return (
    <div className={theme === 'dark' ? 'is-tech' : ''}>
      <div className="ios-proto-tabs" role="tablist" aria-label="改版弹窗状态切换">
        <button
          type="button"
          role="tab"
          aria-selected={stateIdx === 0}
          className={`ios-proto-tab${stateIdx === 0 ? ' is-on' : ''}`}
          onClick={() => handleSwitch(0)}
        >
          状态一：透明展示拦截原因
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={stateIdx === 1}
          className={`ios-proto-tab${stateIdx === 1 ? ' is-on' : ''}`}
          onClick={() => handleSwitch(1)}
        >
          状态二：3 条安全解决出口
        </button>
      </div>

      <div className="ios-mock">
        <div className="ios-mock-handle" />
        {stateIdx === 0 && s1 ? (
          <>
            <h4 className="ios-mock-title">{s1.headline_zh}</h4>
            {s1.account_summary_zh && (
              <div className="ios-mock-box">
                <div style={{ fontWeight: 650, color: '#1d1d1f', marginBottom: 4 }}>当前账号与会员权益</div>
                <div>{s1.account_summary_zh}</div>
              </div>
            )}
            <div className="ios-mock-box">
              <div style={{ fontWeight: 650, color: '#1d1d1f', marginBottom: 4 }}>系统检测到本次拦截原因</div>
              {(s1.blocker_items_zh ?? []).map((item) => (
                <div key={item} style={{ marginTop: 4 }}>
                  • {item}
                </div>
              ))}
            </div>
            <button
              type="button"
              className="ios-mock-btn is-primary is-center"
              onClick={() => handleSwitch(1)}
            >
              查看 3 条安全解决出口 →
            </button>
          </>
        ) : (
          s2 && (
            <>
              <h4 className="ios-mock-title">{s2.headline_zh}</h4>
              {(s2.actions_zh ?? []).map((act, i) => (
                <button
                  key={act.id}
                  type="button"
                  className={`ios-mock-btn${i === 0 ? ' is-primary' : ''}`}
                  onClick={() =>
                    setToast(`已模拟点击「${act.label}」· 仅原型演示，不会触发真实扣费或改动工程`)
                  }
                >
                  <div>{act.label}</div>
                  <div style={{ fontSize: 11.5, fontWeight: 400, opacity: 0.82, marginTop: 2 }}>
                    {act.when}
                  </div>
                </button>
              ))}
              {toast && <div className="ios-mock-toast">{toast}</div>}
              <button
                type="button"
                className="biz-link-btn"
                style={{ display: 'block', margin: '10px auto 0' }}
                onClick={() => handleSwitch(0)}
              >
                ← 返回查看拦截诊断
              </button>
            </>
          )
        )}
      </div>
    </div>
  );
}
