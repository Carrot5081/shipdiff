import { useState } from 'react';
import type { LoadedV3Bundle } from '../types';
import { CloseIcon } from './Icons';

interface InfoSheetsProps {
  sheet: 'about' | 'local' | null;
  bundle: LoadedV3Bundle | null;
  onClose: () => void;
}

const CLI_STEPS = [
  { label: '1. 环境健康与模型能力自检', cmd: 'uv run shipdiff doctor-v3' },
  {
    label: '2. 启动本机实时 HTTP/SSE 服务（仅监听 127.0.0.1:8787）',
    cmd: 'uv run shipdiff serve-v3 --port 8787',
  },
  { label: '3. 隔离 16 条新跑 + 跨模型家族双盲抽审', cmd: 'uv run shipdiff run-fresh-v3' },
  { label: '4. 命令行有界复查与本地只读 MCP 服务', cmd: 'uv run shipdiff review-v3\nuv run shipdiff mcp-v3' },
];

export function InfoSheets({ sheet, bundle, onClose }: InfoSheetsProps) {
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  if (!sheet) return null;

  const copyCmd = (cmd: string, idx: number) => {
    try {
      navigator.clipboard?.writeText(cmd);
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 1600);
    } catch {
      // ignore clipboard restrictions
    }
  };

  return (
    <div className="sheet-overlay" role="dialog" aria-modal="true">
      <div className="sheet-backdrop" onClick={onClose} />
      <article className="sheet-modal">
        <header className="sheet-head">
          <h2>{sheet === 'local' ? 'GitHub 开源 · 本机接入你的 AI' : '关于 ShipDiff V3'}</h2>
          <button
            type="button"
            className="icon-close light-close"
            onClick={onClose}
            aria-label="关闭面板"
          >
            <CloseIcon />
          </button>
        </header>

        <div className="sheet-body">
          {sheet === 'local' ? (
            <>
              <p style={{ marginTop: 0 }}>
                公网作品集模式完全离线运行，只回放 <strong>2026-12-30</strong>{' '}
                的真实公开快照与确定性重算，<strong>零 API Key、零游客模型费用</strong>。
              </p>
              <p>
                想在自己电脑或面试现场输入任意公司实时调研？启动本机开源服务后，刷新本页面顶部即会自动点亮绿灯{' '}
                <strong style={{ color: '#146c2e' }}>「本机实时引擎已连接」</strong>：
              </p>
              {CLI_STEPS.map((step, idx) => (
                <div key={step.label}>
                  <strong>{step.label}</strong>
                  <div className="sheet-cmd">
                    <pre style={{ margin: 0, whiteSpace: 'pre-wrap' }}>{step.cmd}</pre>
                    <button
                      type="button"
                      className="btn-ghost-pill"
                      style={{ padding: '4px 10px', fontSize: 12, flexShrink: 0 }}
                      onClick={() => copyCmd(step.cmd, idx)}
                    >
                      {copiedIdx === idx ? '已复制' : '复制'}
                    </button>
                  </div>
                </div>
              ))}
              <p style={{ fontSize: 12.5, color: '#6e6e73', marginBottom: 0 }}>
                安全边界：服务严格绑定本机回环地址 <code>127.0.0.1</code>，历史归档库始终以只读模式打开；任何 API Key 永不回传浏览器或写入日志。未配置 Key 时会诚实降级为确定性规则分类 + 原文逐字核验。
              </p>
            </>
          ) : (
            <>
              <p style={{ marginTop: 0 }}>
                <strong>ShipDiff V3</strong> 是一个竞品用户反馈与版本复盘工作台。它最重要的能力不是“让 AI 写出更漂亮的话”，而是
                <strong>帮团队拦住样本偏倚、误译、假引文和过度归因</strong>。
              </p>
              <ul style={{ paddingLeft: 20, margin: '12px 0' }}>
                <li style={{ marginBottom: 8 }}>
                  <strong>商业报告（默认）：</strong>100% 人话结论，3 秒看清为什么新版差评表面下降却不能急着庆功，支持筛选真实中英对照原评、把玩两态改版方案并当面追问复查。
                </li>
                <li style={{ marginBottom: 8 }}>
                  <strong>技术引擎盖（一键掀开）：</strong>深空玻璃 9 大交互实验室，完整展示时间窗断层、因果拦截器、逐字验钞、跨模型抽审守恒、只读工具复查轨迹、浏览器端重算核验与 52/52 实测测试账本。
                </li>
                <li>
                  <strong>双模式无缝切换：</strong>公网静态包零外部 CDN 零游客调用；本机启动 <code>serve-v3</code> 后自动升级为实时搜索候选与流式飞卡。
                </li>
              </ul>
              {bundle && (
                <p style={{ fontSize: 12.5, color: '#6e6e73', marginBottom: 0 }}>
                  快照日期：{bundle.manifest.cutoff_utc.slice(0, 10)} · 确定性计算耗时{' '}
                  {bundle.manifest.measured_compute_ms ?? bundle.manifest.real_duration_ms} ms ·{' '}
                  已核验 {bundle.integrity.filter((i) => i.verified === true).length}/{bundle.integrity.length} 份静态数据完整性
                </p>
              )}
            </>
          )}
        </div>
      </article>
    </div>
  );
}
