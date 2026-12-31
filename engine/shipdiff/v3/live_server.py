"""Loopback-only V3 Live Demo Server (`127.0.0.1:8787`) with Real-Time SSE & Scoped Review.

Strictly enforces:
- Loopback bind guard (`127.0.0.1`, `localhost`, `::1` ONLY) and localhost-only CORS regex.
- Archive `shipdiff.sqlite` accessed strictly read-only (`?mode=ro` via `open_readonly_db`);
  every live/fixture run writes exclusively to `engine/data/runs/<run_id>/run.sqlite`.
- Never leaks API keys or tokens (`/api/v3/health` returns strict booleans only).
- Honest 3-way extraction mode resolution (`live_llm` | `deterministic_only` | `fixture_stub`)
  and explicit Fast Demo (~100 sample cap) vs Deep Audit (1,200 sample cap + cross-family audit) caveats.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import math
import os
import re
import sqlite3
import threading
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from google_play_scraper import search as gplay_search
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

from shipdiff.db import init_db, insert_fetch_run, upsert_records
from shipdiff.fetchers.apple_rss import COUNTRY_TO_LANG, fetch_apple_app_market
from shipdiff.fetchers.github_api import fetch_github_repo
from shipdiff.fetchers.google_play import fetch_google_play_package
from shipdiff.schemas import (
    UnifiedRecord,
    hash_pii,
    normalize_full_text,
    redact_pii_text,
    utc_now_iso,
)
from shipdiff.v3.audit_v3 import infer_model_family, run_cross_family_audit
from shipdiff.v3.contracts import (
    ClaimV3,
    Metric,
    PredictionV3,
    SCHEMA_VERSION,
    Scope,
    Snapshot,
    TAXONOMY_VERSION_V3,
    sha256_short,
)
from shipdiff.v3.model_port import (
    BudgetGuard,
    DeterministicFixturePort,
    IsolatedRunStore,
    ModelPort,
    OpenAICompatPort,
    run_micro_batch_extract,
)
from shipdiff.v3.stats_engine import (
    DEFAULT_ARCHIVE_DB,
    DEFAULT_PREREG,
    _row_to_citation,
    compute_filmora_primary_story,
    compute_historical_audit_cases,
    execute_metric_sql,
    load_preregistration,
    open_readonly_db,
)
from shipdiff.v3.tools_and_agent import ReviewConclusionAgent, ScopedReadOnlyToolbox, _slice_quote_for_row
from shipdiff.v3.verifier_v3 import (
    SegmentSlice,
    build_centered_segment,
    compute_incongruity_cue,
    detect_prompt_injection,
    verify_conservation,
    verify_extraction_v3,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RUNS_DIR = PROJECT_ROOT / "engine" / "data" / "runs"

ALLOWED_LOOPBACK_HOSTS: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")
LOOPBACK_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"

SUPPORTED_PLATFORMS: tuple[str, ...] = ("google_play", "apple_rss", "github_api")
SUPPORTED_MODES: tuple[str, ...] = ("fast_demo", "deep_audit")
ARCHIVE_RUN_ALIASES: frozenset[str] = frozenset(
    {"archive_filmora", "primary", "run_v3_history_filmora_20261230"}
)

FAST_DEMO_CAVEAT_ZH = "现场快速 Demo（约 100 条采样，仅作流程演示与方向探测，不作全量统计结论）"
FAST_DEMO_CAVEAT_EN = (
    "Live Fast Demo (~100 sampled records for workflow & directional exploration only; "
    "not a full-population statistical conclusion)"
)
DEEP_AUDIT_CAVEAT_ZH = (
    "深度审计运行（目标配额 1,200 条公开记录 + 微批抽取与跨模型族盲审，仍受各平台公开时间窗限制，不作因果推断）"
)
DEEP_AUDIT_CAVEAT_EN = (
    "Deep Audit Run (1,200-record quota across confirmed targets with micro-batch extraction and "
    "cross-family blind audit; observational storefront data without causal attribution)"
)

HONEST_DEGRADATION_NOTE_ZH = (
    "未配置实时大模型 API Key（DEEPSEEK_API_KEY / DASHSCOPE_API_KEY）：已诚实降级为确定性词典分类建议 + "
    "L1 UTF-16 原文逐字核验（0 次模型调用，绝不伪装为实时大模型抽取）。"
)
HONEST_DEGRADATION_NOTE_EN = (
    "No live LLM API key configured (DEEPSEEK_API_KEY / DASHSCOPE_API_KEY): honestly degraded to "
    "deterministic lexicon suggestion + L1 UTF-16 verbatim span verification (0 LLM calls)."
)

_SAFE_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,127}$")

# Ordered deterministic lexicon rules (every (category, sub_issue) pair strictly valid in ALLOWED_PARENTS_V3)
_DETERMINISTIC_LEXICON_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "pricing_paywall",
        "watermark_export_block",
        ("watermark", "upgrade to export", "blocked from export", "水印", "导出受限", "要求升级"),
    ),
    (
        "customer_support_trust",
        "refund_denied",
        ("refund", "money back", "refused to refund", "scam", "退款", "不退钱", "骗钱"),
    ),
    (
        "pricing_paywall",
        "subscription_billing_trap",
        ("subscription", "billing", "auto-renew", "charged", "扣费", "自动续费", "订阅陷阱"),
    ),
    (
        "pricing_paywall",
        "free_to_pro_paywall",
        ("paywall", "upgrade", "vip", "pro plan", "paid user", "付费", "收费", "会员"),
    ),
    (
        "stability_performance",
        "export_crash",
        ("export crash", "crashes on export", "crash", "crashing", "freezes", "stuck at", "闪退", "崩溃", "卡死", "stürzt"),
    ),
    (
        "stability_performance",
        "slow_rendering",
        ("slow", "lag", "laggy", "rendering", "sluggish", "ruckelt", "卡顿", "渲染慢"),
    ),
    (
        "connectivity_hardware",
        "bluetooth_disconnect",
        ("bluetooth", "disconnect", "wifi drop", "connection lost", "蓝牙", "断连", "连接断开"),
    ),
    (
        "connectivity_hardware",
        "firmware_pairing_fail",
        ("firmware", "pairing", "pair fail", "activation", "固件", "配对", "无法激活"),
    ),
    (
        "connectivity_hardware",
        "battery_drain_overheat",
        ("battery", "overheat", "drains fast", "gets hot", "发热", "掉电", "发烫"),
    ),
    (
        "stability_performance",
        "sdk_api_breaking",
        ("sdk", "api", "exception", "traceback", "breaking change", "compile error", "deprecation"),
    ),
    (
        "stability_performance",
        "post_update_bug",
        ("after update", "new update", "since update", "broken", "bug", "nach dem update", "更新后", "新版"),
    ),
    (
        "ux_workflow",
        "login_forced_friction",
        ("forced login", "sign in", "login", "account", "强制登录", "登录"),
    ),
    (
        "ux_workflow",
        "ui_regression",
        ("ui", "interface", "confusing", "layout", "hard to find", "界面", "改版", "难用"),
    ),
    (
        "customer_support_trust",
        "support_unresponsive",
        ("support", "customer service", "no response", "ticket", "客服", "无人回复", "工单"),
    ),
    (
        "feature_gap",
        "ai_quality_poor",
        ("ai caption", "subtitle", "auto caption", "ai cutout", "字幕识别", "智能抠图"),
    ),
    (
        "feature_gap",
        "missing_feature_request",
        ("missing feature", "feature request", "please add", "wish it had", "希望增加", "缺少功能"),
    ),
)

_POSITIVE_CUES: tuple[str, ...] = (
    "great",
    "love",
    "awesome",
    "smooth",
    "easy to use",
    "best",
    "fantastic",
    "super",
    "toll",
    "好用",
    "很棒",
    "非常流畅",
)


def validate_loopback_host(host: str) -> str:
    """Strictly reject any bind host outside loopback (`127.0.0.1`, `localhost`, `::1`)."""
    cleaned = host.strip().lower() if isinstance(host, str) else ""
    if cleaned not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError("ShipDiff live server is strictly restricted to loopback 127.0.0.1")
    return cleaned


class _RunNotifier:
    """Cross-thread SSE wakeup coordinator (works across Uvicorn and Starlette TestClient portals)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._waiters: list[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = []
        self._terminal = False

    def notify(self, *, terminal: bool = False) -> None:
        with self._lock:
            if terminal:
                self._terminal = True
            waiters = list(self._waiters)
            self._waiters.clear()
        for loop, ev in waiters:
            try:
                if not loop.is_closed():
                    loop.call_soon_threadsafe(ev.set)
            except RuntimeError:
                pass

    async def wait(self, timeout: float = 0.05) -> None:
        loop = asyncio.get_running_loop()
        ev = asyncio.Event()
        with self._lock:
            if self._terminal:
                return
            self._waiters.append((loop, ev))
        try:
            await asyncio.wait_for(ev.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            pass
        finally:
            with self._lock:
                try:
                    self._waiters.remove((loop, ev))
                except ValueError:
                    pass


def _make_async_http_client(timeout_s: float = 5.5, headers: dict[str, str] | None = None) -> httpx.AsyncClient:
    try:
        return httpx.AsyncClient(timeout=timeout_s, headers=headers, follow_redirects=True)
    except ImportError:
        proxy = (
            os.environ.get("https_proxy")
            or os.environ.get("HTTPS_PROXY")
            or os.environ.get("http_proxy")
            or os.environ.get("HTTP_PROXY")
        )
        return httpx.AsyncClient(
            timeout=timeout_s,
            headers=headers,
            follow_redirects=True,
            trust_env=False,
            proxy=proxy or None,
        )


def _scrub_secrets(message: str, env_getter: Callable[[str], str]) -> str:
    out = str(message or "")
    for secret_key in ("DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY", "GITHUB_TOKEN", "OPENAI_API_KEY"):
        val = env_getter(secret_key).strip()
        if val and len(val) >= 4 and val in out:
            out = out.replace(val, "[REDACTED_SECRET]")
    return out


def _extract_created_day(created_at: Any) -> str | None:
    if not created_at:
        return None
    s = str(created_at).strip()
    if len(s) >= 10 and s[4:5] == "-" and s[7:8] == "-":
        return s[:10]
    return s[:10] if s else None


def _parse_iso_dt(raw: Any) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        if len(s) >= 10:
            try:
                return datetime.strptime(s[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                return None
        return None


def _version_sort_key(ver: str) -> tuple[tuple[int, ...], str]:
    nums = tuple(int(tok) for tok in re.findall(r"\d+", ver))
    return (nums, ver)


def _fetchall_dicts(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> list[dict[str, Any]]:
    cur = conn.execute(sql, params)
    cols = [str(d[0]) for d in (cur.description or ())]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


async def _default_discover_apple_rss(query: str, *, country: str = "us") -> list[dict[str, Any]]:
    cc = (country or "us").strip().lower()
    async with _make_async_http_client(timeout_s=5.5) as client:
        resp = await client.get(
            "https://itunes.apple.com/search",
            params={"term": query, "entity": "software", "country": cc, "limit": 5},
        )
        resp.raise_for_status()
        body = resp.json()

    results = body.get("results") if isinstance(body, dict) else []
    out: list[dict[str, Any]] = []
    for item in (results or [])[:5]:
        if not isinstance(item, dict):
            continue
        track_id = item.get("trackId")
        if not track_id:
            continue
        tid = str(track_id)
        avg_rating = item.get("averageUserRating")
        rating_cnt = item.get("userRatingCount")
        out.append(
            {
                "platform": "apple_rss",
                "target_id": tid,
                "app_id": tid,
                "name": str(item.get("trackName") or tid),
                "developer": str(item.get("sellerName") or item.get("artistName") or ""),
                "rating": round(float(avg_rating), 4) if avg_rating is not None else None,
                "rating_count": int(rating_cnt) if rating_cnt is not None else None,
                "url": str(item.get("trackViewUrl") or f"https://apps.apple.com/{cc}/app/id{tid}"),
                "icon_url": item.get("artworkUrl100"),
                "country": cc.upper(),
            }
        )
    return out


async def _default_discover_google_play(
    query: str,
    *,
    country: str = "us",
    lang: str = "en",
) -> list[dict[str, Any]]:
    cc = (country or "us").strip().lower()
    lg = (lang or "en").strip().lower()
    hits = await asyncio.to_thread(gplay_search, query, lang=lg, country=cc, n_hits=5)
    out: list[dict[str, Any]] = []
    for item in (hits or [])[:5]:
        if not isinstance(item, dict):
            continue
        app_id = str(item.get("appId") or "").strip()
        if not app_id:
            continue
        score = item.get("score")
        out.append(
            {
                "platform": "google_play",
                "target_id": app_id,
                "package": app_id,
                "name": str(item.get("title") or app_id),
                "developer": str(item.get("developer") or ""),
                "rating": round(float(score), 4) if score is not None else None,
                "url": f"https://play.google.com/store/apps/details?id={app_id}",
                "icon_url": item.get("icon"),
                "lang": lg,
                "country": cc,
            }
        )
    return out


async def _default_discover_github_api(
    query: str,
    *,
    env_getter: Callable[[str], str],
) -> list[dict[str, Any]]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ShipDiff-V3-LiveDemo/3.0.0",
    }
    token = env_getter("GITHUB_TOKEN").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    async with _make_async_http_client(timeout_s=5.5, headers=headers) as client:
        resp = await client.get(
            "https://api.github.com/search/repositories",
            params={"q": query, "per_page": 5, "sort": "stars"},
        )
        resp.raise_for_status()
        body = resp.json()

    items = body.get("items") if isinstance(body, dict) else []
    out: list[dict[str, Any]] = []
    for item in (items or [])[:5]:
        if not isinstance(item, dict):
            continue
        full_name = str(item.get("full_name") or "").strip()
        if not full_name:
            continue
        owner = item.get("owner") if isinstance(item.get("owner"), dict) else {}
        out.append(
            {
                "platform": "github_api",
                "target_id": full_name,
                "repo": full_name,
                "name": full_name,
                "developer": str(owner.get("login") or ""),
                "stars": int(item.get("stargazers_count") or 0),
                "description": item.get("description"),
                "url": str(item.get("html_url") or f"https://github.com/{full_name}"),
            }
        )
    return out


async def _invoke_discover_handler(
    handler: Callable[..., Any],
    *,
    platform: str,
    query: str,
    country: str,
    lang: str,
) -> list[dict[str, Any]]:
    sig = inspect.signature(handler)
    params = list(sig.parameters.values())
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
    kwargs: dict[str, Any] = {}
    if has_var_kw or any(p.name == "country" for p in params):
        kwargs["country"] = country
    if has_var_kw or any(p.name == "lang" for p in params):
        kwargs["lang"] = lang
    if has_var_kw or any(p.name == "platform" for p in params):
        kwargs["platform"] = platform

    pos_params = [
        p
        for p in params
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        and p.name not in kwargs
    ]
    args = (query,) if (pos_params or any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)) else ()

    if inspect.iscoroutinefunction(handler):
        raw = await handler(*args, **kwargs)
    else:
        raw = await asyncio.to_thread(handler, *args, **kwargs)
        if inspect.isawaitable(raw):
            raw = await raw

    normalized: list[dict[str, Any]] = []
    for item in list(raw or []):
        if not isinstance(item, dict):
            continue
        entry = dict(item)
        entry.setdefault("platform", platform)
        tid = (
            entry.get("target_id")
            or entry.get("package")
            or entry.get("app_id")
            or entry.get("repo")
            or entry.get("id")
            or entry.get("name")
        )
        if not tid:
            continue
        entry["target_id"] = str(tid)
        entry.setdefault("name", str(tid))
        normalized.append(entry)
    return normalized


def _normalize_target_spec(raw_target: Any, company_query: str) -> dict[str, Any]:
    if not isinstance(raw_target, dict):
        raise ValueError("Each target must be a JSON object")
    plat = str(raw_target.get("platform") or "").strip()
    if plat not in SUPPORTED_PLATFORMS:
        raise ValueError(f"Unsupported target platform: {plat!r}")
    tid = str(
        raw_target.get("target_id")
        or raw_target.get("package")
        or raw_target.get("app_id")
        or raw_target.get("repo")
        or ""
    ).strip()
    if not tid:
        raise ValueError(f"Missing target_id for platform {plat!r}")

    country = str(raw_target.get("country") or "us").strip().lower() or "us"
    lang = str(raw_target.get("lang") or COUNTRY_TO_LANG.get(country, "en")).strip().lower() or "en"
    name = str(raw_target.get("name") or company_query or tid).strip() or tid
    brand_raw = str(raw_target.get("brand_id") or company_query or name).strip().lower()
    brand_slug = re.sub(r"[^a-z0-9]+", "_", brand_raw).strip("_") or "live_target"

    return {
        "platform": plat,
        "target_id": tid,
        "name": name,
        "brand_id": brand_slug[:40],
        "country": country,
        "lang": lang,
    }


def _synthesize_fixture_records_for_target(
    target: dict[str, Any],
    *,
    matchup_id: str,
    focus_topic: str,
    count: int,
) -> list[UnifiedRecord]:
    """Synthesize deterministic offline fixture records matching `target` (explicitly marked `fixture_demo`)."""
    plat = target["platform"]
    tid = target["target_id"]
    app_name = target["name"]
    brand_id = target["brand_id"]
    base_cc = target["country"]
    base_lang = target["lang"]
    topic_label = redact_pii_text(focus_topic.strip()) if focus_topic.strip() else "export workflow"

    templates: list[dict[str, Any]] = [
        {
            "rating": 1,
            "version": "15.7.50",
            "market": "US",
            "lang": "en",
            "text": (
                f"Paid Pro subscription active and signed in, yet {topic_label} triggers an upgrade paywall "
                "and blocks exporting my 4K timeline at 98%."
            ),
            "reply": "Thanks for reporting. Please try Restore Purchase in Account Settings while we sync receipts.",
        },
        {
            "rating": 1,
            "version": "15.7.50",
            "market": "DE",
            "lang": "de",
            "text": (
                "Nach dem Update auf 15.7.50 stürzt der Export ständig ab und die Vorschau ruckelt extrem auf Android."
            ),
            "reply": None,
        },
        {
            "rating": 2,
            "version": "15.7.42",
            "market": "US",
            "lang": "en",
            "text": (
                f"App freezes repeatedly during {topic_label} after the new update. Support ticket has had no response for 5 days."
            ),
            "reply": None,
        },
        {
            "rating": 5,
            "version": "15.7.50",
            "market": "US",
            "lang": "en",
            "text": (
                "Love the templates and great editing speed overall, though it did crash twice on export after updating."
            ),
            "reply": "Glad you enjoy the templates! Our team is patching the export stability regression.",
        },
        {
            "rating": 1,
            "version": "14.2.10",
            "market": "DE",
            "lang": "de",
            "text": "Abo wurde abgebucht, aber Wasserzeichen blockiert weiterhin den Export ohne Vorwarnung.",
            "reply": None,
        },
        {
            "rating": 1,
            "version": "14.2.10",
            "market": "US",
            "lang": "en",
            "text": "Bluetooth pairing disconnects mid-transfer and battery drains fast while syncing firmware.",
            "reply": None,
        },
        {
            "rating": 4,
            "version": "15.7.50",
            "market": "US",
            "lang": "en",
            "text": "Smooth multi-track timeline and clean UI layout for quick daily social clips.",
            "reply": None,
        },
        {
            "rating": 3,
            "version": "14.2.20",
            "market": "JP",
            "lang": "ja",
            "text": "編集機能は便利ですが、アップデート後にログイン画面で止まることがあります。",
            "reply": None,
        },
    ]

    base_dt = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
    records: list[UnifiedRecord] = []
    for idx in range(count):
        tpl = templates[idx % len(templates)]
        created_iso = (base_dt - timedelta(days=idx * 2, hours=idx % 6)).isoformat(timespec="seconds")
        src_rid = f"fix_{sha256_short(f'{matchup_id}:{plat}:{tid}:{idx}', 10)}"

        if plat == "github_api":
            is_release = idx % 7 == 6
            item_type = "release" if is_release else "issue"
            gh_text = (
                f"SDK breaking exception in {topic_label}: API callback timeout and crash under v{tpl['version']} (#{100 + idx})"
                if not is_release
                else f"Release v{tpl['version']}: stability patch notes for {topic_label}"
            )
            record_id = f"github:{matchup_id}:{brand_id}:{tid}:{item_type}:{100 + idx}"
            extra = {
                "repo": tid,
                "item_type": item_type,
                "state": "open",
                "html_url": f"https://github.com/{tid}/issues/{100 + idx}",
                "fixture_demo": True,
            }
            records.append(
                UnifiedRecord(
                    record_id=record_id,
                    matchup_id=matchup_id,
                    brand_id=brand_id,
                    app_name=app_name,
                    source="github_api",
                    source_compliance_tier="fixture_synthetic_demo",
                    source_record_id=f"{item_type}-{100 + idx}",
                    market="GLOBAL",
                    lang="en",
                    rating=None,
                    version=tpl["version"] if is_release else None,
                    created_at=created_iso,
                    author_hash=hash_pii(f"fixture_gh_user_{idx}"),
                    title=gh_text[:64],
                    body=gh_text,
                    full_text=gh_text,
                    thumbs_up=idx % 5,
                    reply_content=None,
                    extra_json=json.dumps(extra, ensure_ascii=False),
                )
            )
        elif plat == "apple_rss":
            mkt = tpl["market"] if idx < len(templates) else base_cc.upper()
            lg = tpl["lang"] if idx < len(templates) else base_lang
            record_id = f"apple:{matchup_id}:{brand_id}:{tid}:{mkt.lower()}:{src_rid}"
            extra = {"app_id": tid, "format": "fixture", "fixture_demo": True}
            records.append(
                UnifiedRecord(
                    record_id=record_id,
                    matchup_id=matchup_id,
                    brand_id=brand_id,
                    app_name=app_name,
                    source="apple_rss",
                    source_compliance_tier="fixture_synthetic_demo",
                    source_record_id=src_rid,
                    market=mkt,
                    lang=lg,
                    rating=int(tpl["rating"]),
                    version=tpl["version"],
                    created_at=created_iso,
                    author_hash=hash_pii(f"fixture_apple_user_{idx}"),
                    title=None,
                    body=tpl["text"],
                    full_text=tpl["text"],
                    thumbs_up=idx % 4,
                    reply_content=None,
                    extra_json=json.dumps(extra, ensure_ascii=False),
                )
            )
        else:
            mkt = tpl["market"] if idx < len(templates) else base_cc.upper()
            lg = tpl["lang"] if idx < len(templates) else base_lang
            record_id = f"gplay:{matchup_id}:{brand_id}:{tid}:{lg}_{mkt.lower()}:{src_rid}"
            extra = {
                "package": tid,
                "lang": lg,
                "country": mkt.lower(),
                "app_version": tpl["version"],
                "fixture_demo": True,
            }
            records.append(
                UnifiedRecord(
                    record_id=record_id,
                    matchup_id=matchup_id,
                    brand_id=brand_id,
                    app_name=app_name,
                    source="google_play",
                    source_compliance_tier="fixture_synthetic_demo",
                    source_record_id=src_rid,
                    market=mkt,
                    lang=lg,
                    rating=int(tpl["rating"]),
                    version=tpl["version"],
                    created_at=created_iso,
                    author_hash=hash_pii(f"fixture_gplay_user_{idx}"),
                    title=None,
                    body=tpl["text"],
                    full_text=tpl["text"],
                    thumbs_up=idx % 6,
                    reply_content=tpl["reply"],
                    replied_at=created_iso if tpl["reply"] else None,
                    reply_latency_hours=1.5 if tpl["reply"] else None,
                    extra_json=json.dumps(extra, ensure_ascii=False),
                )
            )
    return records


def _coerce_injected_record(
    raw: UnifiedRecord | dict[str, Any],
    *,
    target: dict[str, Any],
    matchup_id: str,
    idx: int,
) -> UnifiedRecord:
    if isinstance(raw, UnifiedRecord):
        return raw
    d = dict(raw)
    plat = str(d.get("source") or target["platform"])
    tid = target["target_id"]
    src_rid = str(d.get("source_record_id") or d.get("id") or f"inj_{idx:04d}")
    rid = str(d.get("record_id") or f"{plat}:{matchup_id}:{target['brand_id']}:{tid}:{src_rid}")
    raw_title = str(d.get("title") or "") or None
    raw_body = str(d.get("body") if d.get("body") is not None else (d.get("full_text") or ""))
    clean_title = redact_pii_text(raw_title) if raw_title else None
    clean_body = redact_pii_text(raw_body)
    clean_full = redact_pii_text(str(d["full_text"])) if d.get("full_text") else normalize_full_text(clean_title, clean_body)
    mkt = str(d.get("market") or ("GLOBAL" if plat == "github_api" else target["country"].upper()))
    lg = str(d.get("lang") or target["lang"])
    extra = d.get("extra_json")
    if extra is None:
        if plat == "google_play":
            extra_str = json.dumps({"package": tid, "lang": lg, "country": mkt.lower()}, ensure_ascii=False)
        elif plat == "apple_rss":
            extra_str = json.dumps({"app_id": tid}, ensure_ascii=False)
        else:
            extra_str = json.dumps({"repo": tid, "item_type": "issue"}, ensure_ascii=False)
    elif isinstance(extra, str):
        extra_str = extra
    else:
        extra_str = json.dumps(extra, ensure_ascii=False)

    return UnifiedRecord(
        record_id=rid,
        matchup_id=str(d.get("matchup_id") or matchup_id),
        brand_id=str(d.get("brand_id") or target["brand_id"]),
        app_name=str(d.get("app_name") or target["name"]),
        source=plat,
        source_compliance_tier=str(d.get("source_compliance_tier") or "injected_test_handler"),
        source_record_id=src_rid,
        market=mkt,
        lang=lg,
        rating=int(d["rating"]) if d.get("rating") is not None else None,
        version=str(d["version"]) if d.get("version") is not None else None,
        created_at=str(d.get("created_at") or utc_now_iso()),
        author_hash=str(d.get("author_hash") or hash_pii(f"injected_author_{idx}")),
        title=clean_title,
        body=clean_body,
        full_text=clean_full,
        thumbs_up=int(d.get("thumbs_up") or 0),
        reply_content=d.get("reply_content"),
        replied_at=d.get("replied_at"),
        reply_latency_hours=d.get("reply_latency_hours"),
        extra_json=extra_str,
    )


async def _invoke_injected_fetch_handler(
    handler: Callable[..., Any],
    *,
    target: dict[str, Any],
    matchup_id: str,
    per_target_cap: int,
    mode: str,
    company_query: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run an injected fetch handler in an isolated staging DB / return-list adapter."""
    started_at = utc_now_iso()

    def _run_sync_in_staging() -> tuple[list[dict[str, Any]], dict[str, Any], Any]:
        stage_conn = init_db(sqlite3.connect(":memory:"))
        try:
            sig = inspect.signature(handler)
            params = list(sig.parameters.values())
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
            context_map: dict[str, Any] = {
                "conn": stage_conn,
                "target": target,
                "target_id": target["target_id"],
                "platform": target["platform"],
                "per_target_cap": per_target_cap,
                "cap": per_target_cap,
                "limit": per_target_cap,
                "matchup_id": matchup_id,
                "brand_id": target["brand_id"],
                "company_query": company_query,
                "mode": mode,
            }
            kwargs: dict[str, Any] = {}
            pos_args: list[Any] = []
            fallback_pos = [target, per_target_cap, stage_conn]
            fb_idx = 0
            for p in params:
                if p.kind == inspect.Parameter.VAR_KEYWORD:
                    continue
                if p.kind == inspect.Parameter.VAR_POSITIONAL:
                    continue
                if p.name in context_map:
                    if p.kind == inspect.Parameter.POSITIONAL_ONLY:
                        pos_args.append(context_map[p.name])
                    else:
                        kwargs[p.name] = context_map[p.name]
                elif p.default is inspect.Parameter.empty:
                    pos_args.append(fallback_pos[min(fb_idx, len(fallback_pos) - 1)])
                    fb_idx += 1

            if has_var_kw:
                for k, v in context_map.items():
                    if k != "conn":
                        kwargs.setdefault(k, v)

            ret = handler(*pos_args, **kwargs)
            staged_rows = _fetchall_dicts(
                stage_conn,
                "SELECT * FROM records ORDER BY ingested_at ASC, record_id ASC",
            )
            staged_runs = _fetchall_dicts(
                stage_conn,
                "SELECT * FROM fetch_runs ORDER BY run_id DESC LIMIT 1",
            )
            run_meta = staged_runs[0] if staged_runs else {}
            return staged_rows, run_meta, ret
        finally:
            stage_conn.close()

    if inspect.iscoroutinefunction(handler):
        sig = inspect.signature(handler)
        params = list(sig.parameters.values())
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
        context_map = {
            "target": target,
            "target_id": target["target_id"],
            "platform": target["platform"],
            "per_target_cap": per_target_cap,
            "cap": per_target_cap,
            "limit": per_target_cap,
            "matchup_id": matchup_id,
            "brand_id": target["brand_id"],
            "company_query": company_query,
            "mode": mode,
        }
        kwargs = {
            p.name: context_map[p.name]
            for p in params
            if p.kind not in (inspect.Parameter.VAR_KEYWORD, inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.POSITIONAL_ONLY)
            and p.name in context_map
        }
        if has_var_kw:
            kwargs.update(context_map)
        pos_args = [target] if (params and not kwargs) else []
        ret = await handler(*pos_args, **kwargs)
        staged_rows, run_meta = [], {}
    else:
        staged_rows, run_meta, ret = await asyncio.to_thread(_run_sync_in_staging)
        if inspect.isawaitable(ret):
            ret = await ret

    records_out: list[dict[str, Any]] = []
    if isinstance(ret, (list, tuple)):
        for idx, item in enumerate(ret):
            rec = _coerce_injected_record(item, target=target, matchup_id=matchup_id, idx=idx)
            records_out.append(rec.model_dump())
    elif staged_rows:
        records_out = staged_rows
    elif isinstance(ret, dict) and isinstance(ret.get("records"), list):
        for idx, item in enumerate(ret["records"]):
            rec = _coerce_injected_record(item, target=target, matchup_id=matchup_id, idx=idx)
            records_out.append(rec.model_dump())

    kept = records_out[:per_target_cap]
    finished_at = utc_now_iso()
    run_info = {
        "matchup_id": matchup_id,
        "source": target["platform"],
        "target": f"{target['name']}:{target['target_id']}",
        "status": str(run_meta.get("status") or ("ok" if kept else "empty")),
        "fetched_count": len(kept),
        "empty_shells": int(run_meta.get("empty_shells") or 0),
        "retries": int(run_meta.get("retries") or 0),
        "stopped_reason": str(run_meta.get("stopped_reason") or "injected_handler_cap"),
        "started_at": str(run_meta.get("started_at") or started_at),
        "finished_at": finished_at,
        "notes": run_meta.get("notes") or "injected_fetch_handler",
    }
    return kept, run_info


def _live_fetch_target_in_staging(
    target: dict[str, Any],
    *,
    matchup_id: str,
    per_target_cap: int,
    mode: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run real platform fetcher in an isolated in-memory staging SQLite DB and cap kept rows."""
    plat = target["platform"]
    tid = target["target_id"]
    is_fast = mode == "fast_demo"

    stage_conn = init_db(sqlite3.connect(":memory:"))
    try:
        if plat == "google_play":
            run_info = fetch_google_play_package(
                stage_conn,
                matchup_id=matchup_id,
                brand_id=target["brand_id"],
                app_name=target["name"],
                package=tid,
                lang=target["lang"],
                country=target["country"],
                max_pages=1 if is_fast else max(1, math.ceil(per_target_cap / 199)),
                page_size=min(100, per_target_cap) if is_fast else min(199, max(20, per_target_cap)),
                delay_range=(0.0, 0.0) if is_fast else (0.15, 0.35),
            )
        elif plat == "apple_rss":
            run_info = fetch_apple_app_market(
                stage_conn,
                matchup_id=matchup_id,
                brand_id=target["brand_id"],
                app_name=target["name"],
                app_id=tid,
                country=target["country"],
                max_pages=min(2, max(1, math.ceil(per_target_cap / 50)))
                if is_fast
                else min(10, max(2, math.ceil(per_target_cap / 50))),
                delay_range=(0.0, 0.05) if is_fast else (0.15, 0.35),
                retry_backoffs=(0.2, 0.4) if is_fast else (0.8, 1.5),
            )
        else:
            run_info = fetch_github_repo(
                stage_conn,
                matchup_id=matchup_id,
                brand_id=target["brand_id"],
                repo=tid,
                max_issue_pages=1 if is_fast else min(5, max(1, math.ceil(per_target_cap / 100))),
                force=True,
            )

        rows = _fetchall_dicts(
            stage_conn,
            "SELECT * FROM records ORDER BY created_at DESC, record_id ASC LIMIT ?",
            (per_target_cap,),
        )
        run_info = dict(run_info)
        run_info["fetched_count"] = len(rows)
        return rows, run_info
    finally:
        stage_conn.close()


def _compute_ingested_stats_payload(conn: sqlite3.Connection, *, is_fast_demo: bool) -> dict[str, Any]:
    total_ingested = int(conn.execute("SELECT COUNT(*) FROM records").fetchone()[0])
    rated_row = conn.execute(
        """
        SELECT COUNT(*) AS rated_n,
               COALESCE(SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END), 0) AS low_k
        FROM records
        WHERE rating BETWEEN 1 AND 5
        """
    ).fetchone()
    rated_count = int(rated_row[0] or 0) if rated_row else 0
    low_star_k = int(rated_row[1] or 0) if rated_row else 0
    low_star_rate = round(low_star_k / rated_count, 6) if rated_count > 0 else None

    by_platform: dict[str, dict[str, Any]] = {}
    for row in conn.execute(
        """
        SELECT source,
               COUNT(*) AS total_n,
               SUM(CASE WHEN rating BETWEEN 1 AND 5 THEN 1 ELSE 0 END) AS rated_n,
               SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END) AS low_k
        FROM records
        GROUP BY source
        ORDER BY source ASC
        """
    ).fetchall():
        src = str(row[0])
        t_n = int(row[1] or 0)
        r_n = int(row[2] or 0)
        l_k = int(row[3] or 0)
        by_platform[src] = {
            "count": t_n,
            "rated_count": r_n,
            "low_star_k": l_k,
            "low_star_rate": round(l_k / r_n, 6) if r_n > 0 else None,
        }

    by_market: dict[str, dict[str, Any]] = {}
    for row in conn.execute(
        """
        SELECT market,
               COUNT(*) AS total_n,
               SUM(CASE WHEN rating BETWEEN 1 AND 5 THEN 1 ELSE 0 END) AS rated_n,
               SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END) AS low_k
        FROM records
        GROUP BY market
        ORDER BY market ASC
        """
    ).fetchall():
        mkt = str(row[0])
        t_n = int(row[1] or 0)
        r_n = int(row[2] or 0)
        l_k = int(row[3] or 0)
        by_market[mkt] = {
            "count": t_n,
            "rated_count": r_n,
            "low_star_k": l_k,
            "low_star_rate": round(l_k / r_n, 6) if r_n > 0 else None,
        }

    fetch_reasons: dict[str, str] = {}
    for fr in conn.execute("SELECT source, stopped_reason FROM fetch_runs ORDER BY run_id ASC").fetchall():
        fetch_reasons[str(fr[0])] = str(fr[1] or "")

    capture_windows: list[dict[str, Any]] = []
    lookbacks: list[int] = []
    for row in conn.execute(
        """
        SELECT source, market, app_name, COUNT(*) AS cnt,
               MIN(created_at) AS min_ts, MAX(created_at) AS max_ts
        FROM records
        GROUP BY source, market, app_name
        ORDER BY source ASC, market ASC, app_name ASC
        """
    ).fetchall():
        src, mkt, app_n, cnt, min_ts, max_ts = row
        dt_min = _parse_iso_dt(min_ts)
        dt_max = _parse_iso_dt(max_ts)
        lb_days: int | None = None
        if dt_min is not None and dt_max is not None:
            lb_days = max(0, int((dt_max - dt_min).total_seconds() // 86400))
            lookbacks.append(lb_days)
        capture_windows.append(
            {
                "platform": str(src),
                "market": str(mkt),
                "target": str(app_n),
                "count": int(cnt or 0),
                "earliest_created_at": min_ts,
                "latest_created_at": max_ts,
                "lookback_days": lb_days,
                "stopped_reason": fetch_reasons.get(str(src), ""),
            }
        )

    window_warnings: list[str] = []
    if is_fast_demo:
        window_warnings.append("fast_demo_directional_sample_only")
    if "github_api" in by_platform and len(by_platform) > 1:
        window_warnings.append("cross_population_github_vs_store_separated")
    if len(lookbacks) >= 2 and (max(lookbacks) - min(lookbacks) > 90):
        window_warnings.append("capture_window_mismatch")

    return {
        "total_ingested": total_ingested,
        "rated_count": rated_count,
        "low_star_k": low_star_k,
        "low_star_rate": low_star_rate,
        "by_platform": by_platform,
        "by_market": by_market,
        "capture_windows": capture_windows,
        "window_warnings": window_warnings,
    }


def _select_high_signal_records(
    records: list[dict[str, Any]],
    *,
    focus_topic: str,
    extract_cap: int,
) -> list[dict[str, Any]]:
    """Deterministically rank and select up to `extract_cap` high-signal records."""
    if not records or extract_cap <= 0:
        return []

    focus_terms = [t.lower() for t in re.split(r"\s+", focus_topic.strip()) if t.strip()]
    scored: list[tuple[int, str, dict[str, Any]]] = []

    for rec in records:
        rid = str(rec["record_id"])
        text = str(rec.get("full_text") or "")
        text_stripped = text.strip()
        if not text_stripped:
            scored.append((-1000, rid, rec))
            continue

        low_t = text_stripped.lower()
        score = 100
        if len(text_stripped) >= 24:
            score += 12

        if focus_terms:
            hits = sum(1 for term in focus_terms if term in low_t)
            score += hits * 55

        rating = rec.get("rating")
        cue = compute_incongruity_cue(rating, text_stripped)
        if cue != "none":
            score += 35

        if rating == 1:
            score += 30
        elif rating == 2:
            score += 24
        elif rating is None and rec.get("source") == "github_api":
            score += 18

        if detect_prompt_injection(text_stripped):
            score += 15

        scored.append((score, rid, rec))

    scored.sort(key=lambda item: (-item[0], item[1]))

    # Guarantee at least up to 2 top records per ingested platform when multi-platform
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    per_plat_seeded: dict[str, int] = {}
    for score_val, rid, rec in scored:
        if len(selected) >= extract_cap:
            break
        if score_val < 0:
            continue
        plat = str(rec.get("source") or "")
        if per_plat_seeded.get(plat, 0) < 2:
            selected.append(rec)
            selected_ids.add(rid)
            per_plat_seeded[plat] = per_plat_seeded.get(plat, 0) + 1

    for _, rid, rec in scored:
        if len(selected) >= extract_cap:
            break
        if rid not in selected_ids:
            selected.append(rec)
            selected_ids.add(rid)

    return selected


def _run_deterministic_only_extract(
    records: list[dict[str, Any]],
) -> dict[str, PredictionV3]:
    """Honest no-LLM deterministic lexicon suggestion + strict L1 UTF-16 span verification."""
    prompt_hash = sha256_short("deterministic_lexicon_rule_v3_no_llm", 12)
    out: dict[str, PredictionV3] = {}

    for rec in records:
        rid = str(rec["record_id"])
        full_text = str(rec.get("full_text") or "")
        rating = rec.get("rating")
        lang = str(rec.get("lang") or "en")
        rev = sha256_short(
            {"id": rid, "text": full_text, "rating": rating, "version": rec.get("version")},
            12,
        )

        if not full_text.strip():
            out[rid] = PredictionV3(
                record_id=rid,
                record_revision=rev,
                attempt=1,
                model_revision="deterministic_lexicon:rule-v3",
                prompt_hash=prompt_hash,
                taxonomy_version=TAXONOMY_VERSION_V3,
                decision="abstain",
                first_pass_l1_verified=True,
                l1_verified=True,
                confidence=None,
            )
            continue

        low_t = full_text.lower()
        chosen_cat: str | None = None
        chosen_sub: str | None = None
        matched_kw: list[str] = []

        for cat, sub, keywords in _DETERMINISTIC_LEXICON_RULES:
            hit = next((kw for kw in keywords if kw in low_t), None)
            if hit is not None:
                chosen_cat = cat
                chosen_sub = sub
                matched_kw = [hit]
                break

        if chosen_cat is None or chosen_sub is None:
            if rating is not None and int(rating) >= 4 and any(p in low_t for p in _POSITIVE_CUES):
                chosen_cat, chosen_sub = "praise_strength", "positive_workflow"
            elif rating is not None and int(rating) >= 4:
                chosen_cat, chosen_sub = "praise_strength", "positive_workflow"
            elif rec.get("source") == "github_api":
                chosen_cat, chosen_sub = "stability_performance", "sdk_api_breaking"
            elif rating is not None and int(rating) <= 2:
                chosen_cat, chosen_sub = "stability_performance", "post_update_bug"
            else:
                chosen_cat, chosen_sub = "ux_workflow", "ui_regression"

        quote = _slice_quote_for_row(full_text, None, matched_kw, target_len=120)
        mismatch = compute_incongruity_cue(rating, full_text)
        cand_payload = {
            "record_id": rid,
            "decision": "classified",
            "category": chosen_cat,
            "sub_issue": chosen_sub,
            "rating_text_mismatch": mismatch,
            "is_sarcastic": None,
            "verbatim_quote": quote,
            "quote_zh": None,
            "confidence": None,
        }
        v_res = verify_extraction_v3(full_text, cand_payload, source_lang=lang)
        if v_res.ok and v_res.segment is not None:
            out[rid] = PredictionV3(
                record_id=rid,
                record_revision=rev,
                attempt=1,
                model_revision="deterministic_lexicon:rule-v3",
                prompt_hash=prompt_hash,
                taxonomy_version=TAXONOMY_VERSION_V3,
                decision="classified",
                category=chosen_cat,
                sub_issue=chosen_sub,
                rating_text_mismatch=mismatch,  # type: ignore[arg-type]
                is_sarcastic=None,
                segment_id=v_res.segment.segment_id,
                verbatim_quote=quote,
                quote_zh=None,
                translation_status="not_needed" if lang == "zh" else "unverified_fallback",
                translation_source="none",
                first_pass_l1_verified=True,
                l1_verified=True,
                confidence=None,
            )
        else:
            out[rid] = PredictionV3(
                record_id=rid,
                record_revision=rev,
                attempt=1,
                model_revision="deterministic_lexicon:rule-v3",
                prompt_hash=prompt_hash,
                taxonomy_version=TAXONOMY_VERSION_V3,
                decision="technical_failure",
                first_pass_l1_verified=False,
                l1_verified=False,
                l1_error=v_res.error or "deterministic_l1_failed",
                confidence=None,
            )

    accepted = sum(1 for p in out.values() if p.decision == "classified")
    abstained = sum(1 for p in out.values() if p.decision == "abstain")
    disputed = sum(1 for p in out.values() if p.decision == "disputed")
    failed = sum(1 for p in out.values() if p.decision == "technical_failure")
    verify_conservation(len(records), accepted, abstained, disputed, failed)
    return out


def _build_isolated_run_report(conn: sqlite3.Connection, run_id: str) -> dict[str, Any]:
    """Build a complete, contract-valid `primary_report` dict from an isolated `run.sqlite` (`?mode=ro`)."""
    raw_records = _fetchall_dicts(conn, "SELECT * FROM records ORDER BY record_id ASC")
    preds_by_rid: dict[str, dict[str, Any]] = {}
    for prow in conn.execute(
        "SELECT record_id, prediction_json FROM run_predictions ORDER BY attempt ASC"
    ).fetchall():
        preds_by_rid[str(prow[0])] = json.loads(prow[1])

    meta_row = conn.execute(
        "SELECT snapshot_hash, created_at FROM run_meta WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    snap_hash = str(meta_row[0]) if meta_row and meta_row[0] else sha256_short(run_id, 12)
    cutoff_utc = str(meta_row[1]) if meta_row and meta_row[1] else utc_now_iso()

    snapshot = Snapshot(
        snapshot_id=f"snap_live_{sha256_short(run_id + ':' + snap_hash, 10)}",
        run_id=run_id,
        source_manifest_hash=snap_hash,
        record_revision_count=len(raw_records),
        report_revision="rev_live_v3",
        cutoff_utc=cutoff_utc,
    )

    # Identify primary (matchup_id, brand_id, source) group for SQLite-backed ScopedReadOnlyToolbox search
    group_counts: dict[tuple[str, str, str], int] = {}
    for rec in raw_records:
        key = (str(rec["matchup_id"]), str(rec["brand_id"]), str(rec["source"]))
        has_ver_and_rating = 10 if (rec.get("version") and rec.get("rating") in (1, 2, 3, 4, 5)) else 1
        group_counts[key] = group_counts.get(key, 0) + has_ver_and_rating

    if group_counts:
        p_matchup, p_brand, p_source = max(group_counts.items(), key=lambda kv: kv[1])[0]
    else:
        p_matchup, p_brand, p_source = (run_id, "live_target", "google_play")

    distinct_versions = sorted(
        {
            str(r["version"])
            for r in raw_records
            if r.get("version") and str(r["version"]).strip() and r.get("rating") in (1, 2, 3, 4, 5)
        },
        key=_version_sort_key,
    )

    if len(distinct_versions) >= 2:
        mid = len(distinct_versions) // 2
        early_v = distinct_versions[:mid]
        late_v = distinct_versions[mid:]
    elif len(distinct_versions) == 1:
        early_v = []
        late_v = list(distinct_versions)
    else:
        early_v = []
        late_v = []

    all_v = early_v + late_v

    rated_records = [r for r in raw_records if r.get("rating") in (1, 2, 3, 4, 5)]
    if all_v:
        early_rows = [r for r in rated_records if str(r.get("version") or "") in set(early_v)]
        late_rows = [r for r in rated_records if str(r.get("version") or "") in set(late_v)]
    else:
        half = len(rated_records) // 2
        early_rows = rated_records[:half]
        late_rows = rated_records[half:]

    early_n = len(early_rows)
    early_k = sum(1 for r in early_rows if int(r["rating"]) in (1, 2))
    late_n = len(late_rows)
    late_k = sum(1 for r in late_rows if int(r["rating"]) in (1, 2))
    excluded_total = max(0, len(raw_records) - (early_n + late_n))

    early_rate = round(early_k / early_n, 6) if early_n > 0 else 0.0
    late_rate = round(late_k / late_n, 6) if late_n > 0 else 0.0
    raw_delta_pp = (late_rate - early_rate) * 100.0
    display_delta_pp = round(raw_delta_pp, 1)

    distinct_markets = sorted({str(r.get("market") or "US") for r in raw_records}) or ["US"]
    markets_breakdown: list[dict[str, Any]] = []
    for mkt in distinct_markets:
        m_early = [r for r in early_rows if str(r.get("market") or "US") == mkt]
        m_late = [r for r in late_rows if str(r.get("market") or "US") == mkt]
        ek = sum(1 for r in m_early if int(r["rating"]) in (1, 2))
        en = len(m_early)
        lk = sum(1 for r in m_late if int(r["rating"]) in (1, 2))
        ln = len(m_late)
        markets_breakdown.append(
            {
                "market": mkt,
                "early": {
                    "k": ek,
                    "n": en,
                    "low_star_rate": round(ek / en, 6) if en > 0 else None,
                    "composition_share": round(en / early_n, 6) if early_n > 0 else 0.0,
                    "metric_id": f"live_early_low_star_{mkt.lower()}",
                    "sparse": en < 30,
                },
                "late": {
                    "k": lk,
                    "n": ln,
                    "low_star_rate": round(lk / ln, 6) if ln > 0 else None,
                    "composition_share": round(ln / late_n, 6) if late_n > 0 else 0.0,
                    "metric_id": f"live_late_low_star_{mkt.lower()}",
                    "sparse": ln < 30,
                },
                "note_zh": f"隔离运行 {mkt} 切片（早组 {en} 条 / 晚组 {ln} 条）",
                "note_en": f"Isolated run {mkt} slice (early {en} / late {ln})",
            }
        )

    all_sources = sorted({str(r["source"]) for r in raw_records}) or [p_source]
    all_brands = sorted({str(r["brand_id"]) for r in raw_records}) or [p_brand]

    def _build_scope_obj(scope_id: str, vers: list[str]) -> dict[str, Any]:
        if vers:
            ph = ",".join("?" * len(vers))
            sql = (
                "SELECT record_id, market, version, rating, created_at FROM records "
                f"WHERE matchup_id = ? AND brand_id = ? AND source = ? AND version IN ({ph}) AND rating BETWEEN 1 AND 5 "
                "ORDER BY created_at DESC, record_id ASC"
            )
            params: list[Any] = [p_matchup, p_brand, p_source, *vers]
        else:
            sql = (
                "SELECT record_id, market, version, rating, created_at FROM records "
                "WHERE matchup_id = ? ORDER BY created_at DESC, record_id ASC"
            )
            params = [p_matchup]
        return Scope(
            scope_id=scope_id,
            snapshot_id=snapshot.snapshot_id,
            brand_ids=all_brands,
            sources=all_sources,
            markets=distinct_markets,
            versions=vers,
            rating_min=1 if vers else None,
            rating_max=5 if vers else None,
            member_query_sql=sql,
            member_query_params=params,
            excluded_count=excluded_total,
            excluded_reason_zh="无版本号或无星级（如 GitHub Issue/Release）记录未纳入星级版本分组",
            excluded_reason_en="Unversioned or unrated records (e.g. GitHub issues/releases) excluded from version-star cohorts",
        ).model_dump()

    effective_late_v = late_v if late_v else all_v
    effective_early_v = early_v if early_v else all_v
    scopes: dict[str, dict[str, Any]] = {
        "scope_filmora_early": _build_scope_obj("scope_filmora_early", effective_early_v),
        "scope_filmora_late": _build_scope_obj("scope_filmora_late", effective_late_v),
        "scope_filmora_all_cohorts": _build_scope_obj("scope_filmora_all_cohorts", all_v),
        "scope_live_run_all": _build_scope_obj("scope_live_run_all", all_v),
    }

    overall_sql = (
        "SELECT COALESCE(SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END), 0) AS k, "
        "COUNT(*) AS n FROM records WHERE rating BETWEEN 1 AND 5"
    )
    ov_k, ov_n = execute_metric_sql(conn, overall_sql, [])
    metrics: dict[str, dict[str, Any]] = {
        "live_run_low_star": Metric(
            metric_id="live_run_low_star",
            kind="low_star_rate",
            scope_id="scope_live_run_all",
            group_label_zh="本次运行有效星级样本 1–2★ 占比",
            group_label_en="Isolated Run Rated Sample 1–2★ Share",
            k=ov_k,
            n=ov_n,
            unit="low_star_share",
            eligibility_note_zh="隔离运行 run.sqlite 中 1–5★ 有效评分记录",
            eligibility_note_en="Valid 1–5★ rated records in isolated run.sqlite",
            query_id="q_live_run_low_star",
            sql_query=overall_sql,
            sql_params=[],
            member_hash=sha256_short({"run_id": run_id, "k": ov_k, "n": ov_n}, 12),
        ).model_dump(),
        "filmora_early_low_star": Metric(
            metric_id="filmora_early_low_star",
            kind="low_star_rate",
            scope_id="scope_filmora_early",
            group_label_zh="本次运行早组 1–2★ 占比",
            group_label_en="Isolated Run Early Group 1–2★ Share",
            k=early_k,
            n=early_n,
            unit="low_star_share",
            query_id="q_live_early",
            sql_query=overall_sql,
            sql_params=[],
            sql_executable=True,
            member_hash=sha256_short({"run_id": run_id, "ek": early_k, "en": early_n}, 12),
        ).model_dump(),
        "filmora_late_low_star": Metric(
            metric_id="filmora_late_low_star",
            kind="low_star_rate",
            scope_id="scope_filmora_late",
            group_label_zh="本次运行晚组 1–2★ 占比",
            group_label_en="Isolated Run Late Group 1–2★ Share",
            k=late_k,
            n=late_n,
            unit="low_star_share",
            query_id="q_live_late",
            sql_query=overall_sql,
            sql_params=[],
            sql_executable=True,
            member_hash=sha256_short({"run_id": run_id, "lk": late_k, "ln": late_n}, 12),
        ).model_dump(),
    }

    # Build verified citations from records + run_predictions
    ordered_for_evidence = sorted(
        raw_records,
        key=lambda r: (
            0 if (r["record_id"] in preds_by_rid and preds_by_rid[r["record_id"]].get("l1_verified")) else 1,
            r.get("rating") if r.get("rating") is not None else 3,
            r["record_id"],
        ),
    )

    evidence_samples: list[dict[str, Any]] = []
    late_set = set(effective_late_v)
    for idx, rec in enumerate(ordered_for_evidence[:40]):
        full_text = str(rec.get("full_text") or "")
        if not full_text.strip():
            continue
        rid = str(rec["record_id"])
        pred = preds_by_rid.get(rid) or {}
        row_for_cit = dict(rec)
        row_for_cit["category"] = pred.get("category")
        row_for_cit["sub_issue"] = pred.get("sub_issue")
        row_for_cit["verbatim_quote"] = pred.get("verbatim_quote")
        row_for_cit["l1_verified"] = pred.get("l1_verified", True)
        row_for_cit["l2_verdict"] = pred.get("audit_status")

        in_late = str(rec.get("version") or "") in late_set or not effective_early_v
        scope_id = "scope_filmora_late" if in_late else "scope_filmora_early"
        cohort_tag = "late" if in_late else "early"

        cit = _row_to_citation(
            row_for_cit,  # type: ignore[arg-type]
            scope_id=scope_id,
            public_alias_id=f"live_{cohort_tag}_{idx:02d}",
            app_name_public="现场采集公开目标应用",
            ai_translation_zh=pred.get("quote_zh"),
        )
        cit_dict = cit.model_dump()
        cit_dict["cohort"] = cohort_tag
        cit_dict["ai_summary_zh"] = None
        evidence_samples.append(cit_dict)

    showcase_citation = evidence_samples[0] if evidence_samples else None

    claims = [
        ClaimV3(
            claim_id="claim_live_run_directional_caution",
            metric_refs=["live_run_low_star"],
            comparison_kind="descriptive_rate",
            citation_refs=[showcase_citation["citation_id"]] if showcase_citation else [],
            limitation_codes=["live_demo_non_random_sample", "observational_no_causality"],
            support_status="insufficient_retract",
            rendered_title_zh="现场采集样本仅作问题方向探测，不可直接推演全量因果结论",
            rendered_title_en="Live-captured sample provides directional exploration only; no causal population claim",
            rendered_body_zh=(
                f"本次隔离运行共入库 {len(raw_records)} 条记录，其中有效星级样本 {ov_n} 条（1–2★ 共 {ov_k} 条）。"
                "公开商店近期评论受时间窗与地区构成影响，仅用于定位具体体验阻塞个案。"
            ),
            rendered_body_en=(
                f"Isolated run ingested {len(raw_records)} records ({ov_n} rated, {ov_k} 1–2★). "
                "Recent public reviews reflect storefront capture windows and are scoped to concrete UX case discovery."
            ),
        ).model_dump()
    ]

    return {
        "case_id": f"live_case_{run_id}",
        "snapshot": snapshot.model_dump(),
        "aggregate": {
            "early": {"k": early_k, "n": early_n, "rate": early_rate, "versions": early_v},
            "late": {"k": late_k, "n": late_n, "rate": late_rate, "versions": late_v},
            "raw_delta_pp": round(raw_delta_pp, 4),
            "display_delta_pp": display_delta_pp,
            "in_cohort_total": early_n + late_n,
            "total_app_play_records": len(raw_records),
            "excluded_records": excluded_total,
        },
        "markets": markets_breakdown,
        "scopes": scopes,
        "metrics": metrics,
        "claims": claims,
        "showcase_citation": showcase_citation,
        "evidence_samples": evidence_samples,
    }


def create_live_app(
    *,
    runs_dir: Path | str | None = None,
    archive_db_path: Path | str | None = None,
    prereg_path: Path | str | None = None,
    discover_handlers: Mapping[str, Callable[..., Any]] | None = None,
    fetch_handlers: Mapping[str, Callable[..., Any]] | None = None,
    model_port_factory: Callable[..., ModelPort | None] | None = None,
    auditor_port_factory: Callable[..., ModelPort | None] | None = None,
    primary_port: ModelPort | None = None,
    auditor_port: ModelPort | None = None,
    env_overrides: Mapping[str, str | None] | None = None,
    discover_timeout_s: float = 6.0,
) -> Starlette:
    """Create dependency-injectable loopback-only Starlette live demo application."""
    resolved_runs_dir = Path(runs_dir) if runs_dir is not None else DEFAULT_RUNS_DIR
    resolved_archive_db = Path(archive_db_path) if archive_db_path is not None else DEFAULT_ARCHIVE_DB
    resolved_prereg = Path(prereg_path) if prereg_path is not None else DEFAULT_PREREG
    custom_discover = dict(discover_handlers or {})
    custom_fetch = dict(fetch_handlers or {})

    notifiers_lock = threading.Lock()
    notifiers: dict[str, _RunNotifier] = {}

    def _get_or_create_notifier(run_id: str) -> _RunNotifier:
        with notifiers_lock:
            n = notifiers.get(run_id)
            if n is None:
                n = _RunNotifier()
                notifiers[run_id] = n
            return n

    def _get_env(key: str) -> str:
        if env_overrides is not None and key in env_overrides:
            val = env_overrides[key]
            return str(val) if val is not None else ""
        return os.environ.get(key, "")

    def _resolve_custom_port(
        factory: Callable[..., ModelPort | None] | None,
        direct_port: ModelPort | None,
        *,
        role: str,
        mode: str,
        use_fixture: bool,
    ) -> ModelPort | None:
        if direct_port is not None:
            return direct_port
        if factory is None:
            return None
        sig = inspect.signature(factory)
        params = list(sig.parameters.values())
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
        ctx = {"role": role, "mode": mode, "use_fixture": use_fixture}
        kwargs = {
            p.name: ctx[p.name]
            for p in params
            if p.kind not in (inspect.Parameter.VAR_KEYWORD, inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.POSITIONAL_ONLY)
            and p.name in ctx
        }
        if has_var_kw:
            kwargs.update(ctx)
        return factory(**kwargs)

    def _resolve_live_env_ports() -> tuple[ModelPort | None, ModelPort | None]:
        has_deepseek = bool(_get_env("DEEPSEEK_API_KEY").strip())
        has_qwen = bool(_get_env("DASHSCOPE_API_KEY").strip())
        prim: ModelPort | None = None
        aud: ModelPort | None = None
        if has_deepseek and has_qwen:
            prim = OpenAICompatPort(
                provider="deepseek",
                model="deepseek-chat",
                base_url="https://api.deepseek.com",
                api_key_env="DEEPSEEK_API_KEY",
            )
            aud = OpenAICompatPort(
                provider="qwen",
                model="qwen-plus",
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                api_key_env="DASHSCOPE_API_KEY",
            )
        elif has_deepseek:
            prim = OpenAICompatPort(
                provider="deepseek",
                model="deepseek-chat",
                base_url="https://api.deepseek.com",
                api_key_env="DEEPSEEK_API_KEY",
            )
        elif has_qwen:
            prim = OpenAICompatPort(
                provider="qwen",
                model="qwen-plus",
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                api_key_env="DASHSCOPE_API_KEY",
            )
        return prim, aud

    def _check_archive_ready() -> bool:
        if not resolved_archive_db.exists():
            return False
        try:
            conn = open_readonly_db(resolved_archive_db)
            try:
                conn.execute("SELECT 1 FROM records LIMIT 1").fetchone()
                return True
            finally:
                conn.close()
        except sqlite3.Error:
            return False

    async def health_endpoint(_request: Request) -> JSONResponse:
        has_deepseek = bool(_get_env("DEEPSEEK_API_KEY").strip())
        has_qwen = bool(_get_env("DASHSCOPE_API_KEY").strip())
        injected_live = bool(primary_port is not None and getattr(primary_port, "is_live_model", False))
        any_live = bool(has_deepseek or has_qwen or injected_live)

        # Hard invariant: strictly boolean values only — NEVER leak key strings or prefixes
        assert isinstance(has_deepseek, bool) and isinstance(has_qwen, bool) and isinstance(any_live, bool)

        return JSONResponse(
            {
                "ok": True,
                "service": "shipdiff-v3-live-demo",
                "bind_policy": "loopback_only_127.0.0.1",
                "archive_sqlite_ready": _check_archive_ready(),
                "llm_keys_configured": {
                    "deepseek": has_deepseek,
                    "qwen_dashscope": has_qwen,
                    "any_live_llm": any_live,
                },
                "platforms": list(SUPPORTED_PLATFORMS),
                "modes": list(SUPPORTED_MODES),
            }
        )

    async def discover_endpoint(request: Request) -> JSONResponse:
        q = (request.query_params.get("q") or "").strip()
        if not q:
            return JSONResponse(
                {"ok": False, "error": "missing_query_q", "message": "Query parameter 'q' must be non-empty."},
                status_code=400,
            )

        country = (request.query_params.get("country") or "us").strip().lower() or "us"
        lang = (request.query_params.get("lang") or COUNTRY_TO_LANG.get(country, "en")).strip().lower() or "en"

        raw_platforms = request.query_params.get("platforms")
        if raw_platforms is None:
            requested_platforms = list(SUPPORTED_PLATFORMS)
        else:
            parsed = [p.strip() for p in raw_platforms.split(",") if p.strip()]
            if not parsed or not set(parsed).issubset(set(SUPPORTED_PLATFORMS)):
                return JSONResponse(
                    {
                        "ok": False,
                        "error": "invalid_platforms",
                        "allowed_platforms": list(SUPPORTED_PLATFORMS),
                    },
                    status_code=400,
                )
            requested_platforms = list(dict.fromkeys(parsed))

        async def _query_one_platform(plat: str) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
            t0 = time.perf_counter()
            try:
                if plat in custom_discover:
                    coro = _invoke_discover_handler(
                        custom_discover[plat],
                        platform=plat,
                        query=q,
                        country=country,
                        lang=lang,
                    )
                elif plat == "apple_rss":
                    coro = _default_discover_apple_rss(q, country=country)
                elif plat == "google_play":
                    coro = _default_discover_google_play(q, country=country, lang=lang)
                else:
                    coro = _default_discover_github_api(q, env_getter=_get_env)

                cands = await asyncio.wait_for(coro, timeout=discover_timeout_s)
                elapsed_ms = max(0, int(round((time.perf_counter() - t0) * 1000)))
                return (
                    plat,
                    cands,
                    {"ok": True, "count": len(cands), "error": None, "elapsed_ms": elapsed_ms},
                )
            except asyncio.TimeoutError:
                elapsed_ms = max(0, int(round((time.perf_counter() - t0) * 1000)))
                return (
                    plat,
                    [],
                    {
                        "ok": False,
                        "count": 0,
                        "error": f"timeout_exceeded_{discover_timeout_s}s",
                        "elapsed_ms": elapsed_ms,
                    },
                )
            except Exception as exc:
                elapsed_ms = max(0, int(round((time.perf_counter() - t0) * 1000)))
                safe_err = _scrub_secrets(f"{type(exc).__name__}: {exc}", _get_env)
                return (
                    plat,
                    [],
                    {"ok": False, "count": 0, "error": safe_err, "elapsed_ms": elapsed_ms},
                )

        outcomes = await asyncio.gather(*(_query_one_platform(p) for p in requested_platforms))
        all_candidates: list[dict[str, Any]] = []
        platform_status: dict[str, dict[str, Any]] = {}
        for plat, cands, st in outcomes:
            all_candidates.extend(cands)
            platform_status[plat] = st

        return JSONResponse(
            {
                "ok": True,
                "query": q,
                "requires_user_confirmation": True,
                "candidates": all_candidates,
                "platform_status": platform_status,
            }
        )

    def _run_pipeline_worker(
        *,
        run_id: str,
        run_dir: Path,
        company_query: str,
        targets: list[dict[str, Any]],
        focus_topic: str,
        mode: str,
        use_fixture: bool,
        notifier: _RunNotifier,
        started_gate: threading.Event,
    ) -> None:
        """Execute isolated run pipeline inside its own dedicated worker thread + event loop."""
        t0_perf = time.perf_counter()
        is_fast_demo = mode == "fast_demo"
        sample_cap = 100 if is_fast_demo else 1200
        extract_cap = 16 if is_fast_demo else 64
        fetch_timeout_s = 10.0 if is_fast_demo else 45.0
        per_target_cap = max(1, math.ceil(sample_cap / len(targets)))
        input_origin = "fixture_demo" if use_fixture else "live_fetch"
        caveat_zh = FAST_DEMO_CAVEAT_ZH if is_fast_demo else DEEP_AUDIT_CAVEAT_ZH
        caveat_en = FAST_DEMO_CAVEAT_EN if is_fast_demo else DEEP_AUDIT_CAVEAT_EN

        store: IsolatedRunStore | None = None
        try:
            created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            init_hash = sha256_short(
                {"run_id": run_id, "targets": targets, "mode": mode, "use_fixture": use_fixture},
                16,
            )
            store = IsolatedRunStore(run_dir, run_id)
            init_db(store.conn)
            store.init_run(init_hash, created_at)
            store.set_status("running")

            def _emit(event_type: str, payload: dict[str, Any], *, terminal: bool = False) -> None:
                assert store is not None
                store.append_event(event_type, payload)
                notifier.notify(terminal=terminal)

            _emit(
                "run.started",
                {
                    "run_id": run_id,
                    "company_query": company_query,
                    "targets": targets,
                    "focus_topic": focus_topic,
                    "mode": mode,
                    "is_fast_demo": is_fast_demo,
                    "sample_cap": sample_cap,
                    "per_target_cap": per_target_cap,
                    "extract_cap": extract_cap,
                    "use_fixture": use_fixture,
                    "input_origin": input_origin,
                    "caveat_zh": caveat_zh,
                    "caveat_en": caveat_en,
                },
            )
        finally:
            started_gate.set()

        if store is None:
            notifier.notify(terminal=True)
            return

        async def _async_stages() -> None:
            assert store is not None
            ingested_so_far = 0
            target_errors: list[dict[str, Any]] = []

            async def _fetch_one_target(t_spec: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any] | None, str | None]:
                plat = t_spec["platform"]
                try:
                    if use_fixture and plat not in custom_fetch:
                        fix_count = min(per_target_cap, 24 if is_fast_demo else 48)
                        fix_recs = _synthesize_fixture_records_for_target(
                            t_spec,
                            matchup_id=run_id,
                            focus_topic=focus_topic,
                            count=fix_count,
                        )
                        now_ts = utc_now_iso()
                        r_info = {
                            "matchup_id": run_id,
                            "source": plat,
                            "target": f"{t_spec['name']}:{t_spec['target_id']}",
                            "status": "ok",
                            "fetched_count": len(fix_recs),
                            "empty_shells": 0,
                            "retries": 0,
                            "stopped_reason": "fixture_demo_cap",
                            "started_at": now_ts,
                            "finished_at": now_ts,
                            "notes": "fixture_demo",
                        }
                        return t_spec, [r.model_dump() for r in fix_recs], r_info, None

                    if plat in custom_fetch:
                        rows, r_info = await asyncio.wait_for(
                            _invoke_injected_fetch_handler(
                                custom_fetch[plat],
                                target=t_spec,
                                matchup_id=run_id,
                                per_target_cap=per_target_cap,
                                mode=mode,
                                company_query=company_query,
                            ),
                            timeout=fetch_timeout_s,
                        )
                        return t_spec, rows, r_info, None

                    rows, r_info = await asyncio.wait_for(
                        asyncio.to_thread(
                            _live_fetch_target_in_staging,
                            t_spec,
                            matchup_id=run_id,
                            per_target_cap=per_target_cap,
                            mode=mode,
                        ),
                        timeout=fetch_timeout_s,
                    )
                    return t_spec, rows, r_info, None
                except asyncio.TimeoutError:
                    return t_spec, [], None, f"fetch_timeout_{fetch_timeout_s}s"
                except Exception as exc:
                    return t_spec, [], None, _scrub_secrets(f"{type(exc).__name__}: {exc}", _get_env)

            # Fetch targets concurrently; commit & stream card.ingested as each target finishes
            tasks = [asyncio.create_task(_fetch_one_target(t)) for t in targets]
            for completed_fut in asyncio.as_completed(tasks):
                t_spec, rows, r_info, err = await completed_fut
                remaining_budget = max(0, sample_cap - ingested_so_far)
                if err is not None:
                    now_ts = utc_now_iso()
                    insert_fetch_run(
                        store.conn,
                        {
                            "matchup_id": run_id,
                            "source": t_spec["platform"],
                            "target": f"{t_spec['name']}:{t_spec['target_id']}",
                            "status": "error",
                            "fetched_count": 0,
                            "stopped_reason": err[:120],
                            "started_at": now_ts,
                            "finished_at": now_ts,
                            "notes": err[:200],
                        },
                    )
                    target_errors.append(
                        {"platform": t_spec["platform"], "target_id": t_spec["target_id"], "error": err}
                    )
                    _emit(
                        "target.fetch_warning",
                        {"platform": t_spec["platform"], "target_id": t_spec["target_id"], "error": err},
                    )
                    continue

                kept_rows = rows[: min(per_target_cap, remaining_budget)]
                if r_info is not None:
                    r_info_copy = dict(r_info)
                    r_info_copy["fetched_count"] = len(kept_rows)
                    insert_fetch_run(store.conn, r_info_copy)

                if kept_rows:
                    upsert_records(store.conn, kept_rows)
                    for row in kept_rows:
                        ingested_so_far += 1
                        rid = str(row["record_id"])
                        aid = sha256_short(rid, 12)
                        plat = str(row["source"])
                        has_reply = bool(
                            plat == "google_play"
                            and row.get("reply_content") is not None
                            and str(row.get("reply_content")).strip() != ""
                        )
                        excerpt = redact_pii_text(str(row.get("full_text") or ""))[:140]
                        card_payload = {
                            "aid": aid,
                            "platform": plat,
                            "target_id": t_spec["target_id"],
                            "market": str(row.get("market") or "US"),
                            "rating": row.get("rating"),
                            "version": row.get("version"),
                            "created_day": _extract_created_day(row.get("created_at")),
                            "has_reply": has_reply,
                            "excerpt": excerpt,
                            "ingested_so_far": ingested_so_far,
                            "sample_cap": sample_cap,
                        }
                        # Emit individual card flight events up to 200 cards for smooth real-time animation
                        if ingested_so_far <= 200 or ingested_so_far == sample_cap:
                            _emit("card.ingested", {**card_payload, "card": dict(card_payload)})

            # Stage 2: Deterministic stats & capture-window check
            stats_payload = _compute_ingested_stats_payload(store.conn, is_fast_demo=is_fast_demo)
            if target_errors:
                stats_payload["target_errors"] = target_errors
            _emit("stats.checked", stats_payload)

            all_ingested_records = _fetchall_dicts(
                store.conn,
                "SELECT * FROM records ORDER BY record_id ASC",
            )
            selected_records = _select_high_signal_records(
                all_ingested_records,
                focus_topic=focus_topic,
                extract_cap=extract_cap,
            )

            # Stage 3: Honest 3-way extraction mode resolution
            custom_prim = _resolve_custom_port(
                model_port_factory,
                primary_port,
                role="primary",
                mode=mode,
                use_fixture=use_fixture,
            )
            custom_aud = _resolve_custom_port(
                auditor_port_factory,
                auditor_port,
                role="auditor",
                mode=mode,
                use_fixture=use_fixture,
            )
            env_prim, env_aud = _resolve_live_env_ports()

            resolved_primary: ModelPort | None = None
            resolved_auditor: ModelPort | None = None
            is_live_model = False
            extraction_mode: str = "deterministic_only"
            degradation_note_zh: str | None = None
            degradation_note_en: str | None = None

            if use_fixture:
                det_seed_preds = _run_deterministic_only_extract(selected_records) if selected_records else {}
                fixture_responses: dict[str, dict[str, Any]] = {}
                for rid_k, p_v in det_seed_preds.items():
                    if p_v.decision == "classified":
                        fixture_responses[rid_k] = {
                            "record_id": rid_k,
                            "decision": "classified",
                            "category": p_v.category,
                            "sub_issue": p_v.sub_issue,
                            "rating_text_mismatch": p_v.rating_text_mismatch,
                            "is_sarcastic": False,
                            "verbatim_quote": p_v.verbatim_quote,
                            "quote_zh": None,
                            "confidence": 0.84,
                        }
                    else:
                        fixture_responses[rid_k] = {
                            "record_id": rid_k,
                            "decision": "abstain",
                            "is_sarcastic": None,
                        }
                resolved_primary = custom_prim or DeterministicFixturePort(
                    responses=fixture_responses,
                    provider="fixture_primary_stub",
                    model="deterministic-contract-stub-v3",
                )
                is_live_model = False
                extraction_mode = "fixture_stub"
                if mode == "deep_audit":
                    p_fam = infer_model_family(resolved_primary.provider, getattr(resolved_primary, "model", ""))
                    aud_prov = "fixture_auditor_stub" if p_fam != "fixture_auditor_stub" else "fixture_auditor_alt"
                    resolved_auditor = custom_aud or DeterministicFixturePort(
                        responses=fixture_responses,
                        provider=aud_prov,
                        model="deterministic-auditor-stub-v3",
                    )
            elif custom_prim is not None or env_prim is not None:
                resolved_primary = custom_prim or env_prim
                assert resolved_primary is not None
                is_live_model = bool(getattr(resolved_primary, "is_live_model", True))
                extraction_mode = "live_llm" if is_live_model else "fixture_stub"
                if mode == "deep_audit":
                    cand_aud = custom_aud or env_aud
                    if cand_aud is not None:
                        p_fam = infer_model_family(resolved_primary.provider, getattr(resolved_primary, "model", ""))
                        a_fam = infer_model_family(cand_aud.provider, getattr(cand_aud, "model", ""))
                        if p_fam != a_fam:
                            resolved_auditor = cand_aud
            else:
                resolved_primary = None
                is_live_model = False
                extraction_mode = "deterministic_only"
                degradation_note_zh = HONEST_DEGRADATION_NOTE_ZH
                degradation_note_en = HONEST_DEGRADATION_NOTE_EN

            budget = BudgetGuard(
                max_calls=24 if is_fast_demo else 96,
                max_usd=0.35 if is_fast_demo else 1.50,
                max_wall_seconds=45.0 if is_fast_demo else 180.0,
            )

            predictions_by_rid: dict[str, PredictionV3] = {}
            if selected_records:
                if resolved_primary is not None:
                    ext_res = await asyncio.to_thread(
                        run_micro_batch_extract,
                        selected_records,
                        port=resolved_primary,
                        budget=budget,
                        batch_size=8,
                        seed=20261231,
                        max_repairs=1,
                    )
                    predictions_by_rid = {
                        rid: PredictionV3.model_validate(p_dict)
                        for rid, p_dict in ext_res["predictions"].items()
                    }
                else:
                    predictions_by_rid = _run_deterministic_only_extract(selected_records)

            verified_count = 0
            rejected_count = 0
            for rec in selected_records:
                rid = str(rec["record_id"])
                pred = predictions_by_rid[rid]
                cache_key = sha256_short(
                    {
                        "record_id": pred.record_id,
                        "record_revision": pred.record_revision,
                        "model_revision": pred.model_revision,
                        "prompt_hash": pred.prompt_hash,
                    },
                    16,
                )
                store.save_prediction(pred, cache_key)

                full_text = str(rec.get("full_text") or "")
                seg: SegmentSlice | None = None
                if pred.l1_verified and pred.verbatim_quote and pred.verbatim_quote in full_text:
                    try:
                        seg = build_centered_segment(full_text, pred.verbatim_quote)
                    except ValueError:
                        seg = None

                ev_payload: dict[str, Any] = {
                    "aid": sha256_short(rid, 12),
                    "platform": str(rec.get("source") or ""),
                    "market": str(rec.get("market") or ""),
                    "rating": rec.get("rating"),
                    "version": rec.get("version"),
                    "decision": pred.decision,
                    "category": pred.category,
                    "sub_issue": pred.sub_issue,
                    "verbatim_quote": pred.verbatim_quote,
                    "local_utf16_range": [seg.local_utf16_start, seg.local_utf16_end] if seg else None,
                    "global_utf16_range": [seg.global_utf16_start, seg.global_utf16_end] if seg else None,
                    "segment_text": seg.segment_text if seg else None,
                    "l1_verified": bool(pred.l1_verified),
                    "l1_error": pred.l1_error,
                    "is_live_model": is_live_model,
                    "extraction_mode": extraction_mode,
                }
                if degradation_note_zh:
                    ev_payload["honest_degradation_note_zh"] = degradation_note_zh

                if pred.l1_verified and pred.decision != "technical_failure":
                    verified_count += 1
                    _emit("extraction.verified", ev_payload)
                else:
                    rejected_count += 1
                    _emit("extraction.rejected", ev_payload)

            # Stage 4 (deep_audit only): Cross-family second-model audit
            audit_meta: dict[str, Any] | None = None
            if mode == "deep_audit":
                if selected_records:
                    primary_fam = (
                        infer_model_family(resolved_primary.provider, getattr(resolved_primary, "model", ""))
                        if resolved_primary is not None
                        else "deterministic_lexicon"
                    )
                    audit_res = await asyncio.to_thread(
                        run_cross_family_audit,
                        selected_records,
                        {rid: p.model_dump() for rid, p in predictions_by_rid.items()},
                        auditor_port=resolved_auditor,
                        primary_family=primary_fam,
                        random_sample_rate=0.25,
                        seed=20261231,
                        budget=budget,
                        batch_size=8,
                    )
                    for rid, upd_dict in audit_res["predictions"].items():
                        upd_pred = PredictionV3.model_validate(upd_dict)
                        predictions_by_rid[rid] = upd_pred
                        cache_key = sha256_short(
                            {
                                "record_id": upd_pred.record_id,
                                "record_revision": upd_pred.record_revision,
                                "model_revision": upd_pred.model_revision,
                                "prompt_hash": upd_pred.prompt_hash,
                            },
                            16,
                        )
                        store.save_prediction(upd_pred, cache_key)

                    audit_meta = {k: v for k, v in audit_res.items() if k != "predictions"}
                    audit_meta["second_model_unavailable"] = audit_res["audit_status"] in (
                        "second_model_unavailable",
                        "partial_second_model_unavailable",
                    )
                else:
                    audit_meta = {
                        "audit_status": "second_model_unavailable",
                        "second_model_unavailable": True,
                        "is_live_auditor": False,
                        "reviewed_count": 0,
                        "unreviewed_count": 0,
                        "supported_count": 0,
                        "disagreed_count": 0,
                        "audit_coverage_rate": 0.0,
                        "disagreement_rate": None,
                    }
                _emit("audit.completed", audit_meta)

            wall_clock_ms = max(1, int(round((time.perf_counter() - t0_perf) * 1000)))
            completed_payload: dict[str, Any] = {
                "status": "completed",
                "run_id": run_id,
                "mode": mode,
                "is_fast_demo": is_fast_demo,
                "sample_cap": sample_cap,
                "extract_cap": extract_cap,
                "total_ingested": len(all_ingested_records),
                "extracted_count": len(selected_records),
                "verified_count": verified_count,
                "rejected_count": rejected_count,
                "is_live_model": is_live_model,
                "extraction_mode": extraction_mode,
                "input_origin": input_origin,
                "use_fixture": use_fixture,
                "wall_clock_ms": wall_clock_ms,
                "tokens_in": budget.tokens_in,
                "tokens_out": budget.tokens_out,
                "usd_spent": round(budget.usd_spent, 6),
                "caveat_zh": caveat_zh,
                "caveat_en": caveat_en,
                "honest_degradation_note_zh": degradation_note_zh,
                "honest_degradation_note_en": degradation_note_en,
                "audit_summary": audit_meta,
            }
            _emit("run.completed", completed_payload, terminal=True)
            store.set_status("completed")

            events_path = run_dir / "events.ndjson"
            events_count = store.export_ndjson(events_path)
            summary_path = run_dir / "live_run_summary.json"
            summary_doc = {
                "schema_version": SCHEMA_VERSION,
                **completed_payload,
                "company_query": company_query,
                "targets": targets,
                "focus_topic": focus_topic,
                "stats": stats_payload,
                "events_count": events_count,
                "files": {
                    "run_sqlite": str(run_dir / "run.sqlite"),
                    "events_ndjson": str(events_path),
                    "live_run_summary_json": str(summary_path),
                },
            }
            summary_path.write_text(json.dumps(summary_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        try:
            asyncio.run(_async_stages())
        except Exception as exc:
            safe_err = _scrub_secrets(f"{type(exc).__name__}: {exc}", _get_env)
            try:
                store.append_event(
                    "run.failed",
                    {
                        "status": "failed",
                        "run_id": run_id,
                        "mode": mode,
                        "is_fast_demo": is_fast_demo,
                        "error": safe_err,
                        "wall_clock_ms": max(1, int(round((time.perf_counter() - t0_perf) * 1000))),
                    },
                )
                store.set_status("failed")
                store.export_ndjson(run_dir / "events.ndjson")
            except Exception:
                pass
            notifier.notify(terminal=True)
        finally:
            try:
                store.close()
            except Exception:
                pass
            notifier.notify(terminal=True)

    async def create_run_endpoint(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(
                {"ok": False, "error": "invalid_json_body"},
                status_code=400,
            )

        if not isinstance(body, dict):
            return JSONResponse(
                {"ok": False, "error": "body_must_be_object"},
                status_code=400,
            )

        mode = str(body.get("mode") or "fast_demo").strip()
        if mode not in SUPPORTED_MODES:
            return JSONResponse(
                {"ok": False, "error": "invalid_mode", "allowed_modes": list(SUPPORTED_MODES)},
                status_code=400,
            )

        raw_targets = body.get("targets")
        if not isinstance(raw_targets, list) or len(raw_targets) == 0:
            return JSONResponse(
                {"ok": False, "error": "missing_targets", "message": "'targets' must be a non-empty list."},
                status_code=400,
            )

        company_query = str(body.get("company_query") or "").strip()
        try:
            normalized_targets = [_normalize_target_spec(t, company_query) for t in raw_targets]
        except ValueError as exc:
            return JSONResponse(
                {"ok": False, "error": "invalid_target", "message": str(exc)},
                status_code=400,
            )

        if not company_query:
            company_query = normalized_targets[0]["name"]

        focus_topic = str(body.get("focus_topic") or "").strip()
        use_fixture = bool(body.get("use_fixture", False))
        run_sync_for_test = bool(body.get("run_sync_for_test", False))

        ts_tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        nonce = sha256_short(f"{time.time_ns()}:{company_query}:{mode}", 6)
        origin_tag = "fixture" if use_fixture else "live"
        run_id = f"run_v3_{mode}_{origin_tag}_{ts_tag}_{nonce}"
        run_dir = resolved_runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        notifier = _get_or_create_notifier(run_id)
        started_gate = threading.Event()
        worker = threading.Thread(
            target=_run_pipeline_worker,
            kwargs={
                "run_id": run_id,
                "run_dir": run_dir,
                "company_query": company_query,
                "targets": normalized_targets,
                "focus_topic": focus_topic,
                "mode": mode,
                "use_fixture": use_fixture,
                "notifier": notifier,
                "started_gate": started_gate,
            },
            name=f"shipdiff-{run_id}",
            daemon=True,
        )
        worker.start()

        if run_sync_for_test:
            await asyncio.to_thread(worker.join, 120.0)
            status_val = "completed"
        else:
            await asyncio.to_thread(started_gate.wait, 5.0)
            status_val = "running"

        is_fast_demo = mode == "fast_demo"
        return JSONResponse(
            {
                "ok": True,
                "run_id": run_id,
                "status": status_val,
                "mode": mode,
                "is_fast_demo": is_fast_demo,
                "sample_cap": 100 if is_fast_demo else 1200,
                "extract_cap": 16 if is_fast_demo else 64,
                "use_fixture": use_fixture,
                "input_origin": "fixture_demo" if use_fixture else "live_fetch",
                "caveat_zh": FAST_DEMO_CAVEAT_ZH if is_fast_demo else DEEP_AUDIT_CAVEAT_ZH,
                "caveat_en": FAST_DEMO_CAVEAT_EN if is_fast_demo else DEEP_AUDIT_CAVEAT_EN,
                "events_url": f"/api/v3/runs/{run_id}/events",
                "review_url": f"/api/v3/runs/{run_id}/review",
            }
        )

    async def stream_run_events_endpoint(request: Request) -> JSONResponse | StreamingResponse:
        run_id = str(request.path_params.get("run_id") or "").strip()
        if not _SAFE_RUN_ID_RE.match(run_id):
            return JSONResponse({"ok": False, "error": "invalid_run_id"}, status_code=404)

        run_db_path = resolved_runs_dir / run_id / "run.sqlite"
        if not run_db_path.exists():
            return JSONResponse(
                {"ok": False, "error": "run_not_found", "run_id": run_id},
                status_code=404,
            )

        raw_after = request.query_params.get("after_seq") or request.headers.get("Last-Event-ID") or "0"
        try:
            after_seq = max(0, int(raw_after))
        except ValueError:
            after_seq = 0

        notifier = _get_or_create_notifier(run_id)

        async def _sse_generator() -> Any:
            last_seq = after_seq
            deadline = time.monotonic() + 120.0

            while time.monotonic() < deadline:
                conn = open_readonly_db(run_db_path)
                try:
                    rows = conn.execute(
                        """
                        SELECT run_id, seq, elapsed_ms, real_elapsed_ms, compressed_wait_ms, type, payload_json
                        FROM run_events
                        WHERE run_id = ? AND seq > ?
                        ORDER BY seq ASC
                        """,
                        (run_id, last_seq),
                    ).fetchall()
                    meta = conn.execute(
                        "SELECT status FROM run_meta WHERE run_id = ?",
                        (run_id,),
                    ).fetchone()
                    run_status = str(meta[0]) if meta else "unknown"
                finally:
                    conn.close()

                saw_terminal_event = False
                for r in rows:
                    seq = int(r[1])
                    ev_type = str(r[5])
                    ev_doc = {
                        "schema_version": SCHEMA_VERSION,
                        "run_id": str(r[0]),
                        "seq": seq,
                        "elapsed_ms": int(r[2]),
                        "real_elapsed_ms": int(r[3]),
                        "compressed_wait_ms": int(r[4]),
                        "type": ev_type,
                        "payload": json.loads(r[6]),
                    }
                    json_line = json.dumps(ev_doc, ensure_ascii=False, separators=(",", ":"))
                    yield f"id: {seq}\nevent: {ev_type}\ndata: {json_line}\n\n"
                    last_seq = seq
                    if ev_type in ("run.completed", "run.failed", "run.cancelled"):
                        saw_terminal_event = True

                if saw_terminal_event or (not rows and run_status in ("completed", "failed", "cancelled")):
                    break

                await notifier.wait(timeout=0.05)

        return StreamingResponse(
            _sse_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    async def review_run_endpoint(request: Request) -> JSONResponse:
        run_id = str(request.path_params.get("run_id") or "").strip()
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "invalid_json_body"}, status_code=400)

        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "body_must_be_object"}, status_code=400)

        question = str(body.get("question") or "").strip()
        if not question:
            return JSONResponse(
                {"ok": False, "error": "missing_question", "message": "'question' must be non-empty."},
                status_code=400,
            )
        req_metric_id = body.get("metric_id")
        if req_metric_id is not None:
            req_metric_id = str(req_metric_id).strip() or None

        def _resolve_review_live_port(*, allow_live: bool) -> ModelPort | None:
            if not allow_live:
                return None
            cand = _resolve_custom_port(
                model_port_factory,
                primary_port,
                role="review",
                mode="review",
                use_fixture=False,
            )
            if cand is None:
                cand, _ = _resolve_live_env_ports()
            if cand is not None and bool(getattr(cand, "is_live_model", False)):
                return cand
            return None

        if run_id in ARCHIVE_RUN_ALIASES:
            if not resolved_archive_db.exists():
                return JSONResponse(
                    {"ok": False, "error": "archive_sqlite_not_found"},
                    status_code=404,
                )

            def _run_archive_review() -> tuple[str, dict[str, Any]]:
                conn = open_readonly_db(resolved_archive_db)
                try:
                    prereg = load_preregistration(resolved_prereg) if resolved_prereg.exists() else None
                    story = compute_filmora_primary_story(conn, prereg=prereg)
                    audit = compute_historical_audit_cases(conn)
                finally:
                    conn.close()
                toolbox = ScopedReadOnlyToolbox(story, audit, db_path=resolved_archive_db)
                live_port = _resolve_review_live_port(allow_live=True)
                agent = ReviewConclusionAgent(toolbox, live_port=live_port)
                outcome = agent.review(question, metric_id=req_metric_id or "filmora_cohort_overview")
                return toolbox.snapshot_id, dict(outcome.__dict__)

            snap_id, outcome_dict = await asyncio.to_thread(_run_archive_review)
            return JSONResponse(
                {
                    "ok": True,
                    "run_id": run_id,
                    "snapshot_id": snap_id,
                    **outcome_dict,
                    "outcome": outcome_dict,
                }
            )

        if not _SAFE_RUN_ID_RE.match(run_id):
            return JSONResponse({"ok": False, "error": "invalid_run_id"}, status_code=404)

        run_dir = resolved_runs_dir / run_id
        run_db_path = run_dir / "run.sqlite"
        if not run_db_path.exists():
            return JSONResponse(
                {"ok": False, "error": "run_not_found", "run_id": run_id},
                status_code=404,
            )

        def _run_isolated_review() -> tuple[str, dict[str, Any]]:
            summary_path = run_dir / "live_run_summary.json"
            is_fixture_run = False
            if summary_path.exists():
                try:
                    s_doc = json.loads(summary_path.read_text(encoding="utf-8"))
                    is_fixture_run = bool(s_doc.get("use_fixture") or s_doc.get("input_origin") == "fixture_demo")
                except Exception:
                    is_fixture_run = False

            conn = open_readonly_db(run_db_path)
            try:
                run_report = _build_isolated_run_report(conn, run_id)
            finally:
                conn.close()

            toolbox = ScopedReadOnlyToolbox(run_report, db_path=run_db_path)
            live_port = _resolve_review_live_port(allow_live=not is_fixture_run)
            agent = ReviewConclusionAgent(toolbox, live_port=live_port)
            outcome = agent.review(question, metric_id=req_metric_id or "filmora_cohort_overview")
            return toolbox.snapshot_id, dict(outcome.__dict__)

        snap_id, outcome_dict = await asyncio.to_thread(_run_isolated_review)
        return JSONResponse(
            {
                "ok": True,
                "run_id": run_id,
                "snapshot_id": snap_id,
                **outcome_dict,
                "outcome": outcome_dict,
            }
        )

    routes = [
        Route("/api/v3/health", health_endpoint, methods=["GET"]),
        Route("/api/v3/discover", discover_endpoint, methods=["GET"]),
        Route("/api/v3/runs", create_run_endpoint, methods=["POST"]),
        Route("/api/v3/runs/{run_id}/events", stream_run_events_endpoint, methods=["GET"]),
        Route("/api/v3/runs/{run_id}/review", review_run_endpoint, methods=["POST"]),
    ]

    middleware = [
        Middleware(
            CORSMiddleware,
            allow_origin_regex=LOOPBACK_ORIGIN_REGEX,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )
    ]

    return Starlette(debug=False, routes=routes, middleware=middleware)


def run_live_server(host: str = "127.0.0.1", port: int = 8787, **app_kwargs: Any) -> None:
    """Start loopback-only Uvicorn server for ShipDiff V3 Live Demo."""
    validated_host = validate_loopback_host(host)
    app = create_live_app(**app_kwargs)
    uvicorn.run(app, host=validated_host, port=int(port), log_level="info")


__all__ = [
    "ALLOWED_LOOPBACK_HOSTS",
    "DEEP_AUDIT_CAVEAT_EN",
    "DEEP_AUDIT_CAVEAT_ZH",
    "FAST_DEMO_CAVEAT_EN",
    "FAST_DEMO_CAVEAT_ZH",
    "HONEST_DEGRADATION_NOTE_EN",
    "HONEST_DEGRADATION_NOTE_ZH",
    "LOOPBACK_ORIGIN_REGEX",
    "SUPPORTED_MODES",
    "SUPPORTED_PLATFORMS",
    "create_live_app",
    "run_live_server",
    "validate_loopback_host",
]
