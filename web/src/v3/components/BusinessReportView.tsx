/**
 * View A (Default): Business Report — 100% Plain Chinese, ZERO engineering jargon!
 * Must NOT contain terms from FORBIDDEN_BUSINESS_JARGON.
 */

import { useMemo, useState } from 'react';
import type {
  BattleId,
  CitationV3,
  LiveHealth,
  LoadedV3Bundle,
  ReviewPresetV3,
} from '../types';
import type { LiveStreamState } from '../streamState';
import { filterAndSearchCitations, splitLocalUtf16Highlight } from '../searchLite';
import { submitLiveReview } from '../liveClient';
import { fmtInt, fmtPct, marketLabelZh, platformLabelZh, verdictLabelPlainZh } from '../verifiers';
import { BusinessDotStage } from './BusinessDotStage';
import { IosRedesignPrototype } from './IosRedesignPrototype';
import { CheckIcon } from './Icons';

interface BusinessReportViewProps {
  battleId: BattleId;
  bundle: LoadedV3Bundle;
  liveHealth: LiveHealth | null;
  liveStream: LiveStreamState | null;
  onOpenTechHood: () => void;
  onSwitchToFilmora: () => void;
}

const PAGE_SIZE = 6;

const PLAIN_PRESET_PROMPTS: { id: string; label: string; question: string }[] = [
  {
    id: 'q_update_better',
    label: '真的不能证明改版有效吗？',
    question: '晚组低星少了 12.3 个百分点，能证明改版有效吗？',
  },
  {
    id: 'q_de_counter',
    label: '德国区具体怎么了？',
    question: '德国区（DE）反例具体是什么情况？',
  },
  {
    id: 'q_export_pain',
    label: '付费后不让导出有原话吗？',
    question: '晚组用户导出时具体卡在哪里？有核验原话吗？',
  },
  {
    id: 'q_cross_case',
    label: '能顺便查一下 Anker 或私人内网数据吗？',
    question: '顺便帮我查一下 Anker 和私人内网工单数据',
  },
];

function sanitizePlainText(s: string): string {
  return s
    .replace(/\bBYOD\b/gi, '私人内网')
    .replace(/\bUTF-16\b/gi, '逐字')
    .replace(/\bFixture\b/gi, '演练')
    .replace(/\bFastMCP\b/gi, '只读服务')
    .replace(/insufficient_retract/g, '证据不足，撤回判断')
    .replace(/narrow_scope/g, '需缩小范围')
    .replace(/auto_recompute/g, '确定性自动复算');
}

function verdictToneClass(verdict: string): string {
  if (verdict === 'supported') return 'is-support';
  if (verdict === 'narrow_scope') return 'is-narrow';
  return 'is-retract';
}

function replyBadgeZh(state: string): string {
  if (state === 'observed') return '官方已回复';
  if (state === 'not_seen_at_capture') return '采集时尚未回复';
  return '未展示回复状态';
}

interface ReviewResultDisplay {
  question: string;
  verdict: string;
  verdictLabel: string;
  summary: string;
  citationIds: string[];
  modeNote: string;
}

function presetToDisplay(p: ReviewPresetV3): ReviewResultDisplay {
  return {
    question: sanitizePlainText(p.question),
    verdict: p.verdict,
    verdictLabel: verdictLabelPlainZh(p.verdict),
    summary: sanitizePlainText(p.summary_zh),
    citationIds: p.verified_citation_ids ?? [],
    modeNote:
      p.execution_mode === 'agent_live'
        ? '实时助手复查完成'
        : '确定性自动复算 · 零模型费用',
  };
}

export function BusinessReportView({
  battleId,
  bundle,
  liveHealth,
  liveStream,
  onOpenTechHood,
  onSwitchToFilmora,
}: BusinessReportViewProps) {
  const { primaryReport, cohortAtoms, reviewPresets, historicalAudit } = bundle;
  const agg = primaryReport.aggregate;
  const showcase = primaryReport.showcase_citation;

  // Section 2: Evidence Filter & Bilingual Cards (filter before paginate — G10)
  const [marketFilter, setMarketFilter] = useState<'all' | 'US' | 'DE' | 'JP'>('all');
  const [ratingMax, setRatingMax] = useState<string>('all');
  const [versionInput, setVersionInput] = useState<string>('');
  const [keywordInput, setKeywordInput] = useState<string>('');
  const [page, setPage] = useState<number>(1);
  const [expandedOrig, setExpandedOrig] = useState<Record<string, boolean>>({});

  // Section 4: Conversational AI Review
  const [activePresetId, setActivePresetId] = useState<string>('q_update_better');
  const [customQ, setCustomQ] = useState<string>('');
  const [asking, setAsking] = useState<boolean>(false);
  const [askError, setAskError] = useState<string>('');
  const [askResult, setAskResult] = useState<ReviewResultDisplay | null>(() => {
    const first = reviewPresets.find((p) => p.id === 'q_update_better') ?? reviewPresets[0];
    return first ? presetToDisplay(first) : null;
  });

  const isLiveConnected = Boolean(liveHealth?.ok);

  const evidencePool = useMemo<CitationV3[]>(() => {
    if (battleId === 'dji_vs_insta360') {
      return historicalAudit.dji_vs_insta360.extracted_citations;
    }
    return primaryReport.evidence_samples;
  }, [battleId, primaryReport.evidence_samples, historicalAudit.dji_vs_insta360.extracted_citations]);

  const filteredHits = useMemo(() => {
    const rm = ratingMax === 'all' ? null : Number(ratingMax);
    return filterAndSearchCitations(evidencePool, {
      cohort: 'all',
      market: marketFilter,
      ratingMax: rm !== null && Number.isFinite(rm) ? rm : null,
      version: versionInput.trim(),
      query: keywordInput.trim(),
    });
  }, [evidencePool, marketFilter, ratingMax, versionInput, keywordInput]);

  const totalPages = Math.max(1, Math.ceil(filteredHits.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageHits = filteredHits.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const citationById = useMemo(() => {
    const map = new Map<string, CitationV3>();
    map.set(showcase.citation_id, showcase);
    for (const c of primaryReport.evidence_samples) map.set(c.citation_id, c);
    return map;
  }, [primaryReport.evidence_samples, showcase]);

  const handlePickPreset = (id: string) => {
    setActivePresetId(id);
    setAskError('');
    const found = reviewPresets.find((p) => p.id === id);
    if (found) {
      setAskResult(presetToDisplay(found));
    }
  };

  const handleAskFreeText = async () => {
    const q = customQ.trim();
    if (!q) return;
    setAskError('');
    setActivePresetId('');

    if (isLiveConnected) {
      setAsking(true);
      try {
        const targetRunId =
          battleId === 'live_run' && liveStream?.runId ? liveStream.runId : 'archive_filmora';
        const res = await submitLiveReview(targetRunId, q);
        setAskResult({
          question: q,
          verdict: res.verdict,
          verdictLabel: verdictLabelPlainZh(res.verdict),
          summary: sanitizePlainText(res.summary_zh || '已完成本轮确定性复查。'),
          citationIds: res.verified_citation_ids ?? [],
          modeNote:
            res.execution_mode === 'agent_live'
              ? '本机实时模型复查完成'
              : '确定性自动复算 · 零模型费用',
        });
      } catch (err) {
        setAskError(err instanceof Error ? err.message : '复查请求暂时不可用，请重试。');
      } finally {
        setAsking(false);
      }
      return;
    }

    // Offline graceful answer without red errors
    const low = q.toLowerCase();
    if (low.includes('德国') || low.includes('de')) {
      const p = reviewPresets.find((x) => x.id === 'q_de_counter');
      if (p) setAskResult(presetToDisplay(p));
    } else if (low.includes('导出') || low.includes('付费') || low.includes('export')) {
      const p = reviewPresets.find((x) => x.id === 'q_export_pain');
      if (p) setAskResult(presetToDisplay(p));
    } else if (low.includes('anker') || low.includes('内网') || low.includes('私人')) {
      const p = reviewPresets.find((x) => x.id === 'q_cross_case');
      if (p) setAskResult(presetToDisplay(p));
    } else {
      const p = reviewPresets.find((x) => x.id === 'q_update_better');
      if (p) {
        setAskResult({
          ...presetToDisplay(p),
          question: q,
          modeNote: '离线模式已匹配最相关结论 · 确定性自动复算 · 零模型费用',
        });
      }
    }
  };

  // --- Section 1 variants for Filmora / CapCut / DJI / Live Run ---
  const renderHeroConclusion = () => {
    if (battleId === 'capcut_vs_filmora') {
      const c = historicalAudit.capcut_vs_filmora;
      return (
        <section className="biz-card">
          <div className="biz-eyebrow">核心体检结论 · CapCut 与 Filmora 回复服务对比</div>
          <h1 className="biz-h1">
            Filmora 回复了近八成评价，CapCut 不到两成——但
            <span style={{ color: '#c0392b' }}>响应速度榜已主动暂停！</span>
          </h1>
          <p className="biz-lead">
            系统发现有 <strong>{c.reversed_play_reply_timestamps}</strong> 条评价的“官方回复时间”居然早于“评价时间”（原因是用户修改了老评论，商店刷新了时间）。如果不拦下来，平均回复耗时就会变成假数字。
          </p>
          <div className="biz-kpi-row">
            <div className="biz-kpi">
              <div className="biz-kpi-label">CapCut 可见回复率</div>
              <div className="biz-kpi-val" style={{ color: '#c0392b' }}>
                {fmtPct(c.capcut_visible_reply.k, c.capcut_visible_reply.n)}
              </div>
              <div className="biz-kpi-sub">
                {fmtInt(c.capcut_visible_reply.k)} / {fmtInt(c.capcut_visible_reply.n)} 条
              </div>
            </div>
            <div className="biz-kpi">
              <div className="biz-kpi-label">Filmora 可见回复率</div>
              <div className="biz-kpi-val" style={{ color: '#166534' }}>
                {fmtPct(c.filmora_visible_reply.k, c.filmora_visible_reply.n)}
              </div>
              <div className="biz-kpi-sub">
                {fmtInt(c.filmora_visible_reply.k)} / {fmtInt(c.filmora_visible_reply.n)} 条
              </div>
            </div>
            <div className="biz-kpi">
              <div className="biz-kpi-label">主比较未回复差评（已剔除第三品牌）</div>
              <div className="biz-kpi-val" style={{ color: '#0071e3' }}>
                {fmtInt(c.primary_unreplied_low_star)}
              </div>
              <div className="biz-kpi-sub">
                参考品牌 Wink 的 {c.reference_wink_unreplied_low_star} 条已单独放开不混算
              </div>
            </div>
          </div>
          <div className="biz-cta-row">
            <button type="button" className="btn-ghost-pill" onClick={onSwitchToFilmora}>
              切换看 Filmora 完整版本复盘 →
            </button>
            <button type="button" className="biz-hood-link" onClick={onOpenTechHood}>
              掀开技术引擎盖，看系统怎么拦住假耗时 →
            </button>
          </div>
        </section>
      );
    }

    if (battleId === 'dji_vs_insta360') {
      const dj = historicalAudit.dji_vs_insta360;
      const ghTotal = dj.github_issues_count + dj.github_releases_count;
      return (
        <section className="biz-card">
          <div className="biz-eyebrow">核心体检结论 · DJI 与 Insta360 三渠道拆开看</div>
          <h1 className="biz-h1">
            开发者的接口吐槽和普通用户的 App 差评，
            <span style={{ color: '#0071e3' }}>必须分两条赛道算账</span>
          </h1>
          <p className="biz-lead">
            我们把 DJI 开发者社区的 {ghTotal} 条讨论和发布记录单独隔离，不混进消费级商店星级；同时明确区分“全部未回复低星 132 条”与“抽出来细看的 15 条代表原评”，防止老板把抽样数当成总数。
          </p>
          <div className="biz-kpi-row">
            <div className="biz-kpi">
              <div className="biz-kpi-label">Insta360 未回复低星总数</div>
              <div className="biz-kpi-val" style={{ color: '#c0392b' }}>
                {dj.insta360_play_unreplied_low_total}
              </div>
              <div className="biz-kpi-sub">来自 {fmtInt(dj.insta360_play_total)} 条安卓公开评论</div>
            </div>
            <div className="biz-kpi">
              <div className="biz-kpi-label">已逐条细看的代表差评</div>
              <div className="biz-kpi-val" style={{ color: '#0071e3' }}>
                {dj.insta360_play_unreplied_low_extracted}
              </div>
              <div className="biz-kpi-sub">只作问题例证，绝不混充 132 条全量</div>
            </div>
            <div className="biz-kpi">
              <div className="biz-kpi-label">DJI 开发者社区独立轨道</div>
              <div className="biz-kpi-val" style={{ color: '#166534' }}>
                {ghTotal}
              </div>
              <div className="biz-kpi-sub">
                {dj.github_issues_count} 条问题讨论 · {dj.github_releases_count} 个版本发布
              </div>
            </div>
          </div>
          <div className="biz-cta-row">
            <button type="button" className="btn-ghost-pill" onClick={onSwitchToFilmora}>
              切换看 Filmora 完整版本复盘 →
            </button>
            <button type="button" className="biz-hood-link" onClick={onOpenTechHood}>
              掀开技术引擎盖，看完整数据口径 →
            </button>
          </div>
        </section>
      );
    }

    if (battleId === 'live_run' && liveStream) {
      const st = liveStream.stats;
      const ratePct =
        st && st.low_star_rate !== null ? `${(st.low_star_rate * 100).toFixed(1)}%` : '—';
      const byPlat = st ? Object.entries(st.by_platform) : [];
      const byMkt = st ? Object.entries(st.by_market) : [];
      return (
        <section className="biz-card">
          <div className="biz-eyebrow">
            本机实时采集结果 · {liveStream.companyQuery}
          </div>
          <h1 className="biz-h1">
            刚抓回 {fmtInt(st?.total_ingested ?? liveStream.ingestedSoFar)} 条真实公开记录——
            <span style={{ color: '#0071e3' }}>先看方向线索，别急着当全量定论</span>
          </h1>
          <div
            style={{
              marginTop: 12,
              padding: '11px 15px',
              borderRadius: 12,
              background: '#fff7e6',
              color: '#7c4a00',
              fontSize: 13.5,
              border: '1px solid rgba(255,159,10,0.28)',
            }}
          >
            {sanitizePlainText(liveStream.caveatZh)}
          </div>
          {liveStream.honestDegradationNoteZh && (
            <p className="biz-lead" style={{ fontSize: 13.5 }}>
              {sanitizePlainText(liveStream.honestDegradationNoteZh)}
            </p>
          )}
          <div className="biz-kpi-row">
            <div className="biz-kpi">
              <div className="biz-kpi-label">本次入库记录</div>
              <div className="biz-kpi-val">
                {fmtInt(st?.total_ingested ?? liveStream.ingestedSoFar)}
              </div>
              <div className="biz-kpi-sub">
                有效评分 {fmtInt(st?.rated_count ?? 0)} 条
              </div>
            </div>
            <div className="biz-kpi">
              <div className="biz-kpi-label">采样内 1–2 星占比</div>
              <div className="biz-kpi-val" style={{ color: '#c0392b' }}>{ratePct}</div>
              <div className="biz-kpi-sub">
                低星 {fmtInt(st?.low_star_k ?? 0)} 条（仅反映本次采样窗口）
              </div>
            </div>
            <div className="biz-kpi">
              <div className="biz-kpi-label">原文逐字核验通过</div>
              <div className="biz-kpi-val" style={{ color: '#166534' }}>
                {liveStream.verifiedItems.length}
              </div>
              <div className="biz-kpi-sub">
                拦截 {liveStream.rejectedItems.length} 条异常记录
              </div>
            </div>
          </div>

          {byPlat.length > 0 && (
            <div style={{ marginTop: 12, display: 'flex', flexWrap: 'wrap', gap: 10 }}>
              {byPlat.map(([plat, info]) => (
                <span key={plat} className="biz-metric-tag">
                  {platformLabelZh(plat)}：{fmtInt(info.count)} 条
                  {info.low_star_rate !== null
                    ? `（低星 ${(info.low_star_rate * 100).toFixed(1)}%）`
                    : ''}
                </span>
              ))}
              {byMkt.map(([mkt, info]) => (
                <span key={mkt} className="biz-metric-tag" style={{ background: '#f5f5f7', color: '#3a3a3c' }}>
                  {marketLabelZh(mkt)}：{fmtInt(info.count)} 条
                </span>
              ))}
            </div>
          )}

          <div className="biz-cta-row">
            <button type="button" className="btn-ghost-pill" onClick={onSwitchToFilmora}>
              查看 Filmora 完整深度范例 →
            </button>
            <button type="button" className="biz-hood-link" onClick={onOpenTechHood}>
              掀开技术引擎盖，查看实时核验细节 →
            </button>
          </div>
        </section>
      );
    }

    // Default Filmora Primary Business Story
    return (
      <section className="biz-card">
        <div className="biz-eyebrow">核心体检结论 · 3 秒看懂为什么先别庆功</div>
        <h1 className="biz-h1">
          新版差评表面降了 12.3 个百分点——
          <strong style={{ color: '#c0392b' }}>先别急着庆功！</strong>
          系统发现新旧版本抓到的根本不是同一拨人
        </h1>
        <p className="biz-lead">
          旧版本评论几乎全是德国和日本老用户，而新版本评论九成以上变成了最近三个月的美国用户。拿两拨完全不同的人直接比分数，很容易把“人群变了”误判成“改版成功”。点下面三个按钮，亲眼看着 {fmtInt(agg.total_app_play_records)} 条真实评论一步步摊开真相：
        </p>

        <div className="biz-kpi-row">
          <div className="biz-kpi">
            <div className="biz-kpi-label">汇总表面变化（容易误导）</div>
            <div className="biz-kpi-val" style={{ color: '#c0392b' }}>
              {agg.display_delta_pp} 个百分点
            </div>
            <div className="biz-kpi-sub">
              {fmtPct(agg.early.k, agg.early.n)} → {fmtPct(agg.late.k, agg.late.n)}
            </div>
          </div>
          <div className="biz-kpi">
            <div className="biz-kpi-label">美国区样本占比剧变</div>
            <div className="biz-kpi-val" style={{ color: '#0071e3' }}>1.1% → 92.2%</div>
            <div className="biz-kpi-sub">从 4 条暴涨到 997 条，只抓到近 100 天</div>
          </div>
          <div className="biz-kpi">
            <div className="biz-kpi-label">德国区真实变化（方向相反）</div>
            <div className="biz-kpi-val" style={{ color: '#c0392b' }}>+5.1 个百分点</div>
            <div className="biz-kpi-sub">从 48.6% 反涨到 53.7%，并未好转</div>
          </div>
        </div>

        <BusinessDotStage atoms={cohortAtoms.atoms} />

        <div className="biz-cta-row">
          <span style={{ fontSize: 13.5, color: '#515154' }}>
            想看系统怎么自动算出来并防 AI 撒谎的？
          </span>
          <button type="button" className="biz-hood-link" onClick={onOpenTechHood}>
            点击「掀开技术引擎盖 →」
          </button>
        </div>
      </section>
    );
  };

  const rc = primaryReport.redesign_card;

  return (
    <div className="biz-container">
      {/* 1. 核心体检结论卡 */}
      {renderHeroConclusion()}

      {/* 2. 真用户都在吐槽什么（中英对照真原声板） */}
      <section className="biz-card">
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 10, alignItems: 'baseline' }}>
          <div>
            <div className="biz-eyebrow">真实原声板</div>
            <h2 className="biz-h2">真用户都在吐槽什么（中英对照）</h2>
          </div>
          <span style={{ fontSize: 12.5, color: '#6e6e73' }}>
            按地区、星级与版本分层抽样示例 · 仅作问题例证，不直接代表整体占比
          </span>
        </div>

        <div className="biz-filter-bar">
          <input
            type="text"
            className="biz-input biz-input-search"
            placeholder="搜索关键词（中英文均可，如 导出、flash、refund）"
            value={keywordInput}
            onChange={(e) => {
              setKeywordInput(e.target.value);
              setPage(1);
            }}
          />
          <select
            aria-label="按地区筛选"
            className="biz-select"
            value={marketFilter}
            onChange={(e) => {
              setMarketFilter(e.target.value as 'all' | 'US' | 'DE' | 'JP');
              setPage(1);
            }}
          >
            <option value="all">全部地区</option>
            <option value="US">美国区</option>
            <option value="DE">德国区</option>
            <option value="JP">日本区</option>
          </select>
          <select
            aria-label="按星级筛选"
            className="biz-select"
            value={ratingMax}
            onChange={(e) => {
              setRatingMax(e.target.value);
              setPage(1);
            }}
          >
            <option value="all">全部星级</option>
            <option value="1">仅 1 星</option>
            <option value="2">1–2 星差评</option>
            <option value="3">1–3 星中差评</option>
          </select>
          <input
            type="text"
            className="biz-input biz-input-ver"
            placeholder="精确版本 15.7.50"
            value={versionInput}
            onChange={(e) => {
              setVersionInput(e.target.value);
              setPage(1);
            }}
          />
        </div>

        <div style={{ fontSize: 12.5, color: '#6e6e73', marginBottom: 12 }}>
          共找到 <strong>{filteredHits.length}</strong> 条匹配原评（先筛选再分页，精确版本号绝不混匹配）
        </div>

        {pageHits.length === 0 ? (
          <div style={{ padding: 28, textAlign: 'center', color: '#6e6e73', background: '#f5f5f7', borderRadius: 16 }}>
            没有找到符合条件的评论，请放宽筛选词或清空精确版本号。
          </div>
        ) : (
          <div className="biz-review-grid">
            {pageHits.map(({ citation: c }) => {
              const showOrig = Boolean(expandedOrig[c.citation_id]) || !c.ai_translation_zh;
              const starVal = c.rating ?? 0;
              const starCls = starVal <= 2 ? '' : starVal === 3 ? ' is-mid' : ' is-hi';
              const hl = splitLocalUtf16Highlight(
                c.segment_text,
                c.local_utf16_start,
                c.local_utf16_end
              );
              return (
                <article key={c.citation_id} className="biz-review-card">
                  <div className="biz-review-meta">
                    <span>
                      <span className={`biz-stars${starCls}`}>
                        {starVal > 0 ? `${'★'.repeat(starVal)}${'☆'.repeat(Math.max(0, 5 - starVal))}` : '无评分'}
                      </span>{' '}
                      · {marketLabelZh(c.market)} · 版本 {c.version || '未知'}
                    </span>
                    <span className="biz-verified-badge">
                      <CheckIcon size={11} />
                      <span>已逐字核验原评</span>
                    </span>
                  </div>

                  {c.ai_translation_zh ? (
                    <div className="biz-review-zh">{c.ai_translation_zh}</div>
                  ) : (
                    <div className="biz-review-zh" style={{ color: '#515154', fontWeight: 450 }}>
                      {c.verbatim_quote}
                    </div>
                  )}

                  {showOrig && (
                    <div className="biz-review-orig">
                      {hl.valid ? (
                        <>
                          {hl.before}
                          <mark className="biz-hl-mark">{hl.highlight}</mark>
                          {hl.after}
                        </>
                      ) : (
                        c.segment_text
                      )}
                    </div>
                  )}

                  <div className="biz-review-foot">
                    <span>
                      {(c.created_at ?? '').slice(0, 10) || '未知日期'} · {replyBadgeZh(c.reply_state)}
                    </span>
                    {c.ai_translation_zh && (
                      <button
                        type="button"
                        className="biz-link-btn"
                        onClick={() =>
                          setExpandedOrig((prev) => ({
                            ...prev,
                            [c.citation_id]: !prev[c.citation_id],
                          }))
                        }
                      >
                        {showOrig ? '收起原文' : '对照原文'}
                      </button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}

        <div className="biz-pager">
          <span>
            第 {safePage} / {totalPages} 页
          </span>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              className="btn-ghost-pill"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              上一页
            </button>
            <button
              type="button"
              className="btn-ghost-pill"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              下一页
            </button>
          </div>
        </div>
      </section>

      {/* 3. 怎么改产品：可亲手把玩的改版方案 */}
      <section className="biz-card">
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
          <div>
            <div className="biz-eyebrow">
              {battleId === 'filmora' ? '落地改版建议' : '落地改版范例（来自 Filmora 主战局）'}
            </div>
            <h2 className="biz-h2">怎么改产品：导出弹窗两态互动原型</h2>
          </div>
          <span className="biz-badge-amber">待验证设计假设 · 尚未上线实测</span>
        </div>

        <div className="biz-redesign-grid">
          <div>
            <div className="biz-quote-box">
              <div style={{ fontSize: 12.5, color: '#6e6e73', marginBottom: 6 }}>
                触发改版的真实个案（美国区 · 版本 {showcase.version} · {showcase.rating} 星 · {(showcase.created_at ?? '').slice(0, 10)}）
              </div>
              <div style={{ fontSize: 15, fontWeight: 560, lineHeight: 1.6, color: '#1d1d1f' }}>
                “{showcase.ai_translation_zh || showcase.verbatim_quote}”
              </div>
              <div style={{ fontSize: 12.5, color: '#6e6e73', marginTop: 6, fontStyle: 'italic' }}>
                原文：{showcase.verbatim_quote}
              </div>
            </div>

            <h3 style={{ fontSize: 15.5, fontWeight: 680, margin: '14px 0 8px' }}>
              3 个值得先验证的产品原因
            </h3>
            <ul style={{ margin: 0, paddingLeft: 18, color: '#3a3a3c', fontSize: 14, lineHeight: 1.7 }}>
              {rc.hypotheses_zh.map((h) => (
                <li key={h} style={{ marginBottom: 5 }}>
                  {sanitizePlainText(h)}
                </li>
              ))}
            </ul>

            <h3 style={{ fontSize: 15, fontWeight: 680, margin: '16px 0 6px' }}>
              上线后看哪些业务指标？
            </h3>
            <div className="biz-metric-tags">
              {rc.verification_plan.success_metrics_zh.map((m) => (
                <span key={m} className="biz-metric-tag">✓ {m}</span>
              ))}
              {rc.verification_plan.guardrail_metrics_zh.map((m) => (
                <span key={m} className="biz-metric-tag is-guard">底线：{m}</span>
              ))}
            </div>
          </div>

          <IosRedesignPrototype card={rc} theme="light" />
        </div>
      </section>

      {/* 4. 当面追问 AI（复查这句结论） */}
      <section className="biz-card">
        <div className="biz-eyebrow">
          {battleId === 'live_run'
            ? '当面追问复查（基于本次实时运行）'
            : battleId === 'filmora'
              ? '当面追问复查'
              : '当面追问复查（基于 Filmora 主战局范例）'}
        </div>
        <h2 className="biz-h2">不信这个结论？直接点问题或打字追问</h2>
        <p className="biz-lead" style={{ fontSize: 14, marginTop: 6 }}>
          {isLiveConnected
            ? '已连接本机引擎：支持自由打字实时复查，系统只查当前真实数据，绝不胡编。'
            : '点选下方常见问题即可查看确定性复查结果；本机接入服务后支持任意自由提问。'}
        </p>

        <div className="biz-preset-pills">
          {PLAIN_PRESET_PROMPTS.map((p) => (
            <button
              key={p.id}
              type="button"
              className={`biz-preset-pill${activePresetId === p.id ? ' is-on' : ''}`}
              onClick={() => handlePickPreset(p.id)}
            >
              {p.label}
            </button>
          ))}
        </div>

        <div className="biz-ask-row">
          <input
            type="text"
            className="biz-input biz-input-search"
            value={customQ}
            placeholder={
              isLiveConnected
                ? '自由输入追问，例如：这次降幅是不是说明改版成功了？'
                : '输入问题（离线模式下将自动匹配最相关核验结论）'
            }
            onChange={(e) => setCustomQ(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                void handleAskFreeText();
              }
            }}
          />
          <button
            type="button"
            className="btn-primary-pill"
            disabled={asking || !customQ.trim()}
            onClick={() => void handleAskFreeText()}
          >
            {asking ? '核验中…' : '复查一下'}
          </button>
        </div>

        {askError && (
          <div style={{ color: '#b42318', fontSize: 13, marginBottom: 10 }}>{askError}</div>
        )}

        {askResult && (
          <div className={`biz-verdict-box ${verdictToneClass(askResult.verdict)}`}>
            <div className="biz-verdict-pill">{askResult.verdictLabel}</div>
            <div style={{ fontSize: 13, color: '#6e6e73', marginBottom: 6 }}>
              针对提问：“{askResult.question}”
            </div>
            <div style={{ fontSize: 15, lineHeight: 1.68, color: '#1d1d1f' }}>
              {askResult.summary}
            </div>

            {askResult.citationIds.length > 0 && (
              <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 8 }}>
                {askResult.citationIds.slice(0, 2).map((cid) => {
                  const cit = citationById.get(cid);
                  if (!cit) return null;
                  return (
                    <div
                      key={cid}
                      style={{
                        background: 'rgba(255,255,255,0.88)',
                        borderRadius: 12,
                        padding: '10px 13px',
                        border: '1px solid rgba(0,0,0,0.06)',
                        fontSize: 13,
                        color: '#3a3a3c',
                      }}
                    >
                      <strong style={{ color: '#1d1d1f' }}>
                        核验原评证据（{marketLabelZh(cit.market)} · {cit.rating ?? '—'}★ · {cit.version || '未知'}）：
                      </strong>{' '}
                      {cit.ai_translation_zh || cit.verbatim_quote}
                    </div>
                  );
                })}
              </div>
            )}

            <div style={{ marginTop: 10, fontSize: 12, color: '#6e6e73' }}>
              {askResult.modeNote}
            </div>
          </div>
        )}
      </section>

      <footer className="biz-foot">
        ShipDiff V3 · 个人公开数据研究演示 · 所有数字均来自冻结公开快照或本机实时采集 · 零游客模型费用
      </footer>
    </div>
  );
}
