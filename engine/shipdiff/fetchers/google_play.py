"""Google Play review fetcher using manual continuation_token pagination.

NEVER calls reviews_all(). Uses paired (lang, country), polite pacing, and a
seen_review_ids circuit breaker to stop on ghost continuation tokens.
"""

from __future__ import annotations

import json
import random
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any, Callable

from google_play_scraper import Sort, reviews as gplay_reviews

from shipdiff.db import insert_fetch_run, upsert_records
from shipdiff.schemas import (
    UnifiedRecord,
    compute_reply_latency_hours,
    hash_pii,
    normalize_full_text,
    redact_pii_text,
    utc_now_iso,
)

SOURCE_NAME = "google_play"
COMPLIANCE_TIER = "public_store_unauthenticated_feed"


def _to_iso_utc(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        dt = val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    if isinstance(val, str):
        return val
    return str(val)


def fetch_google_play_package(
    conn: sqlite3.Connection,
    *,
    matchup_id: str,
    brand_id: str,
    app_name: str,
    package: str,
    lang: str,
    country: str,
    max_pages: int = 15,
    page_size: int = 199,
    delay_range: tuple[float, float] = (1.5, 2.8),
    reviews_fn: Callable[..., tuple[list[dict[str, Any]], Any]] | None = None,
    sleep_fn: Callable[[float], Any] = time.sleep,
) -> dict[str, Any]:
    """Fetch Google Play reviews with manual continuation_token loop and circuit breaker."""
    started_at = utc_now_iso()
    fetcher = reviews_fn or gplay_reviews
    seen_review_ids: set[str] = set()
    continuation_token: Any = None
    total_fetched = 0
    retries = 0
    empty_shells = 0
    stopped_reason = "max_pages_reached"
    notes_parts: list[str] = []

    cc = country.lower().strip()
    lg = lang.lower().strip()
    market = cc.upper()

    for page in range(1, max_pages + 1):
        if page > 1:
            lo, hi = delay_range
            if hi > 0:
                sleep_fn(random.uniform(lo, hi))

        batch: list[dict[str, Any]] | None = None
        next_token: Any = None
        last_err: str | None = None

        for attempt in range(3):
            try:
                batch, next_token = fetcher(
                    package,
                    lang=lg,
                    country=cc,
                    sort=Sort.NEWEST,
                    count=page_size,
                    continuation_token=continuation_token,
                )
                last_err = None
                break
            except Exception as exc:  # noqa: BLE001 - network/scraper errors logged
                last_err = f"{type(exc).__name__}: {exc}"
                retries += 1
                if attempt < 2 and delay_range[1] > 0:
                    sleep_fn(2.5 * (attempt + 1))

        if last_err is not None:
            empty_shells += 1
            stopped_reason = f"error_page_{page}"
            notes_parts.append(last_err[:160])
            break

        if not batch:
            stopped_reason = "empty_batch"
            break

        page_records: list[UnifiedRecord] = []
        new_count = 0

        for item in batch:
            raw_id = str(item.get("reviewId") or "").strip()
            if not raw_id or raw_id in seen_review_ids:
                continue
            seen_review_ids.add(raw_id)
            new_count += 1

            raw_body = str(item.get("content") or "")
            body = redact_pii_text(raw_body)
            full_text = normalize_full_text(None, body)

            created_at = _to_iso_utc(item.get("at"))
            raw_reply = item.get("replyContent")
            reply_content = redact_pii_text(str(raw_reply)) if raw_reply else None
            replied_at = _to_iso_utc(item.get("repliedAt"))
            reply_latency = compute_reply_latency_hours(created_at, replied_at)

            score = item.get("score")
            rating = int(score) if score is not None else None
            version = item.get("reviewCreatedVersion") or item.get("appVersion")
            thumbs_up = int(item.get("thumbsUpCount") or 0)
            author_name = str(item.get("userName") or "anonymous")

            record_id = f"gplay:{matchup_id}:{brand_id}:{package}:{lg}_{cc}:{raw_id}"
            page_records.append(
                UnifiedRecord(
                    record_id=record_id,
                    matchup_id=matchup_id,
                    brand_id=brand_id,
                    app_name=app_name,
                    source=SOURCE_NAME,
                    source_compliance_tier=COMPLIANCE_TIER,
                    source_record_id=raw_id,
                    market=market,
                    lang=lg,
                    rating=rating,
                    version=str(version).strip() if version else None,
                    created_at=created_at,
                    author_hash=hash_pii(author_name),
                    title=None,
                    body=body,
                    full_text=full_text,
                    thumbs_up=thumbs_up,
                    reply_content=reply_content,
                    replied_at=replied_at,
                    reply_latency_hours=reply_latency,
                    extra_json=json.dumps(
                        {
                            "package": package,
                            "lang": lg,
                            "country": cc,
                            "app_version": item.get("appVersion"),
                        },
                        ensure_ascii=False,
                    ),
                )
            )

        if new_count == 0:
            stopped_reason = "circuit_breaker_zero_new_ids"
            notes_parts.append(f"p{page}:0_new_of_{len(batch)}")
            break

        upsert_records(conn, page_records)
        total_fetched += len(page_records)

        if next_token is None:
            stopped_reason = "no_continuation_token"
            break
        continuation_token = next_token

    status = "ok" if total_fetched > 0 else "empty"
    finished_at = utc_now_iso()
    run_info = {
        "matchup_id": matchup_id,
        "source": SOURCE_NAME,
        "target": f"{app_name}:{package}:{lg}_{cc}",
        "status": status,
        "fetched_count": total_fetched,
        "empty_shells": empty_shells,
        "retries": retries,
        "stopped_reason": stopped_reason,
        "started_at": started_at,
        "finished_at": finished_at,
        "notes": "; ".join(notes_parts) if notes_parts else None,
    }
    insert_fetch_run(conn, run_info)
    return run_info
