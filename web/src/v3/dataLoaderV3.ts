/**
 * Cached, WebCrypto-verified, generation-guarded V3 static JSON loader (G09, G11).
 * - Verifies byte length + SHA-256 prefix against manifest.json when WebCrypto is available.
 * - Immediately evicts failed Promises so retries recover cleanly.
 * - Sanitizes raw record_id prefixes from historical_audit extracted_citations before entering UI.
 */

import type {
  CanaryTestRunV3,
  CaptureWindowsFileV3,
  CardFlightSamplesFileV3,
  CohortAtomsFileV3,
  CorpusStatsV3,
  EvalV3,
  GatesReportV3,
  HistoricalAuditV3,
  IntegrityRecordV3,
  LoadedV3Bundle,
  ManifestFileEntry,
  McpTranscriptV3,
  PrimaryReportV3,
  ReplayEventV3,
  ReviewPresetV3,
  ToolGoldenCasesV3,
  V3Manifest,
} from './types';

const cache = new Map<string, Promise<unknown>>();
const MAX_CACHE_ENTRIES = 32;

function dataUrl(rel: string): string {
  const metaEnv = (import.meta as unknown as { env?: { BASE_URL?: string } }).env;
  const base = metaEnv?.BASE_URL || './';
  return `${base.replace(/\/$/, '')}/data-v3/${rel.replace(/^\//, '')}`;
}

export function clearV3Cache(): void {
  cache.clear();
}

function bufferToHex(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let out = '';
  for (let i = 0; i < bytes.length; i += 1) {
    out += bytes[i].toString(16).padStart(2, '0');
  }
  return out;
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

async function fetchVerifiedJson<T>(
  key: string,
  entry: ManifestFileEntry,
  signal?: AbortSignal
): Promise<{ data: T; integrity: IntegrityRecordV3 }> {
  const url = dataUrl(entry.file);
  const cacheKey = `verified:${url}:${entry.sha256}`;
  const existing = cache.get(cacheKey);
  if (existing) {
    return existing as Promise<{ data: T; integrity: IntegrityRecordV3 }>;
  }

  const p = (async () => {
    const t0 = typeof performance !== 'undefined' ? performance.now() : Date.now();
    const resp = await fetch(url, { signal });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status} while loading ${entry.file}`);
    }
    const buf = await resp.arrayBuffer();
    if (entry.bytes > 0 && buf.byteLength !== entry.bytes) {
      throw new Error(
        `Integrity size mismatch for ${key}: expected ${entry.bytes} bytes, got ${buf.byteLength}`
      );
    }

    let verified: boolean | 'unavailable' = 'unavailable';
    let actualShaPrefix: string | null = null;
    if (globalThis.crypto?.subtle?.digest) {
      const digest = await globalThis.crypto.subtle.digest('SHA-256', buf);
      const hex = bufferToHex(digest);
      actualShaPrefix = hex.slice(0, entry.sha256.length);
      verified = hex.startsWith(entry.sha256.toLowerCase());
      if (!verified) {
        throw new Error(
          `Integrity SHA-256 mismatch for ${key}: expected ${entry.sha256}, got ${actualShaPrefix}`
        );
      }
    }

    const text = new TextDecoder('utf-8').decode(buf);
    const data = JSON.parse(text) as T;
    const t1 = typeof performance !== 'undefined' ? performance.now() : Date.now();

    return {
      data,
      integrity: {
        key,
        file: entry.file,
        expectedSha256: entry.sha256,
        actualSha256Prefix: actualShaPrefix,
        bytes: buf.byteLength,
        verified,
        elapsedMs: Math.max(0, Math.round((t1 - t0) * 10) / 10),
      },
    };
  })().catch((err) => {
    cache.delete(cacheKey);
    throw err;
  });

  if (cache.size >= MAX_CACHE_ENTRIES) {
    const firstKey = cache.keys().next().value;
    if (firstKey) cache.delete(firstKey);
  }
  cache.set(cacheKey, p);
  return p;
}

function sanitizeRawRecordId(rid: string | null | undefined, fallback: string): string {
  if (!rid) return fallback;
  if (/^(gplay|apple|github|byod):/i.test(rid)) {
    return fallback;
  }
  return rid;
}

function sanitizeHistoricalAudit(raw: HistoricalAuditV3): HistoricalAuditV3 {
  return {
    ...raw,
    dji_vs_insta360: {
      ...raw.dji_vs_insta360,
      extracted_citations: (raw.dji_vs_insta360.extracted_citations ?? []).map((c, idx) => ({
        ...c,
        record_id: sanitizeRawRecordId(c.record_id, c.public_alias_id || `ext_${idx}`),
      })),
    },
  };
}

function sanitizePrimaryReport(raw: PrimaryReportV3): PrimaryReportV3 {
  return {
    ...raw,
    showcase_citation: {
      ...raw.showcase_citation,
      record_id: sanitizeRawRecordId(
        raw.showcase_citation.record_id,
        raw.showcase_citation.public_alias_id || raw.showcase_citation.citation_id
      ),
    },
    evidence_samples: (raw.evidence_samples ?? []).map((c) => ({
      ...c,
      record_id: sanitizeRawRecordId(c.record_id, c.public_alias_id || c.citation_id),
    })),
  };
}

export async function loadV3Manifest(signal?: AbortSignal): Promise<V3Manifest> {
  const manifest = await fetchCachedJson<V3Manifest>('manifest.json', signal);
  if (!manifest || manifest.schema_version !== '3.0.0' || !manifest.files?.primary_report) {
    throw new Error(
      `Unsupported or corrupted V3 manifest schema_version: ${String(manifest?.schema_version)}`
    );
  }
  return manifest;
}

export async function loadV3Bundle(signal?: AbortSignal): Promise<LoadedV3Bundle> {
  const manifest = await loadV3Manifest(signal);
  const f = manifest.files;

  const [
    primaryReportRes,
    replayEventsRes,
    reviewPresetsRes,
    historicalAuditRes,
    canaryTestRunRes,
    evalV3Res,
    cohortAtomsRes,
    captureWindowsRes,
    mcpTranscriptRes,
    toolGoldenCasesRes,
    cardFlightSamplesRes,
    gatesReportRes,
    corpusStatsRes,
  ] = await Promise.all([
    fetchVerifiedJson<PrimaryReportV3>('primary_report', f.primary_report, signal),
    fetchVerifiedJson<ReplayEventV3[]>('replay_events', f.replay_events, signal),
    fetchVerifiedJson<ReviewPresetV3[]>('review_presets', f.review_presets, signal),
    fetchVerifiedJson<HistoricalAuditV3>('historical_audit', f.historical_audit, signal),
    fetchVerifiedJson<CanaryTestRunV3>('canary_test_run', f.canary_test_run, signal),
    fetchVerifiedJson<EvalV3>('eval_v3', f.eval_v3, signal),
    fetchVerifiedJson<CohortAtomsFileV3>('cohort_atoms', f.cohort_atoms, signal),
    fetchVerifiedJson<CaptureWindowsFileV3>('capture_windows', f.capture_windows, signal),
    fetchVerifiedJson<McpTranscriptV3>('mcp_transcript', f.mcp_transcript, signal),
    fetchVerifiedJson<ToolGoldenCasesV3>('tool_golden_cases', f.tool_golden_cases, signal),
    fetchVerifiedJson<CardFlightSamplesFileV3>('card_flight_samples', f.card_flight_samples, signal),
    fetchVerifiedJson<GatesReportV3>('gates_report', f.gates_report, signal),
    fetchVerifiedJson<CorpusStatsV3>('corpus_stats', f.corpus_stats, signal),
  ]);

  const primaryReport = sanitizePrimaryReport(primaryReportRes.data);

  // Guard against cross-revision mismatch between manifest and primary report (G09)
  if (
    primaryReport.snapshot.snapshot_id !== manifest.snapshot_id ||
    primaryReport.snapshot.report_revision !== manifest.report_revision
  ) {
    throw new Error('Snapshot/revision mismatch between manifest and primary_report');
  }

  const integrity: IntegrityRecordV3[] = [
    primaryReportRes.integrity,
    replayEventsRes.integrity,
    reviewPresetsRes.integrity,
    historicalAuditRes.integrity,
    canaryTestRunRes.integrity,
    evalV3Res.integrity,
    cohortAtomsRes.integrity,
    captureWindowsRes.integrity,
    mcpTranscriptRes.integrity,
    toolGoldenCasesRes.integrity,
    cardFlightSamplesRes.integrity,
    gatesReportRes.integrity,
    corpusStatsRes.integrity,
  ];

  return {
    manifest,
    primaryReport,
    replayEvents: replayEventsRes.data,
    reviewPresets: reviewPresetsRes.data,
    historicalAudit: sanitizeHistoricalAudit(historicalAuditRes.data),
    canaryTestRun: canaryTestRunRes.data,
    evalV3: evalV3Res.data,
    cohortAtoms: cohortAtomsRes.data,
    captureWindows: captureWindowsRes.data,
    mcpTranscript: mcpTranscriptRes.data,
    toolGoldenCases: toolGoldenCasesRes.data,
    cardFlightSamples: cardFlightSamplesRes.data,
    gatesReport: gatesReportRes.data,
    corpusStats: corpusStatsRes.data,
    integrity,
  };
}
