"""Deterministic V3 Statistics & Scope Engine (Read-Only SQLite, Executable SQL, G01-G05, Phase 2 B1/B2/B6/B8/B9/B10/B11).

Every Metric stores parameterized SQL that is ACTUALLY EXECUTED against the read-only
SQLite snapshot and asserted against displayed (k, n). Zero third-brand leakage, zero
cross-population denominator contamination, zero unverified SLA latency claims.
"""

from __future__ import annotations

from datetime import date
import json
import random
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from shipdiff.v3.contracts import (
    CitationV3,
    ClaimV3,
    Metric,
    ReplyState,
    SCHEMA_VERSION,
    Scope,
    Snapshot,
    TranslationSource,
    sha256_short,
)
from shipdiff.v3.verifier_v3 import build_centered_segment, check_translation_conservation

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ARCHIVE_DB = PROJECT_ROOT / "engine" / "data" / "shipdiff.sqlite"
DEFAULT_PREREG = PROJECT_ROOT / "engine" / "eval" / "v3_preregistration.json"

SHOWCASE_TRANSLATION_ZH = (
    "我已经购买了付费订阅并且已经登录账号，但在导出项目时仍然被要求升级，不让继续导出。"
)
SHOWCASE_TRANSLATION_SOURCE: TranslationSource = "human_verified_translation"
SHOWCASE_TRANSLATION_PROVENANCE = "preset_human"

_LOCALE_TO_MARKET: dict[str, str] = {
    "en_us": "US",
    "de_de": "DE",
    "ja_jp": "JP",
}
_PII_OR_LINK_RE = re.compile(
    r"(?:https?://|\b[\w.+-]+@[\w-]+\.[\w.-]+\b)",
    re.IGNORECASE,
)


def to_iso_day(iso_str: str | None) -> str | None:
    if not iso_str:
        return None
    s = str(iso_str).strip()
    if len(s) < 10:
        return None
    return date.fromisoformat(s[:10]).isoformat()


def to_iso_week(iso_str: str | None) -> str | None:
    if not iso_str:
        return None
    s = str(iso_str).strip()
    if len(s) < 10:
        return None
    iso = date.fromisoformat(s[:10]).isocalendar()
    return f"{iso.year:04d}-W{iso.week:02d}"


def open_readonly_db(db_path: Path = DEFAULT_ARCHIVE_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def load_preregistration(path: Path = DEFAULT_PREREG) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def derive_reply_state(source: str, reply_content: str | None, capture_ok: bool = True) -> ReplyState:
    """Explicit 4-way reply_state separating 'not_seen_at_capture' from 'unavailable' (G03)."""
    if source != "google_play":
        return "unavailable"
    if not capture_ok:
        return "unknown"
    if reply_content is not None and str(reply_content).strip() != "":
        return "observed"
    return "not_seen_at_capture"


def execute_metric_sql(conn: sqlite3.Connection, sql: str, params: list[Any]) -> tuple[int, int]:
    """Execute a parameterized (k, n) metric SQL directly on SQLite and return exact integers."""
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return 0, 0
    k = int(row[0] or 0)
    n = int(row[1] or 0)
    return k, n


def build_source_url(source: str, extra: dict[str, Any], market: str, source_record_id: str) -> tuple[str | None, str, bool]:
    if source == "github_api":
        url = extra.get("html_url")
        return (str(url) if url else None), "direct_post", True
    if source == "google_play":
        pkg = extra.get("package") or ""
        lg = extra.get("lang") or "en"
        cc = (extra.get("country") or market or "us").lower()
        if pkg:
            return (
                f"https://play.google.com/store/apps/details?id={pkg}&hl={lg}&gl={cc}",
                "store_page_search",
                True,
            )
    if source == "apple_rss":
        app_id = extra.get("app_id") or ""
        cc = (market or "us").lower()
        if app_id:
            return (
                f"https://apps.apple.com/{cc}/app/id{app_id}?see-all=reviews",
                "store_page_receipt",
                cc != "cn",
            )
    return None, "synthetic", False


def _row_to_citation(
    row: sqlite3.Row,
    *,
    scope_id: str,
    public_alias_id: str,
    app_name_public: str,
    ai_translation_zh: str | None = None,
    translation_source: TranslationSource | None = None,
    translation_provenance: str | None = None,
    model_id: str | None = None,
) -> CitationV3:
    full_text = str(row["full_text"] or "")
    quote = str(row["verbatim_quote"] or "").strip() if "verbatim_quote" in row.keys() and row["verbatim_quote"] else full_text[:140]
    if quote not in full_text:
        quote = full_text[: min(140, len(full_text))]

    seg = build_centered_segment(full_text, quote, occurrence_index=0, context_chars=120)
    lang = str(row["lang"] or "en")
    t_status, t_flags = check_translation_conservation(
        quote,
        ai_translation_zh,
        source_lang=lang,
    )
    verified_translation = ai_translation_zh if (ai_translation_zh and t_status == "verified_ai") else None
    resolved_translation_source: TranslationSource = (
        (translation_source or "ai_generated") if verified_translation is not None else "none"
    )
    if verified_translation is not None:
        if translation_provenance:
            resolved_provenance = translation_provenance
        elif resolved_translation_source == "human_verified_translation":
            resolved_provenance = SHOWCASE_TRANSLATION_PROVENANCE
        else:
            mb = (
                model_id
                or (
                    str(row["model_backend"]).strip()
                    if "model_backend" in row.keys() and row["model_backend"]
                    else "verified_llm"
                )
            )
            resolved_provenance = mb if mb.startswith("model:") else f"model:{mb}"
    else:
        resolved_provenance = "none"

    extra = json.loads(row["extra_json"]) if row["extra_json"] else {}
    src = str(row["source"])
    mkt = str(row["market"] or "US")
    src_url, url_kind, intl = build_source_url(src, extra, mkt, str(row["source_record_id"] or ""))

    rev = sha256_short(
        {
            "id": row["record_id"],
            "text": full_text,
            "rating": row["rating"],
            "version": row["version"],
            "reply": row["reply_content"],
        },
        12,
    )
    return CitationV3(
        citation_id=f"cit_{sha256_short(row['record_id'] + ':' + seg.segment_id, 10)}",
        public_alias_id=public_alias_id,
        scope_id=scope_id,
        record_id=str(row["record_id"]),
        record_revision=rev,
        brand_id=str(row["brand_id"]),
        app_name_local=str(row["app_name"]),
        app_name_public=app_name_public,
        source=src,
        market=mkt,
        lang=lang,
        rating=row["rating"],
        version=row["version"],
        created_at=row["created_at"],
        reply_state=derive_reply_state(src, row["reply_content"]),
        segment_id=seg.segment_id,
        segment_text=seg.segment_text,
        text_hash=seg.text_hash,
        global_utf16_start=seg.global_utf16_start,
        global_utf16_end=seg.global_utf16_end,
        local_utf16_start=seg.local_utf16_start,
        local_utf16_end=seg.local_utf16_end,
        verbatim_quote=quote,
        occurrence_index=seg.occurrence_index,
        context_before=seg.context_before,
        context_after=seg.context_after,
        ai_translation_zh=verified_translation,
        translation_status=t_status,
        translation_source=resolved_translation_source,
        translation_provenance=resolved_provenance,
        translation_flags=t_flags,
        category=row["category"] if "category" in row.keys() else None,
        sub_issue=row["sub_issue"] if "sub_issue" in row.keys() else None,
        l1_verified=bool(row["l1_verified"]) if "l1_verified" in row.keys() and row["l1_verified"] is not None else True,
        audit_status=(
            str(row["l2_verdict"]).lower()
            if "l2_verdict" in row.keys() and row["l2_verdict"]
            else "not_audited"
        ),
        source_url=src_url,
        source_url_kind=url_kind,
        requires_intl_network=intl,
        capture_fingerprint=sha256_short(f"{src}:{row['source_record_id']}:{seg.text_hash}", 12),
    )


def _rating_bucket(rating: int | None) -> str:
    if rating in (1, 2):
        return "1_2_low"
    if rating == 3:
        return "3_mid"
    return "4_5_high"


def compute_filmora_capture_windows(
    conn: sqlite3.Connection,
    prereg: dict[str, Any] | None = None,
    *,
    snapshot_id: str = "",
    cutoff_utc: str = "2026-12-30T10:30:00Z",
) -> dict[str, Any]:
    """Compute per-storefront capture window root-cause diagnostics from fetch_runs + records (B2)."""
    prereg_obj = prereg or load_preregistration()
    cfg = prereg_obj["primary_story"]
    early_set = set(cfg["early_versions"])
    late_set = set(cfg["late_versions"])
    cutoff_day = date.fromisoformat(cutoff_utc[:10])

    fr_rows = conn.execute(
        """
        SELECT run_id, target, fetched_count, stopped_reason, started_at, finished_at
        FROM fetch_runs
        WHERE matchup_id = ? AND source = ? AND target LIKE 'Filmora:%'
        ORDER BY run_id ASC
        """,
        [cfg["matchup_id"], cfg["source"]],
    ).fetchall()

    fr_by_mkt: dict[str, sqlite3.Row] = {}
    for fr in fr_rows:
        locale = str(fr["target"]).rsplit(":", 1)[-1].lower()
        mkt = _LOCALE_TO_MARKET.get(locale)
        if mkt:
            fr_by_mkt[mkt] = fr

    rec_rows = conn.execute(
        """
        SELECT market, version, rating, created_at
        FROM records
        WHERE matchup_id = ? AND brand_id = ? AND source = ?
        """,
        [cfg["matchup_id"], cfg["brand_id"], cfg["source"]],
    ).fetchall()

    stats_by_mkt: dict[str, dict[str, Any]] = {
        m: {"dates": [], "early_n": 0, "late_n": 0, "excluded_n": 0, "total_n": 0}
        for m in ("US", "DE", "JP")
    }
    for r in rec_rows:
        m = str(r["market"] or "US")
        if m not in stats_by_mkt:
            continue
        st = stats_by_mkt[m]
        st["total_n"] += 1
        d_iso = to_iso_day(r["created_at"])
        if d_iso:
            st["dates"].append(d_iso)
        ver = str(r["version"]).strip() if r["version"] is not None and str(r["version"]).strip() else None
        rt = int(r["rating"]) if r["rating"] is not None else None
        if ver in early_set and rt in (1, 2, 3, 4, 5):
            st["early_n"] += 1
        elif ver in late_set and rt in (1, 2, 3, 4, 5):
            st["late_n"] += 1
        else:
            st["excluded_n"] += 1

    windows: list[dict[str, Any]] = []
    by_market: dict[str, dict[str, Any]] = {}
    locale_for_mkt = {"US": "en_us", "DE": "de_de", "JP": "ja_jp"}

    for mkt in ("US", "DE", "JP"):
        fr = fr_by_mkt.get(mkt)
        st = stats_by_mkt[mkt]
        dates = sorted(st["dates"])
        earliest = dates[0]
        latest = dates[-1]
        lookback_days = (cutoff_day - date.fromisoformat(earliest)).days
        span_days = (date.fromisoformat(latest) - date.fromisoformat(earliest)).days
        fetched_count = int(fr["fetched_count"]) if fr is not None else st["total_n"]
        stopped_reason = str(fr["stopped_reason"]) if fr is not None else "snapshot_observed"
        target_str = str(fr["target"]) if fr is not None else f"Filmora:{cfg['package']}:{locale_for_mkt[mkt]}"
        started_at = str(fr["started_at"]) if fr is not None and fr["started_at"] else None
        finished_at = str(fr["finished_at"]) if fr is not None and fr["finished_at"] else None

        assert st["early_n"] + st["late_n"] + st["excluded_n"] == fetched_count, (
            f"Capture window count mismatch on {mkt}: {st} vs {fetched_count}"
        )

        win_entry = {
            "market": mkt,
            "locale": locale_for_mkt[mkt],
            "target": target_str,
            "fetched_count": fetched_count,
            "stopped_reason": stopped_reason,
            "started_at": started_at,
            "finished_at": finished_at,
            "earliest_created_at": earliest,
            "latest_created_at": latest,
            "lookback_days": lookback_days,
            "span_days": span_days,
            "early_n": st["early_n"],
            "late_n": st["late_n"],
            "excluded_n": st["excluded_n"],
        }
        windows.append(win_entry)
        by_market[mkt] = win_entry

    # Hard B2 invariants on US/DE/JP capture window mismatch
    assert by_market["US"]["fetched_count"] == 1592 and by_market["US"]["lookback_days"] < 180
    assert by_market["DE"]["fetched_count"] == 995 and by_market["DE"]["lookback_days"] > 365
    assert (
        by_market["JP"]["fetched_count"] == 752
        and by_market["JP"]["lookback_days"] > 1800
        and by_market["JP"]["stopped_reason"] == "empty_batch"
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "snapshot_id": snapshot_id,
        "cutoff_utc": cutoff_utc,
        "limitation_code": "capture_window_mismatch",
        "date_granularity": "day",
        "windows": windows,
        "by_market": by_market,
        "root_cause_note_zh": (
            f"同一翻页上限下，US 仅回溯 {by_market['US']['lookback_days']} 天（{by_market['US']['fetched_count']:,} 条触达上限），"
            f"DE 回溯 {by_market['DE']['lookback_days']} 天（{by_market['DE']['fetched_count']:,} 条），"
            f"JP 翻到底回溯 {by_market['JP']['lookback_days']} 天（{by_market['JP']['fetched_count']:,} 条，empty_batch）。"
        ),
        "root_cause_note_en": (
            f"Under identical pagination caps, US spans only {by_market['US']['lookback_days']}d ({by_market['US']['fetched_count']:,} rows, max_pages_reached), "
            f"DE spans {by_market['DE']['lookback_days']}d ({by_market['DE']['fetched_count']:,} rows), and JP reaches bottom across "
            f"{by_market['JP']['lookback_days']}d ({by_market['JP']['fetched_count']:,} rows, empty_batch)."
        ),
    }


def compute_filmora_primary_story(
    conn: sqlite3.Connection,
    prereg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute the frozen Filmora version-cohort story (G01, G04, G12, B2/B6/B8/B10) with executable SQL."""
    t0 = time.perf_counter()
    stage_compute_ms: list[int] = []

    def _mark_stage(force_zero: bool = False) -> None:
        ms = 0 if force_zero else max(0, round((time.perf_counter() - t0) * 1000))
        if stage_compute_ms:
            ms = max(stage_compute_ms[-1], ms)
        stage_compute_ms.append(ms)

    prereg_obj = prereg or load_preregistration()
    cfg = prereg_obj["primary_story"]
    seed = int(prereg_obj.get("seed", 20261231))
    early_v: list[str] = list(cfg["early_versions"])
    late_v: list[str] = list(cfg["late_versions"])
    early_set = set(early_v)
    late_set = set(late_v)
    all_v = early_v + late_v

    total_filmora_play = int(
        conn.execute(
            "SELECT COUNT(*) FROM records WHERE matchup_id=? AND brand_id=? AND source=?",
            [cfg["matchup_id"], cfg["brand_id"], cfg["source"]],
        ).fetchone()[0]
    )

    ph_early = ",".join("?" * len(early_v))
    ph_late = ",".join("?" * len(late_v))
    ph_all = ",".join("?" * len(all_v))

    snapshot_hash = sha256_short(
        {
            "case_id": cfg["case_id"],
            "early": early_v,
            "late": late_v,
            "total": total_filmora_play,
        },
        12,
    )
    cutoff_utc = "2026-12-30T10:30:00Z"
    snapshot = Snapshot(
        snapshot_id=f"snap_filmora_{snapshot_hash}",
        run_id="run_v3_history_filmora_20261230",
        source_manifest_hash=snapshot_hash,
        record_revision_count=total_filmora_play,
        report_revision="rev_v3_1",
        cutoff_utc=cutoff_utc,
    )
    _mark_stage(force_zero=True)

    def _cohort_sql(v_ph: str, market_clause: str = "") -> str:
        return (
            "SELECT SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END) AS k, COUNT(*) AS n "
            "FROM records "
            "WHERE matchup_id = ? AND brand_id = ? AND source = ? "
            f"AND version IN ({v_ph}) AND rating BETWEEN 1 AND 5"
            + market_clause
        )

    def _member_sql(v_ph: str, market_clause: str = "") -> str:
        return (
            "SELECT record_id, market, version, rating, created_at FROM records "
            "WHERE matchup_id = ? AND brand_id = ? AND source = ? "
            f"AND version IN ({v_ph}) AND rating BETWEEN 1 AND 5"
            + market_clause
            + " ORDER BY created_at DESC, record_id"
        )

    base_params_early = [cfg["matchup_id"], cfg["brand_id"], cfg["source"], *early_v]
    base_params_late = [cfg["matchup_id"], cfg["brand_id"], cfg["source"], *late_v]
    base_params_all = [cfg["matchup_id"], cfg["brand_id"], cfg["source"], *all_v]

    early_k, early_n = execute_metric_sql(conn, _cohort_sql(ph_early), base_params_early)
    late_k, late_n = execute_metric_sql(conn, _cohort_sql(ph_late), base_params_late)
    in_cohort_total = early_n + late_n
    excluded_total = total_filmora_play - in_cohort_total

    # Hard G01 invariant assertions
    assert early_k == 174 and early_n == 380, f"Filmora early drift: {early_k}/{early_n}"
    assert late_k == 362 and late_n == 1081, f"Filmora late drift: {late_k}/{late_n}"
    assert "14.3.61" not in all_v

    scopes: dict[str, Scope] = {
        "scope_filmora_early": Scope(
            scope_id="scope_filmora_early",
            snapshot_id=snapshot.snapshot_id,
            brand_ids=["filmora"],
            reference_only_excluded=["capcut", "wink_benchmark"],
            sources=["google_play"],
            markets=["DE", "JP", "US"],
            versions=early_v,
            rating_min=1,
            rating_max=5,
            member_query_sql=_member_sql(ph_early),
            member_query_params=base_params_early,
            excluded_count=excluded_total,
            excluded_reason_zh=f"{excluded_total:,} 条记录版本为空或出现次数 <20 未入组（含 14.3.61 等稀疏版本）",
            excluded_reason_en=f"{excluded_total:,} records excluded (empty version or <20 reviews per version, incl. 14.3.61)",
        ),
        "scope_filmora_late": Scope(
            scope_id="scope_filmora_late",
            snapshot_id=snapshot.snapshot_id,
            brand_ids=["filmora"],
            reference_only_excluded=["capcut", "wink_benchmark"],
            sources=["google_play"],
            markets=["DE", "JP", "US"],
            versions=late_v,
            rating_min=1,
            rating_max=5,
            member_query_sql=_member_sql(ph_late),
            member_query_params=base_params_late,
            excluded_count=excluded_total,
            excluded_reason_zh=f"{excluded_total:,} 条记录版本为空或出现次数 <20 未入组（含 14.3.61 等稀疏版本）",
            excluded_reason_en=f"{excluded_total:,} records excluded (empty version or <20 reviews per version, incl. 14.3.61)",
        ),
        "scope_filmora_all_cohorts": Scope(
            scope_id="scope_filmora_all_cohorts",
            snapshot_id=snapshot.snapshot_id,
            brand_ids=["filmora"],
            reference_only_excluded=["capcut", "wink_benchmark"],
            sources=["google_play"],
            markets=["DE", "JP", "US"],
            versions=all_v,
            rating_min=1,
            rating_max=5,
            member_query_sql=_member_sql(ph_all),
            member_query_params=base_params_all,
            excluded_count=excluded_total,
            excluded_reason_zh=f"26 个合资格版本共 {in_cohort_total:,} 条入组，{excluded_total:,} 条组外",
            excluded_reason_en=f"{in_cohort_total:,} records across 26 eligible versions; {excluded_total:,} outside cohort",
        ),
    }

    metrics: dict[str, Metric] = {}

    def _add_metric(
        mid: str,
        kind: str,
        scope_id: str,
        zh: str,
        en: str,
        sql: str,
        params: list[Any],
        elig_zh: str,
        elig_en: str,
    ) -> Metric:
        k, n = execute_metric_sql(conn, sql, params)
        m = Metric(
            metric_id=mid,
            kind=kind,
            scope_id=scope_id,
            group_label_zh=zh,
            group_label_en=en,
            k=k,
            n=n,
            unknown=0,
            unit="low_star_share",
            eligibility_note_zh=elig_zh,
            eligibility_note_en=elig_en,
            query_id=f"q_{mid}",
            sql_query=sql,
            sql_params=params,
            sql_executable=True,
            copyable=True,
            member_hash=sha256_short({"sql": sql, "params": params, "k": k, "n": n}, 12),
        )
        metrics[mid] = m
        return m

    _add_metric(
        "filmora_early_low_star",
        "low_star_rate",
        "scope_filmora_early",
        f"早组版本（{len(early_v)} 个版本）1–2★ 占比",
        f"Early Cohort ({len(early_v)} versions) 1–2★ Share",
        _cohort_sql(ph_early),
        base_params_early,
        f"Google Play 历史快照，1–5★ 有效评分，仅含 ≥20 条版本的前 {len(early_v)} 个版本",
        f"Google Play snapshot, valid 1–5★ ratings, earliest {len(early_v)} versions with >=20 reviews",
    )
    _add_metric(
        "filmora_late_low_star",
        "low_star_rate",
        "scope_filmora_late",
        f"晚组版本（{len(late_v)} 个版本）1–2★ 占比",
        f"Late Cohort ({len(late_v)} versions) 1–2★ Share",
        _cohort_sql(ph_late),
        base_params_late,
        f"Google Play 历史快照，1–5★ 有效评分，仅含 ≥20 条版本的后 {len(late_v)} 个版本",
        f"Google Play snapshot, valid 1–5★ ratings, latest {len(late_v)} versions with >=20 reviews",
    )
    _mark_stage()

    markets_breakdown: list[dict[str, Any]] = []
    sum_ek = sum_en = sum_lk = sum_ln = 0
    for mkt in ("US", "DE", "JP"):
        e_params = [*base_params_early, mkt]
        l_params = [*base_params_late, mkt]
        em = _add_metric(
            f"filmora_early_low_star_{mkt.lower()}",
            "market_low_star_rate",
            "scope_filmora_early",
            f"早组 · {mkt} 商店请求切片 1–2★ 占比",
            f"Early Cohort · {mkt} Storefront Slice 1–2★ Share",
            _cohort_sql(ph_early, " AND market = ?"),
            e_params,
            f"按商店请求地区 {mkt} 拆分（非用户国籍）",
            f"Split by requested storefront {mkt} (not user nationality)",
        )
        lm = _add_metric(
            f"filmora_late_low_star_{mkt.lower()}",
            "market_low_star_rate",
            "scope_filmora_late",
            f"晚组 · {mkt} 商店请求切片 1–2★ 占比",
            f"Late Cohort · {mkt} Storefront Slice 1–2★ Share",
            _cohort_sql(ph_late, " AND market = ?"),
            l_params,
            f"按商店请求地区 {mkt} 拆分（非用户国籍）",
            f"Split by requested storefront {mkt} (not user nationality)",
        )
        sum_ek += em.k
        sum_en += em.n
        sum_lk += lm.k
        sum_ln += lm.n
        e_share_pct = (em.n / early_n) * 100.0
        l_share_pct = (lm.n / late_n) * 100.0
        e_rate_pct = (em.rate or 0.0) * 100.0
        l_rate_pct = (lm.rate or 0.0) * 100.0
        markets_breakdown.append(
            {
                "market": mkt,
                "early": {
                    "k": em.k,
                    "n": em.n,
                    "low_star_rate": em.rate,
                    "composition_share": round(em.n / early_n, 6),
                    "metric_id": em.metric_id,
                    "sparse": em.n < 30,
                },
                "late": {
                    "k": lm.k,
                    "n": lm.n,
                    "low_star_rate": lm.rate,
                    "composition_share": round(lm.n / late_n, 6),
                    "metric_id": lm.metric_id,
                    "sparse": lm.n < 30,
                },
                "note_zh": (
                    f"美区样本占比从 {e_share_pct:.1f}% 跃升至 {l_share_pct:.1f}%，早组仅 {em.n} 条无法稳健比较"
                    if mkt == "US"
                    else (
                        f"德区切片观察方向与汇总相反（{e_rate_pct:.1f}% → {l_rate_pct:.1f}%）"
                        if mkt == "DE"
                        else f"日区晚组仅 {lm.n} 条，样本稀少"
                    )
                ),
                "note_en": (
                    f"US share surged from {e_share_pct:.1f}% to {l_share_pct:.1f}%; early cohort has only {em.n} rows"
                    if mkt == "US"
                    else (
                        f"DE slice moves opposite to the aggregate ({e_rate_pct:.1f}% -> {l_rate_pct:.1f}%)"
                        if mkt == "DE"
                        else f"JP late cohort has only {lm.n} rows (sparse)"
                    )
                ),
            }
        )

    # G01 exact additivity check
    assert (sum_ek, sum_en) == (early_k, early_n)
    assert (sum_lk, sum_ln) == (late_k, late_n)
    _mark_stage()

    # Exact unrounded delta, rounded only at display
    raw_delta_pp = (late_k / late_n - early_k / early_n) * 100.0
    delta_pp_display = round(raw_delta_pp, 1)

    capture_windows_payload = compute_filmora_capture_windows(
        conn,
        prereg_obj,
        snapshot_id=snapshot.snapshot_id,
        cutoff_utc=cutoff_utc,
    )
    _mark_stage()

    # Showcase late-cohort record 79e0c7d4
    sc_row = conn.execute(
        """
        SELECT r.*, e.model_backend, e.category, e.sub_issue, e.verbatim_quote, e.summary_zh, e.l1_verified, e.l2_verdict
        FROM records r LEFT JOIN extractions e ON r.record_id = e.record_id
        WHERE r.record_id = ?
        """,
        [cfg["showcase_record_id"]],
    ).fetchone()
    assert sc_row is not None, "Missing Filmora showcase record 79e0c7d4"
    assert sc_row["version"] in late_v, "Showcase record must belong to late cohort"

    showcase_citation = _row_to_citation(
        sc_row,
        scope_id="scope_filmora_late",
        public_alias_id="case_late_us_01",
        app_name_public="某头部出海视频剪辑应用",
        ai_translation_zh=SHOWCASE_TRANSLATION_ZH,
        translation_source=SHOWCASE_TRANSLATION_SOURCE,
        translation_provenance=SHOWCASE_TRANSLATION_PROVENANCE,
    )

    # B6: Deterministic fixed-seed stratified sampling across cohort (early/late) x market (US/DE/JP) x rating_bucket (1_2_low, 3_mid, 4_5_high)
    eligible_rows = conn.execute(
        f"""
        SELECT r.*, e.model_backend, e.category, e.sub_issue, e.verbatim_quote, e.summary_zh, e.l1_verified, e.l2_verdict
        FROM records r LEFT JOIN extractions e ON r.record_id = e.record_id
        WHERE r.matchup_id = ? AND r.brand_id = ? AND r.source = ?
          AND r.version IN ({ph_all}) AND r.rating BETWEEN 1 AND 5
          AND (e.l2_verdict IS NULL OR e.l2_verdict != 'MISLABELED')
        ORDER BY r.record_id ASC
        """,
        base_params_all,
    ).fetchall()

    rows_by_id: dict[str, sqlite3.Row] = {str(r["record_id"]): r for r in eligible_rows}
    selected_ids: list[str] = []
    seen_ids: set[str] = set()

    def _add_sample_id(rid: str) -> None:
        if rid in rows_by_id and rid not in seen_ids:
            seen_ids.add(rid)
            selected_ids.append(rid)

    def _quote_is_brand_clean(r: sqlite3.Row) -> bool:
        q = str(r["verbatim_quote"] or r["full_text"] or "")[:200]
        return "Filmora" not in q and "CapCut" not in q

    # 1. Pin showcase_citation first
    _add_sample_id(str(cfg["showcase_record_id"]))

    # 2. Pin UTF-16 surrogate-pair emoji anchor (for Z7 UTF-16 vs code-point demo)
    for r in eligible_rows:
        vq = str(r["verbatim_quote"] or "")
        if vq and len(vq.encode("utf-16-le")) // 2 > len(vq) and _quote_is_brand_clean(r):
            _add_sample_id(str(r["record_id"]))
            break

    # 3. Pin preset / golden search anchors (US 15.7.50 1-star 'export' & DE late 1-2 star)
    us_export_candidates = [
        r
        for r in eligible_rows
        if r["version"] == "15.7.50"
        and r["market"] == "US"
        and r["rating"] == 1
        and "export" in str(r["full_text"] or "").lower()
        and _quote_is_brand_clean(r)
    ]
    for r in us_export_candidates[:3]:
        _add_sample_id(str(r["record_id"]))

    de_low_candidates = [
        r
        for r in eligible_rows
        if r["version"] in late_set
        and r["market"] == "DE"
        and r["rating"] in (1, 2)
        and _quote_is_brand_clean(r)
    ]
    for r in de_low_candidates[:4]:
        _add_sample_id(str(r["record_id"]))

    # 4. Group remaining candidates into 18 strata (cohort x market x rating_bucket) with fixed seed
    rng = random.Random(seed)
    strata_keys = [
        (coh, mkt, rbuk)
        for coh in ("late", "early")
        for mkt in ("US", "DE", "JP")
        for rbuk in ("1_2_low", "3_mid", "4_5_high")
    ]
    strata_pools: dict[tuple[str, str, str], list[str]] = {sk: [] for sk in strata_keys}
    for r in eligible_rows:
        rid = str(r["record_id"])
        if rid in seen_ids:
            continue
        coh = "late" if r["version"] in late_set else "early"
        mkt = str(r["market"] or "US")
        rbuk = _rating_bucket(r["rating"])
        sk = (coh, mkt, rbuk)
        if sk in strata_pools:
            strata_pools[sk].append(rid)

    for sk in strata_keys:
        pool = strata_pools[sk]
        rng.shuffle(pool)
        # Prefer L1-verified extractions first while preserving fixed-seed shuffle within groups
        pool.sort(key=lambda rid: (0 if rows_by_id[rid]["l1_verified"] == 1 else 1))

    target_total = 80
    # Pass 1: Guarantee up to 3 samples from EVERY non-empty (cohort, market, rating_bucket) cell
    for sk in strata_keys:
        pool = strata_pools[sk]
        take = min(3, len(pool), max(0, target_total - len(selected_ids)))
        for _ in range(take):
            _add_sample_id(pool.pop(0))

    # Pass 2: Round-robin across strata until reaching target_total (80)
    while len(selected_ids) < target_total:
        progressed = False
        for sk in strata_keys:
            if len(selected_ids) >= target_total:
                break
            pool = strata_pools[sk]
            if pool:
                _add_sample_id(pool.pop(0))
                progressed = True
        if not progressed:
            break

    evidence_samples: list[dict[str, Any]] = []
    strata_counts: dict[str, int] = {}
    bucket_counts: dict[str, int] = {"1_2_low": 0, "3_mid": 0, "4_5_high": 0}
    cohort_counts: dict[str, int] = {"early": 0, "late": 0}
    market_counts: dict[str, int] = {"US": 0, "DE": 0, "JP": 0}

    for idx, rid in enumerate(selected_ids):
        sr = rows_by_id[rid]
        cohort_tag = "late" if sr["version"] in late_set else "early"
        s_scope = "scope_filmora_late" if cohort_tag == "late" else "scope_filmora_early"
        if rid == cfg["showcase_record_id"]:
            cit = showcase_citation
        else:
            cit = _row_to_citation(
                sr,
                scope_id=s_scope,
                public_alias_id=f"case_{cohort_tag}_{str(sr['market']).lower()}_{idx:02d}",
                app_name_public="某头部出海视频剪辑应用",
                ai_translation_zh=None,  # Honest: summary_zh is summary, NOT literal translation!
            )
        rbuk = _rating_bucket(sr["rating"])
        s_key = f"{cohort_tag}:{sr['market']}:{rbuk}"
        strata_counts[s_key] = strata_counts.get(s_key, 0) + 1
        bucket_counts[rbuk] += 1
        cohort_counts[cohort_tag] += 1
        if sr["market"] in market_counts:
            market_counts[str(sr["market"])] += 1

        entry = cit.model_dump()
        entry["cohort"] = cohort_tag
        entry["rating_bucket"] = rbuk
        entry["ai_summary_zh"] = sr["summary_zh"] if sr["summary_zh"] else None
        evidence_samples.append(entry)

    assert len(evidence_samples) == target_total
    assert bucket_counts["3_mid"] >= 5 and bucket_counts["4_5_high"] >= 10

    evidence_sampling_rule = {
        "method": "stratified_fixed_seed",
        "seed": seed,
        "target_total": target_total,
        "actual_total": len(evidence_samples),
        "strata_axes": ["cohort", "market", "rating_bucket"],
        "rating_buckets": ["1_2_low", "3_mid", "4_5_high"],
        "excludes_l2_mislabeled": True,
        "by_rating_bucket": bucket_counts,
        "by_cohort": cohort_counts,
        "by_market": market_counts,
        "strata_counts": strata_counts,
        "note_zh": "按 早晚组 × 商店地区 × 评分段（1–2★ / 3★ / 4–5★）固定种子分层抽样，仅作原文例证，严禁据抽样列表反推总体占比。",
        "note_en": "Fixed-seed stratified sample across cohort x market x rating bucket (1-2 / 3 / 4-5 stars) for illustration only; never infer population rates from sample list.",
    }
    _mark_stage()

    # B10: Render ClaimV3 strings dynamically from computed Metric objects (zero hardcoded numeric substrings!)
    m_early = metrics["filmora_early_low_star"]
    m_late = metrics["filmora_late_low_star"]
    m_early_us = metrics["filmora_early_low_star_us"]
    m_late_us = metrics["filmora_late_low_star_us"]
    m_early_de = metrics["filmora_early_low_star_de"]
    m_late_de = metrics["filmora_late_low_star_de"]

    early_pct = (m_early.rate or 0.0) * 100.0
    late_pct = (m_late.rate or 0.0) * 100.0
    us_early_share_pct = (m_early_us.n / m_early.n) * 100.0
    us_late_share_pct = (m_late_us.n / m_late.n) * 100.0
    de_early_pct = (m_early_de.rate or 0.0) * 100.0
    de_late_pct = (m_late_de.rate or 0.0) * 100.0
    sc_day = (showcase_citation.created_at or "")[:10]

    claims = [
        ClaimV3(
            claim_id="claim_filmora_headline_caution",
            metric_refs=["filmora_early_low_star", "filmora_late_low_star"],
            comparison_kind="cohort_diff",
            citation_refs=[],
            limitation_codes=[
                "market_mix_shift_us_1_to_92",
                "capture_window_mismatch",
                "sparse_early_us_4",
                "sparse_late_jp_17",
                "observational_no_causality",
            ],
            support_status="insufficient_retract",
            rendered_title_zh=f"低星占比表面降了 {abs(delta_pp_display):.1f} 个百分点，能归功于新版吗？",
            rendered_title_en=f"Low-star share dropped {abs(delta_pp_display):.1f} pp on the surface — can we credit the update?",
            rendered_body_zh=(
                f"历史快照中，早组 {len(early_v)} 个版本 1–2★ 占比为 {early_pct:.1f}%（{m_early.k:,}/{m_early.n:,}），"
                f"晚组 {len(late_v)} 个版本为 {late_pct:.1f}%（{m_late.k:,}/{m_late.n:,}）。"
                f"但按商店请求地区拆开后，US 样本占比从 {us_early_share_pct:.1f}%（{m_early_us.n:,}/{m_early.n:,}）"
                f"跃升至 {us_late_share_pct:.1f}%（{m_late_us.n:,}/{m_late.n:,}），"
                f"DE 切片反而从 {de_early_pct:.1f}% 升至 {de_late_pct:.1f}%。两组地区构成与抓取时间窗剧变，现有样本不足以将改善归功于新版。"
            ),
            rendered_body_en=(
                f"Across the frozen snapshot, early {len(early_v)} versions show {early_pct:.1f}% ({m_early.k:,}/{m_early.n:,}) 1–2★ "
                f"vs. {late_pct:.1f}% ({m_late.k:,}/{m_late.n:,}) in late {len(late_v)} versions. "
                f"Splitting by requested storefront reveals US jumped from {us_early_share_pct:.1f}% ({m_early_us.n:,}/{m_early.n:,}) "
                f"to {us_late_share_pct:.1f}% ({m_late_us.n:,}/{m_late.n:,}), while DE moved opposite ({de_early_pct:.1f}% -> {de_late_pct:.1f}%). "
                f"Sample composition and capture windows shifted sharply; current evidence cannot credit the update."
            ),
        ),
        ClaimV3(
            claim_id="claim_filmora_export_case_study",
            metric_refs=["filmora_late_low_star_us"],
            comparison_kind="descriptive_rate",
            citation_refs=[showcase_citation.citation_id],
            limitation_codes=["single_case_design_hypothesis", "not_trend_cause", "redesign_untested"],
            support_status="narrow_scope",
            rendered_title_zh="晚组真实个案：已付费且已登录，导出时仍被要求升级",
            rendered_title_en="Late-cohort case: paid & logged-in user still blocked by upgrade prompt on export",
            rendered_body_zh=(
                f"选取晚组 {showcase_citation.market} {showcase_citation.version} 的一条 {showcase_citation.rating}★ 反馈（{sc_day}，官方已回复）"
                f"作为设计线索：用户自述已付费并登录，却在导出环节触发升级弹窗。"
                f"该个案用于提出可验证的产品改版假设，不声称代表全部 {m_late.k:,} 条低星反馈，也不解释整体版本变化。"
            ),
            rendered_body_en=(
                f"A verified {showcase_citation.market} {showcase_citation.version} {showcase_citation.rating}★ late-cohort review ({sc_day}, reply observed) "
                f"reports an upgrade block at export despite active paid login. "
                f"This selected case motivates a testable UX hypothesis; it does not represent all {m_late.k:,} low-star reviews or explain cohort trends."
            ),
        ),
    ]

    redesign_card = {
        "card_id": "redesign_paid_export_entitlement",
        "status": "untested_hypothesis",
        "status_label_zh": "待验证设计假设（非实测收益）",
        "status_label_en": "Untested Design Hypothesis (Not Measured ROI)",
        "title_zh": "《为什么我已经付费，却还不能导出？》",
        "title_en": "Why Am I Blocked From Exporting When I Already Paid?",
        "trigger_citation_id": showcase_citation.citation_id,
        "hypotheses_zh": [
            "账号错配：用户登录了未绑定订阅的备用账号，弹窗未明示当前账号邮箱与套餐。",
            "权益同步延迟：商店收据尚未同步到导出校验端，缺少一键“恢复购买 / 重新同步”。",
            "权益边界不清：工程中混用了超出当前套餐的 Premium 素材，但导出前未高亮具体受限项。",
        ],
        "hypotheses_en": [
            "Account mismatch: signed into a non-Pro account with no clear active account/tier indicator.",
            "Entitlement sync lag: store receipt not synced at export time, missing 1-tap Restore/Resync.",
            "Tier boundary opacity: timeline includes out-of-tier Premium assets not flagged before export.",
        ],
        "states": [
            {
                "id": "state_1_diagnose",
                "badge_zh": "状态一 · 透明诊断",
                "badge_en": "State 1 · Transparent Diagnosis",
                "headline_zh": "先说清当前账号、权益与触发拦截的具体项",
                "headline_en": "Show active account, tier, and exact triggering item",
                "account_summary_zh": "当前账号：user@example.com · 套餐：Pro（校验中 / 已生效）",
                "account_summary_en": "Account: user@example.com · Plan: Pro (Checking / Active)",
                "blocker_items_zh": [
                    "触发项：第 2 轨「胶片颗粒 LUT」（需 Creative Add-on，超出当前 Pro 套餐）",
                    "工程保护：当前草稿已本地锁定，任何操作均不丢失剪辑进度",
                ],
                "blocker_items_en": [
                    "Blocker: Track 2 'Film Grain LUT' (requires Creative Add-on beyond Pro)",
                    "Draft safety: project auto-saved locally; zero work lost",
                ],
            },
            {
                "id": "state_2_resolve",
                "badge_zh": "状态二 · 分流解决",
                "badge_en": "State 2 · Actionable Resolution",
                "headline_zh": "按真实权益状态给 3 条安全出口，不再硬逼重复购买",
                "headline_en": "Offer 3 safe exits by real entitlement state instead of forcing repurchase",
                "actions_zh": [
                    {"id": "restore", "label": "恢复购买 / 重新同步权益", "when": "同步状态未知或刚订阅时首选", "kind": "primary"},
                    {"id": "strip_export", "label": "一键移除 1 个受限特效并立即免费导出", "when": "已付费但误用高阶素材时直通导出", "kind": "secondary"},
                    {"id": "compare_tier", "label": "查看当前套餐权益边界 / 切换账号", "when": "怀疑登错账号或需核对权益", "kind": "ghost"},
                ],
                "actions_en": [
                    {"id": "restore", "label": "Restore Purchase / Resync Entitlement", "when": "When sync state is unknown or newly subscribed", "kind": "primary"},
                    {"id": "strip_export", "label": "Remove 1 Out-of-Tier Effect & Export Now", "when": "When Pro user accidentally used an add-on asset", "kind": "secondary"},
                    {"id": "compare_tier", "label": "Inspect Plan Scope / Switch Account", "when": "When account mismatch is suspected", "kind": "ghost"},
                ],
            },
        ],
        "verification_plan": {
            "tasks_zh": [
                "任务 A：已付费且有权用户遇到权益同步延迟 → 能否在 15 秒内找到「恢复购买」并完成导出",
                "任务 B：已付费用户误用 1 个超套餐素材 → 能否理解原因并选择「移除受限项导出」而非误点重复付费",
                "任务 C：权益校验超时（状态未知）→ 能否确认工程未丢失并拿到清晰核对路径",
            ],
            "tasks_en": [
                "Task A: Paid entitled user with sync lag -> finds Restore Purchase & exports within 15s",
                "Task B: Paid user with 1 out-of-tier asset -> removes restricted effect instead of accidental repurchase",
                "Task C: Unknown entitlement timeout -> confirms draft is safe & gets clear recovery step",
            ],
            "success_metrics_zh": ["正确选择下一步比例", "导出完成率", "从触墙到导出耗时（秒）"],
            "guardrail_metrics_zh": ["误触重复购买人数（反向指标，越低越好）", "合法升级套餐转化率（防误伤正当付费）"],
            "success_metrics_en": ["Correct next-step rate", "Export completion rate", "Time-to-export from prompt (s)"],
            "guardrail_metrics_en": ["Accidental repurchase attempts (guardrail)", "Legitimate upgrade conversion rate"],
        },
    }

    return {
        "case_id": cfg["case_id"],
        "brand_display_local": "Filmora（Google Play 历史快照）",
        "brand_display_public": "某头部出海视频剪辑应用（公开商店历史快照）",
        "brand_display_local_en": "Filmora (Google Play Snapshot)",
        "brand_display_public_en": "Leading Global Video Editor App (Public Store Snapshot)",
        "snapshot": snapshot.model_dump(),
        "aggregate": {
            "early": {"k": early_k, "n": early_n, "rate": round(early_k / early_n, 6), "versions": early_v},
            "late": {"k": late_k, "n": late_n, "rate": round(late_k / late_n, 6), "versions": late_v},
            "raw_delta_pp": round(raw_delta_pp, 4),
            "display_delta_pp": delta_pp_display,
            "in_cohort_total": in_cohort_total,
            "total_app_play_records": total_filmora_play,
            "excluded_records": excluded_total,
        },
        "markets": markets_breakdown,
        "capture_windows_summary": capture_windows_payload["windows"],
        "scopes": {k: v.model_dump() for k, v in scopes.items()},
        "metrics": {k: v.model_dump() for k, v in metrics.items()},
        "claims": [c.model_dump() for c in claims],
        "showcase_citation": showcase_citation.model_dump(),
        "evidence_sampling_rule": evidence_sampling_rule,
        "sampling_rule": evidence_sampling_rule,
        "evidence_samples": evidence_samples,
        "redesign_card": redesign_card,
        "stage_compute_ms": [*stage_compute_ms, max(stage_compute_ms[-1], round((time.perf_counter() - t0) * 1000))],
    }


def compute_filmora_cohort_atoms(
    conn: sqlite3.Connection,
    primary_report: dict[str, Any],
    prereg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Export ALL 3,339 Filmora Google Play rows as text-free, raw-ID-free dot-matrix atoms (B1)."""
    prereg_obj = prereg or load_preregistration()
    cfg = prereg_obj["primary_story"]
    early_set = set(cfg["early_versions"])
    late_set = set(cfg["late_versions"])

    cit_by_rid: dict[str, str] = {}
    sc = primary_report.get("showcase_citation")
    if isinstance(sc, dict) and sc.get("record_id") and sc.get("citation_id"):
        cit_by_rid[str(sc["record_id"])] = str(sc["citation_id"])
    for c in primary_report.get("evidence_samples", []):
        if isinstance(c, dict) and c.get("record_id") and c.get("citation_id"):
            cit_by_rid[str(c["record_id"])] = str(c["citation_id"])

    rows = conn.execute(
        """
        SELECT record_id, market, version, rating, created_at, reply_content
        FROM records
        WHERE matchup_id = ? AND brand_id = ? AND source = ?
        ORDER BY created_at ASC, record_id ASC
        """,
        [cfg["matchup_id"], cfg["brand_id"], cfg["source"]],
    ).fetchall()

    atoms: list[dict[str, Any]] = []
    early_cnt = late_cnt = excluded_cnt = no_ver_cnt = out_list_cnt = 0

    for r in rows:
        raw_rid = str(r["record_id"])
        raw_ver = r["version"]
        ver = str(raw_ver).strip() if (raw_ver is not None and str(raw_ver).strip() != "") else None
        rt = int(r["rating"]) if r["rating"] is not None else None

        if ver in early_set and rt in (1, 2, 3, 4, 5):
            cohort = "early"
            exclusion_reason = None
            early_cnt += 1
        elif ver in late_set and rt in (1, 2, 3, 4, 5):
            cohort = "late"
            exclusion_reason = None
            late_cnt += 1
        else:
            cohort = "excluded"
            excluded_cnt += 1
            if ver is None:
                exclusion_reason = "no_version"
                no_ver_cnt += 1
            else:
                exclusion_reason = "outside_cohort_list"
                out_list_cnt += 1

        has_reply = bool(r["reply_content"] is not None and str(r["reply_content"]).strip() != "")
        atoms.append(
            {
                "aid": sha256_short(raw_rid, 12),
                "cohort": cohort,
                "exclusion_reason": exclusion_reason,
                "market": str(r["market"] or "US"),
                "version": ver,
                "rating": rt,
                "created_day": to_iso_day(r["created_at"]),
                "has_reply": has_reply,
                "citation_id": cit_by_rid.get(raw_rid),
            }
        )

    total = len(atoms)
    assert total == 3339, f"Expected 3339 Filmora Play atoms, got {total}"
    assert early_cnt == 380, f"Expected 380 early atoms, got {early_cnt}"
    assert late_cnt == 1081, f"Expected 1081 late atoms, got {late_cnt}"
    assert excluded_cnt == 1878, f"Expected 1878 excluded atoms, got {excluded_cnt}"
    assert no_ver_cnt + out_list_cnt == 1878, f"Exclusion breakdown mismatch: {no_ver_cnt} + {out_list_cnt}"

    return {
        "schema_version": SCHEMA_VERSION,
        "snapshot_id": primary_report["snapshot"]["snapshot_id"],
        "date_granularity": "day",
        "total": total,
        "counts": {
            "total": total,
            "early": early_cnt,
            "late": late_cnt,
            "excluded": excluded_cnt,
            "no_version": no_ver_cnt,
            "outside_cohort_list": out_list_cnt,
        },
        "atoms": atoms,
    }


def compute_card_flight_samples(
    conn: sqlite3.Connection,
    *,
    seed: int = 20261231,
    per_platform: int = 12,
) -> dict[str, Any]:
    """Build ~36 real short cross-platform card flight samples from non-BYOD archive rows (B6)."""
    rng = random.Random(seed)
    platforms = ("google_play", "apple_rss", "github_api")
    cards: list[dict[str, Any]] = []

    for plat in platforms:
        rows = conn.execute(
            """
            SELECT record_id, source, market, rating, version, created_at, reply_content, full_text
            FROM records
            WHERE source = ?
              AND matchup_id != 'byod_internal_tickets'
              AND source != 'byod_csv'
              AND full_text IS NOT NULL
              AND LENGTH(TRIM(full_text)) BETWEEN 24 AND 400
            ORDER BY record_id ASC
            LIMIT 240
            """,
            [plat],
        ).fetchall()

        clean_rows: list[tuple[sqlite3.Row, str]] = []
        for r in rows:
            compact = " ".join(str(r["full_text"] or "").split())
            if not compact or _PII_OR_LINK_RE.search(compact):
                continue
            excerpt = compact if len(compact) <= 120 else (compact[:117].rstrip() + "…")
            clean_rows.append((r, excerpt))

        rng.shuffle(clean_rows)
        for r, excerpt in clean_rows[:per_platform]:
            ver = str(r["version"]).strip() if (r["version"] is not None and str(r["version"]).strip() != "") else None
            cards.append(
                {
                    "aid": sha256_short(str(r["record_id"]), 12),
                    "platform": plat,
                    "market": str(r["market"] or "GLOBAL"),
                    "rating": int(r["rating"]) if r["rating"] is not None else None,
                    "version": ver,
                    "created_day": to_iso_day(r["created_at"]),
                    "has_reply": bool(r["reply_content"] is not None and str(r["reply_content"]).strip() != ""),
                    "excerpt": excerpt,
                }
            )

    return {
        "schema_version": SCHEMA_VERSION,
        "seed": seed,
        "per_platform_target": per_platform,
        "date_granularity": "day",
        "total": len(cards),
        "platforms": list(platforms),
        "cards": cards,
    }


def compute_corpus_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    """Build count-only full archive corpus statistics (B11: zero text, zero brand slugs, zero IDs)."""
    total_archive = int(conn.execute("SELECT COUNT(*) FROM records").fetchone()[0])
    byod_demo = int(
        conn.execute(
            "SELECT COUNT(*) FROM records WHERE source = 'byod_csv' OR matchup_id = 'byod_internal_tickets'"
        ).fetchone()[0]
    )
    public_non_byod = int(
        conn.execute(
            "SELECT COUNT(*) FROM records WHERE source != 'byod_csv' AND matchup_id != 'byod_internal_tickets'"
        ).fetchone()[0]
    )
    assert public_non_byod + byod_demo == total_archive

    by_source_rows = conn.execute(
        "SELECT source, COUNT(*) AS n FROM records GROUP BY source ORDER BY n DESC, source ASC"
    ).fetchall()
    by_source = {str(r["source"]): int(r["n"]) for r in by_source_rows}
    public_by_source = {k: v for k, v in by_source.items() if k != "byod_csv"}

    extractions_total = int(conn.execute("SELECT COUNT(*) FROM extractions").fetchone()[0])
    l1_verified_total = int(
        conn.execute("SELECT COUNT(*) FROM extractions WHERE l1_verified = 1").fetchone()[0]
    )
    l2_audited_total = int(
        conn.execute("SELECT COUNT(*) FROM extractions WHERE l2_audited = 1").fetchone()[0]
    )
    verdict_rows = conn.execute(
        "SELECT l2_verdict, COUNT(*) AS n FROM extractions WHERE l2_verdict IS NOT NULL GROUP BY l2_verdict"
    ).fetchall()
    raw_verdicts = {str(r["l2_verdict"]): int(r["n"]) for r in verdict_rows}
    l2_verdict_breakdown = {
        "SUPPORTED": raw_verdicts.get("SUPPORTED", 0),
        "MISLABELED": raw_verdicts.get("MISLABELED", 0),
        "OVER_INFERRED": raw_verdicts.get("OVER_INFERRED", 0),
        "AMBIGUOUS_ABSTAIN": raw_verdicts.get("AMBIGUOUS_ABSTAIN", 0),
    }
    assert sum(l2_verdict_breakdown.values()) == l2_audited_total
    assert l2_verdict_breakdown["MISLABELED"] == 42

    return {
        "schema_version": SCHEMA_VERSION,
        "total_archive_records": total_archive,
        "public_non_byod_records": public_non_byod,
        "synthetic_byod_demo_records": byod_demo,
        "by_source": by_source,
        "public_by_source": public_by_source,
        "extractions_total": extractions_total,
        "l1_verified_total": l1_verified_total,
        "l2_audited_total": l2_audited_total,
        "l2_unaudited_total": extractions_total - l2_audited_total,
        "l2_verdict_breakdown": l2_verdict_breakdown,
    }


def compute_historical_audit_cases(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compute verified regression/audit cases (G02, G03, G04, G05, B9 Structured Fix Log)."""
    prereg = load_preregistration()
    f_cfg = prereg["primary_story"]
    f_early = list(f_cfg["early_versions"])
    f_late = list(f_cfg["late_versions"])
    f_total = int(
        conn.execute(
            "SELECT COUNT(*) FROM records WHERE matchup_id=? AND brand_id=? AND source=?",
            [f_cfg["matchup_id"], f_cfg["brand_id"], f_cfg["source"]],
        ).fetchone()[0]
    )
    f_early_n = int(
        conn.execute(
            f"SELECT COUNT(*) FROM records WHERE matchup_id=? AND brand_id=? AND source=? AND version IN ({','.join('?' * len(f_early))}) AND rating BETWEEN 1 AND 5",
            [f_cfg["matchup_id"], f_cfg["brand_id"], f_cfg["source"], *f_early],
        ).fetchone()[0]
    )
    f_late_n = int(
        conn.execute(
            f"SELECT COUNT(*) FROM records WHERE matchup_id=? AND brand_id=? AND source=? AND version IN ({','.join('?' * len(f_late))}) AND rating BETWEEN 1 AND 5",
            [f_cfg["matchup_id"], f_cfg["brand_id"], f_cfg["source"], *f_late],
        ).fetchone()[0]
    )
    f_excluded_n = f_total - (f_early_n + f_late_n)

    # 1. CapCut vs Filmora (strictly separating Wink reference_only!)
    cf_sql = (
        "SELECT SUM(CASE WHEN rating IN (1, 2) AND (reply_content IS NULL OR TRIM(reply_content) = '') THEN 1 ELSE 0 END) AS k, "
        "COUNT(*) AS n FROM records "
        "WHERE matchup_id = ? AND source = ? AND brand_id IN (?, ?)"
    )
    cf_params = ["capcut_vs_filmora", "google_play", "capcut", "filmora"]
    cf_unreplied_low, cf_total = execute_metric_sql(conn, cf_sql, cf_params)
    assert cf_unreplied_low == 1756, f"Expected 1756, got {cf_unreplied_low}"

    wink_sql = (
        "SELECT SUM(CASE WHEN rating IN (1, 2) AND (reply_content IS NULL OR TRIM(reply_content) = '') THEN 1 ELSE 0 END) AS k, "
        "COUNT(*) AS n FROM records "
        "WHERE matchup_id = ? AND source = ? AND brand_id = ?"
    )
    wink_unreplied_low, wink_total = execute_metric_sql(conn, wink_sql, ["capcut_vs_filmora", "google_play", "wink_benchmark"])
    assert wink_unreplied_low == 131

    capcut_vis_k, capcut_vis_n = execute_metric_sql(
        conn,
        "SELECT SUM(CASE WHEN reply_content IS NOT NULL AND TRIM(reply_content) != '' THEN 1 ELSE 0 END), COUNT(*) "
        "FROM records WHERE matchup_id = ? AND source = ? AND brand_id = ?",
        ["capcut_vs_filmora", "google_play", "capcut"],
    )
    filmora_vis_k, filmora_vis_n = execute_metric_sql(
        conn,
        "SELECT SUM(CASE WHEN reply_content IS NOT NULL AND TRIM(reply_content) != '' THEN 1 ELSE 0 END), COUNT(*) "
        "FROM records WHERE matchup_id = ? AND source = ? AND brand_id = ?",
        ["capcut_vs_filmora", "google_play", "filmora"],
    )
    reversed_ts = int(
        conn.execute(
            "SELECT COUNT(*) FROM records WHERE source='google_play' AND reply_content IS NOT NULL AND replied_at IS NOT NULL AND created_at IS NOT NULL AND replied_at < created_at"
        ).fetchone()[0]
    )

    # 2. DJI vs Insta360 Play unreplied 132 total vs 15 extracted (G03) + GitHub 577/30 split (D2)
    dji_play_sql = (
        "SELECT SUM(CASE WHEN rating IN (1, 2) AND (reply_content IS NULL OR TRIM(reply_content) = '') THEN 1 ELSE 0 END) AS k, "
        "COUNT(*) AS n FROM records WHERE matchup_id = ? AND source = ? AND brand_id = ?"
    )
    dji_unreplied_total, dji_play_n = execute_metric_sql(conn, dji_play_sql, ["dji_vs_insta360", "google_play", "insta360"])
    assert dji_unreplied_total == 132

    dji_ext_rows = conn.execute(
        """
        SELECT r.*, e.model_backend, e.category, e.sub_issue, e.verbatim_quote, e.summary_zh, e.l1_verified, e.l2_verdict
        FROM records r JOIN extractions e USING(record_id)
        WHERE r.matchup_id = 'dji_vs_insta360'
          AND r.source = 'google_play'
          AND r.brand_id = 'insta360'
          AND r.rating IN (1, 2)
          AND (r.reply_content IS NULL OR TRIM(r.reply_content) = '')
          AND e.l1_verified = 1
          AND (e.l2_verdict IS NULL OR e.l2_verdict != 'MISLABELED')
        ORDER BY r.created_at DESC, r.record_id
        """
    ).fetchall()
    assert len(dji_ext_rows) == 15, f"Expected 15 extracted Insta360 Play unreplied low, got {len(dji_ext_rows)}"
    dji_ext_citations = [
        _row_to_citation(
            r,
            scope_id="scope_dji_insta360_play_unreplied_low",
            public_alias_id=f"dji_play_unrep_{i:02d}",
            app_name_public="全景生态应用 B",
            ai_translation_zh=None,
        ).model_dump()
        for i, r in enumerate(dji_ext_rows)
    ]

    gh_issues = int(
        conn.execute("SELECT COUNT(*) FROM records WHERE source='github_api' AND json_extract(extra_json, '$.item_type')='issue'").fetchone()[0]
    )
    gh_releases = int(
        conn.execute("SELECT COUNT(*) FROM records WHERE source='github_api' AND json_extract(extra_json, '$.item_type')='release'").fetchone()[0]
    )
    assert gh_issues == 577 and gh_releases == 30

    # 3. L2 Mislabeled audit count (G07)
    extractions_total = int(conn.execute("SELECT COUNT(*) FROM extractions").fetchone()[0])
    l2_mislabeled = int(
        conn.execute("SELECT COUNT(*) FROM extractions WHERE l2_verdict = 'MISLABELED'").fetchone()[0]
    )
    assert l2_mislabeled == 42

    gh_total = gh_issues + gh_releases
    dji_v2_leaked_list = 874
    dji_leaked_apple = dji_v2_leaked_list - gh_total - len(dji_ext_citations)  # 252
    assert gh_total + dji_leaked_apple + len(dji_ext_citations) == dji_v2_leaked_list

    # 4. Honest V2 -> V3 Fix Log with B9 structured numeric_breakdown
    fix_log = [
        {
            "id": "FIX-01",
            "severity": "P0",
            "title_zh": "撤回 Filmora 表面 -12.3pp 版本庆功结论（地区构成剧变）",
            "title_en": "Retracted premature Filmora -12.3pp version celebration (market mix shift)",
            "before_zh": "V2 直接宣称晚组 1–2★ 差评率下降 12.3 个百分点，且挂入不在入组清单内的 14.3.61 样本",
            "after_zh": "按商店请求地区拆出 US（1.1% → 92.2%）与 DE（48.6% → 53.7% 反向），主动撤回归因，并固定 26 版本入组清单",
            "before_en": "V2 celebrated a -12.3pp drop and attached out-of-cohort v14.3.61",
            "after_en": "Split US (1.1% -> 92.2%) & DE (48.6% -> 53.7%), retracted causal credit, froze 26 eligible versions",
            "numeric_breakdown": {
                "before": f_total,
                "after": f_early_n + f_late_n,
                "unit": "records",
                "parts": [
                    {
                        "label_zh": "早组 13 个合资格版本样本",
                        "label_en": "Early cohort (13 eligible versions)",
                        "n": f_early_n,
                        "role": "retained_early",
                    },
                    {
                        "label_zh": "晚组 13 个合资格版本样本",
                        "label_en": "Late cohort (13 eligible versions)",
                        "n": f_late_n,
                        "role": "retained_late",
                    },
                    {
                        "label_zh": "组外排除（无版本号或 <20 条稀疏版本）",
                        "label_en": "Excluded (no version or <20 sparse versions)",
                        "n": f_excluded_n,
                        "role": "excluded_outside_cohort",
                    },
                ],
            },
        },
        {
            "id": "FIX-02",
            "severity": "P0",
            "title_zh": "根治 DJI 未回复低星差评 132 / 267 / 874 / 15 四口径打架",
            "title_en": "Resolved 4 conflicting DJI unreplied low-star counts (132/267/874/15)",
            "before_zh": "按钮显示 267、列表放过 874（混入 607 GitHub 与 252 Apple）、战报徽章错挂 2 条 Apple 评论",
            "after_zh": "引入 4 态 reply_state 与统一 Scope：明确展示全量 132、旧抽取可展 15，0 条 Apple/GitHub 混入",
            "before_en": "Button showed 267, filter leaked 874 (607 GitHub + 252 Apple), verdict attached Apple badges",
            "after_en": "4-state reply_state + shared Scope: 132 total, 15 extracted, 0 Apple/GitHub contamination",
            "numeric_breakdown": {
                "before": dji_v2_leaked_list,
                "after": len(dji_ext_citations),
                "population_total": dji_unreplied_total,
                "unit": "records",
                "parts": [
                    {
                        "label_zh": "混入的 GitHub 记录（577 issue + 30 release）",
                        "label_en": "Leaked GitHub records (577 issues + 30 releases)",
                        "n": gh_total,
                        "role": "purged_github",
                    },
                    {
                        "label_zh": "混入的 Apple 无回复字段评论",
                        "label_en": "Leaked Apple reviews (reply field unavailable)",
                        "n": dji_leaked_apple,
                        "role": "purged_apple",
                    },
                    {
                        "label_zh": "Insta360 Google Play 已抽取核验未见回复低星",
                        "label_en": "Insta360 Google Play extracted unreplied 1–2★",
                        "n": len(dji_ext_citations),
                        "role": "retained_extracted",
                    },
                ],
            },
        },
        {
            "id": "FIX-03",
            "severity": "P0",
            "title_zh": "清除 CapCut vs Filmora 中混入的 131 条第三品牌 Wink 样本",
            "title_en": "Purged 131 third-brand Wink reviews from CapCut vs Filmora count",
            "before_zh": "两品牌战报写成 1,887 条未回复低星（夹带 Wink 131 条）并展示受 620 条逆序时间影响的回复耗时",
            "after_zh": "锁定 primary_a/b 与 reference_only：两家精确为 1,756（Wink 131 独立），暂停无可靠时区验证的 SLA 耗时宣称",
            "before_en": "Bilateral headline reported 1,887 (leaking 131 Wink) and unverified reply SLA latency",
            "after_en": "Primary/reference isolation yields exact 1,756 (+131 reference); paused SLA latency due to 620 reversed timestamps",
            "numeric_breakdown": {
                "before": cf_unreplied_low + wink_unreplied_low,
                "after": cf_unreplied_low,
                "unit": "records",
                "parts": [
                    {
                        "label_zh": "CapCut + Filmora 双主品牌未见回复低星",
                        "label_en": "CapCut + Filmora bilateral unreplied 1–2★",
                        "n": cf_unreplied_low,
                        "role": "retained_primary",
                    },
                    {
                        "label_zh": "隔离至 reference_only 的第三品牌 Wink",
                        "label_en": "Third-brand Wink isolated to reference_only",
                        "n": wink_unreplied_low,
                        "role": "isolated_reference",
                    },
                ],
            },
        },
        {
            "id": "FIX-04",
            "severity": "P0",
            "title_zh": "撤回 Anker -7.1pp 抽样偏差头条与 DJI 跨人群（64% GitHub）对比",
            "title_en": "Withdrew Anker -7.1pp sampling artifact & DJI 64% GitHub denominator mix",
            "before_zh": "Anker 1–3★ 抽样率 16.7% 对比 EcoFlow 41.3% 未加权；DJI 把 607 条 GitHub（含 30 条 release）混进商店分母",
            "after_zh": "全面撤回非随机抽样推广结论；商店评论与 GitHub 577 issue / 30 release 物理分道",
            "before_en": "Unweighted 16.7% vs 41.3% sampling skewed Anker; 607 GitHub records mixed into consumer denominator",
            "after_en": "Withdrew non-probability gap claims; separated store reviews, 577 GitHub issues, and 30 releases",
            "numeric_breakdown": {
                "before": gh_total,
                "after": 0,
                "unit": "records",
                "sampling_rates_pct": {
                    "brand_a_sampled_pct": 16.7,
                    "brand_b_sampled_pct": 41.3,
                },
                "parts": [
                    {
                        "label_zh": "从消费者商店分母剥离的 GitHub Issue",
                        "label_en": "GitHub Issues separated from consumer store denominator",
                        "n": gh_issues,
                        "role": "separated_github_issues",
                    },
                    {
                        "label_zh": "从消费者商店分母剥离的 GitHub Release",
                        "label_en": "GitHub Releases separated from consumer store denominator",
                        "n": gh_releases,
                        "role": "separated_github_releases",
                    },
                ],
            },
        },
        {
            "id": "FIX-05",
            "severity": "P0",
            "title_zh": "封存 V2 旧 120 题评测数字、隔离 42 条 L2 错标与修复 4 条不可执行 SQL",
            "title_en": "Retired legacy 120-item F1 claims, quarantined 42 L2 mislabels, fixed 4 broken SQLs",
            "before_zh": "旧 120 题无独立人工盲标且含 25% 合成重复单；42 条 MISLABELED 仍进统计；4 条 STAT-VER SQL 报语法错",
            "after_zh": "旧 120 题降级内部回归并预注册真人工盲测；42 条错标移入争议区；全部可复制 SQL 经 SQLite 实跑对数",
            "before_en": "Legacy 120 lacked human blinding & had 25% synthetic dupes; 42 MISLABELED stayed in stats; 4 SQLs failed EXPLAIN",
            "after_en": "Legacy 120 retired to regression; preregistered human blind eval; 42 mislabels quarantined; all copyable SQLs verified",
            "numeric_breakdown": {
                "before": extractions_total,
                "after": extractions_total - l2_mislabeled,
                "quarantined_mislabeled": l2_mislabeled,
                "retired_legacy_eval_items": 120,
                "fixed_broken_sql_count": 4,
                "unit": "extractions",
                "parts": [
                    {
                        "label_zh": "保留的有效抽取记录",
                        "label_en": "Retained non-mislabeled extractions",
                        "n": extractions_total - l2_mislabeled,
                        "role": "retained",
                    },
                    {
                        "label_zh": "L2 判定 MISLABELED 物理隔离记录",
                        "label_en": "Quarantined L2-MISLABELED records",
                        "n": l2_mislabeled,
                        "role": "quarantined",
                    },
                ],
            },
        },
    ]

    return {
        "capcut_vs_filmora": {
            "primary_brands": ["capcut", "filmora"],
            "reference_only": ["wink_benchmark"],
            "capcut_visible_reply": {"k": capcut_vis_k, "n": capcut_vis_n, "rate": round(capcut_vis_k / capcut_vis_n, 6)},
            "filmora_visible_reply": {"k": filmora_vis_k, "n": filmora_vis_n, "rate": round(filmora_vis_k / filmora_vis_n, 6)},
            "primary_unreplied_low_star": cf_unreplied_low,
            "reference_wink_unreplied_low_star": wink_unreplied_low,
            "sla_latency_suspended": True,
            "reversed_play_reply_timestamps": reversed_ts,
            "sql_query": cf_sql,
            "sql_params": cf_params,
        },
        "dji_vs_insta360": {
            "insta360_play_unreplied_low_total": dji_unreplied_total,
            "insta360_play_total": dji_play_n,
            "insta360_play_unreplied_low_extracted": len(dji_ext_citations),
            "extracted_citations": dji_ext_citations,
            "github_issues_count": gh_issues,
            "github_releases_count": gh_releases,
            "sql_query": dji_play_sql,
            "sql_params": ["dji_vs_insta360", "google_play", "insta360"],
        },
        "anker_vs_ecoflow": {
            "headline_status": "withdrawn_sampling_bias",
            "note_zh": "旧版 -7.1pp 结论因 Anker（16.7%）与 EcoFlow（41.3%）抽样率差异且非随机挑选，已主动撤回，待同品类同窗重采后评估。",
            "note_en": "Legacy -7.1pp gap withdrawn due to unequal non-random sampling (16.7% vs 41.3%); pending matched-window re-collection.",
        },
        "l2_quarantine": {
            "mislabeled_quarantined_count": l2_mislabeled,
            "note_zh": f"旧库中 {l2_mislabeled} 条 L2 判定为 MISLABELED 的记录已从肯定业务统计中隔离移出。",
            "note_en": f"{l2_mislabeled} L2-MISLABELED records quarantined from affirmative counts.",
        },
        "honest_fix_log": fix_log,
    }


def compute_bilateral_comparison_guard(
    primary_a_rows: list[dict[str, Any]],
    primary_b_rows: list[dict[str, Any]],
    reference_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Enforce G02 & G05: if either primary brand is empty, suppress bilateral card; reference_only NEVER substitutes."""
    if not primary_a_rows or not primary_b_rows:
        return {
            "bilateral_enabled": False,
            "comparison_kind": "insufficient",
            "reason": "missing_primary_brand",
            "primary_a_count": len(primary_a_rows),
            "primary_b_count": len(primary_b_rows),
            "reference_excluded_count": len(reference_rows or []),
        }
    return {
        "bilateral_enabled": True,
        "comparison_kind": "reply_visibility",
        "primary_a_count": len(primary_a_rows),
        "primary_b_count": len(primary_b_rows),
        "reference_excluded_count": len(reference_rows or []),
    }
