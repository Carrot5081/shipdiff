import { useEffect, useMemo, useRef, useState } from 'react';
import type {
  FrozenBattleId,
  LiveTargetSpec,
  LoadedV3Bundle,
  PlatformId,
  RunModeId,
} from '../types';
import type { FrozenBattleConfig } from '../battles';
import type { LiveStreamState } from '../streamState';
import { fmtDurZh, fmtInt, platformLabelZh } from '../verifiers';
import { CheckIcon, PlatformIcon } from './Icons';

interface FlightCardItem {
  key: string;
  platform: PlatformId;
  market: string;
  rating: number | null;
  version: string;
  date: string;
  excerpt: string;
}

export interface CollectorPodStageProps {
  source:
    | {
        kind: 'offline';
        battle: FrozenBattleConfig;
        platforms: PlatformId[];
        bundle: LoadedV3Bundle;
      }
    | {
        kind: 'live';
        companyQuery: string;
        mode: RunModeId;
        targets: LiveTargetSpec[];
        streamState: LiveStreamState;
      };
  fromRect: DOMRect | null;
  onFinish: (targetBattleId: FrozenBattleId | 'live_run') => void;
  onBackHome: () => void;
}

interface Pt {
  x: number;
  y: number;
}

interface ActiveCard {
  el: HTMLDivElement;
  pid: PlatformId;
  t: number;
  spd: number;
  p0: Pt;
  p1: Pt;
  p2: Pt;
  tilt: number;
  curX: number;
  curY: number;
}

interface DotParticle {
  t: number;
  spd: number;
  p0: Pt;
  p1: Pt;
  p2: Pt;
  r: number;
  color: string;
}

const PLAT_COLORS: Record<PlatformId, string> = {
  google_play: '#2997ff',
  apple_rss: '#e5e5ea',
  github_api: '#30d158',
};

// QA Fix #1: Wide 4-lane fan-out + minimum cooldown + spatial separation guard
const LANE_LAUNCH_DX = [-116, -38, 38, 116];
const LANE_CTRL_DX = [-165, -55, 55, 165];
const LANE_CTRL_DY = [-28, 22, -16, 32];
const MIN_SPAWN_COOLDOWN_MS = 560;
const MIN_CARD_DISTANCE_PX = 185;

function bezier(t: number, p0: Pt, p1: Pt, p2: Pt): Pt {
  const u = 1 - t;
  return {
    x: u * u * p0.x + 2 * u * t * p1.x + t * t * p2.x,
    y: u * u * p0.y + 2 * u * t * p1.y + t * t * p2.y,
  };
}

function emitterPositions(count: number, w: number, h: number): Pt[] {
  const cx = w * 0.5;
  if (count <= 1) return [{ x: cx, y: Math.max(122, h * 0.19) }];
  if (count === 2) {
    return [
      { x: Math.max(185, cx - Math.min(410, w * 0.31)), y: Math.max(124, h * 0.20) },
      { x: Math.min(w - 185, cx + Math.min(410, w * 0.31)), y: Math.max(124, h * 0.20) },
    ];
  }
  return [
    { x: Math.max(180, cx - Math.min(430, w * 0.33)), y: Math.max(132, h * 0.22) },
    { x: cx, y: Math.max(114, h * 0.14) },
    { x: Math.min(w - 180, cx + Math.min(430, w * 0.33)), y: Math.max(132, h * 0.22) },
  ];
}

function makeCardElement(item: FlightCardItem): HTMLDivElement {
  const el = document.createElement('div');
  el.className = 'fly-card';
  el.dataset.platform = item.platform;

  const top = document.createElement('div');
  top.className = 'fly-card-top';

  const stars = document.createElement('span');
  if (typeof item.rating === 'number' && item.rating > 0) {
    const cls = item.rating <= 2 ? '' : item.rating === 3 ? ' is-mid' : ' is-hi';
    stars.className = `fly-stars${cls}`;
    stars.textContent = `${'★'.repeat(item.rating)}${'☆'.repeat(Math.max(0, 5 - item.rating))}`;
  } else {
    stars.className = 'fly-stars is-hi';
    stars.textContent = item.platform === 'github_api' ? 'SDK' : platformLabelZh(item.platform);
  }

  const meta = document.createElement('span');
  meta.textContent = [item.market, item.version].filter(Boolean).join(' · ');

  top.appendChild(stars);
  top.appendChild(meta);
  el.appendChild(top);

  const body = document.createElement('div');
  body.className = 'fly-card-quote';
  body.textContent = item.excerpt || `${platformLabelZh(item.platform)} · ${item.date || '真实快照记录'}`;
  el.appendChild(body);
  return el;
}

function buildOfflineCardPool(
  battleId: FrozenBattleId,
  bundle: LoadedV3Bundle,
  platforms: PlatformId[]
): Record<PlatformId, FlightCardItem[]> {
  const pool: Record<PlatformId, FlightCardItem[]> = {
    google_play: [],
    apple_rss: [],
    github_api: [],
  };

  // Use strictly authentic battle-matched card pools (never mix unrelated brand samples into Filmora)
  if (battleId === 'filmora') {
    for (const c of bundle.primaryReport.evidence_samples.slice(0, 48)) {
      pool.google_play.push({
        key: c.citation_id,
        platform: 'google_play',
        market: c.market,
        rating: c.rating,
        version: c.version ?? '—',
        date: (c.created_at ?? '').slice(0, 10),
        excerpt: (c.ai_translation_zh || c.verbatim_quote || '').slice(0, 88),
      });
    }
    const sidecarMarkets = ['US', 'GB', 'DE', 'JP', 'CN'];
    for (let i = 0; i < 12; i += 1) {
      pool.apple_rss.push({
        key: `filmora_apple_sidecar_${i}`,
        platform: 'apple_rss',
        market: sidecarMarkets[i % sidecarMarkets.length],
        rating: null,
        version: '侧翼快照',
        date: '2026-12-30',
        excerpt: 'App Store 侧翼公开评论（共 418 条，已独立隔离，不混入安卓主口径）',
      });
    }
    return pool;
  }

  if (battleId === 'dji_vs_insta360') {
    for (const c of bundle.historicalAudit.dji_vs_insta360.extracted_citations) {
      pool.google_play.push({
        key: c.citation_id,
        platform: 'google_play',
        market: c.market,
        rating: c.rating,
        version: c.version ?? '—',
        date: (c.created_at ?? '').slice(0, 10),
        excerpt: (c.verbatim_quote || '').slice(0, 88),
      });
    }
    for (const sc of bundle.cardFlightSamples.cards) {
      if (sc.platform !== 'github_api' || !platforms.includes('github_api')) continue;
      pool.github_api.push({
        key: `github_api_${sc.aid}`,
        platform: 'github_api',
        market: sc.market,
        rating: null,
        version: sc.version ?? 'SDK',
        date: sc.created_day ?? '',
        excerpt: (sc.excerpt || '').slice(0, 88),
      });
    }
    for (let i = 0; i < 10; i += 1) {
      pool.apple_rss.push({
        key: `dji_apple_sidecar_${i}`,
        platform: 'apple_rss',
        market: i % 2 === 0 ? 'US' : 'DE',
        rating: null,
        version: '商店快照',
        date: '2026-12-30',
        excerpt: 'DJI / Insta360 多区 App Store 公开评价记录',
      });
    }
    return pool;
  }

  // CapCut vs Filmora: Filmora Play quotes + honest sidecar placeholders
  for (const c of bundle.primaryReport.evidence_samples.slice(0, 32)) {
    pool.google_play.push({
      key: `cvf_${c.citation_id}`,
      platform: 'google_play',
      market: c.market,
      rating: c.rating,
      version: c.version ?? '—',
      date: (c.created_at ?? '').slice(0, 10),
      excerpt: (c.ai_translation_zh || c.verbatim_quote || '').slice(0, 88),
    });
  }
  for (let i = 0; i < 10; i += 1) {
    pool.apple_rss.push({
      key: `cvf_apple_sidecar_${i}`,
      platform: 'apple_rss',
      market: i % 2 === 0 ? 'US' : 'CN',
      rating: null,
      version: '商店快照',
      date: '2026-12-30',
      excerpt: 'CapCut / Filmora 多区 App Store 公开评价记录',
    });
  }

  return pool;
}

export function CollectorPodStage({
  source,
  fromRect,
  onFinish,
  onBackHome,
}: CollectorPodStageProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const cardsLayerRef = useRef<HTMLDivElement | null>(null);
  const podRef = useRef<HTMLDivElement | null>(null);
  const finishedRef = useRef(false);

  const liveStreamRef = useRef<LiveStreamState | null>(
    source.kind === 'live' ? source.streamState : null
  );
  if (source.kind === 'live') {
    liveStreamRef.current = source.streamState;
  }

  const activePlatforms = useMemo<PlatformId[]>(() => {
    if (source.kind === 'offline') return source.platforms;
    const uniq = Array.from(new Set(source.targets.map((t) => t.platform)));
    return uniq.length > 0 ? uniq : ['google_play'];
  }, [source]);

  const totalTarget = useMemo(() => {
    if (source.kind === 'offline') {
      return activePlatforms.reduce((acc, pid) => acc + source.battle.platforms[pid].fetched, 0);
    }
    return source.streamState.sampleCap;
  }, [source, activePlatforms]);

  const [displayCount, setDisplayCount] = useState(0);
  const [platCounts, setPlatCounts] = useState<Record<string, number>>({});
  const [platDone, setPlatDone] = useState<Record<string, boolean>>({});
  const [statusText, setStatusText] = useState(
    source.kind === 'live'
      ? '正在连接本机实时引擎并拉取公开评论…'
      : '正在展开平台发射器并加载冻结真实快照…'
  );
  const [podComplete, setPodComplete] = useState(false);

  const triggerFinish = () => {
    if (finishedRef.current) return;
    finishedRef.current = true;
    onFinish(source.kind === 'offline' ? source.battle.id : 'live_run');
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    const layer = cardsLayerRef.current;
    const pod = podRef.current;
    if (!canvas || !layer || !pod) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    finishedRef.current = false;
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    const w = window.innerWidth;
    const h = window.innerHeight;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.width = `${w}px`;
    canvas.style.height = `${h}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Smooth FLIP morph from search shell to central collector pod
    if (fromRect && !reduced && typeof pod.animate === 'function') {
      const podRect = pod.getBoundingClientRect();
      const dx = fromRect.left + fromRect.width / 2 - (podRect.left + podRect.width / 2);
      const dy = fromRect.top + fromRect.height / 2 - (podRect.top + podRect.height / 2);
      const sx = Math.max(0.32, fromRect.width / Math.max(1, podRect.width));
      const sy = Math.max(0.22, fromRect.height / Math.max(1, podRect.height));
      pod.animate(
        [
          {
            transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px)) scale(${sx}, ${sy})`,
            borderRadius: '40px',
            opacity: 0.92,
          },
          {
            transform: 'translate(-50%, -50%) scale(1, 1)',
            borderRadius: '30px',
            opacity: 1,
          },
        ],
        { duration: 680, easing: 'cubic-bezier(0.22, 1, 0.36, 1)' }
      );
    }

    if (reduced && source.kind === 'offline') {
      const doneMap: Record<string, boolean> = {};
      const cntMap: Record<string, number> = {};
      activePlatforms.forEach((pid) => {
        doneMap[pid] = true;
        cntMap[pid] = source.battle.platforms[pid].fetched;
      });
      setPlatCounts(cntMap);
      setPlatDone(doneMap);
      setDisplayCount(totalTarget);
      setPodComplete(true);
      const t = setTimeout(triggerFinish, 260);
      return () => clearTimeout(t);
    }

    const posList = emitterPositions(activePlatforms.length, w, h);
    const podRect = pod.getBoundingClientRect();
    const podCenter: Pt = {
      x: podRect.left + podRect.width * 0.5,
      y: podRect.top + podRect.height * 0.45,
    };

    const maxVisibleCards = w < 1360 ? 6 : 8;
    const activeCards: ActiveCard[] = [];
    const dots: DotParticle[] = [];
    const lastSpawnAt: Record<string, number> = {};
    const laneIdx: Record<string, number> = {};
    const offlineCardIdx: Record<string, number> = {};
    const dotsSpawned: Record<string, number> = {};
    let liveQueueCursor = 0;

    const offlinePool =
      source.kind === 'offline'
        ? buildOfflineCardPool(source.battle.id, source.bundle, activePlatforms)
        : null;

    const maxDurS =
      source.kind === 'offline'
        ? Math.max(15, ...activePlatforms.map((pid) => source.battle.platforms[pid].durationS))
        : 15;
    const replayFactor = Math.max(1, Math.ceil(maxDurS / 6.5));
    const offlineStreamDurMs = 5200;

    const canSpawnForPlatform = (pid: PlatformId, now: number, launchPt: Pt): boolean => {
      if (activeCards.length >= maxVisibleCards) return false;
      if (now - (lastSpawnAt[pid] ?? 0) < MIN_SPAWN_COOLDOWN_MS) return false;
      for (const c of activeCards) {
        if (c.pid !== pid) continue;
        const dist = Math.hypot(c.curX - launchPt.x, c.curY - launchPt.y);
        if (dist < MIN_CARD_DISTANCE_PX) return false;
      }
      return true;
    };

    const spawnCard = (item: FlightCardItem, emPos: Pt, now: number) => {
      const li = (laneIdx[item.platform] ?? 0) % LANE_LAUNCH_DX.length;
      const sideSign = emPos.x < podCenter.x ? -1 : emPos.x > podCenter.x ? 1 : li % 2 === 0 ? -1 : 1;
      const p0: Pt = {
        x: Math.max(128, Math.min(w - 128, emPos.x + LANE_LAUNCH_DX[li] * (activePlatforms.length === 1 ? 1.15 : 0.78))),
        y: emPos.y + 118 + (li % 2) * 20,
      };
      if (!canSpawnForPlatform(item.platform, now, p0)) return false;

      laneIdx[item.platform] = li + 1;
      lastSpawnAt[item.platform] = now;

      const p1: Pt = {
        x: Math.max(130, Math.min(w - 130, (emPos.x + podCenter.x) * 0.5 + LANE_CTRL_DX[li] * 0.65)),
        y: Math.max(140, (emPos.y + podCenter.y) * 0.5 + LANE_CTRL_DY[li]),
      };
      const p2: Pt = {
        x: podCenter.x + sideSign * (24 + (li % 2) * 32),
        y: podCenter.y - 40,
      };

      const el = makeCardElement(item);
      el.style.opacity = '0';
      layer.appendChild(el);
      activeCards.push({
        el,
        pid: item.platform,
        t: 0,
        spd: 0.0072 + (li % 2) * 0.0009,
        p0,
        p1,
        p2,
        tilt: sideSign * (2.2 + (li % 2) * 1.4),
        curX: p0.x,
        curY: p0.y,
      });
      return true;
    };

    const t0 = performance.now();
    let lastTs = t0;
    let lastPulse = 0;
    let lastUiSync = 0;
    let rafId = 0;
    let finishTimer = 0;
    let doneAll = false;

    const step = (ts: number) => {
      if (finishedRef.current) return;
      const dt = Math.min(50, ts - lastTs);
      lastTs = ts;
      const elapsed = ts - t0;

      ctx.clearRect(0, 0, w, h);

      // Guide arcs from emitters to pod
      ctx.save();
      ctx.lineWidth = 1;
      activePlatforms.forEach((_pid, idx) => {
        const sPos = posList[idx];
        const ctrl = {
          x: (sPos.x + podCenter.x) * 0.5 + (sPos.x - podCenter.x) * 0.14,
          y: Math.min(sPos.y, podCenter.y) - 18,
        };
        ctx.beginPath();
        ctx.moveTo(sPos.x, sPos.y + 20);
        ctx.quadraticCurveTo(ctrl.x, ctrl.y, podCenter.x, podCenter.y - 38);
        ctx.strokeStyle = 'rgba(255,255,255,0.075)';
        ctx.stroke();
      });
      ctx.restore();

      const nextCounts: Record<string, number> = {};
      const nextDone: Record<string, boolean> = {};
      let sumDelivered = 0;

      if (source.kind === 'offline' && offlinePool) {
        let allComplete = true;
        activePlatforms.forEach((pid, idx) => {
          const meta = source.battle.platforms[pid];
          const localT = Math.max(0, elapsed - 380 - idx * 140);
          const p = Math.min(1, localT / offlineStreamDurMs);
          const eased = p < 1 ? 1 - Math.pow(1 - p, 1.3) : 1;
          const delivered = Math.round(eased * meta.fetched);
          nextCounts[pid] = delivered;
          sumDelivered += delivered;
          nextDone[pid] = p >= 1;
          if (p < 1) allComplete = false;

          // Particle dots proportional to fetched count
          const targetDots = Math.floor(eased * Math.min(meta.fetched, 220));
          const emPos = posList[idx];
          const ctrl = {
            x: (emPos.x + podCenter.x) * 0.5 + (emPos.x - podCenter.x) * 0.18,
            y: Math.min(emPos.y, podCenter.y) - 22,
          };
          while ((dotsSpawned[pid] ?? 0) < targetDots) {
            dotsSpawned[pid] = (dotsSpawned[pid] ?? 0) + 1;
            dots.push({
              t: 0,
              spd: 0.016 + Math.random() * 0.012,
              p0: { x: emPos.x + (Math.random() - 0.5) * 20, y: emPos.y + 18 },
              p1: { x: ctrl.x + (Math.random() - 0.5) * 100, y: ctrl.y + (Math.random() - 0.5) * 45 },
              p2: { x: podCenter.x + (Math.random() - 0.5) * 90, y: podCenter.y + (Math.random() - 0.5) * 26 },
              r: 1.7 + Math.random() * 1.4,
              color: PLAT_COLORS[pid],
            });
          }

          // Anti-overlap spaced review cards
          if (p > 0.02 && p < 0.90) {
            const items = offlinePool[pid];
            if (items.length > 0) {
              const ci = offlineCardIdx[pid] ?? 0;
              if (spawnCard(items[ci % items.length], emPos, ts)) {
                offlineCardIdx[pid] = ci + 1;
              }
            }
          }
        });

        if (ts - lastUiSync > 70 || allComplete) {
          lastUiSync = ts;
          setDisplayCount(sumDelivered);
          setPlatCounts(nextCounts);
          setPlatDone(nextDone);
          if (allComplete) {
            setStatusText(`真实快照收集完成（×${replayFactor} 倍速回放）· 正在打开商业报告…`);
          } else {
            setStatusText(
              `正在从 ${activePlatforms.map(platformLabelZh).join('、')} 汇入真实记录卡片…`
            );
          }
        }

        if (allComplete && activeCards.length === 0 && dots.length === 0 && !doneAll) {
          doneAll = true;
          setPodComplete(true);
          finishTimer = window.setTimeout(triggerFinish, 360);
          return;
        }
      } else if (source.kind === 'live' && liveStreamRef.current) {
        const st = liveStreamRef.current;
        sumDelivered = st.ingestedSoFar;
        activePlatforms.forEach((pid, idx) => {
          const c = st.perPlatformCounts[pid] ?? 0;
          nextCounts[pid] = c;
          nextDone[pid] = st.status === 'completed';

          const targetDots = Math.min(c, 160);
          const emPos = posList[idx];
          const ctrl = {
            x: (emPos.x + podCenter.x) * 0.5 + (emPos.x - podCenter.x) * 0.18,
            y: Math.min(emPos.y, podCenter.y) - 22,
          };
          while ((dotsSpawned[pid] ?? 0) < targetDots) {
            dotsSpawned[pid] = (dotsSpawned[pid] ?? 0) + 1;
            dots.push({
              t: 0,
              spd: 0.017 + Math.random() * 0.012,
              p0: { x: emPos.x + (Math.random() - 0.5) * 20, y: emPos.y + 18 },
              p1: { x: ctrl.x + (Math.random() - 0.5) * 90, y: ctrl.y + (Math.random() - 0.5) * 45 },
              p2: { x: podCenter.x + (Math.random() - 0.5) * 80, y: podCenter.y + (Math.random() - 0.5) * 24 },
              r: 1.9 + Math.random() * 1.4,
              color: PLAT_COLORS[pid],
            });
          }
        });

        // Drain real SSE card.ingested events through anti-overlap lane scheduler
        if (liveQueueCursor < st.ingestedCards.length) {
          const ev = st.ingestedCards[liveQueueCursor];
          const pIdx = Math.max(0, activePlatforms.indexOf(ev.platform));
          const emPos = posList[pIdx];
          const spawned = spawnCard(
            {
              key: ev.aid,
              platform: ev.platform,
              market: ev.market,
              rating: ev.rating,
              version: ev.version ?? '—',
              date: ev.created_day ?? '',
              excerpt: ev.excerpt,
            },
            emPos,
            ts
          );
          if (spawned) {
            liveQueueCursor += 1;
          }
        }

        if (ts - lastUiSync > 90) {
          lastUiSync = ts;
          setDisplayCount(sumDelivered);
          setPlatCounts(nextCounts);
          setPlatDone(nextDone);
          if (st.status === 'failed') {
            setStatusText(`实时调研遇到错误：${st.error || '请检查本机服务状态'}`);
          } else if (st.status === 'completed') {
            setStatusText(
              `本机实时采集完成：共入库 ${fmtInt(st.ingestedSoFar)} 条 · 原文核验 ${st.verifiedItems.length} 条 · 拦截 ${st.rejectedItems.length} 条`
            );
          } else if (st.verifiedItems.length > 0) {
            setStatusText(
              `正在逐字核验原评：已通过 ${st.verifiedItems.length} 条 · 拦截 ${st.rejectedItems.length} 条…`
            );
          } else {
            setStatusText(
              `本机实时流运行中：已接收 ${fmtInt(st.ingestedSoFar)} 条真实公开记录…`
            );
          }
        }

        if (st.status === 'completed' && !doneAll) {
          const remaining = st.ingestedCards.length - liveQueueCursor;
          if ((remaining <= 0 || remaining > 12) && activeCards.length === 0 && dots.length === 0) {
            doneAll = true;
            setPodComplete(true);
            finishTimer = window.setTimeout(triggerFinish, 450);
            return;
          }
        }
      }

      // Draw particle dots
      for (let i = dots.length - 1; i >= 0; i -= 1) {
        const d = dots[i];
        d.t += d.spd * (dt / 16.67);
        if (d.t >= 1) {
          dots.splice(i, 1);
          continue;
        }
        const pt = bezier(d.t, d.p0, d.p1, d.p2);
        const alpha = d.t < 0.15 ? d.t / 0.15 : 1 - Math.max(0, (d.t - 0.8) / 0.2);
        ctx.globalAlpha = Math.max(0, alpha * 0.9);
        ctx.fillStyle = d.color;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, d.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      // Update flying white review cards
      for (let i = activeCards.length - 1; i >= 0; i -= 1) {
        const c = activeCards[i];
        c.t += c.spd * (dt / 16.67);
        if (c.t >= 1) {
          c.el.remove();
          activeCards.splice(i, 1);
          if (ts - lastPulse > 160) {
            lastPulse = ts;
            pod.classList.add('is-pulse');
            window.setTimeout(() => pod.classList.remove('is-pulse'), 140);
          }
          continue;
        }
        const pt = bezier(c.t, c.p0, c.p1, c.p2);
        c.curX = pt.x;
        c.curY = pt.y;
        const scale =
          c.t < 0.14
            ? 0.68 + (c.t / 0.14) * 0.28
            : c.t > 0.74
              ? 0.96 - ((c.t - 0.74) / 0.26) * 0.66
              : 0.96;
        const opacity = c.t < 0.10 ? c.t / 0.10 : c.t > 0.80 ? 1 - (c.t - 0.80) / 0.20 : 0.98;
        const rot = c.tilt * (1 - c.t);
        c.el.style.opacity = opacity.toFixed(3);
        c.el.style.transform = `translate3d(${(pt.x - 106).toFixed(1)}px, ${(pt.y - 35).toFixed(1)}px, 0) scale(${scale.toFixed(3)}) rotate(${rot.toFixed(2)}deg)`;
      }

      rafId = requestAnimationFrame(step);
    };

    rafId = requestAnimationFrame(step);

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      if (finishTimer) clearTimeout(finishTimer);
      activeCards.forEach((c) => c.el.remove());
      activeCards.length = 0;
    };
  }, [activePlatforms, totalTarget]);

  const posList = useMemo(
    () =>
      emitterPositions(
        activePlatforms.length,
        typeof window !== 'undefined' ? window.innerWidth : 1280,
        typeof window !== 'undefined' ? window.innerHeight : 720
      ),
    [activePlatforms.length]
  );

  const liquidPct = Math.min(100, (displayCount / Math.max(1, totalTarget)) * 100);
  const isLive = source.kind === 'live';
  const liveFailed = isLive && source.streamState.status === 'failed';

  const topBadge = isLive
    ? source.mode === 'fast_demo'
      ? '本机实时流 · 现场快速 Demo（约 100 条采样，仅作趋势探测与流程演示）'
      : '本机实时流 · 深度全量审计（最高 1,200 条）'
    : `历史快照回放 ×${Math.max(
        1,
        Math.ceil(
          Math.max(15, ...activePlatforms.map((pid) => source.battle.platforms[pid].durationS)) / 6.5
        )
      )} · 2026-12-30 真实抓取（原始串行 ${fmtDurZh(
        Math.max(...activePlatforms.map((pid) => source.battle.platforms[pid].durationS))
      )}）`;

  return (
    <section className="sd-view view-capture" aria-label="数据抓取与收集舱">
      <canvas ref={canvasRef} className="cap-canvas" />

      <div className="cap-topbar">
        <div className={`cap-speed-badge${isLive ? ' is-live' : ''}`}>{topBadge}</div>
        <button type="button" className="cap-skip" onClick={triggerFinish}>
          跳过动画
        </button>
      </div>

      {/* Platform Emitters */}
      <div className="cap-emitters">
        {activePlatforms.map((pid, idx) => {
          const p = posList[idx] ?? { x: 640, y: 140 };
          const warn = isLive ? source.streamState.perPlatformWarnings[pid] : undefined;
          const target =
            source.kind === 'offline' ? source.battle.platforms[pid].fetched : undefined;
          const count = platCounts[pid] ?? 0;
          const isDone = Boolean(platDone[pid]);
          return (
            <div
              key={pid}
              className={`emitter is-in${isDone ? ' is-done' : ''}${warn ? ' is-warn' : ''}`}
              style={{ left: p.x, top: p.y }}
            >
              <div className="emitter-ico">
                <PlatformIcon platform={pid} size={19} />
              </div>
              <div className="emitter-meta">
                <div className="emitter-name">
                  <span>{platformLabelZh(pid)}</span>
                  {isDone && (
                    <span style={{ color: 'var(--sage)', display: 'inline-flex' }}>
                      <CheckIcon size={14} />
                    </span>
                  )}
                </div>
                <div className="emitter-count">
                  {target !== undefined
                    ? `${fmtInt(count)} / ${fmtInt(target)}`
                    : `已拉取 ${fmtInt(count)} 条`}
                </div>
                {warn && <div className="emitter-warn-tag">部分抓取受阻</div>}
              </div>
            </div>
          );
        })}
      </div>

      {/* Flying Real Review Cards Layer */}
      <div ref={cardsLayerRef} className="cap-cards-layer" aria-hidden="true" />

      {/* Central Frosted-Glass Collector Pod */}
      <div
        ref={podRef}
        className={`collector-pod glass${podComplete ? ' is-complete' : ''}`}
      >
        <div className="pod-liquid" style={{ height: `${liquidPct.toFixed(1)}%` }} />
        <div className="pod-inner">
          <div className="pod-kicker">
            {source.kind === 'offline' ? source.battle.title : `${source.companyQuery} · 实时收集`}
          </div>
          <div className="pod-count">
            <span>{fmtInt(displayCount)}</span>
            <span className="pod-total">/ {fmtInt(totalTarget)}</span>
          </div>
          <div className="pod-sub">
            {isLive
              ? source.streamState.caveatZh
              : '真实公开评价卡片 · 离开平台发射口自动错峰分流防重叠'}
          </div>
          <div className="pod-bars">
            {activePlatforms.map((pid) => {
              const c = platCounts[pid] ?? 0;
              const denom =
                source.kind === 'offline'
                  ? Math.max(1, source.battle.platforms[pid].fetched)
                  : Math.max(1, Math.ceil(totalTarget / activePlatforms.length));
              const pct = Math.min(100, (c / denom) * 100);
              return (
                <div key={pid} className="pod-bar-row">
                  <span>{platformLabelZh(pid)}</span>
                  <div className="pod-bar-track">
                    <div
                      className="pod-bar-fill"
                      style={{ width: `${pct.toFixed(1)}%`, background: PLAT_COLORS[pid] }}
                    />
                  </div>
                  <span>{fmtInt(c)}</span>
                </div>
              );
            })}
          </div>

          {liveFailed && (
            <div className="cap-error-card">
              <div>{source.kind === 'live' ? source.streamState.error : ''}</div>
              <button
                type="button"
                className="cap-skip"
                style={{ marginTop: 10 }}
                onClick={onBackHome}
              >
                返回启动台
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="cap-status-line">{statusText}</div>
    </section>
  );
}
