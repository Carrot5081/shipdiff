"""SQLite persistence layer (WAL mode) for ShipDiff."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from shipdiff.schemas import ExtractionResult, UnifiedRecord, utc_now_iso

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "shipdiff.sqlite"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS records (
    record_id TEXT PRIMARY KEY,
    matchup_id TEXT NOT NULL,
    brand_id TEXT NOT NULL,
    app_name TEXT NOT NULL,
    source TEXT NOT NULL,
    source_compliance_tier TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    market TEXT NOT NULL,
    lang TEXT NOT NULL,
    rating INTEGER,
    version TEXT,
    created_at TEXT,
    author_hash TEXT NOT NULL,
    title TEXT,
    body TEXT NOT NULL,
    full_text TEXT NOT NULL,
    thumbs_up INTEGER DEFAULT 0,
    reply_content TEXT,
    replied_at TEXT,
    reply_latency_hours REAL,
    extra_json TEXT DEFAULT '{}',
    ingested_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_records_matchup ON records(matchup_id);
CREATE INDEX IF NOT EXISTS idx_records_matchup_brand ON records(matchup_id, brand_id);
CREATE INDEX IF NOT EXISTS idx_records_source_market ON records(matchup_id, source, market);
CREATE INDEX IF NOT EXISTS idx_records_version ON records(matchup_id, version);

CREATE TABLE IF NOT EXISTS fetch_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    matchup_id TEXT NOT NULL,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    status TEXT NOT NULL,
    fetched_count INTEGER DEFAULT 0,
    empty_shells INTEGER DEFAULT 0,
    retries INTEGER DEFAULT 0,
    stopped_reason TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_fetch_runs_matchup ON fetch_runs(matchup_id);

CREATE TABLE IF NOT EXISTS routed_queue (
    record_id TEXT PRIMARY KEY,
    matchup_id TEXT NOT NULL,
    tier TEXT NOT NULL,
    route_reason TEXT NOT NULL,
    selected INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_routed_queue_matchup ON routed_queue(matchup_id, selected);

CREATE TABLE IF NOT EXISTS extractions (
    record_id TEXT PRIMARY KEY,
    matchup_id TEXT NOT NULL,
    model_backend TEXT NOT NULL,
    taxonomy_version TEXT NOT NULL,
    category TEXT NOT NULL,
    sub_issue TEXT NOT NULL,
    severity TEXT NOT NULL,
    lifecycle_stage TEXT NOT NULL,
    sentiment TEXT NOT NULL,
    verbatim_quote TEXT NOT NULL,
    quote_start_py INTEGER,
    quote_end_py INTEGER,
    quote_start_utf16 INTEGER,
    quote_end_utf16 INTEGER,
    summary_zh TEXT DEFAULT '',
    summary_en TEXT DEFAULT '',
    confidence REAL DEFAULT 0.0,
    is_ironic_or_implicit INTEGER DEFAULT 0,
    l1_verified INTEGER DEFAULT 0,
    l1_error TEXT,
    l2_audited INTEGER DEFAULT 0,
    l2_verdict TEXT,
    l2_note TEXT,
    raw_json TEXT DEFAULT '{}',
    extracted_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_extractions_matchup ON extractions(matchup_id);
CREATE INDEX IF NOT EXISTS idx_extractions_category ON extractions(matchup_id, category);
CREATE INDEX IF NOT EXISTS idx_extractions_l1 ON extractions(matchup_id, l1_verified);
"""

_RECORD_COLUMNS = (
    "record_id",
    "matchup_id",
    "brand_id",
    "app_name",
    "source",
    "source_compliance_tier",
    "source_record_id",
    "market",
    "lang",
    "rating",
    "version",
    "created_at",
    "author_hash",
    "title",
    "body",
    "full_text",
    "thumbs_up",
    "reply_content",
    "replied_at",
    "reply_latency_hours",
    "extra_json",
    "ingested_at",
)

_EXTRACTION_COLUMNS = (
    "record_id",
    "matchup_id",
    "model_backend",
    "taxonomy_version",
    "category",
    "sub_issue",
    "severity",
    "lifecycle_stage",
    "sentiment",
    "verbatim_quote",
    "quote_start_py",
    "quote_end_py",
    "quote_start_utf16",
    "quote_end_utf16",
    "summary_zh",
    "summary_en",
    "confidence",
    "is_ironic_or_implicit",
    "l1_verified",
    "l1_error",
    "l2_audited",
    "l2_verdict",
    "l2_note",
    "raw_json",
    "extracted_at",
)


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open SQLite connection with WAL mode and 30s busy timeout."""
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db(target: sqlite3.Connection | str | Path | None = None) -> sqlite3.Connection:
    """Initialize schema on an existing connection or a new path."""
    if isinstance(target, sqlite3.Connection):
        conn = target
    else:
        conn = get_connection(target)
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    return conn


def upsert_records(
    conn: sqlite3.Connection,
    records: Iterable[UnifiedRecord | dict[str, Any]],
) -> int:
    """Idempotently upsert records into the records table."""
    rows: list[tuple[Any, ...]] = []
    for item in records:
        data = item.model_dump() if isinstance(item, UnifiedRecord) else dict(item)
        if not data.get("ingested_at"):
            data["ingested_at"] = utc_now_iso()
        if data.get("extra_json") is None:
            data["extra_json"] = "{}"
        elif not isinstance(data["extra_json"], str):
            data["extra_json"] = json.dumps(data["extra_json"], ensure_ascii=False)
        rows.append(tuple(data.get(col) for col in _RECORD_COLUMNS))

    if not rows:
        return 0

    placeholders = ", ".join(["?"] * len(_RECORD_COLUMNS))
    col_list = ", ".join(_RECORD_COLUMNS)
    update_cols = ", ".join(
        f"{c} = excluded.{c}" for c in _RECORD_COLUMNS if c != "record_id"
    )
    sql = (
        f"INSERT INTO records ({col_list}) VALUES ({placeholders}) "
        f"ON CONFLICT(record_id) DO UPDATE SET {update_cols}"
    )
    conn.executemany(sql, rows)
    conn.commit()
    return len(rows)


def insert_fetch_run(conn: sqlite3.Connection, run: dict[str, Any]) -> int:
    """Insert a fetch audit row and return its run_id."""
    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO fetch_runs (
            matchup_id, source, target, status, fetched_count,
            empty_shells, retries, stopped_reason, started_at, finished_at, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run["matchup_id"],
            run["source"],
            run["target"],
            run.get("status", "ok"),
            int(run.get("fetched_count", 0)),
            int(run.get("empty_shells", 0)),
            int(run.get("retries", 0)),
            run.get("stopped_reason"),
            run.get("started_at", now),
            run.get("finished_at", now),
            run.get("notes"),
        ),
    )
    conn.commit()
    return int(cur.lastrowid or 0)


def upsert_routed_queue(
    conn: sqlite3.Connection,
    items: Iterable[dict[str, Any]],
) -> int:
    """Idempotently upsert tiered routing decisions."""
    now = utc_now_iso()
    rows = [
        (
            item["record_id"],
            item["matchup_id"],
            item["tier"],
            item["route_reason"],
            int(bool(item.get("selected", 0))),
            item.get("created_at", now),
        )
        for item in items
    ]
    if not rows:
        return 0
    conn.executemany(
        """
        INSERT INTO routed_queue (record_id, matchup_id, tier, route_reason, selected, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(record_id) DO UPDATE SET
            matchup_id = excluded.matchup_id,
            tier = excluded.tier,
            route_reason = excluded.route_reason,
            selected = excluded.selected,
            created_at = excluded.created_at
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def upsert_extractions(
    conn: sqlite3.Connection,
    extractions: Iterable[ExtractionResult | dict[str, Any]],
) -> int:
    """Idempotently upsert structured extraction rows."""
    rows: list[tuple[Any, ...]] = []
    for item in extractions:
        data = item.model_dump() if isinstance(item, ExtractionResult) else dict(item)
        if not data.get("extracted_at"):
            data["extracted_at"] = utc_now_iso()
        if data.get("raw_json") is None:
            data["raw_json"] = "{}"
        elif not isinstance(data["raw_json"], str):
            data["raw_json"] = json.dumps(data["raw_json"], ensure_ascii=False)
        rows.append(tuple(data.get(col) for col in _EXTRACTION_COLUMNS))

    if not rows:
        return 0

    placeholders = ", ".join(["?"] * len(_EXTRACTION_COLUMNS))
    col_list = ", ".join(_EXTRACTION_COLUMNS)
    update_cols = ", ".join(
        f"{c} = excluded.{c}" for c in _EXTRACTION_COLUMNS if c != "record_id"
    )
    sql = (
        f"INSERT INTO extractions ({col_list}) VALUES ({placeholders}) "
        f"ON CONFLICT(record_id) DO UPDATE SET {update_cols}"
    )
    conn.executemany(sql, rows)
    conn.commit()
    return len(rows)


def get_records_by_matchup(
    conn: sqlite3.Connection, matchup_id: str
) -> list[dict[str, Any]]:
    """Fetch all records for a matchup ordered deterministically by record_id."""
    cur = conn.execute(
        "SELECT * FROM records WHERE matchup_id = ? ORDER BY record_id ASC",
        (matchup_id,),
    )
    return [dict(row) for row in cur.fetchall()]


def get_extractions_by_matchup(
    conn: sqlite3.Connection, matchup_id: str
) -> list[dict[str, Any]]:
    """Fetch all extractions for a matchup ordered deterministically by record_id."""
    cur = conn.execute(
        "SELECT * FROM extractions WHERE matchup_id = ? ORDER BY record_id ASC",
        (matchup_id,),
    )
    return [dict(row) for row in cur.fetchall()]


def get_fetch_runs(
    conn: sqlite3.Connection, matchup_id: str | None = None
) -> list[dict[str, Any]]:
    """Fetch audit logs from fetch_runs."""
    if matchup_id:
        cur = conn.execute(
            "SELECT * FROM fetch_runs WHERE matchup_id = ? ORDER BY run_id ASC",
            (matchup_id,),
        )
    else:
        cur = conn.execute("SELECT * FROM fetch_runs ORDER BY run_id ASC")
    return [dict(row) for row in cur.fetchall()]


def list_matchups(conn: sqlite3.Connection) -> list[str]:
    """Return sorted distinct matchup IDs present in records."""
    cur = conn.execute("SELECT DISTINCT matchup_id FROM records ORDER BY matchup_id ASC")
    return [str(row[0]) for row in cur.fetchall()]


def count_records_for_target(
    conn: sqlite3.Connection, matchup_id: str, source: str, app_name: str
) -> int:
    """Return existing record count for a specific matchup/source/app target."""
    cur = conn.execute(
        "SELECT COUNT(*) FROM records WHERE matchup_id = ? AND source = ? AND app_name = ?",
        (matchup_id, source, app_name),
    )
    return int(cur.fetchone()[0])


def compute_corpus_sha256(
    conn: sqlite3.Connection, matchup_id: str | None = None
) -> str:
    """Compute a deterministic SHA-256 fingerprint over canonical ingested records."""
    if matchup_id:
        cur = conn.execute(
            """
            SELECT record_id, source, market, rating, version, created_at, author_hash, full_text
            FROM records
            WHERE matchup_id = ?
            ORDER BY record_id ASC
            """,
            (matchup_id,),
        )
    else:
        cur = conn.execute(
            """
            SELECT record_id, source, market, rating, version, created_at, author_hash, full_text
            FROM records
            ORDER BY record_id ASC
            """
        )

    hasher = hashlib.sha256()
    for row in cur:
        payload = json.dumps(list(row), ensure_ascii=False, separators=(",", ":"))
        hasher.update(payload.encode("utf-8"))
        hasher.update(b"\n")
    return hasher.hexdigest()
