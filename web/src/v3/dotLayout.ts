/**
 * Parameterized 2D Canvas dot layouts over all 3,339 real Filmora CohortAtomV3 records.
 * Supports both Tech Hood (deep-space dark) and Business Report (editorial dark-framed canvas).
 */

import type { CohortAtomV3 } from './types';

export type DotLayoutMode = 'surface' | 'scope' | 'cohorts' | 'split' | 'time';

export interface DotLayoutResult {
  xs: Float32Array;
  ys: Float32Array;
  rs: Float32Array;
  cols: string[];
  dayMin: number;
  dayMax: number;
}

const COLORS = {
  low: '#ff6961',
  high: 'rgba(218, 224, 236, 0.48)',
  excl: 'rgba(134, 134, 144, 0.30)',
  exclSoft: 'rgba(134, 134, 144, 0.16)',
  us: '#2997ff',
  de: '#30d158',
  jp: '#ff9f0a',
};

const EPOCH_MS = Date.parse('2016-01-01T00:00:00Z');
const MARKET_ORDER = ['US', 'DE', 'JP'];

function parseDayIdx(createdDay: string): number {
  const ms = Date.parse(`${createdDay.slice(0, 10)}T00:00:00Z`);
  if (!Number.isFinite(ms)) return 0;
  return Math.max(0, Math.round((ms - EPOCH_MS) / 86400000));
}

function packGrid(
  indices: number[],
  x0: number,
  y0: number,
  w: number,
  h: number
): { pts: { i: number; x: number; y: number }[]; r: number } {
  const n = indices.length;
  if (n === 0) return { pts: [], r: 1.5 };
  const aspect = Math.max(0.25, w / Math.max(1, h));
  const cols = Math.max(4, Math.ceil(Math.sqrt(n * aspect)));
  const rows = Math.ceil(n / cols);
  const step = Math.min(w / cols, h / rows);
  const totalW = cols * step;
  const totalH = rows * step;
  const ox = x0 + (w - totalW) * 0.5 + step * 0.5;
  const oy = y0 + (h - totalH) * 0.5 + step * 0.5;

  const pts = new Array<{ i: number; x: number; y: number }>(n);
  for (let j = 0; j < n; j += 1) {
    const r = Math.floor(j / cols);
    const c = j % cols;
    pts[j] = { i: indices[j], x: ox + c * step, y: oy + r * step };
  }
  return { pts, r: Math.max(1.15, Math.min(3.5, step * 0.37)) };
}

export function computeDotLayout(
  atoms: CohortAtomV3[],
  mode: DotLayoutMode,
  width: number,
  height: number
): DotLayoutResult {
  const n = atoms.length;
  const xs = new Float32Array(n);
  const ys = new Float32Array(n);
  const rs = new Float32Array(n);
  const cols = new Array<string>(n);

  const padX = Math.max(20, width * 0.045);
  const padY = Math.max(22, height * 0.09);
  const uw = Math.max(100, width - padX * 2);
  const uh = Math.max(100, height - padY * 2);

  const earlyAll: number[] = [];
  const lateAll: number[] = [];
  const exclAll: number[] = [];
  const days = new Int32Array(n);
  let dayMin = Infinity;
  let dayMax = -Infinity;

  for (let i = 0; i < n; i += 1) {
    const a = atoms[i];
    const d = parseDayIdx(a.created_day);
    days[i] = d;
    if (d < dayMin) dayMin = d;
    if (d > dayMax) dayMax = d;

    if (a.cohort === 'early') earlyAll.push(i);
    else if (a.cohort === 'late') lateAll.push(i);
    else exclAll.push(i);
  }

  const byLowStar = (ia: number, ib: number) =>
    (atoms[ia].rating <= 2 ? 0 : 1) - (atoms[ib].rating <= 2 ? 0 : 1);
  earlyAll.sort(byLowStar);
  lateAll.sort(byLowStar);

  if (mode === 'surface') {
    const allIdx = earlyAll.concat(lateAll, exclAll);
    const pk = packGrid(allIdx, padX, padY, uw, uh);
    for (const p of pk.pts) {
      xs[p.i] = p.x;
      ys[p.i] = p.y;
      rs[p.i] = pk.r;
      const a = atoms[p.i];
      cols[p.i] =
        a.cohort === 'excluded'
          ? 'rgba(134, 134, 144, 0.22)'
          : a.rating <= 2
            ? COLORS.low
            : COLORS.high;
    }
  } else if (mode === 'scope') {
    const leftW = uw * 0.48;
    const rightW = uw * 0.46;
    const pL = packGrid(earlyAll.concat(lateAll), padX, padY + 12, leftW, uh - 22);
    const pR = packGrid(exclAll, padX + leftW + uw * 0.06, padY + 12, rightW, uh - 22);
    for (const p of pL.pts) {
      xs[p.i] = p.x;
      ys[p.i] = p.y;
      rs[p.i] = pL.r;
      cols[p.i] = atoms[p.i].rating <= 2 ? COLORS.low : COLORS.high;
    }
    for (const p of pR.pts) {
      xs[p.i] = p.x;
      ys[p.i] = p.y;
      rs[p.i] = pR.r;
      cols[p.i] = COLORS.excl;
    }
  } else if (mode === 'cohorts') {
    const pE = packGrid(earlyAll, padX, padY + 16, uw * 0.30, uh * 0.70);
    const pLa = packGrid(lateAll, padX + uw * 0.36, padY + 16, uw * 0.64, uh * 0.70);
    const pEx = packGrid(exclAll, padX, padY + uh * 0.85, uw, uh * 0.14);
    for (const p of pE.pts) {
      xs[p.i] = p.x;
      ys[p.i] = p.y;
      rs[p.i] = Math.min(3.4, pE.r);
      cols[p.i] = atoms[p.i].rating <= 2 ? COLORS.low : COLORS.high;
    }
    for (const p of pLa.pts) {
      xs[p.i] = p.x;
      ys[p.i] = p.y;
      rs[p.i] = Math.min(3.4, pLa.r);
      cols[p.i] = atoms[p.i].rating <= 2 ? COLORS.low : COLORS.high;
    }
    for (const p of pEx.pts) {
      xs[p.i] = p.x;
      ys[p.i] = p.y;
      rs[p.i] = 1.0;
      cols[p.i] = COLORS.exclSoft;
    }
  } else if (mode === 'split') {
    const colW = (uw - 30) / 3;
    const rowH = uh * 0.37;
    for (let m = 0; m < MARKET_ORDER.length; m += 1) {
      const mkt = MARKET_ORDER[m];
      for (let c = 0; c < 2; c += 1) {
        const coh = c === 0 ? 'early' : 'late';
        const grp: number[] = [];
        for (let i = 0; i < n; i += 1) {
          if (atoms[i].cohort === coh && atoms[i].market === mkt) {
            grp.push(i);
          }
        }
        grp.sort(byLowStar);
        const x0 = padX + 14 + m * (colW + 10);
        const y0 = padY + 20 + c * (rowH + 18);
        const pk = packGrid(grp, x0, y0, colW - 10, rowH - 10);
        for (const p of pk.pts) {
          xs[p.i] = p.x;
          ys[p.i] = p.y;
          rs[p.i] = Math.max(1.5, Math.min(3.9, pk.r));
          cols[p.i] = atoms[p.i].rating <= 2 ? COLORS.low : COLORS.high;
        }
      }
    }
    for (let i = 0; i < n; i += 1) {
      if (atoms[i].cohort === 'excluded') {
        xs[i] = width * 0.5 + Math.sin(i * 12.9898) * uw * 0.45;
        ys[i] = height - 8;
        rs[i] = 0.85;
        cols[i] = 'rgba(134, 134, 144, 0.08)';
      }
    }
  } else {
    const span = Math.max(1, dayMax - dayMin);
    const bandH = (uh - 32) / 3;
    const mColors = [COLORS.us, COLORS.de, COLORS.jp];
    for (let i = 0; i < n; i += 1) {
      const a = atoms[i];
      const mIdx = Math.max(0, MARKET_ORDER.indexOf(a.market));
      const tx = padX + 38 + ((days[i] - dayMin) / span) * (uw - 48);
      const jitter = (Math.sin(i * 78.233) * 43758.5453) % 1;
      const jf = Math.abs(jitter) - 0.5;
      const ty = padY + 12 + mIdx * bandH + bandH * 0.5 + jf * bandH * 0.62;
      xs[i] = tx;
      ys[i] = ty;
      rs[i] = a.cohort === 'excluded' ? 1.15 : 2.15;
      cols[i] =
        a.cohort === 'excluded'
          ? 'rgba(148, 148, 158, 0.22)'
          : a.rating <= 2
            ? COLORS.low
            : mColors[mIdx];
    }
  }

  return { xs, ys, rs, cols, dayMin, dayMax };
}
