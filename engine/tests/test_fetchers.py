"""Unit tests for Apple RSS, Google Play, GitHub API, and BYOD CSV fetchers."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import respx

from shipdiff.db import get_fetch_runs, get_records_by_matchup, init_db
from shipdiff.fetchers.apple_rss import build_apple_rss_url, fetch_apple_app_market
from shipdiff.fetchers.byod_csv import ingest_byod_csv
from shipdiff.fetchers.github_api import fetch_github_repo
from shipdiff.fetchers.google_play import fetch_google_play_package
from shipdiff.schemas import hash_pii, redact_pii_text


def _apple_empty_shell_json() -> dict:
    return {
        "feed": {
            "author": {"name": {"label": "iTunes Store"}},
            "updated": {"label": "2026-12-30T00:00:00-07:00"},
            "rights": {"label": "Copyright 2008 Apple Inc."},
            "title": {"label": "iTunes Store: Customer Reviews"},
            "id": {"label": "https://itunes.apple.com/us/rss/customerreviews/page=1/id=123"},
        }
    }


def _apple_page_json(count: int, start_id: int = 1) -> dict:
    entries = []
    for i in range(start_id, start_id + count):
        entries.append(
            {
                "id": {"label": f"rev-{i}"},
                "author": {"name": {"label": f"user_{i}"}},
                "title": {"label": f"Title {i}"},
                "content": {"label": f"Body {i} 😡🔥 mail me test{i}@foo.bar"},
                "im:rating": {"label": "1" if i % 2 == 0 else "4"},
                "im:version": {"label": "2.1.0"},
                "im:voteSum": {"label": "3"},
                "im:voteCount": {"label": "5"},
                "updated": {"label": "2026-12-20T10:00:00-07:00"},
            }
        )
    return {"feed": {"entry": entries}}


def _apple_page_xml(count: int, start_id: int = 1) -> str:
    items = []
    for i in range(start_id, start_id + count):
        items.append(
            f"""
            <entry>
              <id>rev-{i}</id>
              <updated>2026-12-21T12:00:00-07:00</updated>
              <title>XML Title {i}</title>
              <content type="text">XML Body {i} worked via fallback</content>
              <im:rating>2</im:rating>
              <im:version>2.1.1</im:version>
              <im:voteSum>7</im:voteSum>
              <im:voteCount>9</im:voteCount>
              <author><name>xml_user_{i}</name></author>
            </entry>
            """
        )
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:im="http://itunes.apple.com/rss">'
        + "".join(items)
        + "</feed>"
    )


def test_apple_rss_url_strict_camelcase_and_cb() -> None:
    url = build_apple_rss_url("US", "1479649251", 1, fmt="json", cb="abcd1234")
    assert "sortBy=mostRecent" in url
    assert "/us/rss/customerreviews/page=1/id=1479649251/sortBy=mostRecent/json?cb=abcd1234" in url


@respx.mock
def test_apple_rss_empty_shell_retries_and_xml_fallback() -> None:
    conn = init_db(":memory:")

    # Page 1: JSON returns Akamai empty-shell 200 -> queued to retry as XML -> returns 50 reviews!
    # Page 2: JSON returns 12 reviews (1..49) -> legitimate tail page stops sweep!
    p1_json = respx.get(url__regex=r".*/page=1/id=999/sortBy=mostRecent/json\?cb=.*").mock(
        return_value=httpx.Response(200, json=_apple_empty_shell_json())
    )
    p1_xml = respx.get(url__regex=r".*/page=1/id=999/sortBy=mostRecent/xml\?cb=.*").mock(
        return_value=httpx.Response(200, text=_apple_page_xml(50, start_id=100))
    )
    p2_json = respx.get(url__regex=r".*/page=2/id=999/sortBy=mostRecent/json\?cb=.*").mock(
        return_value=httpx.Response(200, json=_apple_page_json(12, start_id=200))
    )
    p3_json = respx.get(url__regex=r".*/page=3/id=999/sortBy=mostRecent/json\?cb=.*").mock(
        return_value=httpx.Response(200, json=_apple_page_json(50, start_id=300))
    )

    sleeps: list[float] = []
    with httpx.Client(trust_env=False) as client:
        run = fetch_apple_app_market(
            conn,
            matchup_id="test_m",
            brand_id="brand_a",
            app_name="TestApp",
            app_id="999",
            country="us",
            max_pages=5,
            delay_range=(0.0, 0.0),
            retry_backoffs=(0.1, 0.2),
            client=client,
            sleep_fn=sleeps.append,
        )

    assert p1_json.called
    assert p1_xml.called
    assert p2_json.called
    assert not p3_json.called, "Should stop after valid tail page (12 reviews in 1..49)"
    assert run["empty_shells"] == 1
    assert run["retries"] == 1
    assert run["fetched_count"] == 62
    assert run["status"] == "ok"

    recs = get_records_by_matchup(conn, "test_m")
    assert len(recs) == 62
    # Verify PII hashing and email redaction
    assert all(len(r["author_hash"]) == 16 for r in recs)
    assert all("test200@foo.bar" not in r["full_text"] for r in recs)
    assert any("[REDACTED_EMAIL]" in r["full_text"] for r in recs)
    assert any("xml_user_100" not in r["author_hash"] for r in recs)


def test_google_play_circuit_breaker_and_reply_latency() -> None:
    conn = init_db(":memory:")
    calls: list[dict] = []

    def fake_reviews(package, lang, country, sort, count, continuation_token):
        calls.append({"tok": continuation_token, "lang": lang, "country": country, "count": count})
        if continuation_token is None:
            return (
                [
                    {
                        "reviewId": "gp-1",
                        "userName": "Alice",
                        "score": 1,
                        "reviewCreatedVersion": "3.0.1",
                        "at": datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
                        "content": "Crash on export 😡 call 13800138000",
                        "thumbsUpCount": 14,
                        "replyContent": "Sorry! Please update.",
                        "repliedAt": datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
                    },
                    {
                        "reviewId": "gp-2",
                        "userName": "Bob",
                        "score": 5,
                        "reviewCreatedVersion": "3.0.2",
                        "at": datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc),
                        "content": "Works great!",
                        "thumbsUpCount": 2,
                        "replyContent": None,
                        "repliedAt": None,
                    },
                ],
                "ghost-token-loop",
            )
        # Ghost continuation token returns duplicate IDs only -> circuit breaker must fire!
        return (
            [
                {
                    "reviewId": "gp-1",
                    "userName": "Alice",
                    "score": 1,
                    "content": "duplicate",
                }
            ],
            "ghost-token-loop-2",
        )

    run = fetch_google_play_package(
        conn,
        matchup_id="test_gp",
        brand_id="b1",
        app_name="DemoPlay",
        package="com.demo.app",
        lang="en",
        country="us",
        max_pages=5,
        delay_range=(0.0, 0.0),
        reviews_fn=fake_reviews,
        sleep_fn=lambda _: None,
    )

    assert len(calls) == 2, "Circuit breaker must stop on page 2 after 0 new IDs"
    assert run["stopped_reason"] == "circuit_breaker_zero_new_ids"
    assert run["fetched_count"] == 2

    recs = get_records_by_matchup(conn, "test_gp")
    by_src = {r["source_record_id"]: r for r in recs}
    assert by_src["gp-1"]["reply_latency_hours"] == 24.0
    assert by_src["gp-2"]["reply_latency_hours"] is None
    assert "[REDACTED_PHONE]" in by_src["gp-1"]["full_text"]
    assert by_src["gp-1"]["author_hash"] == hash_pii("Alice")


@respx.mock
def test_github_pr_filtering_rate_limit_and_cache() -> None:
    conn = init_db(":memory:")

    issues_payload = [
        {
            "number": 101,
            "title": "Real SDK Bug",
            "body": "Crash on Android 15 email dev@example.com",
            "state": "open",
            "created_at": "2026-12-01T00:00:00Z",
            "user": {"login": "dev1"},
            "labels": [{"name": "bug"}],
            "comments": 3,
            "reactions": {"+1": 5},
            "html_url": "https://github.com/org/repo/issues/101",
        },
        {
            "number": 102,
            "title": "PR should be skipped",
            "body": "Fix typo",
            "state": "closed",
            "pull_request": {"url": "https://api.github.com/repos/org/repo/pulls/102"},
            "user": {"login": "dev2"},
        },
    ]
    releases_payload = [
        {
            "id": 9001,
            "tag_name": "v5.10.0",
            "name": "SDK v5.10.0",
            "body": "Added telemetry",
            "published_at": "2026-11-20T00:00:00Z",
            "author": {"login": "release-bot"},
            "prerelease": False,
            "html_url": "https://github.com/org/repo/releases/tag/v5.10.0",
        }
    ]

    respx.get("https://api.github.com/repos/org/repo/issues").mock(
        return_value=httpx.Response(
            200,
            json=issues_payload,
            headers={"X-RateLimit-Remaining": "55"},
        )
    )
    rel_route = respx.get("https://api.github.com/repos/org/repo/releases").mock(
        return_value=httpx.Response(
            200,
            json=releases_payload,
            headers={"X-RateLimit-Remaining": "54"},
        )
    )

    with httpx.Client(trust_env=False) as client:
        run1 = fetch_github_repo(
            conn,
            matchup_id="test_gh",
            brand_id="dji",
            repo="org/repo",
            client=client,
            sleep_fn=lambda _: None,
        )
        assert run1["status"] == "ok"
        assert run1["fetched_count"] == 2  # 1 issue (PR skipped) + 1 release
        assert rel_route.call_count == 1

        # Second call should skip network due to SQLite cache
        run2 = fetch_github_repo(
            conn,
            matchup_id="test_gh",
            brand_id="dji",
            repo="org/repo",
            client=client,
            sleep_fn=lambda _: None,
        )
        assert run2["status"] == "cached"
        assert rel_route.call_count == 1

    # Verify rate-limit guard stops cleanly before fetching releases
    conn2 = init_db(":memory:")
    respx.get("https://api.github.com/repos/org/limited/issues").mock(
        return_value=httpx.Response(
            200,
            json=issues_payload[:1],
            headers={"X-RateLimit-Remaining": "1"},
        )
    )
    rel_limited = respx.get("https://api.github.com/repos/org/limited/releases").mock(
        return_value=httpx.Response(200, json=releases_payload)
    )
    with httpx.Client(trust_env=False) as client:
        run_lim = fetch_github_repo(
            conn2,
            matchup_id="test_gh2",
            brand_id="dji",
            repo="org/limited",
            client=client,
            sleep_fn=lambda _: None,
        )
    assert run_lim["stopped_reason"] == "rate_limit_guard"
    assert not rel_limited.called


def test_byod_csv_pii_redaction_and_hashing(tmp_path: Path) -> None:
    csv_file = tmp_path / "tickets.csv"
    with csv_file.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["ticket_id", "channel", "sprint", "rating", "created_at", "replied_at", "author", "title", "body"],
        )
        w.writeheader()
        w.writerow(
            {
                "ticket_id": "T-1",
                "channel": "merchant_ops",
                "sprint": "v4.2.0",
                "rating": "1",
                "created_at": "2026-12-01T10:00:00+00:00",
                "replied_at": "2026-12-01T16:30:00+00:00",
                "author": "boss@shop.cn",
                "title": "结算延迟😡",
                "body": "订单号: ORD-998877 未到账，请拨打 13912345678 或 +1-415-555-0199 或发邮件 ops@shop.cn，版本 v4.2.0 日期 2026-12-01。",
            }
        )

    conn = init_db(":memory:")
    run = ingest_byod_csv(conn, csv_file, matchup_id="byod_t", is_synthetic=True)
    assert run["fetched_count"] == 1

    recs = get_records_by_matchup(conn, "byod_t")
    rec = recs[0]
    assert rec["author_hash"] == hash_pii("boss@shop.cn")
    assert rec["reply_latency_hours"] == 6.5
    assert rec["source_compliance_tier"] == "enterprise_byod_csv"
    assert "ORD-998877" not in rec["full_text"]
    assert "13912345678" not in rec["full_text"]
    assert "415-555-0199" not in rec["full_text"]
    assert "ops@shop.cn" not in rec["full_text"]
    assert "[REDACTED_ORDER]" in rec["full_text"]
    assert "[REDACTED_PHONE]" in rec["full_text"]
    assert "[REDACTED_EMAIL]" in rec["full_text"]
    # Version string and ISO date must NOT be falsely redacted as phone numbers!
    assert "v4.2.0" in rec["full_text"]
    assert "2026-12-01" in rec["full_text"]
    assert len(get_fetch_runs(conn, "byod_t")) == 1


def test_redact_pii_preserves_versions_and_dates() -> None:
    s = "Updated to 4.2.0 on 2026-12-30; ref SO-2026-445566; call 400-888-1234"
    out = redact_pii_text(s)
    assert "4.2.0" in out
    assert "2026-12-30" in out
    assert "[REDACTED_ORDER]" in out
    assert "[REDACTED_PHONE]" in out
