"""Apple iTunes RSS customer review fetcher with Akamai empty-shell retry queue.

Endpoint pattern (strict camelCase sortBy=mostRecent):
  https://itunes.apple.com/{cc}/rss/customerreviews/page={1..10}/id={APP_ID}/sortBy=mostRecent/{json|xml}?cb={rand8}

Live-verified behavior: Akamai sometimes returns empty-shell HTTP 200 (~875-899 bytes,
no `feed.entry`) on bursts or missing `?cb=`. Empty pages are enqueued onto a
retry_queue with exponential-ish backoff, alternating `/json` and `/xml` formats.
A page is ONLY treated as the tail page when `1 <= review_count <= 49` or `page == 10`.
"""

from __future__ import annotations

import json
import os
import random
import sqlite3
import string
import time
import xml.etree.ElementTree as ET
from collections import deque
from typing import Any

import httpx

from shipdiff.db import insert_fetch_run, upsert_records
from shipdiff.schemas import (
    UnifiedRecord,
    hash_pii,
    normalize_full_text,
    redact_pii_text,
    utc_now_iso,
)

SOURCE_NAME = "apple_rss"
COMPLIANCE_TIER = "public_store_unauthenticated_feed"

CHROME_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

COUNTRY_TO_LANG: dict[str, str] = {
    "us": "en",
    "gb": "en",
    "ca": "en",
    "au": "en",
    "cn": "zh",
    "hk": "zh",
    "tw": "zh",
    "jp": "ja",
    "de": "de",
    "fr": "fr",
    "kr": "ko",
}

_ATOM_NS = "http://www.w3.org/2005/Atom"
_IM_NS = "http://itunes.apple.com/rss"


def _rand_cb(length: int = 8) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))


def build_apple_rss_url(
    country: str,
    app_id: str,
    page: int,
    fmt: str = "json",
    cb: str | None = None,
) -> str:
    """Build strict camelCase sortBy=mostRecent Apple RSS URL with cache-buster."""
    cc = country.lower().strip()
    cache_bust = cb or _rand_cb(8)
    return (
        f"https://itunes.apple.com/{cc}/rss/customerreviews/"
        f"page={page}/id={app_id}/sortBy=mostRecent/{fmt}?cb={cache_bust}"
    )


def _extract_label(obj: Any) -> str | None:
    if isinstance(obj, dict):
        val = obj.get("label")
        return str(val) if val is not None else None
    if isinstance(obj, str):
        return obj
    return None


def parse_apple_json(
    payload: dict[str, Any],
    *,
    matchup_id: str,
    brand_id: str,
    app_name: str,
    app_id: str,
    country: str,
) -> list[UnifiedRecord]:
    """Parse Apple RSS JSON response into UnifiedRecord list (skips app metadata entry)."""
    feed = payload.get("feed") if isinstance(payload, dict) else None
    if not isinstance(feed, dict):
        return []
    entries = feed.get("entry")
    if not entries:
        return []
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        return []

    cc = country.lower().strip()
    lang = COUNTRY_TO_LANG.get(cc, "en")
    records: list[UnifiedRecord] = []

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        rating_raw = _extract_label(entry.get("im:rating"))
        if rating_raw is None:
            # First entry in some Apple RSS payloads is app metadata, not a review.
            continue
        try:
            rating = int(rating_raw)
        except ValueError:
            continue

        entry_id = _extract_label(entry.get("id")) or ""
        if not entry_id:
            continue

        author_obj = entry.get("author") or {}
        author_name = (
            _extract_label(author_obj.get("name"))
            if isinstance(author_obj, dict)
            else "anonymous"
        ) or "anonymous"

        raw_title = _extract_label(entry.get("title")) or ""
        raw_body = _extract_label(entry.get("content")) or ""
        title = redact_pii_text(raw_title)
        body = redact_pii_text(raw_body)
        full_text = normalize_full_text(title, body)

        version = _extract_label(entry.get("im:version"))
        created_at = _extract_label(entry.get("updated"))
        vote_sum_raw = _extract_label(entry.get("im:voteSum")) or "0"
        vote_count_raw = _extract_label(entry.get("im:voteCount")) or "0"
        try:
            thumbs_up = int(vote_sum_raw)
        except ValueError:
            thumbs_up = 0

        record_id = f"apple:{matchup_id}:{brand_id}:{app_id}:{cc}:{entry_id}"
        records.append(
            UnifiedRecord(
                record_id=record_id,
                matchup_id=matchup_id,
                brand_id=brand_id,
                app_name=app_name,
                source=SOURCE_NAME,
                source_compliance_tier=COMPLIANCE_TIER,
                source_record_id=entry_id,
                market=cc.upper(),
                lang=lang,
                rating=rating,
                version=version,
                created_at=created_at,
                author_hash=hash_pii(author_name),
                title=title or None,
                body=body,
                full_text=full_text,
                thumbs_up=thumbs_up,
                extra_json=json.dumps(
                    {
                        "app_id": str(app_id),
                        "format": "json",
                        "vote_count": vote_count_raw,
                    },
                    ensure_ascii=False,
                ),
            )
        )
    return records


def parse_apple_xml(
    xml_text: str,
    *,
    matchup_id: str,
    brand_id: str,
    app_name: str,
    app_id: str,
    country: str,
) -> list[UnifiedRecord]:
    """Parse Apple RSS Atom XML response into UnifiedRecord list."""
    if not xml_text or not xml_text.strip():
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    cc = country.lower().strip()
    lang = COUNTRY_TO_LANG.get(cc, "en")
    records: list[UnifiedRecord] = []

    ns = {"atom": _ATOM_NS, "im": _IM_NS}
    entries = root.findall("atom:entry", ns)
    if not entries:
        # Fallback if default namespace was stripped
        entries = root.findall("entry")

    for entry in entries:
        rating_el = entry.find("im:rating", ns)
        if rating_el is None or not (rating_el.text or "").strip():
            continue
        try:
            rating = int(rating_el.text.strip())
        except ValueError:
            continue

        id_el = entry.find("atom:id", ns)
        if id_el is None:
            id_el = entry.find("id")
        entry_id = (id_el.text or "").strip() if id_el is not None else ""
        if not entry_id:
            continue

        author_name = "anonymous"
        author_name_el = entry.find("atom:author/atom:name", ns)
        if author_name_el is None:
            author_name_el = entry.find("author/name")
        if author_name_el is not None and author_name_el.text:
            author_name = author_name_el.text.strip()

        title_el = entry.find("atom:title", ns)
        if title_el is None:
            title_el = entry.find("title")
        raw_title = (title_el.text or "").strip() if title_el is not None else ""

        content_el = entry.find("atom:content[@type='text']", ns)
        if content_el is None:
            content_el = entry.find("atom:content", ns)
        if content_el is None:
            content_el = entry.find("content")
        raw_body = (content_el.text or "").strip() if content_el is not None else ""

        title = redact_pii_text(raw_title)
        body = redact_pii_text(raw_body)
        full_text = normalize_full_text(title, body)

        version_el = entry.find("im:version", ns)
        version = (version_el.text or "").strip() if version_el is not None and version_el.text else None

        updated_el = entry.find("atom:updated", ns)
        if updated_el is None:
            updated_el = entry.find("updated")
        created_at = (updated_el.text or "").strip() if updated_el is not None and updated_el.text else None

        vote_sum_el = entry.find("im:voteSum", ns)
        vote_count_el = entry.find("im:voteCount", ns)
        try:
            thumbs_up = int((vote_sum_el.text or "0").strip()) if vote_sum_el is not None else 0
        except ValueError:
            thumbs_up = 0
        vote_count_raw = (vote_count_el.text or "0").strip() if vote_count_el is not None else "0"

        record_id = f"apple:{matchup_id}:{brand_id}:{app_id}:{cc}:{entry_id}"
        records.append(
            UnifiedRecord(
                record_id=record_id,
                matchup_id=matchup_id,
                brand_id=brand_id,
                app_name=app_name,
                source=SOURCE_NAME,
                source_compliance_tier=COMPLIANCE_TIER,
                source_record_id=entry_id,
                market=cc.upper(),
                lang=lang,
                rating=rating,
                version=version,
                created_at=created_at,
                author_hash=hash_pii(author_name),
                title=title or None,
                body=body,
                full_text=full_text,
                thumbs_up=thumbs_up,
                extra_json=json.dumps(
                    {
                        "app_id": str(app_id),
                        "format": "xml",
                        "vote_count": vote_count_raw,
                    },
                    ensure_ascii=False,
                ),
            )
        )
    return records


def _parse_response(
    resp: httpx.Response,
    fmt: str,
    *,
    matchup_id: str,
    brand_id: str,
    app_name: str,
    app_id: str,
    country: str,
) -> list[UnifiedRecord]:
    if fmt == "json":
        try:
            payload = resp.json()
        except json.JSONDecodeError:
            return []
        return parse_apple_json(
            payload,
            matchup_id=matchup_id,
            brand_id=brand_id,
            app_name=app_name,
            app_id=app_id,
            country=country,
        )
    return parse_apple_xml(
        resp.text,
        matchup_id=matchup_id,
        brand_id=brand_id,
        app_name=app_name,
        app_id=app_id,
        country=country,
    )


def fetch_apple_app_market(
    conn: sqlite3.Connection,
    *,
    matchup_id: str,
    brand_id: str,
    app_name: str,
    app_id: str,
    country: str,
    max_pages: int = 10,
    delay_range: tuple[float, float] = (1.5, 2.2),
    retry_backoffs: tuple[float, ...] = (3.0, 6.0, 10.0, 15.0),
    client: httpx.Client | None = None,
    sleep_fn: Any = time.sleep,
) -> dict[str, Any]:
    """Fetch up to max_pages of Apple RSS reviews for one app/market with checkpointing."""
    started_at = utc_now_iso()
    cc = country.lower().strip()
    max_pages = min(max(1, max_pages), 10)
    own_client = client is None
    if own_client:
        hdrs = {
            "User-Agent": CHROME_UA,
            "Accept": "application/json, application/atom+xml, application/xml;q=0.9, */*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
        }
        try:
            client = httpx.Client(headers=hdrs, timeout=20.0, follow_redirects=True)
        except ImportError:
            http_proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY")
            client = httpx.Client(headers=hdrs, timeout=20.0, follow_redirects=True, trust_env=False, proxy=http_proxy or None)

    assert client is not None
    total_fetched = 0
    seen_ids: set[str] = set()
    empty_shells = 0
    retries = 0
    tail_page_seen: int | None = None
    stopped_reason = "max_pages_reached"
    notes_parts: list[str] = []
    retry_queue: deque[tuple[int, int, str]] = deque()
    first_request = True

    def _polite_sleep(delay: float) -> None:
        if delay > 0:
            sleep_fn(delay)

    def _do_request(page: int, fmt: str) -> tuple[list[UnifiedRecord], int | None, str | None]:
        nonlocal first_request
        if not first_request:
            lo, hi = delay_range
            if hi > 0:
                _polite_sleep(random.uniform(lo, hi))
        first_request = False

        url = build_apple_rss_url(cc, app_id, page, fmt=fmt)
        try:
            resp = client.get(url)
        except httpx.HTTPError as exc:
            return [], None, f"http_error:{type(exc).__name__}"

        if resp.status_code != 200:
            return [], resp.status_code, f"status_{resp.status_code}"

        recs = _parse_response(
            resp,
            fmt,
            matchup_id=matchup_id,
            brand_id=brand_id,
            app_name=app_name,
            app_id=app_id,
            country=cc,
        )
        return recs, 200, None

    try:
        # Initial sequential sweep over pages 1..max_pages
        for page in range(1, max_pages + 1):
            if tail_page_seen is not None and page > tail_page_seen:
                break
            recs, status_code, err = _do_request(page, "json")
            if err is not None or not recs:
                empty_shells += 1
                next_fmt = "xml"
                retry_queue.append((page, 0, next_fmt))
                notes_parts.append(f"p{page}:empty_or_err({err or f'len0_http{status_code}'})")
                continue

            # Valid non-empty page -> checkpoint immediately
            upsert_records(conn, recs)
            new_recs = [r for r in recs if r.source_record_id not in seen_ids]
            for r in new_recs:
                seen_ids.add(r.source_record_id)
            total_fetched += len(new_recs)

            # Only judge tail page when 1 <= review_count <= 49 or page == 10
            if 1 <= len(recs) <= 49:
                tail_page_seen = page
                stopped_reason = f"tail_page_{page}_count_{len(recs)}"
                break
            if page == 10:
                stopped_reason = "cap_page_10"

        # Drain retry_queue with backoff, alternating /xml and /json
        while retry_queue:
            page, attempt, fmt = retry_queue.popleft()
            if tail_page_seen is not None and page > tail_page_seen:
                continue
            if attempt >= len(retry_backoffs):
                notes_parts.append(f"p{page}:exhausted_retries")
                if stopped_reason == "max_pages_reached" and total_fetched == 0:
                    stopped_reason = "persistent_empty_shell"
                continue

            backoff = retry_backoffs[attempt]
            retries += 1
            _polite_sleep(backoff)

            recs, status_code, err = _do_request(page, fmt)
            if err is not None or not recs:
                empty_shells += 1
                alt_fmt = "json" if fmt == "xml" else "xml"
                retry_queue.append((page, attempt + 1, alt_fmt))
                continue

            upsert_records(conn, recs)
            new_recs = [r for r in recs if r.source_record_id not in seen_ids]
            for r in new_recs:
                seen_ids.add(r.source_record_id)
            total_fetched += len(new_recs)
            notes_parts.append(f"p{page}:recovered_{fmt}_attempt{attempt + 1}_n{len(recs)}")

            if 1 <= len(recs) <= 49:
                tail_page_seen = min(tail_page_seen, page) if tail_page_seen is not None else page
                stopped_reason = f"tail_page_{page}_count_{len(recs)}"

    finally:
        if own_client:
            client.close()

    status = "ok" if total_fetched > 0 else "empty"
    if total_fetched == 0 and stopped_reason == "max_pages_reached":
        stopped_reason = "persistent_empty_shell"
    elif total_fetched > 0 and empty_shells > 0 and stopped_reason == "max_pages_reached":
        stopped_reason = "completed_with_empty_shells"

    finished_at = utc_now_iso()
    run_info = {
        "matchup_id": matchup_id,
        "source": SOURCE_NAME,
        "target": f"{app_name}:{app_id}:{cc.upper()}",
        "status": status,
        "fetched_count": total_fetched,
        "empty_shells": empty_shells,
        "retries": retries,
        "stopped_reason": stopped_reason,
        "started_at": started_at,
        "finished_at": finished_at,
        "notes": "; ".join(notes_parts[:20]) if notes_parts else None,
    }
    insert_fetch_run(conn, run_info)
    return run_info
