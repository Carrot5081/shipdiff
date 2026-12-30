import type {
  EvalReport,
  Manifest,
  MatchupEvidence,
  MatchupSummary,
} from '../types/shipdiff';

async function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, {
    signal,
    cache: 'no-cache',
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status} loading ${url}`);
  }
  const contentType = res.headers.get('content-type') ?? '';
  if (contentType && !contentType.includes('json') && !contentType.includes('text/plain')) {
    throw new Error(`Unexpected content-type "${contentType}" from ${url}`);
  }
  return (await res.json()) as T;
}

export function fetchManifest(signal?: AbortSignal): Promise<Manifest> {
  return fetchJson<Manifest>('./data/manifest.json', signal);
}

export function fetchMatchupSummary(
  matchupId: string,
  signal?: AbortSignal
): Promise<MatchupSummary> {
  return fetchJson<MatchupSummary>(
    `./data/${encodeURIComponent(matchupId)}/summary.json`,
    signal
  );
}

export function fetchMatchupEvidence(
  matchupId: string,
  signal?: AbortSignal
): Promise<MatchupEvidence> {
  return fetchJson<MatchupEvidence>(
    `./data/${encodeURIComponent(matchupId)}/evidence.json`,
    signal
  );
}

export function fetchEvalReport(signal?: AbortSignal): Promise<EvalReport> {
  return fetchJson<EvalReport>('./data/eval_report.json', signal);
}
