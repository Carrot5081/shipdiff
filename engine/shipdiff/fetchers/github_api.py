"""GitHub REST API fetcher for public SDK issues (PRs excluded) and releases.

Respects the 60 req/hr unauthenticated rate limit via X-RateLimit-Remaining
and skips re-fetching when already cached in SQLite unless force=True.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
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

SOURCE_NAME = "github_api"
COMPLIANCE_TIER = "official_public_api"


def _has_cached_repo(conn: sqlite3.Connection, matchup_id: str, repo: str) -> bool:
    cur = conn.execute(
        """
        SELECT COUNT(*) FROM records
        WHERE matchup_id = ? AND source = ? AND extra_json LIKE ?
        """,
        (matchup_id, SOURCE_NAME, f'%"repo": "{repo}"%'),
    )
    return int(cur.fetchone()[0]) > 0


def _detect_lang(text: str) -> str:
    if not text:
        return "en"
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    return "zh" if cjk / max(1, len(text)) >= 0.12 else "en"


def fetch_github_repo(
    conn: sqlite3.Connection,
    *,
    matchup_id: str,
    brand_id: str,
    repo: str,
    max_issue_pages: int = 3,
    force: bool = False,
    min_remaining: int = 2,
    client: httpx.Client | None = None,
    sleep_fn: Any = time.sleep,
) -> dict[str, Any]:
    """Fetch up to max_issue_pages (state=all, PRs skipped) + 1 releases page."""
    started_at = utc_now_iso()
    if not force and _has_cached_repo(conn, matchup_id, repo):
        finished_at = utc_now_iso()
        run_info = {
            "matchup_id": matchup_id,
            "source": SOURCE_NAME,
            "target": repo,
            "status": "cached",
            "fetched_count": 0,
            "empty_shells": 0,
            "retries": 0,
            "stopped_reason": "already_cached",
            "started_at": started_at,
            "finished_at": finished_at,
            "notes": "Skipped network request; records already in SQLite",
        }
        insert_fetch_run(conn, run_info)
        return run_info

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ShipDiff-Research/0.1.0",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    own_client = client is None
    if own_client:
        try:
            client = httpx.Client(headers=headers, timeout=20.0, follow_redirects=True)
        except ImportError:
            http_proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY")
            client = httpx.Client(headers=headers, timeout=20.0, follow_redirects=True, trust_env=False, proxy=http_proxy or None)
    assert client is not None

    total_fetched = 0
    prs_skipped = 0
    releases_fetched = 0
    issues_fetched = 0
    retries = 0
    stopped_reason = "completed"
    notes_parts: list[str] = []
    rate_remaining: int | None = None

    def _check_rate_limit(resp: httpx.Response) -> bool:
        nonlocal rate_remaining
        rem_hdr = resp.headers.get("X-RateLimit-Remaining")
        if rem_hdr is not None:
            try:
                rate_remaining = int(rem_hdr)
                if rate_remaining <= min_remaining:
                    return True
            except ValueError:
                pass
        return False

    try:
        # 1. Fetch issues (skip pull requests)
        for page in range(1, max_issue_pages + 1):
            url = (
                f"https://api.github.com/repos/{repo}/issues"
                f"?state=all&per_page=100&page={page}&sort=updated&direction=desc"
            )
            try:
                resp = client.get(url)
            except httpx.HTTPError as exc:
                stopped_reason = f"http_error_{type(exc).__name__}"
                notes_parts.append(str(exc)[:120])
                break

            limit_hit = _check_rate_limit(resp)
            if resp.status_code in (403, 429):
                stopped_reason = f"rate_limited_http_{resp.status_code}"
                notes_parts.append(f"issues_p{page}:http{resp.status_code},rem={rate_remaining}")
                break
            if resp.status_code != 200:
                stopped_reason = f"http_{resp.status_code}"
                notes_parts.append(f"issues_p{page}:http{resp.status_code}")
                break

            items = resp.json()
            if not isinstance(items, list) or not items:
                break

            recs: list[UnifiedRecord] = []
            for item in items:
                if "pull_request" in item:
                    prs_skipped += 1
                    continue
                number = item.get("number")
                raw_title = str(item.get("title") or "")
                raw_body = str(item.get("body") or "")
                title = redact_pii_text(raw_title)
                body = redact_pii_text(raw_body)[:4000]
                full_text = normalize_full_text(title, body)
                user = item.get("user") or {}
                login = str(user.get("login") or "anonymous")
                labels = [lbl.get("name", "") for lbl in (item.get("labels") or []) if isinstance(lbl, dict)]
                reactions = item.get("reactions") or {}
                thumbs_up = int(reactions.get("+1") or 0) if isinstance(reactions, dict) else 0

                record_id = f"github:{matchup_id}:{brand_id}:{repo}:issue:{number}"
                recs.append(
                    UnifiedRecord(
                        record_id=record_id,
                        matchup_id=matchup_id,
                        brand_id=brand_id,
                        app_name=repo,
                        source=SOURCE_NAME,
                        source_compliance_tier=COMPLIANCE_TIER,
                        source_record_id=f"issue-{number}",
                        market="GLOBAL",
                        lang=_detect_lang(full_text),
                        rating=None,
                        version=None,
                        created_at=item.get("created_at"),
                        author_hash=hash_pii(login),
                        title=title or None,
                        body=body,
                        full_text=full_text,
                        thumbs_up=thumbs_up,
                        extra_json=json.dumps(
                            {
                                "repo": repo,
                                "item_type": "issue",
                                "state": item.get("state"),
                                "labels": labels,
                                "comments": item.get("comments", 0),
                                "html_url": item.get("html_url"),
                            },
                            ensure_ascii=False,
                        ),
                    )
                )

            if recs:
                upsert_records(conn, recs)
                issues_fetched += len(recs)
                total_fetched += len(recs)

            if limit_hit:
                stopped_reason = "rate_limit_guard"
                notes_parts.append(f"rem={rate_remaining}_after_issues_p{page}")
                break

            if len(items) < 100:
                break
            sleep_fn(0.4)

        # 2. Fetch 1 releases page if rate limit permits
        if stopped_reason == "completed":
            rel_url = f"https://api.github.com/repos/{repo}/releases?per_page=100&page=1"
            try:
                resp = client.get(rel_url)
                _check_rate_limit(resp)
                if resp.status_code == 200:
                    releases = resp.json()
                    if isinstance(releases, list) and releases:
                        rel_recs: list[UnifiedRecord] = []
                        for rel in releases:
                            rel_id = rel.get("id")
                            tag = str(rel.get("tag_name") or "").strip()
                            raw_title = str(rel.get("name") or tag)
                            raw_body = str(rel.get("body") or "")
                            title = redact_pii_text(raw_title)
                            body = redact_pii_text(raw_body)[:4000]
                            full_text = normalize_full_text(title, body)
                            author = rel.get("author") or {}
                            login = str(author.get("login") or "release-bot")
                            record_id = f"github:{matchup_id}:{brand_id}:{repo}:release:{rel_id}"
                            rel_recs.append(
                                UnifiedRecord(
                                    record_id=record_id,
                                    matchup_id=matchup_id,
                                    brand_id=brand_id,
                                    app_name=repo,
                                    source=SOURCE_NAME,
                                    source_compliance_tier=COMPLIANCE_TIER,
                                    source_record_id=f"release-{rel_id}",
                                    market="GLOBAL",
                                    lang=_detect_lang(full_text),
                                    rating=None,
                                    version=tag or None,
                                    created_at=rel.get("published_at") or rel.get("created_at"),
                                    author_hash=hash_pii(login),
                                    title=title or None,
                                    body=body,
                                    full_text=full_text,
                                    thumbs_up=0,
                                    extra_json=json.dumps(
                                        {
                                            "repo": repo,
                                            "item_type": "release",
                                            "tag_name": tag,
                                            "prerelease": bool(rel.get("prerelease", False)),
                                            "html_url": rel.get("html_url"),
                                        },
                                        ensure_ascii=False,
                                    ),
                                )
                            )
                        if rel_recs:
                            upsert_records(conn, rel_recs)
                            releases_fetched += len(rel_recs)
                            total_fetched += len(rel_recs)
                elif resp.status_code in (403, 429):
                    stopped_reason = f"rate_limited_releases_http_{resp.status_code}"
                    notes_parts.append(f"releases:http{resp.status_code},rem={rate_remaining}")
            except httpx.HTTPError as exc:
                notes_parts.append(f"releases_err:{type(exc).__name__}")
    finally:
        if own_client:
            client.close()

    notes_parts.append(f"issues={issues_fetched},prs_skipped={prs_skipped},releases={releases_fetched},rem={rate_remaining}")
    status = "ok" if total_fetched > 0 else "empty"
    finished_at = utc_now_iso()
    run_info = {
        "matchup_id": matchup_id,
        "source": SOURCE_NAME,
        "target": repo,
        "status": status,
        "fetched_count": total_fetched,
        "empty_shells": 0,
        "retries": retries,
        "stopped_reason": stopped_reason,
        "started_at": started_at,
        "finished_at": finished_at,
        "notes": "; ".join(notes_parts),
    }
    insert_fetch_run(conn, run_info)
    return run_info
