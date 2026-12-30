"""Comprehensive unit tests for routing, pluggable backends, L1/stat verifier, tickets, and evaluation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from shipdiff import db, evaluate, router, schemas, taxonomy, tickets, verifier
from shipdiff.backends import codex_cli, openai_batch, swarm_batches


def _make_sample_record(
    record_id: str,
    matchup_id: str = "capcut_vs_filmora",
    brand_id: str = "capcut",
    app_name: str = "CapCut",
    source: str = "google_play",
    market: str = "us",
    lang: str = "en",
    rating: int | None = 1,
    version: str = "12.0.0",
    created_at: str = "2026-12-01T10:00:00+00:00",
    full_text: str = "Export crashes every time after update.",
    thumbs_up: int = 3,
    reply_content: str | None = None,
) -> dict:
    return {
        "record_id": record_id,
        "matchup_id": matchup_id,
        "brand_id": brand_id,
        "app_name": app_name,
        "source": source,
        "source_compliance_tier": "public_store_unofficial",
        "source_record_id": record_id,
        "market": market,
        "lang": lang,
        "rating": rating,
        "version": version,
        "created_at": created_at,
        "author_hash": schemas.hash_pii(f"author-{record_id}"),
        "title": "",
        "body": full_text,
        "full_text": full_text,
        "thumbs_up": thumbs_up,
        "reply_content": reply_content,
        "replied_at": None,
        "reply_latency_hours": None,
        "extra_json": "{}",
    }


def _valid_payload(record_id: str, quote: str, category: str = "stability_performance", sub_issue: str = "export_crash") -> dict:
    return {
        "record_id": record_id,
        "category": category,
        "sub_issue": sub_issue,
        "severity": "high",
        "lifecycle_stage": "post_update_regression",
        "sentiment": "negative",
        "verbatim_quote": quote,
        "summary_zh": "更新后导出频繁闪退。",
        "summary_en": "Export crashes repeatedly after updating.",
        "confidence": 0.92,
        "is_ironic_or_implicit": False,
    }


# ---------------------------------------------------------------------------
# 1. Router tests
# ---------------------------------------------------------------------------
def test_router_filters_short_5star_praise_and_caps_with_diversity() -> None:
    recs = [
        _make_sample_record("p1", rating=5, full_text="Good app!"),
        _make_sample_record("p2", rating=5, full_text="好用👍"),
        _make_sample_record("p3", rating=5, full_text="不错"),
        _make_sample_record("p4", rating=5, full_text="Super smooth 4K timeline editing experience across devices."),
        _make_sample_record("p5", rating=5, full_text="Works nicely.", reply_content="Thanks for the feedback!"),
        _make_sample_record("n1", rating=1, market="us", brand_id="capcut", full_text="App crashes on export constantly."),
        _make_sample_record("n2", rating=2, market="de", brand_id="filmora", full_text="Absturz beim Export nach Update."),
        _make_sample_record("n3", rating=3, market="jp", brand_id="capcut", full_text="無料機能が減って有料になった。"),
        _make_sample_record("n4", rating=1, market="us", brand_id="filmora", full_text="Charged twice for annual subscription."),
        _make_sample_record("e1", rating=4, full_text="   "),
    ]
    decisions, counts = router.route_records(recs, matchup_id="capcut_vs_filmora", target_cap=5, min_4_5_share=0.20)
    by_id = {d.record_id: d for d in decisions}

    assert by_id["p1"].selected == 0 and by_id["p1"].tier == "excluded_short_praise"
    assert by_id["p2"].selected == 0 and by_id["p2"].tier == "excluded_short_praise"
    assert by_id["p3"].selected == 0 and by_id["p3"].tier == "excluded_short_praise"
    assert by_id["e1"].selected == 0 and by_id["e1"].tier == "excluded_empty"
    assert counts["total_selected"] == 5
    # High-signal 1-3★ across diverse markets/brands must be selected
    assert sum(by_id[k].selected for k in ("n1", "n2", "n3", "n4")) == 4
    # Replied/longer 4-5★ fills remaining reserved budget
    assert by_id["p5"].selected == 1 or by_id["p4"].selected == 1


def test_router_byod_selects_all_non_empty() -> None:
    recs = [
        _make_sample_record("b1", matchup_id="byod_internal_tickets", rating=5, full_text="好用"),
        _make_sample_record("b2", matchup_id="byod_internal_tickets", rating=1, full_text="结算延迟超过48小时"),
    ]
    decisions, counts = router.route_records(recs, matchup_id="byod_internal_tickets")
    assert counts["total_selected"] == 2
    assert all(d.selected == 1 for d in decisions)


# ---------------------------------------------------------------------------
# 2. Verifier L1 + Emoji UTF-16 + [#STAT_ID] tests
# ---------------------------------------------------------------------------
def test_verifier_l1_enum_hallucination_and_emoji_utf16() -> None:
    text = "😡🔥 更新后一直闪退💀 export crash immediately!"
    quote = "更新后一直闪退💀"
    res = verifier.verify_extraction(text, _valid_payload("r1", quote))
    assert res.ok is True
    assert res.quote_start_utf16 is not None and res.quote_end_utf16 is not None
    # Verify exact UTF-16 slice (leading two astral emojis = 4 UTF-16 code units!)
    assert res.quote_start_utf16 == 5  # "😡"(2) + "🔥"(2) + " "(1)
    verifier.assert_utf16_roundtrip(text, quote, res.quote_start_utf16, res.quote_end_utf16)

    # Bad enum rejected
    bad_enum = _valid_payload("r1", quote, category="made_up_topic")
    assert verifier.verify_extraction(text, bad_enum).ok is False

    # Hallucinated quote rejected with repair hint
    bad_quote = _valid_payload("r1", "updated app keeps crashing nonstop")
    bad_res = verifier.verify_extraction(text, bad_quote)
    assert bad_res.ok is False
    assert bad_res.repair_hint is not None

    # [#STAT_ID] binding validation (underscore and hyphen IDs)
    stats_reg = {
        "STAT_CAT_01": {"stat_id": "STAT_CAT_01"},
        "STAT-REP-001": {"stat_id": "STAT-REP-001"},
        "STAT-VER-001": {"stat_id": "STAT-VER-001"},
    }
    missing = verifier.verify_stat_bindings(
        "Issue [#STAT_CAT_01], reply [#STAT-REP-001], ver [#STAT-VER-001], phantom [#STAT_GHOST_99] & [#STAT-BAD-99].",
        stats_reg,
    )
    assert missing == ["STAT_GHOST_99", "STAT-BAD-99"]


# ---------------------------------------------------------------------------
# 3. Swarm Mode A batch export/ingest/repair & L2 audit tests
# ---------------------------------------------------------------------------
def test_swarm_batches_export_ingest_repair_and_l2(tmp_path: Path) -> None:
    db_path = tmp_path / "test.sqlite"
    conn = db.init_db(db_path)
    recs = [
        _make_sample_record("s1", full_text="😡 导出一直闪退无法保存"),
        _make_sample_record("s2", full_text="After update paywall blocked 1080p export."),
        _make_sample_record("s3", full_text="Great job breaking bluetooth pairing again!"),
    ]
    db.upsert_records(conn, recs)
    conn.close()

    router.route_matchup_in_db("capcut_vs_filmora", db_path=db_path, select_all=True)

    batch_dir = tmp_path / "batches_in"
    exp = swarm_batches.prepare_batches(
        "capcut_vs_filmora", batch_size=2, out_dir=batch_dir, db_path=db_path
    )
    assert exp["records_exported"] == 3
    assert exp["num_batches"] == 2
    assert (batch_dir / "SCHEMA_INSTRUCTIONS.md").exists()

    # Simulate worker outputs: s1 valid (with Emoji offset), s2 hallucinated quote, s3 valid
    out_dir = tmp_path / "batches_out"
    out_dir.mkdir()
    (out_dir / "out_0001.jsonl").write_text(
        "\n".join(
            [
                json.dumps(_valid_payload("s1", "导出一直闪退")),
                json.dumps(_valid_payload("s2", "hallucinated non-existent quote")),
                json.dumps(
                    _valid_payload(
                        "s3",
                        "breaking bluetooth pairing",
                        category="connectivity_hardware",
                        sub_issue="bluetooth_disconnect",
                    )
                ),
            ]
        ),
        encoding="utf-8",
    )

    ing = swarm_batches.ingest_batches("capcut_vs_filmora", out_dir, db_path=db_path)
    assert ing["l1_passed"] == 2
    assert ing["l1_failed"] == 1
    assert ing["repair_queue_path"] is not None
    repair_lines = Path(ing["repair_queue_path"]).read_text(encoding="utf-8").splitlines()
    assert len(repair_lines) == 1
    assert json.loads(repair_lines[0])["record_id"] == "s2"

    # Prepare L2 audit (100% cited + sample)
    l2_in = tmp_path / "l2_in"
    l2_prep = swarm_batches.prepare_l2_audit_batches(
        "capcut_vs_filmora", out_dir=l2_in, sample_frac=0.5, cited_ids=["s1"], db_path=db_path
    )
    assert l2_prep["cited_included"] == 1
    assert l2_prep["total_exported"] >= 1

    # Ingest L2 verdicts -> AMBIGUOUS_ABSTAIN flips s3 to ABSTAIN
    l2_out = tmp_path / "l2_out"
    l2_out.mkdir()
    (l2_out / "l2_res.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"record_id": "s1", "l2_verdict": "SUPPORTED", "l2_note": "Exact match"}),
                json.dumps({"record_id": "s3", "l2_verdict": "AMBIGUOUS_ABSTAIN", "l2_note": "Sarcastic ambiguity"}),
            ]
        ),
        encoding="utf-8",
    )
    l2_ing = swarm_batches.ingest_l2_audit("capcut_vs_filmora", l2_out, db_path=db_path)
    assert l2_ing["flipped_to_abstain"] == 1

    conn = db.get_connection(db_path)
    row_s3 = conn.execute("SELECT category, sub_issue, l2_audited, l2_verdict FROM extractions WHERE record_id = 's3'").fetchone()
    conn.close()
    assert row_s3["category"] == "ABSTAIN"
    assert row_s3["sub_issue"] == "abstain_ambiguous"
    assert row_s3["l2_audited"] == 1


# ---------------------------------------------------------------------------
# 4. OpenAI Batch API backend tests
# ---------------------------------------------------------------------------
def test_openai_batch_jsonl_generation_and_parsing(tmp_path: Path) -> None:
    recs = [_make_sample_record("oa1", full_text="Free feature moved behind paywall.")]
    req_path = tmp_path / "requests.jsonl"
    n = openai_batch.write_openai_batch_jsonl(recs, req_path, model="gpt-4.1-mini")
    assert n == 1

    req = json.loads(req_path.read_text(encoding="utf-8").strip())
    assert req["custom_id"] == "shipdiff:oa1"
    rf = req["body"]["response_format"]
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["schema"]["additionalProperties"] is False
    assert set(rf["json_schema"]["schema"]["properties"]["category"]["enum"]) == set(taxonomy.CATEGORIES)

    # Response parsing (valid + error line)
    good_payload = _valid_payload("oa1", "moved behind paywall", "pricing_paywall", "free_to_pro_paywall")
    resp_path = tmp_path / "responses.jsonl"
    resp_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "custom_id": "shipdiff:oa1",
                        "response": {
                            "status_code": 200,
                            "body": {
                                "choices": [{"message": {"content": json.dumps(good_payload)}}]
                            },
                        },
                    }
                ),
                json.dumps(
                    {
                        "custom_id": "shipdiff:oa2",
                        "error": {"message": "rate limit"},
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )
    parsed, errors = openai_batch.parse_openai_batch_response_jsonl(resp_path)
    assert len(parsed) == 1 and parsed[0]["record_id"] == "oa1"
    assert len(errors) == 1


# ---------------------------------------------------------------------------
# 5. Codex CLI backend tests (rate limit & mocked subprocess)
# ---------------------------------------------------------------------------
def test_codex_cli_rate_limit_and_mocked_subprocess() -> None:
    sleeps: list[float] = []
    now_box = [100.0]

    def fake_clock() -> float:
        return now_box[0]

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        now_box[0] += sec

    def fake_run(cmd, **kwargs):
        payload = _valid_payload("cx1", "Export crashes")
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=f"```json\n{json.dumps(payload)}\n```",
            stderr="",
        )

    runner = codex_cli.CodexCLIRunner(
        config=codex_cli.RateLimitConfig(max_calls=2, min_interval_sec=2.0, timeout_sec=10.0),
        runner_fn=fake_run,
        clock_fn=fake_clock,
        sleep_fn=fake_sleep,
    )
    rec = _make_sample_record("cx1", full_text="Export crashes every time.")
    p1 = runner.extract_record(rec)
    p2 = runner.extract_record(rec)
    assert p1["record_id"] == "cx1" and p2["record_id"] == "cx1"
    assert sleeps == [2.0]

    with pytest.raises(codex_cli.RateLimitExceeded):
        runner.extract_record(rec)


# ---------------------------------------------------------------------------
# 6. Ticket compiler tests
# ---------------------------------------------------------------------------
def test_tickets_wireframe_patch_and_neutral_copy() -> None:
    stats_reg = {
        "STAT_CAT_STAB": {"stat_id": "STAT_CAT_STAB"},
        "STAT_CAT_PRICE": {"stat_id": "STAT_CAT_PRICE"},
        "STAT_CAT_SUP": {"stat_id": "STAT_CAT_SUP"},
    }
    cat_diffs = [
        {"stat_id": "STAT_CAT_STAB", "category": "stability_performance", "category_label_en": "Stability", "delta_pp": 12.4, "q_value": 0.002, "is_significant": True, "underpowered": False},
        {"stat_id": "STAT_CAT_PRICE", "category": "pricing_paywall", "category_label_en": "Pricing & Paywall", "delta_pp": 9.1, "q_value": 0.014, "is_significant": True, "underpowered": False},
        {"stat_id": "STAT_CAT_SUP", "category": "customer_support_trust", "category_label_en": "Support & Trust", "delta_pp": 3.0, "q_value": 0.21, "is_significant": False, "underpowered": False},
    ]
    extracted = [
        {**_make_sample_record("e1"), "category": "stability_performance", "sub_issue": "export_crash", "severity": "critical", "l1_verified": 1, "l2_audited": 1, "l2_verdict": "SUPPORTED"},
        {**_make_sample_record("e2"), "category": "pricing_paywall", "sub_issue": "free_to_pro_paywall", "severity": "high", "l1_verified": 1},
    ]
    audit = {"available": True, "overall_reply_rate": 0.62, "median_latency_hours": 14.2, "p90_latency_hours": 72.5, "unreplied_1_2_count": 41}

    out = tickets.compile_tickets(
        "capcut_vs_filmora",
        "Mobile Video Editor A vs. Editor B",
        "CapCut vs. Filmora",
        stats_reg,
        cat_diffs,
        audit,
        extracted,
    )
    assert len(out) == 4
    by_team = {t["team"]: t for t in out}
    assert "wireframe_patch" in by_team["conversion_paywall"]
    wf = by_team["conversion_paywall"]["wireframe_patch"]
    assert "before" in wf and "after" in wf and "RevenueCat" in wf["citation"]

    # Every [#STAT_...] token resolves in stats_reg
    for t in out:
        assert verifier.verify_stat_bindings(t["summary_neutral"], stats_reg) == []
        assert verifier.verify_stat_bindings(t["markdown_neutral"], stats_reg) == []
        tickets.assert_no_attack_slang(t["markdown_neutral"])
        tickets.assert_no_attack_slang(t["markdown_real"])


# ---------------------------------------------------------------------------
# 7. Evaluator tests (ablation metrics, drift, Kappa, confusion matrix, ROI)
# ---------------------------------------------------------------------------
def test_evaluate_ablation_metrics_and_baseline() -> None:
    gold = [
        {"record_id": "g1", "matchup_id": "m1", "market": "us", "lang": "en", "rating": 1, "full_text": "Export crash every time!", "gold_category": "stability_performance", "gold_is_ironic_or_implicit": False},
        {"record_id": "g2", "matchup_id": "m1", "market": "us", "lang": "en", "rating": 5, "full_text": "Great job breaking bluetooth pairing again!", "gold_category": "connectivity_hardware", "gold_is_ironic_or_implicit": True},
        {"record_id": "g3", "matchup_id": "m1", "market": "cn", "lang": "zh", "rating": 2, "full_text": "免费功能全部变成收费会员了", "gold_category": "pricing_paywall", "gold_is_ironic_or_implicit": False},
        {"record_id": "g4", "matchup_id": "m1", "market": "us", "lang": "en", "rating": 3, "full_text": "hmm", "gold_category": "ABSTAIN", "gold_is_ironic_or_implicit": False},
    ]
    regex_preds = evaluate.run_regex_tfidf_baseline(gold)
    assert len(regex_preds) == 4

    zeroshot_preds = [
        {"record_id": "g1", "category": "export_problems_custom", "verbatim_quote": "app crashes constantly"},  # drift + ghost quote
        {"record_id": "g2", "category": "praise_strength", "verbatim_quote": "Great job"},
        {"record_id": "g3", "category": "pricing_paywall", "verbatim_quote": "变成收费会员"},
        {"record_id": "g4", "category": "other_non_actionable", "verbatim_quote": "hmm"},
    ]
    shipdiff_preds = [
        {"record_id": "g1", "category": "stability_performance", "verbatim_quote": "Export crash"},
        {"record_id": "g2", "category": "connectivity_hardware", "verbatim_quote": "breaking bluetooth pairing"},
        {"record_id": "g3", "category": "pricing_paywall", "verbatim_quote": "变成收费会员"},
        {"record_id": "g4", "category": "ABSTAIN", "verbatim_quote": "hmm"},
    ]

    metrics = evaluate.compute_ablation_metrics(
        gold,
        {
            "regex_tfidf": regex_preds,
            "zeroshot_llm": zeroshot_preds,
            "shipdiff_pipeline": shipdiff_preds,
        },
    )
    by_sys = {s["id"]: s for s in metrics["systems"]}
    assert by_sys["shipdiff_pipeline"]["macro_f1"] == 1.0
    assert by_sys["shipdiff_pipeline"]["cohens_kappa"] == 1.0
    assert by_sys["shipdiff_pipeline"]["l1_quote_grounding_rate"] == 1.0
    assert by_sys["shipdiff_pipeline"]["topic_drift_rate"] == 0.0
    assert by_sys["shipdiff_pipeline"]["implicit_irony_recall"] == 1.0
    assert by_sys["zeroshot_llm"]["topic_drift_rate"] == 0.25
    assert by_sys["zeroshot_llm"]["l1_quote_grounding_rate"] == 0.75
    assert len(metrics["confusion_matrix"]["matrix"]) == len(taxonomy.CATEGORIES)

    roi = evaluate.build_roi_ledger()
    assert [c["id"] for c in roi["columns"]] == ["manual_2019", "adhoc_ai_2026", "shipdiff_pipeline"]
    assert roi["columns"][2]["total_hours"] == 2.5


# ---------------------------------------------------------------------------
# 8. End-to-end Compiler + DuckDB + UTF-16 + [#STAT_ID] verification test
# ---------------------------------------------------------------------------
def test_compiler_end_to_end_with_duckdb(tmp_path: Path) -> None:
    from shipdiff import compiler

    db_path = tmp_path / "compile.sqlite"
    out_dir = tmp_path / "web_data"
    conn = db.init_db(db_path)
    recs = []
    exts = []
    for i in range(35):
        rid = f"c_{i:03d}"
        text = "😡 Export crash after update!" if i % 2 == 0 else "Love this smooth workflow."
        quote = "😡 Export crash" if i % 2 == 0 else "smooth workflow"
        cat = "stability_performance" if i % 2 == 0 else "praise_strength"
        sub = "export_crash" if i % 2 == 0 else "positive_workflow"
        brand = "capcut" if i < 20 else "filmora"
        recs.append(_make_sample_record(rid, brand_id=brand, app_name=brand.title(), rating=1 if i % 2 == 0 else 5, full_text=text))
        res = verifier.verify_extraction(text, _valid_payload(rid, quote, category=cat, sub_issue=sub))
        assert res.ok
        exts.append(
            {
                "record_id": rid,
                "matchup_id": "capcut_vs_filmora",
                "model_backend": "test",
                "taxonomy_version": taxonomy.TAXONOMY_VERSION,
                "category": cat,
                "sub_issue": sub,
                "severity": "high" if i % 2 == 0 else "low",
                "lifecycle_stage": "post_update_regression" if i % 2 == 0 else "core_usage",
                "sentiment": "negative" if i % 2 == 0 else "positive",
                "verbatim_quote": quote,
                "quote_start_py": res.quote_start_py,
                "quote_end_py": res.quote_end_py,
                "quote_start_utf16": res.quote_start_utf16,
                "quote_end_utf16": res.quote_end_utf16,
                "summary_zh": "测试摘要",
                "summary_en": "Test summary",
                "confidence": 0.9,
                "is_ironic_or_implicit": 0,
                "l1_verified": 1,
                "l2_audited": 1 if i < 5 else 0,
                "l2_verdict": "SUPPORTED" if i < 5 else None,
            }
        )
    db.upsert_records(conn, recs)
    db.upsert_extractions(conn, exts)
    conn.close()

    manifest = compiler.compile_all(db_path=db_path, out_dir=out_dir, matchup_ids=["capcut_vs_filmora"])
    assert manifest["taxonomy_version"] == taxonomy.TAXONOMY_VERSION
    assert (out_dir / "manifest.json").exists()
    summary = json.loads((out_dir / "capcut_vs_filmora" / "summary.json").read_text(encoding="utf-8"))
    evidence = json.loads((out_dir / "capcut_vs_filmora" / "evidence.json").read_text(encoding="utf-8"))
    assert summary["kpis"]["l1_verified_rate"] == 1.0
    assert len(summary["tickets"]) == 4
    assert len(evidence["records"]) == 35
    # Spot-check Emoji UTF-16 slice exactly like JS String.slice()
    ev0 = evidence["records"][0]
    verifier.assert_utf16_roundtrip(ev0["full_text"], ev0["verbatim_quote"], ev0["quote_start_utf16"], ev0["quote_end_utf16"])


# ---------------------------------------------------------------------------
# 9. V2 Hard-Bug Zeroing & Bilingual Executive Compiler Tests
# ---------------------------------------------------------------------------
def test_v2_hero_excludes_noise_praise_abstain_and_negative_badges() -> None:
    from shipdiff import compiler

    cat_diffs = [
        {
            "stat_id": "STAT-BRD-CAT-008",
            "category": "other_non_actionable",
            "category_label_zh": "非可执行噪音",
            "category_label_en": "Non-Actionable / Noise",
            "group_a": "dji",
            "group_b": "insta360",
            "rate_a": 0.22,
            "rate_b": 0.004,
            "delta_pp": 21.6,
            "q_value": 0.0,
            "is_significant": True,
            "underpowered": False,
        },
        {
            "stat_id": "STAT-BRD-CAT-007",
            "category": "praise_strength",
            "category_label_zh": "正向口碑与亮点",
            "category_label_en": "Praise & Strengths",
            "group_a": "dji",
            "group_b": "insta360",
            "rate_a": 0.08,
            "rate_b": 0.25,
            "delta_pp": -17.0,
            "q_value": 0.0,
            "is_significant": True,
            "underpowered": False,
        },
        {
            "stat_id": "STAT-BRD-CAT-009",
            "category": "ABSTAIN",
            "category_label_zh": "拒答/待人工复核",
            "category_label_en": "ABSTAIN / Ambiguous",
            "group_a": "dji",
            "group_b": "insta360",
            "rate_a": 0.19,
            "rate_b": 0.01,
            "delta_pp": 18.0,
            "q_value": 0.0,
            "is_significant": True,
            "underpowered": False,
        },
        {
            "stat_id": "STAT-BRD-CAT-004",
            "category": "ux_workflow",
            "category_label_zh": "交互与工作流",
            "category_label_en": "UX & Workflow",
            "group_a": "dji",
            "group_b": "insta360",
            "rate_a": 0.057,
            "rate_b": 0.217,
            "delta_pp": -15.9,
            "q_value": 0.0,
            "is_significant": True,
            "underpowered": False,
        },
    ]
    extracted = [
        {**_make_sample_record("u5", rating=5, brand_id="dji", full_text="5 star praise UX!"), "category": "ux_workflow", "sub_issue": "ui_regression", "severity": "low", "verbatim_quote": "5 star praise", "l1_verified": True},
        {**_make_sample_record("u1", rating=1, brand_id="dji", full_text="Confusing menu after update."), "category": "ux_workflow", "sub_issue": "ui_regression", "severity": "high", "verbatim_quote": "Confusing menu", "l1_verified": True},
        {**_make_sample_record("u2", rating=2, brand_id="insta360", full_text="Hard to find export button."), "category": "ux_workflow", "sub_issue": "ui_regression", "severity": "medium", "verbatim_quote": "Hard to find", "l1_verified": True},
    ]
    verdicts = compiler._build_verdicts(
        "dji_vs_insta360",
        "Aerial Imaging App A vs. Action Camera App B",
        "航拍生态 A 对比 全景生态 B",
        "DJI vs. Insta360",
        "DJI 对比 Insta360",
        cat_diffs,
        {"rational_pain_2_3_count": 1, "rational_pain_2_3_share": 0.33},
        {"available": False},
        extracted,
        stats_registry={d["stat_id"]: d for d in cat_diffs},
    )
    hero = verdicts[0]
    assert hero["is_hero"] is True
    assert all(v["is_hero"] is False for v in verdicts[1:])
    assert hero["stat_refs"] == ["STAT-BRD-CAT-004"]
    assert "Noise" not in hero["title_neutral_en"]
    assert "低 15.9 个百分点" in hero["direction_zh"]
    # Negative verdict badges must NEVER contain 4-5★ reviews
    assert all((b["rating"] is None or b["rating"] <= 3) for b in hero["evidence_badges"])
    assert all(not b["label"].startswith("#") for b in hero["evidence_badges"])


def test_v2_capcut_promotes_significant_reply_rate_gap_as_hero() -> None:
    from shipdiff import compiler

    cat_diffs = [
        {
            "stat_id": "STAT-BRD-CAT-003",
            "category": "pricing_paywall",
            "category_label_zh": "定价与付费墙",
            "category_label_en": "Pricing & Paywall",
            "group_a": "capcut",
            "group_b": "filmora",
            "rate_a": 0.412,
            "rate_b": 0.412,
            "delta_pp": 0.0,
            "q_value": 0.99,
            "is_significant": False,
            "underpowered": False,
        }
    ]
    play_reply_diffs = [
        {
            "stat_id": "STAT-REP-001",
            "rate_a": 0.018,
            "rate_b": 0.796,
            "delta_pp": -77.8,
            "q_value": 0.0,
            "significant": True,
            "extra": {"val_a": "capcut", "val_b": "filmora"},
        }
    ]
    ver_diffs = [
        {
            "stat_id": "STAT-VER-001",
            "rate_a": 0.502,
            "rate_b": 0.576,
            "delta_pp": -7.3,
            "q_value": 0.0056,
            "significant": True,
            "extra": {"brand_id": "capcut"},
        }
    ]
    extracted = [
        {**_make_sample_record("c1", rating=1, brand_id="capcut", full_text="No reply from support for weeks."), "category": "customer_support_trust", "sub_issue": "support_unresponsive", "severity": "high", "verbatim_quote": "No reply from support", "l1_verified": True},
        {**_make_sample_record("c5", rating=5, brand_id="capcut", full_text="Best video editor ever!"), "category": "praise_strength", "sub_issue": "positive_workflow", "severity": "low", "verbatim_quote": "Best video editor", "l1_verified": True},
    ]
    reg = {"STAT-BRD-CAT-003": cat_diffs[0], "STAT-REP-001": play_reply_diffs[0], "STAT-VER-001": ver_diffs[0]}
    verdicts = compiler._build_verdicts(
        "capcut_vs_filmora",
        "Editor A vs. Editor B",
        "剪辑应用 A 对比 剪辑应用 B",
        "CapCut vs. Filmora",
        "CapCut 对比 Filmora",
        cat_diffs,
        {"rational_pain_2_3_count": 0, "rational_pain_2_3_share": 0.0},
        {"available": True, "overall_reply_rate": 0.324, "median_latency_hours": 0.0, "unreplied_1_2_count": 1887},
        extracted,
        stats_registry=reg,
        play_reply_diffs=play_reply_diffs,
        version_cohort_diffs=ver_diffs,
    )
    assert verdicts[0]["is_hero"] is True
    assert verdicts[0]["stat_refs"] == ["STAT-REP-001"]
    assert "低 77.8 个百分点" in verdicts[0]["direction_zh"]
    assert any(v["stat_refs"] == ["STAT-VER-001"] and not v["is_hero"] for v in verdicts[1:])
    # Non-significant category parity card must never be critical red
    parity_cards = [v for v in verdicts if v["verdict_kind"] == "category_parity"]
    assert all(v["severity"] != "critical" for v in parity_cards)
    for v in verdicts:
        assert all((b["rating"] is None or b["rating"] <= 3) for b in v["evidence_badges"])


def test_v2_rd_ticket_decontamination_and_dynamic_scores() -> None:
    stats_reg = {
        "STAT-BRD-CAT-001": {"stat_id": "STAT-BRD-CAT-001", "is_significant": True},
        "STAT-BRD-CAT-002": {"stat_id": "STAT-BRD-CAT-002", "is_significant": False},
        "STAT-REP-001": {"stat_id": "STAT-REP-001", "is_significant": True},
    }
    cat_diffs_a = [
        {"stat_id": "STAT-BRD-CAT-002", "category": "stability_performance", "category_label_en": "Stability", "delta_pp": 4.5, "q_value": 0.126, "is_significant": False, "underpowered": False},
        {"stat_id": "STAT-BRD-CAT-001", "category": "pricing_paywall", "category_label_en": "Pricing", "delta_pp": 0.5, "q_value": 0.86, "is_significant": False, "underpowered": False},
    ]
    extracted_a = [
        {**_make_sample_record(f"pw{i}", rating=1, version="20.7.0", full_text="Paywall blocked export."), "category": "pricing_paywall", "sub_issue": "free_to_pro_paywall", "severity": "high", "verbatim_quote": "Paywall blocked export", "l1_verified": True}
        for i in range(10)
    ] + [
        {**_make_sample_record("rd1", rating=1, version="20.7.1", full_text="Export crash after update."), "category": "stability_performance", "sub_issue": "export_crash", "severity": "critical", "verbatim_quote": "Export crash", "l1_verified": True},
    ]
    t_a = tickets.compile_tickets(
        "capcut_vs_filmora", "Editor A vs B", "CapCut vs Filmora",
        stats_reg, cat_diffs_a,
        {"available": True, "overall_reply_rate": 0.32, "median_latency_hours": 1.0, "p90_latency_hours": 12.0, "unreplied_1_2_count": 1800},
        extracted_a,
    )
    rd_a = next(t for t in t_a if t["team"] == "rd_qa")
    assert "free_to_pro_paywall" not in rd_a["summary_neutral"]
    assert "付费墙" not in rd_a["summary_neutral_zh"]
    assert "Export Crash" in rd_a["summary_neutral"]
    assert rd_a["score_rationale_zh"] and rd_a["score_rationale_en"]
    assert len(rd_a["evidence_badges"]) >= 1
    assert "quote_preview" in rd_a["evidence_badges"][0]

    # Second matchup with high R&D share + version concentration + no reply audit
    cat_diffs_b = [
        {"stat_id": "STAT-BRD-CAT-001", "category": "connectivity_hardware", "category_label_en": "Connectivity", "delta_pp": -12.0, "q_value": 0.001, "is_significant": True, "underpowered": False},
    ]
    extracted_b = [
        {**_make_sample_record(f"hb{i}", rating=1, version="1.9.0", full_text="Bluetooth disconnect on pairing."), "category": "connectivity_hardware", "sub_issue": "bluetooth_disconnect", "severity": "critical", "verbatim_quote": "Bluetooth disconnect", "l1_verified": True}
        for i in range(12)
    ]
    t_b = tickets.compile_tickets(
        "anker_vs_ecoflow", "Hardware A vs B", "Anker vs EcoFlow",
        stats_reg, cat_diffs_b,
        {"available": False},
        extracted_b,
    )
    scores_a = {t["team"]: t["priority_score"] for t in t_a}
    scores_b = {t["team"]: t["priority_score"] for t in t_b}
    assert scores_a["rd_qa"] != scores_b["rd_qa"]
    assert scores_a["support_ops"] != scores_b["support_ops"]
    assert scores_a["conversion_paywall"] != scores_b["conversion_paywall"]


def test_v2_word_boundary_truncation_and_4_system_eval_and_sql_samples(tmp_path: Path) -> None:
    # German half-word guard
    de_text = "Gute App die ich oft gebrauchen kann aber es verbraucht zu viel Datenvolumen unterwegs"
    cut = tickets.truncate_at_boundary(de_text, max_chars=52)
    assert cut.endswith("…")
    assert "verbrauc" not in cut
    assert cut.startswith("Gute App")

    # 4-system canonical ordering + bilingual failure cases + harvested SQL samples
    gold = [
        {"record_id": "g1", "matchup_id": "m1", "market": "de", "lang": "de", "rating": 1, "full_text": de_text, "gold_category": "stability_performance", "gold_is_ironic_or_implicit": False},
        {"record_id": "g2", "matchup_id": "m1", "market": "us", "lang": "en", "rating": 5, "full_text": "Great job breaking bluetooth pairing again!", "gold_category": "connectivity_hardware", "gold_is_ironic_or_implicit": True},
    ]
    preds = {
        "shipdiff_pipeline": [
            {"record_id": "g1", "category": "pricing_paywall", "verbatim_quote": "Datenvolumen"},
            {"record_id": "g2", "category": "connectivity_hardware", "verbatim_quote": "breaking bluetooth pairing"},
        ],
        "zeroshot_constrained": [
            {"record_id": "g1", "category": "stability_performance", "verbatim_quote": "verbraucht"},
            {"record_id": "g2", "category": "connectivity_hardware", "verbatim_quote": "breaking bluetooth"},
        ],
        "zeroshot_llm": [
            {"record_id": "g1", "category": "custom_data_usage", "verbatim_quote": "uses lots"},
            {"record_id": "g2", "category": "praise", "verbatim_quote": "Great job"},
        ],
        "regex_tfidf": evaluate.run_regex_tfidf_baseline(gold),
    }
    res = evaluate.compute_ablation_metrics(gold, preds)
    assert [s["id"] for s in res["systems"]] == [
        "regex_tfidf",
        "zeroshot_llm",
        "zeroshot_constrained",
        "shipdiff_pipeline",
    ]
    for s in res["systems"]:
        assert s["label_zh"] and s["label_en"] and s["notes_zh"] and s["notes_en"]
    fc = res["failure_cases"][0]
    assert fc["reason_zh"] and fc["reason_en"] and fc["gold_category_zh"] and fc["pred_category_zh"]

    # Harvest SQL provenance samples from a dummy summary.json
    m_dir = tmp_path / "dji_vs_insta360"
    m_dir.mkdir()
    (m_dir / "summary.json").write_text(
        json.dumps(
            {
                "matchup_id": "dji_vs_insta360",
                "display_name_neutral_zh": "航拍生态 A 对比 全景生态 B",
                "display_name_neutral_en": "Aerial A vs Action B",
                "display_name_real_zh": "DJI 对比 Insta360",
                "display_name_real_en": "DJI vs Insta360",
                "verdicts": [{"stat_refs": ["STAT-BRD-CAT-004"]}],
                "category_diffs": [{"stat_id": "STAT-BRD-CAT-004", "is_significant": True}],
                "stats_registry": {
                    "STAT-BRD-CAT-004": {
                        "stat_id": "STAT-BRD-CAT-004",
                        "rate_a": 0.057,
                        "rate_b": 0.217,
                        "delta_pp": -15.9,
                        "is_significant": True,
                        "plain_explainer_zh": "交互与工作流：5.7% 对比 21.7%",
                        "plain_explainer_en": "UX & Workflow: 5.7% vs 21.7%",
                        "sql_provenance": "SELECT brand_id, COUNT(*) FROM extractions GROUP BY brand_id",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    samples = evaluate.harvest_sql_provenance_samples(tmp_path)
    assert len(samples) == 1
    assert samples[0]["stat_id"] == "STAT-BRD-CAT-004"
    assert "SELECT brand_id" in samples[0]["sql"]


