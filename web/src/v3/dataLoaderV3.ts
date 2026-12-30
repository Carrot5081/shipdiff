/**
 * Cached, generation-guarded V3 JSON loader with failed-Promise eviction & schema check (G09, G11).
 * Never caches failed Promises; rejects cross-revision or unknown schema_version payloads.
 */

import type {
  CanaryTestRunV3,
  EvalV3,
  HistoricalAuditV3,
  LoadedV3Bundle,
  PrimaryReportV3,
  ReplayEventV3,
  ReviewPresetV3,
  V3Manifest,
} from './types';

const cache = new Map<string, Promise<unknown>>();
const MAX_CACHE_ENTRIES = 24;

function dataUrl(rel: string): string {
  const metaEnv = (import.meta as unknown as { env?: { BASE_URL?: string } }).env;
  const base = metaEnv?.BASE_URL || './';
  return `${base.replace(/\/$/, '')}/data-v3/${rel.replace(/^\//, '')}`;
}

export function clearV3Cache(): void {
  cache.clear();
}

export function fetchCachedJson<T>(relPath: string, signal?: AbortSignal): Promise<T> {
  const url = dataUrl(relPath);
  const existing = cache.get(url);
  if (existing) {
    return existing as Promise<T>;
  }

  const p = fetch(url, { signal })
    .then(async (resp) => {
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status} while loading ${relPath}`);
      }
      return (await resp.json()) as T;
    })
    .catch((err) => {
      // Evict failed Promise immediately so retry works cleanly (G09)
      cache.delete(url);
      throw err;
    });

  if (cache.size >= MAX_CACHE_ENTRIES) {
    const firstKey = cache.keys().next().value;
    if (firstKey) cache.delete(firstKey);
  }
  cache.set(url, p);
  return p;
}

export async function loadV3Manifest(signal?: AbortSignal): Promise<V3Manifest> {
  const manifest = await fetchCachedJson<V3Manifest>('manifest.json', signal);
  if (!manifest || manifest.schema_version !== '3.0.0' || !manifest.files?.primary_report) {
    throw new Error(`Unsupported or corrupted V3 manifest schema_version: ${String(manifest?.schema_version)}`);
  }
  return manifest;
}

export async function loadV3Bundle(signal?: AbortSignal): Promise<LoadedV3Bundle> {
  const manifest = await loadV3Manifest(signal);
  const [primaryReport, replayEvents, reviewPresets, historicalAudit, canaryTestRun, evalV3] =
    await Promise.all([
      fetchCachedJson<PrimaryReportV3>(manifest.files.primary_report.file, signal),
      fetchCachedJson<ReplayEventV3[]>(manifest.files.replay_events.file, signal),
      fetchCachedJson<ReviewPresetV3[]>(manifest.files.review_presets.file, signal),
      fetchCachedJson<HistoricalAuditV3>(manifest.files.historical_audit.file, signal),
      fetchCachedJson<CanaryTestRunV3>(manifest.files.canary_test_run.file, signal),
      fetchCachedJson<EvalV3>(manifest.files.eval_v3.file, signal),
    ]);

  // Guard against cross-revision mismatch between manifest and report (G09)
  if (
    primaryReport.snapshot.snapshot_id !== manifest.snapshot_id ||
    primaryReport.snapshot.report_revision !== manifest.report_revision
  ) {
    throw new Error('Snapshot/revision mismatch between manifest and primary_report');
  }

  return {
    manifest,
    primaryReport,
    replayEvents,
    reviewPresets,
    historicalAudit,
    canaryTestRun,
    evalV3,
  };
}
