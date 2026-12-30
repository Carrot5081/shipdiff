"""Unit tests for deterministic DuckDB stats engine."""

from __future__ import annotations

import math

import pytest

from shipdiff.db import init_db, upsert_extractions, upsert_records
from shipdiff.schemas import ExtractionResult, StatEntry, UnifiedRecord, hash_pii
from shipdiff.stats_duckdb import (
    apply_bh_fdr,
    build_matchup_stats_bundle,
    compute_beeswarm_coords,
    compute_category_diffs,
    compute_data_health,
    compute_j_curve,
    compute_play_reply_audit,
    compute_play_reply_rate_diffs,
    compute_version_cohort_diffs,
    load_sqlite_into_duckdb,
    two_prop_z_test,
    wilson_ci,
)


def test_wilson_ci_bounds_and_accuracy() -> None:
    assert wilson_ci(0, 0) == (0.0, 0.0)
    lo0, hi0 = wilson_ci(0, 100)
    assert lo0 == 0.0 and 0.03 < hi0 < 0.04
    lo1, hi1 = wilson_ci(100, 100)
    assert 0.96 < lo1 < 0.97 and hi1 == 1.0
    lo50, hi50 = wilson_ci(50, 100)
    assert lo50 == pytest.approx(0.40383, abs=1e-3)
    assert hi50 == pytest.approx(0.59617, abs=1e-3)


def test_two_prop_z_test_and_edge_cases() -> None:
    assert two_prop_z_test(0, 0, 5, 10) == (None, None)
    assert two_prop_z_test(0, 50, 0, 50) == (0.0, 1.0)
    assert two_prop_z_test(50, 50, 50, 50) == (0.0, 1.0)
    z, p = two_prop_z_test(40, 100, 15, 100)
    assert z is not None and z > 3.5
    assert p is not None and p < 0.001


def test_bh_fdr_and_underpowered_gating() -> None:
    entries = [
        StatEntry(
            stat_id="S1", matchup_id="m", metric_group="g", dimension="d1",
            label_zh="a", label_en="a", p_value=0.001, underpowered=False,
        ),
        StatEntry(
            stat_id="S2", matchup_id="m", metric_group="g", dimension="d2",
            label_zh="b", label_en="b", p_value=0.04, underpowered=False,
        ),
        StatEntry(
            stat_id="S3", matchup_id="m", metric_group="g", dimension="d3",
            label_zh="c", label_en="c", p_value=0.0001, underpowered=True,
        ),
    ]
    out = apply_bh_fdr(entries, alpha=0.05)
    assert out[0].significant is True and out[0].q_value is not None
    assert out[1].significant is True and out[1].q_value >= out[1].p_value
    assert out[2].significant is False and out[2].q_value is None


def test_duckdb_stats_j_curve_play_audit_and_diffs() -> None:
    conn = init_db(":memory:")
    recs: list[UnifiedRecord] = []
    exts: list[ExtractionResult] = []

    # Build 60 records for brand_a (heavy pricing_paywall) and 60 for brand_b (heavy praise_strength)
    for i in range(60):
        rid_a = f"r-a-{i}"
        rating_a = 1 if i < 20 else (2 if i < 35 else (3 if i < 45 else 5))
        ver_a = f"1.{i // 20}.0"  # 3 versions, 20 each -> eligible for version diff
        replied = "Thanks" if i < 42 else None
        lat = float(i % 10 + 2) if replied else None
        recs.append(
            UnifiedRecord(
                record_id=rid_a, matchup_id="m_test", brand_id="brand_a", app_name="AppA",
                source="google_play", source_compliance_tier="public_store_unauthenticated_feed",
                source_record_id=rid_a, market="US", lang="en", rating=rating_a,
                version=ver_a, created_at=f"2026-11-{(i % 28) + 1:02d}T12:00:00+00:00",
                author_hash=hash_pii(rid_a), body=f"Sample review {i} paywall crash",
                full_text=f"Sample review {i} paywall crash",
                reply_content=replied, replied_at="2026-11-29T12:00:00+00:00" if replied else None,
                reply_latency_hours=lat,
            )
        )
        cat_a = "pricing_paywall" if i < 40 else "stability_performance"
        sub_a = "free_to_pro_paywall" if i < 40 else "export_crash"
        exts.append(
            ExtractionResult(
                record_id=rid_a, matchup_id="m_test", model_backend="test",
                category=cat_a, sub_issue=sub_a, severity="high",
                lifecycle_stage="paywall_checkout", sentiment="negative",
                verbatim_quote="paywall crash", l1_verified=1, confidence=0.9,
            )
        )

    for i in range(60):
        rid_b = f"r-b-{i}"
        rating_b = 2 if i < 10 else (3 if i < 20 else 5)
        recs.append(
            UnifiedRecord(
                record_id=rid_b, matchup_id="m_test", brand_id="brand_b", app_name="AppB",
                source="apple_rss", source_compliance_tier="public_store_unauthenticated_feed",
                source_record_id=rid_b, market="US", lang="en", rating=rating_b,
                version="2.0.0",  # single version -> NOT eligible for version diff
                created_at=f"2026-12-{(i % 20) + 1:02d}T12:00:00+00:00",
                author_hash=hash_pii(rid_b), body=f"Good app {i}",
                full_text=f"Good app {i}",
            )
        )
        cat_b = "praise_strength" if i < 45 else "pricing_paywall"
        sub_b = "positive_workflow" if i < 45 else "free_to_pro_paywall"
        exts.append(
            ExtractionResult(
                record_id=rid_b, matchup_id="m_test", model_backend="test",
                category=cat_b, sub_issue=sub_b, severity="low",
                lifecycle_stage="core_usage", sentiment="positive",
                verbatim_quote="Good app", l1_verified=1, confidence=0.9,
            )
        )

    upsert_records(conn, recs)
    upsert_extractions(conn, exts)

    duck = load_sqlite_into_duckdb(conn, "m_test")
    health = {h.brand_id: h for h in compute_data_health(duck, "m_test")}
    assert health["brand_a"].can_run_version_diff is True
    assert health["brand_b"].can_run_version_diff is False

    jc = compute_j_curve(duck, "m_test")
    assert jc["overall"]["total_rated"] == 120
    assert jc["by_brand"]["brand_a"]["rational_pain_count"] == 25  # 15 two-star + 10 three-star

    audit = compute_play_reply_audit(duck, "m_test")
    assert audit["available"] is True
    assert audit["overall"]["total"] == 60
    assert audit["overall"]["replied"] == 42
    assert audit["overall"]["reply_rate"] == pytest.approx(0.7, abs=1e-4)
    assert audit["overall"]["median_latency_hours"] is not None
    assert audit["overall"]["p90_latency_hours"] is not None

    diffs = compute_category_diffs(duck, "m_test", "brand_id", "brand_a", "brand_b", "BRD")
    paywall = next(e for e in diffs["categories"] if e.dimension == "pricing_paywall")
    assert paywall.significant is True
    assert paywall.delta_pp > 30.0
    assert paywall.stat_id.startswith("STAT-BRD-CAT-")
    assert "records" in paywall.sql_provenance

    bundle = build_matchup_stats_bundle(conn, "m_test")
    assert bundle["l1_pass_rate"] == 1.0
    assert len(bundle["corpus_sha256"]) == 64


def test_small_sample_underpowered_guard() -> None:
    conn = init_db(":memory:")
    recs = []
    exts = []
    for i in range(12):
        for bid in ("a", "b"):
            rid = f"{bid}-{i}"
            recs.append(
                UnifiedRecord(
                    record_id=rid, matchup_id="small", brand_id=bid, app_name="X",
                    source="apple_rss", source_compliance_tier="public_store_unauthenticated_feed",
                    source_record_id=rid, market="US", lang="en", rating=1,
                    author_hash=hash_pii(rid), body="bug", full_text="bug",
                )
            )
            exts.append(
                ExtractionResult(
                    record_id=rid, matchup_id="small", model_backend="test",
                    category="stability_performance", sub_issue="export_crash",
                    severity="high", lifecycle_stage="core_usage", sentiment="negative",
                    verbatim_quote="bug", l1_verified=1, confidence=0.8,
                )
            )
    upsert_records(conn, recs)
    upsert_extractions(conn, exts)
    duck = load_sqlite_into_duckdb(conn, "small")
    diffs = compute_category_diffs(duck, "small", "brand_id", "a", "b", "SM")
    for e in diffs["categories"]:
        assert e.underpowered is True
        assert e.significant is False
        assert e.q_value is None


def test_beeswarm_coords_deterministic_and_collision_free() -> None:
    pts = [
        {"record_id": f"rec-{i}", "lane": "v1.0" if i < 20 else "v2.0", "rating": (i % 5) + 1}
        for i in range(40)
    ]
    c1 = compute_beeswarm_coords(pts, radius=0.015, y_spread=0.40)
    c2 = compute_beeswarm_coords(pts, radius=0.015, y_spread=0.40)
    assert c1 == c2, "Beeswarm coords must be strictly deterministic"
    assert len(c1) == 40

    # Check minimum pairwise distance within each lane >= 2 * radius (allow tiny rounding eps)
    min_dist = 2 * 0.015 - 1e-4
    by_lane: dict[int, list[tuple[float, float]]] = {}
    for item in c1:
        by_lane.setdefault(item["lane_idx"], []).append((item["bx"], item["by"]))
    for lane_idx, coords in by_lane.items():
        for i in range(len(coords)):
            for j in range(i + 1, len(coords)):
                d = math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])
                assert d >= min_dist, f"Overlap in lane {lane_idx}: d={d} < {min_dist}"


def test_byod_primary_diff_compares_sprints_not_channels() -> None:
    conn = init_db(":memory:")
    recs = []
    exts = []
    for i in range(80):
        rid = f"byod-{i}"
        sprint = "v4.1.0" if i < 40 else "v4.2.0"
        channel = "merchant_portal" if i % 2 == 0 else "pos_hotline"
        is_delay = (sprint == "v4.2.0" and i < 70) or (sprint == "v4.1.0" and i < 6)
        cat = "customer_support_trust" if is_delay else "praise_strength"
        sub = "merchant_settlement_delay" if is_delay else "positive_workflow"
        recs.append(
            UnifiedRecord(
                record_id=rid, matchup_id="byod_internal_tickets", brand_id=channel,
                app_name="MerchantSupportPortal", source="byod_csv",
                source_compliance_tier="enterprise_byod_csv", source_record_id=rid,
                market="CN-SH", lang="zh", rating=1 if is_delay else 5,
                version=sprint, author_hash=hash_pii(rid), body="ticket", full_text="ticket",
            )
        )
        exts.append(
            ExtractionResult(
                record_id=rid, matchup_id="byod_internal_tickets", model_backend="test",
                category=cat, sub_issue=sub, severity="high" if is_delay else "low",
                lifecycle_stage="support_aftersales", sentiment="negative" if is_delay else "positive",
                verbatim_quote="ticket", l1_verified=1, confidence=0.9,
            )
        )
    upsert_records(conn, recs)
    upsert_extractions(conn, exts)
    bundle = build_matchup_stats_bundle(conn, "byod_internal_tickets")
    cats = bundle["primary_brand_diffs"]["categories"]
    assert cats
    assert cats[0]["stat_id"].startswith("STAT-SPR-CAT-")
    assert cats[0]["extra"]["val_a"] == "v4.2.0"
    assert cats[0]["extra"]["val_b"] == "v4.1.0"
    assert any(c["significant"] for c in cats)
    assert bundle["significant_diffs_count_all"] >= sum(1 for c in cats if c["significant"])


def test_play_reply_rate_z_tests_and_version_cohort_diff() -> None:
    conn = init_db(":memory:")
    recs = []
    exts = []
    # 3 brands on Play: capcut (low reply), filmora (high reply), wink_benchmark (low reply)
    specs = [("capcut", 60, 2), ("filmora", 60, 48), ("wink_benchmark", 40, 2)]
    for brand, total, replied_n in specs:
        for i in range(total):
            rid = f"{brand}-{i}"
            ver = "1.0.0" if i < total // 2 else "2.0.0"
            rating = (1 if i % 4 != 0 else 5) if ver == "2.0.0" and brand == "capcut" else (5 if i % 3 != 0 else 2)
            replied = "ok" if i < replied_n else None
            recs.append(
                UnifiedRecord(
                    record_id=rid, matchup_id="capcut_vs_filmora", brand_id=brand,
                    app_name=brand, source="google_play",
                    source_compliance_tier="public_store_unauthenticated_feed",
                    source_record_id=rid, market="US", lang="en", rating=rating,
                    version=ver, author_hash=hash_pii(rid), body="paywall", full_text="paywall",
                    reply_content=replied,
                )
            )
            exts.append(
                ExtractionResult(
                    record_id=rid, matchup_id="capcut_vs_filmora", model_backend="test",
                    category="pricing_paywall" if (ver == "2.0.0" and brand == "capcut" and i < 55) else "praise_strength",
                    sub_issue="free_to_pro_paywall" if (ver == "2.0.0" and brand == "capcut" and i < 55) else "positive_workflow",
                    severity="high", lifecycle_stage="paywall_checkout",
                    sentiment="negative", verbatim_quote="paywall", l1_verified=1, confidence=0.9,
                )
            )
    upsert_records(conn, recs)
    upsert_extractions(conn, exts)
    duck = load_sqlite_into_duckdb(conn, "capcut_vs_filmora")
    audit = compute_play_reply_audit(duck, "capcut_vs_filmora")
    rep = compute_play_reply_rate_diffs("capcut_vs_filmora", audit)
    assert [e.stat_id for e in rep] == ["STAT-REP-001", "STAT-REP-002"]
    assert rep[0].significant is True  # capcut vs filmora
    assert rep[1].significant is True  # filmora vs wink_benchmark

    ver_diffs = compute_version_cohort_diffs(duck, "capcut_vs_filmora")
    assert ver_diffs and ver_diffs[0].stat_id == "STAT-VER-001"
    assert any(e.dimension == "capcut:low_1_2_share" and e.significant for e in ver_diffs)
    assert any(e.dimension == "capcut:pricing_paywall_share" and e.significant for e in ver_diffs)

    bundle = build_matchup_stats_bundle(conn, "capcut_vs_filmora")
    assert len(bundle["play_reply_diffs"]) == 2
    assert len(bundle["version_cohort_diffs"]) >= 2
    assert bundle["significant_diffs_count_all"] >= 4

