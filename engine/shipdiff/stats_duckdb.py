"""Deterministic statistics engine powered by in-memory DuckDB and statsmodels.

Loads SQLite tables into DuckDB via Python sqlite3 + pandas (never runs online
`INSTALL sqlite`), guaranteeing zero arithmetic drift, reproducible Wilson 95% CIs,
two-proportion Z-tests with Benjamini-Hochberg FDR correction, honest underpowered
gating, and deterministic collision-free Beeswarm (x, y) layout coordinates.
"""

from __future__ import annotations

import hashlib
import math
import re
import sqlite3
from collections import defaultdict
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

from shipdiff.db import compute_corpus_sha256
from shipdiff.schemas import DataHealthRow, StatEntry
from shipdiff.taxonomy import (
    CATEGORIES,
    CATEGORY_LABELS,
    SUB_ISSUES,
    SUB_ISSUE_LABELS,
)

WILSON_Z_95 = 1.959963984540054


def wilson_ci(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Return Wilson score confidence interval (low, high) bounded in [0.0, 1.0]."""
    if n <= 0:
        return (0.0, 0.0)
    k_clamped = max(0, min(int(k), int(n)))
    low, high = proportion_confint(count=k_clamped, nobs=int(n), alpha=alpha, method="wilson")
    low_f = 0.0 if (math.isnan(low) or low < 0.0) else float(low)
    high_f = 1.0 if (math.isnan(high) or high > 1.0) else float(high)
    return (round(low_f, 6), round(high_f, 6))


def _min_expected_cell(k1: int, n1: int, k2: int, n2: int) -> float:
    total = n1 + n2
    if total <= 0:
        return 0.0
    pos = k1 + k2
    neg = total - pos
    return min(
        n1 * pos / total,
        n1 * neg / total,
        n2 * pos / total,
        n2 * neg / total,
    )


def two_prop_z_test(k1: int, n1: int, k2: int, n2: int) -> tuple[float | None, float | None]:
    """Pooled two-proportion Z-test via statsmodels with safe zero/boundary handling."""
    if n1 <= 0 or n2 <= 0:
        return (None, None)
    if (k1 == 0 and k2 == 0) or (k1 == n1 and k2 == n2):
        return (0.0, 1.0)
    z_stat, p_val = proportions_ztest(
        count=np.array([k1, k2], dtype=float),
        nobs=np.array([n1, n2], dtype=float),
    )
    if math.isnan(z_stat) or math.isnan(p_val):
        return (None, None)
    return (round(float(z_stat), 4), round(float(p_val), 6))


def apply_bh_fdr(entries: list[StatEntry], alpha: float = 0.05) -> list[StatEntry]:
    """Apply Benjamini-Hochberg FDR correction across eligible (non-underpowered) entries."""
    eligible_idx = [
        i
        for i, e in enumerate(entries)
        if not e.underpowered and e.p_value is not None and not math.isnan(e.p_value)
    ]
    if not eligible_idx:
        for e in entries:
            e.q_value = None
            e.significant = False
        return entries

    pvals = [float(entries[i].p_value) for i in eligible_idx]
    reject, qvals, _, _ = multipletests(pvals, alpha=alpha, method="fdr_bh")

    eligible_set = set(eligible_idx)
    for pos, idx in enumerate(eligible_idx):
        entries[idx].q_value = round(float(qvals[pos]), 6)
        entries[idx].significant = bool(reject[pos])

    for i, e in enumerate(entries):
        if i not in eligible_set:
            e.q_value = None
            e.significant = False
    return entries


def _version_sort_key(ver: str) -> tuple[Any, ...]:
    """Sort semver-like strings naturally (e.g. 4.2.0 < 4.10.0)."""
    parts = re.split(r"([0-9]+)", ver or "")
    return tuple(int(p) if p.isdigit() else p.lower() for p in parts)


def load_sqlite_into_duckdb(
    sqlite_conn: sqlite3.Connection,
    matchup_id: str | None = None,
) -> duckdb.DuckDBPyConnection:
    """Load SQLite records & extractions into an in-memory DuckDB connection."""
    duck_conn = duckdb.connect(database=":memory:")

    if matchup_id:
        rec_df = pd.read_sql_query(
            "SELECT * FROM records WHERE matchup_id = ?",
            sqlite_conn,
            params=(matchup_id,),
        )
        ext_df = pd.read_sql_query(
            "SELECT * FROM extractions WHERE matchup_id = ?",
            sqlite_conn,
            params=(matchup_id,),
        )
    else:
        rec_df = pd.read_sql_query("SELECT * FROM records", sqlite_conn)
        ext_df = pd.read_sql_query("SELECT * FROM extractions", sqlite_conn)

    # Ensure explicit numeric dtypes when empty
    for col in ("rating", "thumbs_up"):
        if col in rec_df.columns:
            rec_df[col] = pd.to_numeric(rec_df[col], errors="coerce")
    if "reply_latency_hours" in rec_df.columns:
        rec_df["reply_latency_hours"] = pd.to_numeric(rec_df["reply_latency_hours"], errors="coerce")

    for col in ("confidence", "is_ironic_or_implicit", "l1_verified", "l2_audited"):
        if col in ext_df.columns:
            ext_df[col] = pd.to_numeric(ext_df[col], errors="coerce")

    duck_conn.register("records_df", rec_df)
    duck_conn.register("extractions_df", ext_df)
    duck_conn.execute("CREATE TABLE records AS SELECT * FROM records_df")
    duck_conn.execute("CREATE TABLE extractions AS SELECT * FROM extractions_df")
    duck_conn.unregister("records_df")
    duck_conn.unregister("extractions_df")
    return duck_conn


def compute_data_health(
    duck_conn: duckdb.DuckDBPyConnection,
    matchup_id: str,
) -> list[DataHealthRow]:
    """Audit date windows, sample sizes, and longitudinal version-diff eligibility."""
    summary_sql = """
        SELECT
            matchup_id,
            brand_id,
            app_name,
            source,
            source_compliance_tier,
            market,
            COUNT(*) AS cnt,
            MIN(created_at) AS min_date,
            MAX(created_at) AS max_date,
            COUNT(DISTINCT NULLIF(TRIM(COALESCE(version, '')), '')) AS unique_versions
        FROM records
        WHERE matchup_id = ?
        GROUP BY matchup_id, brand_id, app_name, source, source_compliance_tier, market
        ORDER BY brand_id, app_name, source, market
    """
    ver_sql = """
        SELECT brand_id, app_name, source, market, version, COUNT(*) AS v_cnt
        FROM records
        WHERE matchup_id = ? AND version IS NOT NULL AND TRIM(version) != ''
        GROUP BY brand_id, app_name, source, market, version
        HAVING COUNT(*) >= 20
    """
    rows = duck_conn.execute(summary_sql, [matchup_id]).fetchall()
    ver_rows = duck_conn.execute(ver_sql, [matchup_id]).fetchall()

    ver_ge_20_map: dict[tuple[str, str, str, str], int] = defaultdict(int)
    for b, a, s, m, _v, _c in ver_rows:
        ver_ge_20_map[(b, a, s, m)] += 1

    out: list[DataHealthRow] = []
    for (mid, bid, app, src, tier, mkt, cnt, min_d, max_d, u_ver) in rows:
        cnt_i = int(cnt)
        u_ver_i = int(u_ver)
        ge20 = ver_ge_20_map.get((bid, app, src, mkt), 0)
        can_diff = (u_ver_i >= 3) and (ge20 >= 2)
        if src == "byod_csv" and u_ver_i >= 2 and ge20 >= 2:
            # Sprint diff across two release sprints (e.g., v4.1.0 vs v4.2.0)
            can_diff = True

        warning: str | None = None
        if src == "apple_rss" and cnt_i >= 450:
            warning = "Apple RSS 500/market cap — recent-window slice, not full historical cohort"
        elif src == "apple_rss" and not can_diff:
            warning = "Insufficient version cohorts (<3 versions or <2 with n>=20) for longitudinal Z-test"
        elif src == "github_api":
            warning = "Issues/releases feed (no star rating); analyzed by state/labels/category"
        elif not can_diff:
            warning = "Insufficient version depth for longitudinal diff"

        out.append(
            DataHealthRow(
                matchup_id=mid,
                brand_id=bid,
                app_name=app,
                source=src,
                source_compliance_tier=tier,
                market=mkt,
                count=cnt_i,
                min_date=str(min_d) if min_d is not None else None,
                max_date=str(max_d) if max_d is not None else None,
                unique_versions=u_ver_i,
                versions_ge_20=ge20,
                can_run_version_diff=can_diff,
                cap_warning=warning,
            )
        )
    return out


def compute_j_curve(
    duck_conn: duckdb.DuckDBPyConnection,
    matchup_id: str,
) -> dict[str, Any]:
    """Compute J-curve star distribution (overall + per brand) and 2-3★ rational pain share."""
    sql = """
        SELECT brand_id, CAST(rating AS INTEGER) AS star, COUNT(*) AS cnt
        FROM records
        WHERE matchup_id = ? AND rating BETWEEN 1 AND 5
        GROUP BY brand_id, star
        ORDER BY brand_id, star
    """
    rows = duck_conn.execute(sql, [matchup_id]).fetchall()
    overall = {s: 0 for s in range(1, 6)}
    by_brand: dict[str, dict[int, int]] = defaultdict(lambda: {s: 0 for s in range(1, 6)})

    for bid, star, cnt in rows:
        s = int(star)
        c = int(cnt)
        overall[s] += c
        by_brand[str(bid)][s] += c

    def _summarize(hist: dict[int, int]) -> dict[str, Any]:
        total = sum(hist.values())
        rational = hist[2] + hist[3]
        low_crit = hist[1] + hist[2]
        extremes = hist[1] + hist[5]
        mean_rating = (
            round(sum(k * v for k, v in hist.items()) / total, 3) if total > 0 else 0.0
        )
        return {
            "total_rated": total,
            "mean_rating": mean_rating,
            "histogram": {str(k): hist[k] for k in range(1, 6)},
            "shares": {
                str(k): round(hist[k] / total, 4) if total > 0 else 0.0
                for k in range(1, 6)
            },
            "rational_pain_count": rational,
            "rational_pain_share": round(rational / total, 4) if total > 0 else 0.0,
            "rational_pain_ci": list(wilson_ci(rational, total)),
            "low_1_2_count": low_crit,
            "low_1_2_share": round(low_crit / total, 4) if total > 0 else 0.0,
            "low_1_2_ci": list(wilson_ci(low_crit, total)),
            "bimodal_extreme_share": round(extremes / total, 4) if total > 0 else 0.0,
        }

    return {
        "overall": _summarize(overall),
        "by_brand": {bid: _summarize(hist) for bid, hist in sorted(by_brand.items())},
        "sql_provenance": sql.strip(),
    }


def compute_play_reply_audit(
    duck_conn: duckdb.DuckDBPyConnection,
    matchup_id: str,
    source_filter: str = "google_play",
) -> dict[str, Any]:
    """Audit official reply rate, Wilson CI, latency median/p90, and unreplied 1-2★ count."""
    sql = """
        SELECT
            brand_id,
            app_name,
            rating,
            reply_content,
            reply_latency_hours
        FROM records
        WHERE matchup_id = ? AND source = ?
    """
    df = duck_conn.execute(sql, [matchup_id, source_filter]).df()
    if df.empty:
        return {
            "source": source_filter,
            "available": False,
            "overall": None,
            "by_brand": {},
            "by_app": {},
            "sql_provenance": sql.strip(),
        }

    def _agg(sub: pd.DataFrame) -> dict[str, Any]:
        total = int(len(sub))
        replied_mask = sub["reply_content"].notna() & (sub["reply_content"].astype(str).str.strip() != "")
        replied = int(replied_mask.sum())
        ci_lo, ci_hi = wilson_ci(replied, total)
        lat = pd.to_numeric(sub.loc[replied_mask, "reply_latency_hours"], errors="coerce").dropna()
        lat = lat[lat >= 0]
        median_lat = round(float(lat.median()), 2) if not lat.empty else None
        p90_lat = round(float(lat.quantile(0.90)), 2) if not lat.empty else None
        ratings = pd.to_numeric(sub["rating"], errors="coerce")
        low_mask = ratings.isin([1, 2])
        low_total = int(low_mask.sum())
        unreplied_low = int((low_mask & ~replied_mask).sum())
        return {
            "total": total,
            "replied": replied,
            "reply_rate": round(replied / total, 4) if total > 0 else 0.0,
            "ci_low": ci_lo,
            "ci_high": ci_hi,
            "median_latency_hours": median_lat,
            "p90_latency_hours": p90_lat,
            "low_1_2_total": low_total,
            "unreplied_1_2_star": unreplied_low,
        }

    by_brand = {
        str(bid): _agg(grp)
        for bid, grp in sorted(df.groupby("brand_id"), key=lambda x: str(x[0]))
    }
    by_app = {
        f"{bid}:{app}": _agg(grp)
        for (bid, app), grp in sorted(
            df.groupby(["brand_id", "app_name"]),
            key=lambda x: (str(x[0][0]), str(x[0][1])),
        )
    }

    return {
        "source": source_filter,
        "available": True,
        "overall": _agg(df),
        "by_brand": by_brand,
        "by_app": by_app,
        "sql_provenance": sql.strip(),
    }


def compute_play_reply_rate_diffs(
    matchup_id: str,
    reply_audit: dict[str, Any],
    alpha: float = 0.05,
) -> list[StatEntry]:
    """Compute 2-proportion Z-tests on Google Play official reply rates across brands.

    Emits STAT-REP-001 for brands[0] vs brands[1], and STAT-REP-002 for brands[1] vs
    brands[2] when a third benchmark brand (e.g. wink_benchmark) is present.
    """
    if not reply_audit.get("available"):
        return []
    by_brand = reply_audit.get("by_brand") or {}
    brand_keys = sorted(by_brand.keys())
    if len(brand_keys) < 2:
        return []

    pairs: list[tuple[str, str]] = [(brand_keys[0], brand_keys[1])]
    if len(brand_keys) >= 3:
        pairs.append((brand_keys[1], brand_keys[2]))

    entries: list[StatEntry] = []
    for idx, (ba, bb) in enumerate(pairs, start=1):
        sa = by_brand[ba]
        sb = by_brand[bb]
        k_a, n_a = int(sa.get("replied") or 0), int(sa.get("total") or 0)
        k_b, n_b = int(sb.get("replied") or 0), int(sb.get("total") or 0)
        rate_a = round(k_a / n_a, 4) if n_a > 0 else 0.0
        rate_b = round(k_b / n_b, 4) if n_b > 0 else 0.0
        ci_a_lo, ci_a_hi = wilson_ci(k_a, n_a)
        ci_b_lo, ci_b_hi = wilson_ci(k_b, n_b)
        delta_pp = round((rate_a - rate_b) * 100.0, 2)

        min_exp = _min_expected_cell(k_a, n_a, k_b, n_b)
        underpowered = False
        reason: str | None = None
        if n_a < 30 or n_b < 30:
            underpowered = True
            reason = f"small_sample(n_a={n_a}, n_b={n_b} < 30)"
        elif min_exp < 5.0:
            underpowered = True
            reason = f"low_expected_count(min_expected={min_exp:.2f} < 5)"

        z_stat, p_val = (None, None) if underpowered else two_prop_z_test(k_a, n_a, k_b, n_b)
        provenance = (
            f"SELECT brand_id, COUNT(*) AS n, "
            f"SUM(CASE WHEN reply_content IS NOT NULL AND TRIM(reply_content)!='' THEN 1 ELSE 0 END) AS replied "
            f"FROM records WHERE matchup_id='{matchup_id}' AND source='google_play' "
            f"AND brand_id IN ('{ba}','{bb}') GROUP BY brand_id"
        )
        entries.append(
            StatEntry(
                stat_id=f"STAT-REP-{idx:03d}",
                matchup_id=matchup_id,
                metric_group="play_reply_rate_diff",
                dimension=f"reply_rate:{ba}_vs_{bb}",
                label_zh=f"Play 官方回复率 ({ba} vs {bb})",
                label_en=f"Play Official Reply Rate ({ba} vs {bb})",
                k_a=k_a,
                n_a=n_a,
                rate_a=rate_a,
                ci_a_low=ci_a_lo,
                ci_a_high=ci_a_hi,
                k_b=k_b,
                n_b=n_b,
                rate_b=rate_b,
                ci_b_low=ci_b_lo,
                ci_b_high=ci_b_hi,
                delta_pp=delta_pp,
                z_stat=z_stat,
                p_value=p_val,
                q_value=None,
                significant=False,
                underpowered=underpowered,
                underpowered_reason=reason,
                sql_provenance=provenance,
                extra={"group_col": "brand_id", "val_a": ba, "val_b": bb},
            )
        )

    return apply_bh_fdr(entries, alpha=alpha)


def compute_version_cohort_diffs(
    duck_conn: duckdb.DuckDBPyConnection,
    matchup_id: str,
    alpha: float = 0.05,
) -> list[StatEntry]:
    """Compare recent vs earlier Google Play version windows (low 1-2★ & paywall share).

    Specifically emits STAT-VER-001+ for longitudinal Play matchups (e.g. capcut_vs_filmora).
    Splits each brand's semver-ordered cohorts (n>=20) into earlier vs recent halves so
    group sizes stay balanced and underpowered cases (<30 or min_expected<5) are gated.
    """
    ver_sql = """
        SELECT brand_id, version, COUNT(*) AS n
        FROM records
        WHERE matchup_id = ? AND source = 'google_play'
          AND version IS NOT NULL AND TRIM(version) != ''
        GROUP BY brand_id, version
        HAVING COUNT(*) >= 20
    """
    rows = duck_conn.execute(ver_sql, [matchup_id]).fetchall()
    by_brand_vers: dict[str, list[str]] = defaultdict(list)
    for bid, ver, _cnt in rows:
        by_brand_vers[str(bid)].append(str(ver))

    if not by_brand_vers:
        return []

    target_brands = (
        [b for b in ("capcut", "filmora") if b in by_brand_vers]
        if matchup_id == "capcut_vs_filmora"
        else sorted(by_brand_vers.keys())[:2]
    )

    entries: list[StatEntry] = []
    idx = 0

    def _make_entry(
        *,
        brand: str,
        metric_key: str,
        label_zh: str,
        label_en: str,
        recent_vers: list[str],
        earlier_vers: list[str],
        k_recent: int,
        n_recent: int,
        k_earlier: int,
        n_earlier: int,
        provenance: str,
    ) -> StatEntry:
        nonlocal idx
        idx += 1
        rate_a = round(k_recent / n_recent, 4) if n_recent > 0 else 0.0
        rate_b = round(k_earlier / n_earlier, 4) if n_earlier > 0 else 0.0
        ci_a_lo, ci_a_hi = wilson_ci(k_recent, n_recent)
        ci_b_lo, ci_b_hi = wilson_ci(k_earlier, n_earlier)
        delta_pp = round((rate_a - rate_b) * 100.0, 2)
        min_exp = _min_expected_cell(k_recent, n_recent, k_earlier, n_earlier)
        underpowered = False
        reason: str | None = None
        if n_recent < 30 or n_earlier < 30:
            underpowered = True
            reason = f"small_sample(n_a={n_recent}, n_b={n_earlier} < 30)"
        elif min_exp < 5.0:
            underpowered = True
            reason = f"low_expected_count(min_expected={min_exp:.2f} < 5)"
        z_stat, p_val = (None, None) if underpowered else two_prop_z_test(
            k_recent, n_recent, k_earlier, n_earlier
        )
        return StatEntry(
            stat_id=f"STAT-VER-{idx:03d}",
            matchup_id=matchup_id,
            metric_group="play_version_cohort_diff",
            dimension=f"{brand}:{metric_key}",
            label_zh=label_zh,
            label_en=label_en,
            k_a=k_recent,
            n_a=n_recent,
            rate_a=rate_a,
            ci_a_low=ci_a_lo,
            ci_a_high=ci_a_hi,
            k_b=k_earlier,
            n_b=n_earlier,
            rate_b=rate_b,
            ci_b_low=ci_b_lo,
            ci_b_high=ci_b_hi,
            delta_pp=delta_pp,
            z_stat=z_stat,
            p_value=p_val,
            q_value=None,
            significant=False,
            underpowered=underpowered,
            underpowered_reason=reason,
            sql_provenance=provenance,
            extra={
                "brand_id": brand,
                "val_a": f"{brand}_recent({recent_vers[0]}..{recent_vers[-1]})",
                "val_b": f"{brand}_earlier({earlier_vers[0]}..{earlier_vers[-1]})",
                "recent_versions_count": len(recent_vers),
                "earlier_versions_count": len(earlier_vers),
            },
        )

    for brand in target_brands:
        vers = sorted(by_brand_vers[brand], key=_version_sort_key)
        if len(vers) < 2:
            continue
        mid = len(vers) // 2
        earlier_vers = vers[:mid]
        recent_vers = vers[mid:]
        e_placeholders = ", ".join(["?"] * len(earlier_vers))
        r_placeholders = ", ".join(["?"] * len(recent_vers))

        # 1) Low 1-2★ share across all Play reviews in recent vs earlier versions
        low_sql = f"""
            SELECT
                CASE WHEN version IN ({r_placeholders}) THEN 'recent' ELSE 'earlier' END AS win,
                COUNT(*) AS n,
                SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END) AS k
            FROM records
            WHERE matchup_id = ? AND source = 'google_play' AND brand_id = ?
              AND rating BETWEEN 1 AND 5
              AND version IN ({r_placeholders}, {e_placeholders})
            GROUP BY win
        """
        low_rows = duck_conn.execute(
            low_sql,
            [*recent_vers, matchup_id, brand, *recent_vers, *earlier_vers],
        ).fetchall()
        low_map = {str(w): (int(k), int(n)) for w, n, k in low_rows}
        k_r, n_r = low_map.get("recent", (0, 0))
        k_e, n_e = low_map.get("earlier", (0, 0))
        entries.append(
            _make_entry(
                brand=brand,
                metric_key="low_1_2_share",
                label_zh=f"{brand} 近期 vs 早期 Play 版本 1–2★ 差评率",
                label_en=f"{brand} Recent vs Earlier Play Versions 1–2★ Share",
                recent_vers=recent_vers,
                earlier_vers=earlier_vers,
                k_recent=k_r,
                n_recent=n_r,
                k_earlier=k_e,
                n_earlier=n_e,
                provenance=(
                    f"SELECT version_window, COUNT(*) AS n, SUM(rating IN (1,2)) AS k "
                    f"FROM records WHERE matchup_id='{matchup_id}' AND source='google_play' "
                    f"AND brand_id='{brand}' (recent={recent_vers[0]}..{recent_vers[-1]} "
                    f"vs earlier={earlier_vers[0]}..{earlier_vers[-1]})"
                ),
            )
        )

        # 2) pricing_paywall share among L1-verified Play extractions (when present)
        pw_sql = f"""
            SELECT
                CASE WHEN r.version IN ({r_placeholders}) THEN 'recent' ELSE 'earlier' END AS win,
                COUNT(*) AS n,
                SUM(CASE WHEN e.category = 'pricing_paywall' THEN 1 ELSE 0 END) AS k
            FROM records r
            JOIN extractions e ON r.record_id = e.record_id
            WHERE r.matchup_id = ? AND r.source = 'google_play' AND r.brand_id = ?
              AND e.l1_verified = 1
              AND r.version IN ({r_placeholders}, {e_placeholders})
            GROUP BY win
        """
        pw_rows = duck_conn.execute(
            pw_sql,
            [*recent_vers, matchup_id, brand, *recent_vers, *earlier_vers],
        ).fetchall()
        pw_map = {str(w): (int(k), int(n)) for w, n, k in pw_rows}
        if pw_map:
            pk_r, pn_r = pw_map.get("recent", (0, 0))
            pk_e, pn_e = pw_map.get("earlier", (0, 0))
            entries.append(
                _make_entry(
                    brand=brand,
                    metric_key="pricing_paywall_share",
                    label_zh=f"{brand} 近期 vs 早期 Play 版本付费墙提及率",
                    label_en=f"{brand} Recent vs Earlier Play Versions Paywall Share",
                    recent_vers=recent_vers,
                    earlier_vers=earlier_vers,
                    k_recent=pk_r,
                    n_recent=pn_r,
                    k_earlier=pk_e,
                    n_earlier=pn_e,
                    provenance=(
                        f"SELECT version_window, COUNT(*) AS n, SUM(e.category='pricing_paywall') AS k "
                        f"FROM records r JOIN extractions e ON r.record_id=e.record_id "
                        f"WHERE r.matchup_id='{matchup_id}' AND r.source='google_play' "
                        f"AND r.brand_id='{brand}' AND e.l1_verified=1"
                    ),
                )
            )

    return apply_bh_fdr(entries, alpha=alpha)


def _build_proportion_diff_entries(
    duck_conn: duckdb.DuckDBPyConnection,
    *,
    matchup_id: str,
    group_col: str,
    val_a: str,
    val_b: str,
    dim_col: str,
    dim_values: tuple[str, ...],
    labels: dict[str, dict[str, str]],
    metric_group: str,
    stat_prefix: str,
    source_filter: str | None = None,
    alpha: float = 0.05,
) -> list[StatEntry]:
    """Compute Wilson CIs, 2-prop Z-tests, underpowered flags, and BH-FDR across a dimension."""
    if group_col not in ("brand_id", "market", "version", "source"):
        raise ValueError(f"Unsupported group_col: {group_col}")
    if dim_col not in ("category", "sub_issue"):
        raise ValueError(f"Unsupported dim_col: {dim_col}")

    where_extra = "AND r.source = ?" if source_filter else ""
    params_base: list[Any] = [matchup_id]
    if source_filter:
        params_base.append(source_filter)

    totals_sql = f"""
        SELECT r.{group_col} AS grp, COUNT(*) AS n
        FROM records r
        JOIN extractions e ON r.record_id = e.record_id
        WHERE r.matchup_id = ? AND e.l1_verified = 1 {where_extra}
          AND r.{group_col} IN (?, ?)
        GROUP BY r.{group_col}
    """
    counts_sql = f"""
        SELECT r.{group_col} AS grp, e.{dim_col} AS dim, COUNT(*) AS k
        FROM records r
        JOIN extractions e ON r.record_id = e.record_id
        WHERE r.matchup_id = ? AND e.l1_verified = 1 {where_extra}
          AND r.{group_col} IN (?, ?)
        GROUP BY r.{group_col}, e.{dim_col}
    """

    tot_rows = duck_conn.execute(totals_sql, [*params_base, val_a, val_b]).fetchall()
    cnt_rows = duck_conn.execute(counts_sql, [*params_base, val_a, val_b]).fetchall()

    totals = {str(g): int(n) for g, n in tot_rows}
    n_a = totals.get(val_a, 0)
    n_b = totals.get(val_b, 0)

    counts: dict[tuple[str, str], int] = {
        (str(g), str(d)): int(k) for g, d, k in cnt_rows
    }

    entries: list[StatEntry] = []
    idx = 0
    for dim in dim_values:
        k_a = counts.get((val_a, dim), 0)
        k_b = counts.get((val_b, dim), 0)
        if k_a == 0 and k_b == 0:
            continue
        idx += 1
        rate_a = round(k_a / n_a, 4) if n_a > 0 else 0.0
        rate_b = round(k_b / n_b, 4) if n_b > 0 else 0.0
        ci_a_lo, ci_a_hi = wilson_ci(k_a, n_a)
        ci_b_lo, ci_b_hi = wilson_ci(k_b, n_b)
        delta_pp = round((rate_a - rate_b) * 100.0, 2)

        min_exp = _min_expected_cell(k_a, n_a, k_b, n_b)
        underpowered = False
        reason: str | None = None
        if n_a < 30 or n_b < 30:
            underpowered = True
            reason = f"small_sample(n_a={n_a}, n_b={n_b} < 30)"
        elif min_exp < 5.0:
            underpowered = True
            reason = f"low_expected_count(min_expected={min_exp:.2f} < 5)"

        if underpowered:
            z_stat, p_val = None, None
        else:
            z_stat, p_val = two_prop_z_test(k_a, n_a, k_b, n_b)

        lbl = labels.get(dim, {"zh": dim, "en": dim})
        provenance = (
            f"SELECT COUNT(*) FROM records r JOIN extractions e ON r.record_id = e.record_id "
            f"WHERE r.matchup_id='{matchup_id}' AND e.l1_verified=1 "
            + (f"AND r.source='{source_filter}' " if source_filter else "")
            + f"AND r.{group_col} IN ('{val_a}','{val_b}') AND e.{dim_col}='{dim}'"
        )

        entries.append(
            StatEntry(
                stat_id=f"STAT-{stat_prefix}-{idx:03d}",
                matchup_id=matchup_id,
                metric_group=metric_group,
                dimension=dim,
                label_zh=lbl["zh"],
                label_en=lbl["en"],
                k_a=k_a,
                n_a=n_a,
                rate_a=rate_a,
                ci_a_low=ci_a_lo,
                ci_a_high=ci_a_hi,
                k_b=k_b,
                n_b=n_b,
                rate_b=rate_b,
                ci_b_low=ci_b_lo,
                ci_b_high=ci_b_hi,
                delta_pp=delta_pp,
                z_stat=z_stat,
                p_value=p_val,
                q_value=None,
                significant=False,
                underpowered=underpowered,
                underpowered_reason=reason,
                sql_provenance=provenance,
                extra={"group_col": group_col, "val_a": val_a, "val_b": val_b},
            )
        )

    return apply_bh_fdr(entries, alpha=alpha)


def compute_category_diffs(
    duck_conn: duckdb.DuckDBPyConnection,
    matchup_id: str,
    group_col: str,
    val_a: str,
    val_b: str,
    prefix: str,
    source_filter: str | None = None,
    alpha: float = 0.05,
) -> dict[str, list[StatEntry]]:
    """Compute both category and sub_issue diffs with BH-FDR correction."""
    cats = _build_proportion_diff_entries(
        duck_conn,
        matchup_id=matchup_id,
        group_col=group_col,
        val_a=val_a,
        val_b=val_b,
        dim_col="category",
        dim_values=CATEGORIES,
        labels=CATEGORY_LABELS,
        metric_group=f"{prefix}_category",
        stat_prefix=f"{prefix}-CAT",
        source_filter=source_filter,
        alpha=alpha,
    )
    subs = _build_proportion_diff_entries(
        duck_conn,
        matchup_id=matchup_id,
        group_col=group_col,
        val_a=val_a,
        val_b=val_b,
        dim_col="sub_issue",
        dim_values=SUB_ISSUES,
        labels=SUB_ISSUE_LABELS,
        metric_group=f"{prefix}_sub_issue",
        stat_prefix=f"{prefix}-SUB",
        source_filter=source_filter,
        alpha=alpha,
    )
    return {"categories": cats, "sub_issues": subs}


def compute_secondary_diffs(
    duck_conn: duckdb.DuckDBPyConnection,
    matchup_id: str,
) -> dict[str, Any]:
    """Compute matchup-tailored secondary diffs (scissors, versions, sub-brands, sprints)."""
    out: dict[str, Any] = {"matchup_id": matchup_id}

    if matchup_id == "dji_vs_insta360":
        # US vs CN region scissors on Apple RSS ratings
        sql = """
            SELECT brand_id, market,
                   COUNT(*) AS n,
                   SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END) AS low_cnt,
                   AVG(CAST(rating AS DOUBLE)) AS mean_rating
            FROM records
            WHERE matchup_id = ? AND source = 'apple_rss' AND market IN ('US', 'CN')
            GROUP BY brand_id, market
            ORDER BY brand_id, market
        """
        rows = duck_conn.execute(sql, [matchup_id]).fetchall()
        scissors: dict[str, dict[str, Any]] = defaultdict(dict)
        for bid, mkt, n, low_cnt, mean_r in rows:
            n_i = int(n)
            l_i = int(low_cnt)
            lo, hi = wilson_ci(l_i, n_i)
            scissors[str(bid)][str(mkt)] = {
                "n": n_i,
                "low_1_2_count": l_i,
                "low_1_2_share": round(l_i / n_i, 4) if n_i > 0 else 0.0,
                "ci_low": lo,
                "ci_high": hi,
                "mean_rating": round(float(mean_r), 3) if mean_r is not None else 0.0,
            }
        # GitHub SDK breakdown
        gh_sql = """
            SELECT app_name,
                   json_extract_string(extra_json, '$.item_type') AS item_type,
                   json_extract_string(extra_json, '$.state') AS state,
                   COUNT(*) AS cnt
            FROM records
            WHERE matchup_id = ? AND source = 'github_api'
            GROUP BY app_name, item_type, state
            ORDER BY app_name, item_type, state
        """
        gh_rows = duck_conn.execute(gh_sql, [matchup_id]).fetchall()
        gh_summary: dict[str, dict[str, int]] = defaultdict(dict)
        for repo, item_type, state, cnt in gh_rows:
            key = f"{item_type or 'unknown'}_{state or 'all'}"
            gh_summary[str(repo)][key] = int(cnt)

        out["region_scissors_us_vs_cn"] = dict(scissors)
        out["github_sdk_summary"] = dict(gh_summary)
        out["us_vs_cn_category_diffs"] = {
            k: [e.model_dump() for e in v]
            for k, v in compute_category_diffs(
                duck_conn,
                matchup_id=matchup_id,
                group_col="market",
                val_a="US",
                val_b="CN",
                prefix="MKT",
                source_filter="apple_rss",
            ).items()
        }

    elif matchup_id == "capcut_vs_filmora":
        # Google Play longitudinal version cohorts (n >= 20 per version)
        sql = """
            SELECT brand_id, app_name, version,
                   COUNT(*) AS n,
                   SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END) AS low_cnt,
                   AVG(CAST(rating AS DOUBLE)) AS mean_rating,
                   MIN(created_at) AS min_date,
                   MAX(created_at) AS max_date
            FROM records
            WHERE matchup_id = ? AND source = 'google_play'
              AND version IS NOT NULL AND TRIM(version) != ''
            GROUP BY brand_id, app_name, version
            HAVING COUNT(*) >= 20
        """
        rows = duck_conn.execute(sql, [matchup_id]).fetchall()
        cohorts: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for bid, app, ver, n, low_cnt, mean_r, min_d, max_d in rows:
            n_i = int(n)
            l_i = int(low_cnt)
            lo, hi = wilson_ci(l_i, n_i)
            cohorts[str(bid)].append(
                {
                    "app_name": str(app),
                    "version": str(ver),
                    "n": n_i,
                    "low_1_2_count": l_i,
                    "low_1_2_share": round(l_i / n_i, 4) if n_i > 0 else 0.0,
                    "ci_low": lo,
                    "ci_high": hi,
                    "mean_rating": round(float(mean_r), 3) if mean_r is not None else 0.0,
                    "min_date": str(min_d) if min_d else None,
                    "max_date": str(max_d) if max_d else None,
                }
            )
        for bid in cohorts:
            cohorts[bid].sort(key=lambda r: _version_sort_key(r["version"]))
        out["play_version_cohorts"] = dict(cohorts)

    elif matchup_id == "anker_vs_ecoflow":
        sql = """
            SELECT brand_id, app_name, source,
                   COUNT(*) AS n,
                   AVG(CAST(rating AS DOUBLE)) AS mean_rating,
                   SUM(CASE WHEN rating IN (1, 2) THEN 1 ELSE 0 END) AS low_cnt
            FROM records
            WHERE matchup_id = ?
            GROUP BY brand_id, app_name, source
            ORDER BY brand_id, app_name, source
        """
        rows = duck_conn.execute(sql, [matchup_id]).fetchall()
        sub_brands = []
        for bid, app, src, n, mean_r, low_cnt in rows:
            n_i = int(n)
            l_i = int(low_cnt or 0)
            lo, hi = wilson_ci(l_i, n_i)
            sub_brands.append(
                {
                    "brand_id": str(bid),
                    "app_name": str(app),
                    "source": str(src),
                    "n": n_i,
                    "mean_rating": round(float(mean_r), 3) if mean_r is not None else None,
                    "low_1_2_count": l_i,
                    "low_1_2_share": round(l_i / n_i, 4) if n_i > 0 else 0.0,
                    "ci_low": lo,
                    "ci_high": hi,
                }
            )
        out["sub_brand_breakdown"] = sub_brands

    elif matchup_id == "byod_internal_tickets":
        out["sprint_diffs_v41_vs_v42"] = {
            k: [e.model_dump() for e in v]
            for k, v in compute_category_diffs(
                duck_conn,
                matchup_id=matchup_id,
                group_col="version",
                val_a="v4.2.0",
                val_b="v4.1.0",
                prefix="SPR",
                source_filter="byod_csv",
            ).items()
        }
        out["byod_reply_audit"] = compute_play_reply_audit(
            duck_conn, matchup_id, source_filter="byod_csv"
        )

    return out


def _det_hash_unit(key: str, salt: str = "") -> float:
    """Deterministic uniform float in [0.0, 1.0) from SHA-256."""
    digest = hashlib.sha256(f"{salt}:{key}".encode("utf-8")).digest()
    val = int.from_bytes(digest[:8], "big")
    return val / float(1 << 64)


def compute_beeswarm_coords(
    points: list[dict[str, Any]],
    *,
    lane_key: str = "lane",
    x_value_key: str = "rating",
    id_key: str = "record_id",
    max_lanes: int = 8,
    radius: float = 0.018,
    y_spread: float = 0.36,
) -> list[dict[str, Any]]:
    """Deterministic collision-free Beeswarm (bx, by) packer for Canvas 60fps rendering.

    - Each distinct lane gets an integer center `lane_idx` in `0..L-1`.
    - `bx` is placed deterministically in `[0.04, 0.96]` derived from `x_value_key`
      (e.g., 1..5 stars mapped across the axis with slight deterministic jitter).
    - `by` is packed outward from `lane_idx` so every pair of circles in the same
      lane satisfies Euclidean distance `>= 2 * radius` whenever space allows.
    """
    if not points:
        return []

    # Determine deterministic lane order (most frequent up to max_lanes, tie-break lex)
    lane_counts: dict[str, int] = defaultdict(int)
    for p in points:
        lane = str(p.get(lane_key) or "unknown")
        lane_counts[lane] += 1

    sorted_lanes = sorted(lane_counts.keys(), key=lambda l: (-lane_counts[l], l))
    top_lanes = sorted_lanes[:max_lanes]
    lane_to_idx = {lane: i for i, lane in enumerate(top_lanes)}

    # Pre-sort points deterministically by (lane, id)
    ordered = sorted(
        points,
        key=lambda p: (
            lane_to_idx.get(str(p.get(lane_key) or "unknown"), -1),
            str(p.get(id_key) or ""),
        ),
    )

    placed_by_lane: dict[int, list[tuple[float, float]]] = defaultdict(list)
    min_dist = 2.0 * radius
    min_dist_sq = min_dist * min_dist

    # Build candidate vertical offset ladder (0, +step, -step, +2*step, -2*step, ...)
    step = radius * 0.95
    max_steps = max(1, int(math.ceil(y_spread / step)))
    offsets = [0.0]
    for s in range(1, max_steps + 1):
        val = s * step
        if val <= y_spread:
            offsets.append(val)
            offsets.append(-val)

    results: list[dict[str, Any]] = []
    for p in ordered:
        raw_lane = str(p.get(lane_key) or "unknown")
        if raw_lane not in lane_to_idx:
            raw_lane = "other"
            if raw_lane not in lane_to_idx:
                lane_to_idx[raw_lane] = len(lane_to_idx)
        l_idx = lane_to_idx[raw_lane]
        rid = str(p.get(id_key) or "")

        raw_x = p.get(x_value_key)
        if isinstance(raw_x, (int, float)) and not math.isnan(raw_x):
            # Map 1..5 rating cleanly into [0.08, 0.92] with small deterministic hash spread
            norm = max(0.0, min(1.0, (float(raw_x) - 1.0) / 4.0))
            jitter = (_det_hash_unit(rid, "xj") - 0.5) * 0.08
            bx = max(0.04, min(0.96, 0.08 + norm * 0.84 + jitter))
        else:
            bx = 0.08 + _det_hash_unit(rid, "xu") * 0.84

        # Find first collision-free vertical offset within this lane
        existing = placed_by_lane[l_idx]
        chosen_y: float | None = None
        prefer_sign = 1.0 if _det_hash_unit(rid, "ys") >= 0.5 else -1.0

        # Slightly widen horizontal search if vertical ladder is full (dense cluster)
        x_nudges = [0.0, radius * 0.85, -radius * 0.85, radius * 1.7, -radius * 1.7]
        chosen_x = bx
        for nudge in x_nudges:
            cand_x = max(0.03, min(0.97, bx + nudge))
            for off in offsets:
                signed_off = off * prefer_sign
                cand_y = l_idx + signed_off
                ok = True
                for px, py in existing:
                    dx = cand_x - px
                    if abs(dx) >= min_dist:
                        continue
                    dy = cand_y - py
                    if dx * dx + dy * dy < min_dist_sq:
                        ok = False
                        break
                if ok:
                    chosen_x = cand_x
                    chosen_y = cand_y
                    break
            if chosen_y is not None:
                break

        if chosen_y is None:
            # Deterministic spiral fallback inside lane bounds
            chosen_y = l_idx + (_det_hash_unit(rid, "fb") - 0.5) * 2.0 * y_spread

        placed_by_lane[l_idx].append((chosen_x, chosen_y))
        results.append(
            {
                id_key: rid,
                "lane": raw_lane,
                "lane_idx": l_idx,
                "bx": round(chosen_x, 5),
                "by": round(chosen_y, 5),
            }
        )
    return results


def build_matchup_stats_bundle(
    sqlite_conn: sqlite3.Connection,
    matchup_id: str,
) -> dict[str, Any]:
    """Build complete deterministic stats bundle for a matchup from SQLite via DuckDB."""
    duck_conn = load_sqlite_into_duckdb(sqlite_conn, matchup_id=matchup_id)
    try:
        health = compute_data_health(duck_conn, matchup_id)
        j_curve = compute_j_curve(duck_conn, matchup_id)
        reply_audit = compute_play_reply_audit(duck_conn, matchup_id)

        brands = [
            str(r[0])
            for r in duck_conn.execute(
                "SELECT DISTINCT brand_id FROM records WHERE matchup_id = ? ORDER BY brand_id ASC",
                [matchup_id],
            ).fetchall()
        ]
        primary_diffs: dict[str, list[dict[str, Any]]] = {"categories": [], "sub_issues": []}
        if matchup_id == "byod_internal_tickets":
            # Internal release sprint diff (v4.2.0 vs v4.1.0), NOT channel comparison.
            diffs = compute_category_diffs(
                duck_conn,
                matchup_id=matchup_id,
                group_col="version",
                val_a="v4.2.0",
                val_b="v4.1.0",
                prefix="SPR",
                source_filter="byod_csv",
            )
            primary_diffs = {
                "categories": [e.model_dump() for e in diffs["categories"]],
                "sub_issues": [e.model_dump() for e in diffs["sub_issues"]],
            }
        elif len(brands) >= 2:
            diffs = compute_category_diffs(
                duck_conn,
                matchup_id=matchup_id,
                group_col="brand_id",
                val_a=brands[0],
                val_b=brands[1],
                prefix="BRD",
            )
            primary_diffs = {
                "categories": [e.model_dump() for e in diffs["categories"]],
                "sub_issues": [e.model_dump() for e in diffs["sub_issues"]],
            }

        play_reply_diffs = [
            e.model_dump() for e in compute_play_reply_rate_diffs(matchup_id, reply_audit)
        ]
        version_cohort_diffs = [
            e.model_dump()
            for e in (
                compute_version_cohort_diffs(duck_conn, matchup_id)
                if matchup_id == "capcut_vs_filmora"
                else []
            )
        ]

        secondary = compute_secondary_diffs(duck_conn, matchup_id)

        # Count ALL statistically significant entries across every stat family (deduped by stat_id).
        sig_by_id: dict[str, bool] = {}
        for item in (
            primary_diffs["categories"]
            + primary_diffs["sub_issues"]
            + play_reply_diffs
            + version_cohort_diffs
        ):
            sig_by_id[str(item["stat_id"])] = bool(item.get("significant"))
        for sec_key in ("us_vs_cn_category_diffs", "sprint_diffs_v41_vs_v42"):
            sec_block = secondary.get(sec_key)
            if isinstance(sec_block, dict):
                for item in sec_block.get("categories") or []:
                    sig_by_id[str(item["stat_id"])] = bool(item.get("significant"))
                for item in sec_block.get("sub_issues") or []:
                    sig_by_id[str(item["stat_id"])] = bool(item.get("significant"))
        sig_all_count = sum(1 for v in sig_by_id.values() if v)
        total_records = int(
            duck_conn.execute(
                "SELECT COUNT(*) FROM records WHERE matchup_id = ?", [matchup_id]
            ).fetchone()[0]
        )
        total_extractions = int(
            duck_conn.execute(
                "SELECT COUNT(*) FROM extractions WHERE matchup_id = ?", [matchup_id]
            ).fetchone()[0]
        )
        l1_verified = int(
            duck_conn.execute(
                "SELECT COUNT(*) FROM extractions WHERE matchup_id = ? AND l1_verified = 1",
                [matchup_id],
            ).fetchone()[0]
        )
        corpus_sha = compute_corpus_sha256(sqlite_conn, matchup_id=matchup_id)

        return {
            "matchup_id": matchup_id,
            "corpus_sha256": corpus_sha,
            "total_records": total_records,
            "total_extractions": total_extractions,
            "l1_verified_count": l1_verified,
            "l1_pass_rate": round(l1_verified / total_extractions, 4) if total_extractions else 0.0,
            "brands": brands,
            "data_health": [h.model_dump() for h in health],
            "j_curve": j_curve,
            "play_reply_audit": reply_audit,
            "play_reply_diffs": play_reply_diffs,
            "version_cohort_diffs": version_cohort_diffs,
            "primary_brand_diffs": primary_diffs,
            "secondary_diffs": secondary,
            "significant_diffs_count_all": sig_all_count,
        }
    finally:
        duck_conn.close()
