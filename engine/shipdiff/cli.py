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
    byod_csv_path: Optional[Path] = typer.Option(None, "--byod-csv", exists=True, help="Optional BYOD CSV to ingest end-to-end"),
    matchup: str = typer.Option("byod_internal_tickets", "--matchup", "-m"),
    batch_size: int = typer.Option(5, "--batch-size"),
    db_path: Path = typer.Option(db.DEFAULT_DB_PATH, "--db"),
    out_dir: Path = typer.Option(DEFAULT_OUT_DIR, "--out-dir"),
) -> None:
    """Convenience end-to-end driver: ingest BYOD (optional) -> route -> prepare batches / compile."""
    if byod_csv_path is not None:
        conn = db.init_db(db_path)
        try:
            ingest_res = byod_csv.ingest_byod_csv(
                conn, byod_csv_path, matchup_id=matchup, is_synthetic=False
            )
        finally:
            conn.close()
        typer.echo(f"Ingested BYOD CSV: {ingest_res}")

    route_res = router.route_matchup_in_db(matchup, db_path=db_path, select_all=(matchup == "byod_internal_tickets"))
    prep_res = swarm_batches.prepare_batches(matchup, batch_size=batch_size, db_path=db_path)
    _echo_json({"matchup_id": matchup, "route": route_res, "batches": prep_res, "out_dir": str(out_dir)})


if __name__ == "__main__":
    app()
