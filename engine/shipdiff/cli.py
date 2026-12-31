"""Typer CLI (`shipdiff`) for ingestion, routing, pluggable extraction, auditing, compilation, and evaluation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
import yaml

from shipdiff import compiler, db, evaluate, router, taxonomy
from shipdiff.backends import swarm_batches
from shipdiff.fetchers import apple_rss, byod_csv, github_api, google_play

app = typer.Typer(
    name="shipdiff",
    help="ShipDiff deterministic release & competitor evidence workbench CLI.",
    no_args_is_help=True,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCES_YAML = PROJECT_ROOT / "DATA_SOURCES_VERIFIED.yaml"
DEFAULT_OUT_DIR = PROJECT_ROOT / "web" / "public" / "data"


def _echo_json(payload: object) -> None:
    typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))


@app.command("fetch")
def cmd_fetch(
    matchup: str = typer.Option(..., "--matchup", "-m", help="Matchup ID from DATA_SOURCES_VERIFIED.yaml"),
    sources_yaml: Path = typer.Option(DEFAULT_SOURCES_YAML, "--sources"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
    apple_max_pages: int = typer.Option(10, "--apple-max-pages"),
    play_max_pages: int = typer.Option(10, "--play-max-pages"),
    gh_max_pages: int = typer.Option(3, "--gh-max-pages"),
) -> None:
    """Fetch public verified data sources for one matchup into SQLite."""
    cfg = yaml.safe_load(sources_yaml.read_text(encoding="utf-8")) or {}
    mcfg = (cfg.get("matchups") or {}).get(matchup)
    if not mcfg:
        raise typer.BadParameter(f"Unknown matchup_id: {matchup}")

    conn = db.init_db(db_path)
    totals: dict[str, int] = {"apple_rss": 0, "google_play": 0, "github_api": 0}
    try:
        for brand_id, bcfg in (mcfg.get("brands") or {}).items():
            for app_cfg in bcfg.get("apple_apps") or []:
                for cc in app_cfg.get("markets") or []:
                    res = apple_rss.fetch_apple_app_market(
                        conn,
                        matchup_id=matchup,
                        brand_id=brand_id,
                        app_name=app_cfg["name"],
                        app_id=str(app_cfg["id"]),
                        country=cc,
                        max_pages=apple_max_pages,
                    )
                    totals["apple_rss"] += int(res.get("fetched_count", 0))
            for pkg_cfg in bcfg.get("google_play_packages") or []:
                for lang, country in pkg_cfg.get("lang_country_pairs") or []:
                    res = google_play.fetch_google_play_package(
                        conn,
                        matchup_id=matchup,
                        brand_id=brand_id,
                        app_name=pkg_cfg["name"],
                        package=pkg_cfg["package"],
                        lang=lang,
                        country=country,
                        max_pages=play_max_pages,
                    )
                    totals["google_play"] += int(res.get("fetched_count", 0))
            for repo in bcfg.get("github_repos") or []:
                res = github_api.fetch_github_repo(
                    conn,
                    matchup_id=matchup,
                    brand_id=brand_id,
                    repo=repo,
                    max_issue_pages=gh_max_pages,
                )
                totals["github_api"] += int(res.get("fetched_count", 0))
    finally:
        conn.close()
    _echo_json({"matchup_id": matchup, "fetched": totals})


@app.command("byod-csv")
def cmd_byod_csv(
    csv_path: Path = typer.Argument(..., exists=True, help="Path to enterprise CSV ticket export"),
    matchup: str = typer.Option("byod_internal_tickets", "--matchup", "-m"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
    synthetic: bool = typer.Option(True, "--synthetic/--real"),
) -> None:
    """Ingest a BYOD enterprise CSV file with SHA-256 PII hashing & redaction."""
    conn = db.init_db(db_path)
    try:
        res = byod_csv.ingest_byod_csv(conn, csv_path, matchup_id=matchup, is_synthetic=synthetic)
    finally:
        conn.close()
    _echo_json(res)


@app.command("route")
def cmd_route(
    matchup: str = typer.Option(..., "--matchup", "-m"),
    target_cap: int = typer.Option(2000, "--cap"),
    min_4_5_share: float = typer.Option(0.20, "--min-4-5-share"),
    select_all: bool = typer.Option(False, "--all"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Deterministically route high-signal records into `routed_queue`."""
    summary = router.route_matchup_in_db(
        matchup,
        db_path=db_path,
        target_cap=target_cap,
        min_4_5_share=min_4_5_share,
        select_all=select_all,
    )
    _echo_json({"matchup_id": matchup, "routing": summary})


@app.command("prepare-batches")
def cmd_prepare_batches(
    matchup: str = typer.Option(..., "--matchup", "-m"),
    batch_size: int = typer.Option(5, "--batch-size", help="Records per JSONL micro-batch (default 5 per spec)"),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
    include_extracted: bool = typer.Option(False, "--include-extracted"),
) -> None:
    """Export routed JSONL micro-batches + SCHEMA_INSTRUCTIONS.md for Swarm Mode A extraction."""
    res = swarm_batches.prepare_batches(
        matchup,
        batch_size=batch_size,
        out_dir=out_dir,
        db_path=db_path,
        only_unextracted=not include_extracted,
    )
    _echo_json(res)


@app.command("ingest-batches")
def cmd_ingest_batches(
    matchup: str = typer.Option(..., "--matchup", "-m"),
    in_dir: Path = typer.Option(..., "--in-dir", exists=True),
    backend_name: str = typer.Option("swarm_mode_a", "--backend"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Validate extraction JSONL outputs through L1 gate and save valid rows to SQLite."""
    res = swarm_batches.ingest_batches(
        matchup,
        in_dir=in_dir,
        backend_name=backend_name,
        db_path=db_path,
    )
    _echo_json(res)


@app.command("prepare-l2")
def cmd_prepare_l2(
    matchup: str = typer.Option(..., "--matchup", "-m"),
    out_dir: Path = typer.Option(..., "--out-dir"),
    sample_frac: float = typer.Option(0.15, "--sample-frac"),
    cited_ids_file: Optional[Path] = typer.Option(None, "--cited-ids-file"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Export 100% cited evidence + 15% stratified sample for independent L2 audit."""
    cited_ids = None
    if cited_ids_file and cited_ids_file.exists():
        cited_ids = [line.strip() for line in cited_ids_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    res = swarm_batches.prepare_l2_audit_batches(
        matchup,
        out_dir=out_dir,
        sample_frac=sample_frac,
        cited_ids=cited_ids,
        db_path=db_path,
    )
    _echo_json(res)


@app.command("ingest-l2")
def cmd_ingest_l2(
    matchup: str = typer.Option(..., "--matchup", "-m"),
    in_dir: Path = typer.Option(..., "--in-dir", exists=True),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Ingest L2 semantic faithfulness audit verdicts and auto-flip ambiguous items to ABSTAIN."""
    res = swarm_batches.ingest_l2_audit(matchup, in_dir=in_dir, db_path=db_path)
    _echo_json(res)


@app.command("compile")
def cmd_compile(
    matchup: Optional[str] = typer.Option(None, "--matchup", "-m", help="Compile one matchup or all if omitted"),
    out_dir: Path = typer.Option(DEFAULT_OUT_DIR, "--out-dir"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Compile static JSON shards (`manifest.json`, `summary.json`, `evidence.json`)."""
    targets = [matchup] if matchup else None
    manifest = compiler.compile_all(db_path=db_path, out_dir=out_dir, matchup_ids=targets)
    _echo_json(manifest)


@app.command("sample-golden")
def cmd_sample_golden(
    out_path: Path = typer.Option(PROJECT_ROOT / "engine" / "eval" / "golden_candidates.jsonl", "--out"),
    n: int = typer.Option(120, "--n"),
    seed: int = typer.Option(42, "--seed"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Deterministically sample 120 stratified golden-set candidate items across all matchups."""
    strata = evaluate.export_golden_candidates(out_path, db_path=db_path, n=n, seed=seed)
    _echo_json({"out_path": str(out_path), "strata": strata})


@app.command("eval")
def cmd_eval(
    gold_path: Path = typer.Option(PROJECT_ROOT / "engine" / "eval" / "golden_set.jsonl", "--gold", exists=True),
    zeroshot_path: Optional[Path] = typer.Option(None, "--zeroshot"),
    zeroshot_constrained_path: Optional[Path] = typer.Option(None, "--zeroshot-constrained"),
    shipdiff_path: Optional[Path] = typer.Option(None, "--shipdiff"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir", help="Directory containing compiled matchup summary.json files for SQL samples"),
    out_path: Path = typer.Option(DEFAULT_OUT_DIR / "eval_report.json", "--out"),
) -> None:
    """Run 4-baseline ablation evaluation and emit `eval_report.json`."""
    pred_paths: dict[str, Path] = {}
    if zeroshot_path:
        pred_paths["zeroshot_llm"] = zeroshot_path
    if zeroshot_constrained_path:
        pred_paths["zeroshot_constrained"] = zeroshot_constrained_path
    if shipdiff_path:
        pred_paths["shipdiff_pipeline"] = shipdiff_path
    report = evaluate.build_eval_report(
        gold_path,
        pred_paths,
        out_path,
        data_dir=data_dir,
    )
    _echo_json(
        {
            "out_path": str(out_path),
            "golden_set_size": report["golden_set_size"],
            "sql_provenance_samples_count": len(report["sql_provenance_samples"]),
            "systems": report["systems"],
        }
    )


@app.command("status")
def cmd_status(
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Show live counts across records, routed_queue, extractions, L1, L2, and ABSTAIN."""
    conn = db.init_db(db_path)
    try:
        rows = []
        for mid in db.list_matchups(conn):
            rec_cnt = conn.execute("SELECT COUNT(*) FROM records WHERE matchup_id = ?", (mid,)).fetchone()[0]
            routed_cnt = conn.execute("SELECT COUNT(*) FROM routed_queue WHERE matchup_id = ? AND selected = 1", (mid,)).fetchone()[0]
            ext_cnt = conn.execute("SELECT COUNT(*) FROM extractions WHERE matchup_id = ?", (mid,)).fetchone()[0]
            l1_cnt = conn.execute("SELECT COUNT(*) FROM extractions WHERE matchup_id = ? AND l1_verified = 1", (mid,)).fetchone()[0]
            l2_cnt = conn.execute("SELECT COUNT(*) FROM extractions WHERE matchup_id = ? AND l2_audited = 1", (mid,)).fetchone()[0]
            ab_cnt = conn.execute("SELECT COUNT(*) FROM extractions WHERE matchup_id = ? AND category = 'ABSTAIN'", (mid,)).fetchone()[0]
            rows.append(
                {
                    "matchup_id": mid,
                    "records": int(rec_cnt),
                    "routed_selected": int(routed_cnt),
                    "extracted": int(ext_cnt),
                    "l1_verified": int(l1_cnt),
                    "l2_audited": int(l2_cnt),
                    "abstain": int(ab_cnt),
                }
            )
    finally:
        conn.close()
    _echo_json({"taxonomy_version": taxonomy.TAXONOMY_VERSION, "db_path": str(db_path), "matchups": rows})


@app.command("run")
def cmd_run(
    byod_csv_path: Optional[Path] = typer.Option(None, "--byod-csv", exists=True, help="Optional private BYOD CSV to ingest into isolated private DB"),
    matchup: str = typer.Option("private_byod_run", "--matchup", "-m"),
    batch_size: int = typer.Option(8, "--batch-size"),
    db_path: Path = typer.Option(PROJECT_ROOT / "engine" / "data" / "private" / "private_byod.sqlite", "--db"),
    out_dir: Path = typer.Option(PROJECT_ROOT / "engine" / "data" / "private" / "out", "--out-dir"),
) -> None:
    """Private BYOD runner (physically isolated from archival SQLite and public web/public/data-v3)."""
    if byod_csv_path is not None:
        if matchup == "byod_internal_tickets":
            raise typer.BadParameter("Private BYOD CSV must NEVER reuse synthetic demo matchup_id 'byod_internal_tickets'.")
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = db.init_db(db_path)
        try:
            ingest_res = byod_csv.ingest_byod_csv(
                conn, byod_csv_path, matchup_id=matchup, is_synthetic=False
            )
        finally:
            conn.close()
        typer.echo(f"Ingested private BYOD CSV into isolated DB: {ingest_res}")

    route_res = router.route_matchup_in_db(matchup, db_path=db_path, select_all=True)
    prep_res = swarm_batches.prepare_batches(matchup, batch_size=batch_size, db_path=db_path)
    _echo_json({"matchup_id": matchup, "visibility": "private", "route": route_res, "batches": prep_res, "out_dir": str(out_dir)})


@app.command("export-v3")
def cmd_export_v3(
    visibility: str = typer.Option("local_interview", "--visibility", help="local_interview | public_safe"),
    out_dir: Path = typer.Option(PROJECT_ROOT / "web" / "public-v3" / "data-v3", "--out-dir"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Whitelist atomic exporter for ShipDiff V3 static bundle (G01-G05, G15)."""
    from shipdiff.v3.exporter import export_v3_bundle

    if visibility not in ("local_interview", "public_safe"):
        raise typer.BadParameter("visibility must be 'local_interview' or 'public_safe'")
    manifest = export_v3_bundle(db_path=db_path, out_dir=out_dir, visibility=visibility)  # type: ignore[arg-type]
    _echo_json(manifest)


@app.command("review-v3")
def cmd_review_v3(
    question: str = typer.Argument(..., help="Conclusion question to audit via bounded ReviewConclusionAgent"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
) -> None:
    """Run the bounded「复查这句结论」Agent (or deterministic auto-recompute if no API key)."""
    import inspect
    import os
    from shipdiff.v3.model_port import OpenAICompatPort
    from shipdiff.v3.stats_engine import compute_filmora_primary_story, compute_historical_audit_cases, open_readonly_db
    from shipdiff.v3.tools_and_agent import ReviewConclusionAgent, ScopedReadOnlyToolbox

    conn = open_readonly_db(db_path)
    try:
        story = compute_filmora_primary_story(conn)
        audit = compute_historical_audit_cases(conn)
    finally:
        conn.close()

    live_port = None
    if os.environ.get("DEEPSEEK_API_KEY"):
        live_port = OpenAICompatPort(provider="deepseek", model="deepseek-chat", base_url="https://api.deepseek.com", api_key_env="DEEPSEEK_API_KEY")
    elif os.environ.get("DASHSCOPE_API_KEY"):
        live_port = OpenAICompatPort(provider="qwen", model="qwen-plus", base_url="https://dashscope.aliyuncs.com/compatible-mode/v1", api_key_env="DASHSCOPE_API_KEY")

    tb_params = inspect.signature(ScopedReadOnlyToolbox.__init__).parameters
    toolbox = (
        ScopedReadOnlyToolbox(story, audit, db_path=db_path)
        if "db_path" in tb_params
        else ScopedReadOnlyToolbox(story, audit)
    )
    agent = ReviewConclusionAgent(toolbox, live_port=live_port)
    res = agent.review(question)
    _echo_json(res.__dict__)


@app.command("run-fresh-v3")
def cmd_run_fresh_v3(
    use_fixture: bool = typer.Option(False, "--use-fixture", help="Run offline deterministic fixture stub (is_live_model=False)"),
    with_audit: bool = typer.Option(True, "--with-audit/--no-audit", help="Run cross-family L2 audit"),
    batch_size: int = typer.Option(8, "--batch-size", help="Micro-batch size (1..8)"),
    run_id: Optional[str] = typer.Option(None, "--run-id", help="Optional custom run_id"),
    runs_dir: Path = typer.Option(PROJECT_ROOT / "engine" / "data" / "runs", "--runs-dir"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
    prereg_path: Path = typer.Option(PROJECT_ROOT / "engine" / "eval" / "v3_preregistration.json", "--prereg"),
) -> None:
    """Run isolated Fresh-16 V3 inference & cross-family audit pipeline into runs/<run_id>/."""
    from shipdiff.v3.model_port import run_fresh_16_pipeline

    try:
        summary = run_fresh_16_pipeline(
            db_path=db_path,
            prereg_path=prereg_path,
            runs_dir=runs_dir,
            run_id=run_id,
            use_fixture=use_fixture,
            with_audit=with_audit,
            batch_size=batch_size,
        )
    except (RuntimeError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    _echo_json(summary)


@app.command("export-blind-sheet-v3")
def cmd_export_blind_sheet_v3(
    out_dir: Path = typer.Option(PROJECT_ROOT / "engine" / "eval" / "blind_sheets", "--out-dir"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
    prereg_path: Path = typer.Option(PROJECT_ROOT / "engine" / "eval" / "v3_preregistration.json", "--prereg"),
) -> None:
    """Export zero-leakage dev_20 and blind_40 human blind coding sheets (CSV + JSONL + manifest)."""
    from shipdiff.v3.eval_v3 import export_blind_sheets_v3

    try:
        manifest = export_blind_sheets_v3(db_path=db_path, prereg_path=prereg_path, out_dir=out_dir)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    _echo_json(manifest)


@app.command("eval-v3")
def cmd_eval_v3(
    human_a: Optional[Path] = typer.Option(None, "--human-a", help="Completed primary human blind annotations (.csv/.jsonl/.json)"),
    preds: Optional[Path] = typer.Option(None, "--preds", help="V3 model predictions (.jsonl/.json)"),
    human_b: Optional[Path] = typer.Option(None, "--human-b", help="Optional second independent human annotations for Cohen's kappa"),
    split: str = typer.Option("blind_40", "--split", help="dev_20 | blind_40 | both"),
    out: Optional[Path] = typer.Option(None, "--out", help="Optional output JSON report path"),
    run_summary: Optional[Path] = typer.Option(None, "--run-summary", help="Optional fresh_run_summary.json path"),
    legacy_gold: Optional[Path] = typer.Option(None, "--legacy-gold", help="Optional legacy 120 golden_set.jsonl (isolated regression only)"),
    legacy_preds: Optional[Path] = typer.Option(None, "--legacy-preds", help="Optional predictions on legacy 120 set"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
    prereg_path: Path = typer.Option(PROJECT_ROOT / "engine" / "eval" / "v3_preregistration.json", "--prereg"),
) -> None:
    """Run honest V3 evaluation over completed human blind annotations (refuses missing/blank sheets)."""
    from shipdiff.v3.eval_v3 import evaluate_v3

    try:
        report = evaluate_v3(
            human_a_path=human_a,
            predictions_path=preds,
            split=split,  # type: ignore[arg-type]
            human_b_path=human_b,
            prereg_path=prereg_path,
            db_path=db_path,
            out_path=out,
            run_summary_path=run_summary,
            legacy_gold_path=legacy_gold,
            legacy_preds_path=legacy_preds,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    _echo_json(report)


@app.command("canary-v3")
def cmd_canary_v3() -> None:
    """Run physically isolated Canary Self-Check test_run (D16 / PM-2)."""
    from shipdiff.v3.model_port import run_canary_self_check

    _echo_json(run_canary_self_check())


@app.command("mcp-v3")
def cmd_mcp_v3() -> None:
    """Launch ShipDiff V3 local stdio MCP Server (3 read-only tools)."""
    from shipdiff.v3.mcp_server import main as mcp_main

    mcp_main()


@app.command("export-gates-report-v3")
def cmd_export_gates_report_v3(
    out_dir: Path = typer.Option(PROJECT_ROOT / "web" / "public-v3" / "data-v3", "--out-dir"),
) -> None:
    """Execute real pytest suite and export measured gates_report.<sha10>.json into V3 bundle."""
    from shipdiff.v3.gates_reporter import run_and_export_gates_report_v3

    res = run_and_export_gates_report_v3(out_dir=out_dir)
    summary = {k: v for k, v in res.items() if k != "cases"}
    summary["cases_count"] = len(res.get("cases") or [])
    _echo_json(summary)
    if not res.get("all_passed"):
        raise typer.Exit(code=1)


@app.command("serve-v3")
def cmd_serve_v3(
    host: str = typer.Option("127.0.0.1", "--host", help="Loopback host ONLY (127.0.0.1 / localhost / ::1)"),
    port: int = typer.Option(8787, "--port", help="Local port for ShipDiff V3 live demo HTTP/SSE server"),
) -> None:
    """Launch local loopback-only ShipDiff V3 Live Demo HTTP/SSE server."""
    normalized_host = host.strip().lower()
    if normalized_host not in ("127.0.0.1", "localhost", "::1"):
        raise typer.BadParameter(
            f"ShipDiff live server is strictly restricted to loopback 127.0.0.1 (got {host!r})."
        )
    from shipdiff.v3.live_server import run_live_server

    try:
        run_live_server(host=host.strip(), port=port)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc


@app.command("doctor-v3")
def cmd_doctor_v3(db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db")) -> None:
    """Pre-demo health check for snapshot integrity, keys, and offline readiness."""
    import os
    from shipdiff.v3.stats_engine import DEFAULT_PREREG

    checks = {
        "archive_sqlite_exists": db_path.exists(),
        "preregistration_exists": DEFAULT_PREREG.exists(),
        "v3_bundle_ready": (PROJECT_ROOT / "web" / "public-v3" / "data-v3" / "manifest.json").exists(),
        "deepseek_key_configured": bool(os.environ.get("DEEPSEEK_API_KEY")),
        "qwen_key_configured": bool(os.environ.get("DASHSCOPE_API_KEY")),
        "recommended_demo_mode": "live_agent_ready" if (os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("DASHSCOPE_API_KEY")) else "offline_replay_and_auto_recompute",
    }
    _echo_json(checks)


if __name__ == "__main__":
    app()
