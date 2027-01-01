/**
 * Loopback-only client for ShipDiff V3 Live Demo Server (`http://127.0.0.1:8787`).
 * Strictly silent on failure when running in public offline portfolio mode.
 */

import type {
  DiscoverResponse,
  LiveHealth,
  LiveReviewResponse,
  PlatformId,
  StartLiveRunRequest,
  StartLiveRunResponse,
  StreamEventV3,
} from './types';

export const LIVE_BASE_URL = 'http://127.0.0.1:8787';

const SSE_EVENT_NAMES = [
  'run.started',
  'card.ingested',
  'target.fetch_warning',
  'stats.checked',
  'extraction.verified',
  'extraction.rejected',
  'audit.completed',
  'run.completed',
  'run.failed',
  'run.cancelled',
] as const;

const TERMINAL_EVENTS = new Set<string>(['run.completed', 'run.failed', 'run.cancelled']);

export async function probeLiveHealth(timeoutMs = 1400): Promise<LiveHealth | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(`${LIVE_BASE_URL}/api/v3/health`, {
      method: 'GET',
      signal: controller.signal,
      cache: 'no-store',
    });
    if (!resp.ok) return null;
    const data = (await resp.json()) as LiveHealth;
    if (data && data.ok === true && data.service === 'shipdiff-v3-live-demo') {
      return data;
    }
    return null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export async function discoverLiveTargets(
  query: string,
  platforms: PlatformId[],
  signal?: AbortSignal
): Promise<DiscoverResponse> {
  const params = new URLSearchParams({
    q: query.trim(),
    platforms: platforms.join(','),
  });
  const resp = await fetch(`${LIVE_BASE_URL}/api/v3/discover?${params.toString()}`, {
    method: 'GET',
    signal,
    cache: 'no-store',
  });
  if (!resp.ok) {
    throw new Error(`搜索候选失败 (HTTP ${resp.status})`);
  }
  return (await resp.json()) as DiscoverResponse;
}

export async function startLiveRun(req: StartLiveRunRequest): Promise<StartLiveRunResponse> {
  const resp = await fetch(`${LIVE_BASE_URL}/api/v3/runs`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  });
  const data = (await resp.json()) as StartLiveRunResponse & { message?: string; error?: string };
  if (!resp.ok || !data.ok) {
    throw new Error(data.message || data.error || `启动实时调研失败 (HTTP ${resp.status})`);
  }
  return data;
}

export function subscribeLiveRunEvents(
  runId: string,
  onEvent: (ev: StreamEventV3) => void,
  onConnectionError?: () => void
): () => void {
  if (typeof EventSource === 'undefined') {
    onConnectionError?.();
    return () => {};
  }

  const url = `${LIVE_BASE_URL}/api/v3/runs/${encodeURIComponent(runId)}/events`;
  const source = new EventSource(url);
  let closed = false;

  const closeCleanly = () => {
    if (closed) return;
    closed = true;
    source.close();
  };

  const handleMessage = (eventName: string, raw: MessageEvent<string>) => {
    if (closed) return;
    try {
      const parsed = JSON.parse(raw.data) as Partial<StreamEventV3>;
      const ev: StreamEventV3 = {
        schema_version: parsed.schema_version,
        run_id: parsed.run_id ?? runId,
        seq: typeof parsed.seq === 'number' ? parsed.seq : Number(raw.lastEventId || 0),
        elapsed_ms: parsed.elapsed_ms,
        real_elapsed_ms: parsed.real_elapsed_ms,
        compressed_wait_ms: parsed.compressed_wait_ms,
        type: parsed.type || eventName,
        payload:
          parsed.payload && typeof parsed.payload === 'object'
            ? (parsed.payload as Record<string, unknown>)
            : {},
      };
      onEvent(ev);
      if (TERMINAL_EVENTS.has(ev.type)) {
        closeCleanly();
      }
    } catch {
      // Ignore malformed chunk cleanly without crashing stream
    }
  };

  for (const evName of SSE_EVENT_NAMES) {
    source.addEventListener(evName, (evt) => handleMessage(evName, evt as MessageEvent<string>));
  }

  source.onmessage = (evt) => handleMessage('message', evt as MessageEvent<string>);
  source.onerror = () => {
    if (!closed) {
      onConnectionError?.();
    }
  };

  return closeCleanly;
}

export async function submitLiveReview(
  runId: string,
  question: string,
  metricId?: string
): Promise<LiveReviewResponse> {
  const resp = await fetch(`${LIVE_BASE_URL}/api/v3/runs/${encodeURIComponent(runId)}/review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question: question.trim(),
      metric_id: metricId,
    }),
  });
  const data = (await resp.json()) as LiveReviewResponse & { message?: string; error?: string };
  if (!resp.ok || !data.ok) {
    throw new Error(data.message || data.error || `复查请求失败 (HTTP ${resp.status})`);
  }
  return data;
}
