/**
 * G09 Anti-Bleed Request Generation Guard.
 * Ensures late responses never overwrite a newer case/snapshot/revision,
 * and errors on the active request strictly clear stale data.
 */

export interface CaseGuardKey {
  caseId: string;
  snapshotId: string;
  revision: string;
}

export interface CaseGuardToken {
  gen: number;
  key: CaseGuardKey;
}

export class CaseRequestGuard {
  private gen = 0;
  private activeKey: CaseGuardKey | null = null;

  begin(key: CaseGuardKey): CaseGuardToken {
    this.gen += 1;
    this.activeKey = { ...key };
    return { gen: this.gen, key: { ...key } };
  }

  invalidate(): void {
    this.gen += 1;
    this.activeKey = null;
  }

  get currentGen(): number {
    return this.gen;
  }

  get currentKey(): CaseGuardKey | null {
    return this.activeKey ? { ...this.activeKey } : null;
  }

  isCurrent(token: CaseGuardToken, responseMeta?: Partial<CaseGuardKey>): boolean {
    if (token.gen !== this.gen) return false;
    if (!this.activeKey) return false;
    if (
      token.key.caseId !== this.activeKey.caseId ||
      token.key.snapshotId !== this.activeKey.snapshotId ||
      token.key.revision !== this.activeKey.revision
    ) {
      return false;
    }
    if (responseMeta) {
      if (responseMeta.caseId !== undefined && responseMeta.caseId !== this.activeKey.caseId) {
        return false;
      }
      if (
        responseMeta.snapshotId !== undefined &&
        responseMeta.snapshotId !== this.activeKey.snapshotId
      ) {
        return false;
      }
      if (responseMeta.revision !== undefined && responseMeta.revision !== this.activeKey.revision) {
        return false;
      }
    }
    return true;
  }
}

export interface GuardedLoadState<T> {
  status: 'idle' | 'loading' | 'ready' | 'error';
  data: T | null;
  error: string | null;
  activeCaseId: string | null;
}

export function applyGuardedSuccess<T>(
  prev: GuardedLoadState<T>,
  guard: CaseRequestGuard,
  token: CaseGuardToken,
  data: T,
  responseMeta?: Partial<CaseGuardKey>
): GuardedLoadState<T> {
  if (!guard.isCurrent(token, responseMeta)) {
    return prev;
  }
  return {
    status: 'ready',
    data,
    error: null,
    activeCaseId: token.key.caseId,
  };
}

export function applyGuardedError<T>(
  prev: GuardedLoadState<T>,
  guard: CaseRequestGuard,
  token: CaseGuardToken,
  errorMessage: string
): GuardedLoadState<T> {
  if (!guard.isCurrent(token)) {
    return prev;
  }
  // Errors on the active generation strictly clear stale payload (never leak previous case!)
  return {
    status: 'error',
    data: null,
    error: errorMessage,
    activeCaseId: token.key.caseId,
  };
}
