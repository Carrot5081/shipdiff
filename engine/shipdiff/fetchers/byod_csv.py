"""Enterprise BYOD CSV fetcher with automatic PII hashing and text redaction."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any

from shipdiff.db import insert_fetch_run, upsert_records
from shipdiff.schemas import (
    UnifiedRecord,
    compute_reply_latency_hours,
    hash_pii,
    normalize_full_text,
    redact_pii_text,
    utc_now_iso,
)

SOURCE_NAME = "byod_csv"
COMPLIANCE_TIER = "enterprise_byod_csv"

_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "source_record_id": ("record_id", "ticket_id", "id", "case_id", "feedback_id"),
    "brand_id": ("brand_id", "brand", "channel", "team", "segment"),
    "app_name": ("app_name", "product", "queue", "module"),
    "market": ("market", "region", "city", "country"),
    "lang": ("lang", "language", "locale"),
    "rating": ("rating", "score", "csat", "stars"),
    "version": ("version", "sprint", "release", "app_version"),
    "created_at": ("created_at", "timestamp", "date", "submitted_at"),
    "author": ("author", "user_id", "customer_id", "merchant_id", "reporter", "email", "phone"),
    "title": ("title", "subject", "summary"),
    "body": ("body", "content", "text", "description", "message", "comment"),
    "thumbs_up": ("thumbs_up", "upvotes", "votes", "priority_votes"),
    "reply_content": ("reply_content", "reply", "agent_reply", "resolution_note"),
    "replied_at": ("replied_at", "reply_time", "resolved_at"),
    "synthetic_label": ("synthetic_topic", "topic", "tag", "category_hint"),
}


def _resolve_columns(fieldnames: list[str]) -> dict[str, str]:
    lower_map = {name.strip().lower(): name for name in fieldnames if name}
    resolved: dict[str, str] = {}
    for canonical, aliases in _COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lower_map:
                resolved[canonical] = lower_map[alias]
                break
    return resolved


def _detect_lang(text: str) -> str:
    if not text:
        return "en"
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    return "zh" if cjk / max(1, len(text)) >= 0.12 else "en"


def ingest_byod_csv(
    conn: sqlite3.Connection,
    csv_path: str | Path,
    *,
    matchup_id: str = "byod_internal_tickets",
    default_brand_id: str = "internal_ops",
    default_app_name: str = "MerchantSupportPortal",
    is_synthetic: bool = True,
) -> dict[str, Any]:
    """Parse an enterprise BYOD CSV, apply PII hashing + redaction, and upsert into SQLite."""
    started_at = utc_now_iso()
    path = Path(csv_path)
    records: list[UnifiedRecord] = []

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"CSV has no header row: {path}")
        col_map = _resolve_columns(list(reader.fieldnames))
        if "body" not in col_map and "title" not in col_map:
            raise ValueError(
                f"CSV must contain at least one text column (body/content/text/title). Found: {reader.fieldnames}"
            )

        for idx, row in enumerate(reader, start=1):
            def _get(key: str) -> str:
                col = col_map.get(key)
                if not col:
                    return ""
                return str(row.get(col) or "").strip()

            src_id = _get("source_record_id") or f"row-{idx:05d}"
            brand_id = _get("brand_id") or default_brand_id
            app_name = _get("app_name") or default_app_name
            market = (_get("market") or "INTERNAL").upper()

            raw_title = _get("title")
            raw_body = _get("body")
            title = redact_pii_text(raw_title) if raw_title else None
            body = redact_pii_text(raw_body)
            full_text = normalize_full_text(title, body)
            if not full_text:
                continue

            lang = _get("lang").lower() or _detect_lang(full_text)
            rating_raw = _get("rating")
            rating: int | None = None
            if rating_raw:
                try:
                    rating = int(float(rating_raw))
                except ValueError:
                    rating = None

            version = _get("version") or None
            created_at = _get("created_at") or None
            raw_author = _get("author") or f"anon-{idx}"
            author_hash = hash_pii(raw_author)

            thumbs_raw = _get("thumbs_up")
            try:
                thumbs_up = int(thumbs_raw) if thumbs_raw else 0
            except ValueError:
                thumbs_up = 0

            raw_reply = _get("reply_content")
            reply_content = redact_pii_text(raw_reply) if raw_reply else None
            replied_at = _get("replied_at") or None
            reply_latency = compute_reply_latency_hours(created_at, replied_at)

            extra: dict[str, Any] = {
                "csv_file": path.name,
                "is_synthetic_demo": is_synthetic,
            }
            hint = _get("synthetic_label")
            if hint:
                extra["topic_hint"] = hint

            record_id = f"byod:{matchup_id}:{brand_id}:{src_id}"
            records.append(
                UnifiedRecord(
                    record_id=record_id,
                    matchup_id=matchup_id,
                    brand_id=brand_id,
                    app_name=app_name,
                    source=SOURCE_NAME,
                    source_compliance_tier=COMPLIANCE_TIER,
                    source_record_id=src_id,
                    market=market,
                    lang=lang,
                    rating=rating,
                    version=version,
                    created_at=created_at,
                    author_hash=author_hash,
                    title=title,
                    body=body,
                    full_text=full_text,
                    thumbs_up=thumbs_up,
                    reply_content=reply_content,
                    replied_at=replied_at,
                    reply_latency_hours=reply_latency,
                    extra_json=json.dumps(extra, ensure_ascii=False),
                )
            )

    upsert_records(conn, records)
    finished_at = utc_now_iso()
    run_info = {
        "matchup_id": matchup_id,
        "source": SOURCE_NAME,
        "target": path.name,
        "status": "ok" if records else "empty",
        "fetched_count": len(records),
        "empty_shells": 0,
        "retries": 0,
        "stopped_reason": "eof",
        "started_at": started_at,
        "finished_at": finished_at,
        "notes": f"synthetic={is_synthetic}; cols={sorted(col_map.keys())}",
    }
    insert_fetch_run(conn, run_info)
    return run_info
