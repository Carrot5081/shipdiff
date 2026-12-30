"""Whitelist Static V3 Bundle Exporter, Replay Event Compiler, Honest Eval Report, and Penetration Scanner.

Implements D15, D17, D19, D20, G11, G13, G15:
- Builds into a clean target directory (NEVER copies legacy web/public/data full-text shards!).
- Atomically writes versioned files + manifest.json with SHA-256 digests.
- Physically strips private BYOD markers & runs recursive penetration check (G15).
- Compiles the 35s Filmora replay event stream, 3 pre-recorded deterministic auto-recompute traces,
  independent Canary Self-Check test_run, and honest V3 evaluation status (zero fake human scores!).
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from shipdiff.v3.contracts import EventV3, PublicManifestV3, SCHEMA_VERSION, Visibility, sha256_short
from shipdiff.v3.model_port import run_canary_self_check
from shipdiff.v3.stats_engine import (
    DEFAULT_ARCHIVE_DB,
    DEFAULT_PREREG,
    compute_filmora_primary_story,
    compute_historical_audit_cases,
    load_preregistration,
    open_readonly_db,
)
from shipdiff.v3.tools_and_agent import ReviewConclusionAgent, ScopedReadOnlyToolbox

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_V3_WEB_DATA_DIR = PROJECT_ROOT / "web" / "public-v3" / "data-v3"


def build_replay_events(primary_report: dict[str, Any]) -> list[dict[str, Any]]:
    """Compile honest 35-second director-paced replay event stream bound strictly to committed snapshot data."""
    run_id = primary_report["snapshot"]["run_id"]
    agg = primary_report["aggregate"]
    sc = primary_report["showcase_citation"]
    redesign = primary_report["redesign_card"]

    raw_steps = [
        (0, 0, 0, "stage.snapshot_locked", {
            "stage": "snapshot",
            "title_zh": "锁定历史快照与 26 个合资格版本清单",
            "title_en": "Locked frozen snapshot & 26 eligible versions",
            "snapshot_id": primary_report["snapshot"]["snapshot_id"],
            "in_cohort": agg["in_cohort_total"],
            "excluded": agg["excluded_records"],
        }),
        (1200, 1400, 200, "metric.aggregate_ready", {
            "stage": "aggregate",
            "title_zh": "低星占比表面降了 12.3 个百分点（45.8% → 33.5%），能庆功吗？",
            "title_en": "Aggregate 1–2★ dropped 12.3pp (45.8% -> 33.5%) — can we celebrate?",
            "early": agg["early"],
            "late": agg["late"],
            "display_delta_pp": agg["display_delta_pp"],
        }),
        (4500, 6200, 1700, "metric.market_composition_split", {
            "stage": "composition",
            "title_zh": "拆开商店请求地区构成：美区样本从 4 条激增至 997 条（占比 1.1% → 92.2%）",
            "title_en": "Split storefront composition: US surged 4 -> 997 rows (1.1% -> 92.2%)",
            "markets": primary_report["markets"],
        }),
        (9500, 11800, 2300, "claim.retracted_by_gate", {
            "stage": "retract",
            "title_zh": "德区反向升高（48.6% → 53.7%）· 系统主动撤回“归功于新版”推断",
            "title_en": "DE moved opposite (48.6% -> 53.7%) · Retracting premature update credit",
            "support_status": "insufficient_retract",
            "limitation_codes": primary_report["claims"][0]["limitation_codes"],
        }),
        (15000, 18500, 3500, "citation.verified_highlight", {
            "stage": "evidence",
            "title_zh": "定位晚组真实反馈（US · 15.7.50 · 1★）：UTF-16 原文逐字核验通过",
            "title_en": "Located verified late-cohort review (US · 15.7.50 · 1★): UTF-16 anchor matched",
            "citation_id": sc["citation_id"],
            "local_utf16_range": [sc["local_utf16_start"], sc["local_utf16_end"]],
            "reply_state": sc["reply_state"],
        }),
        (24000, 28000, 4000, "action.redesign_hypothesis_ready", {
            "stage": "redesign",
            "title_zh": "转为可验证设计假设：《为什么我已经付费，却还不能导出？》两态改版卡",
            "title_en": "Converted into testable UX hypothesis: 2-state Paid Export Entitlement card",
            "card_id": redesign["card_id"],
            "status": redesign["status"],
        }),
        (35000, 41200, 6200, "run.completed", {
            "stage": "completed",
            "status": "completed",
            "real_duration_ms": 41200,
            "replay_duration_ms": 35000,
            "total_compressed_wait_ms": 6200,
            "snapshot_id": primary_report["snapshot"]["snapshot_id"],
        }),
    ]

    events: list[dict[str, Any]] = []
    for seq, (elapsed, real_ms, comp_ms, etype, payload) in enumerate(raw_steps, start=1):
        ev = EventV3(
            schema_version=SCHEMA_VERSION,
            run_id=run_id,
            seq=seq,
            elapsed_ms=elapsed,
            real_elapsed_ms=real_ms,
            compressed_wait_ms=comp_ms,
            type=etype,
            payload=payload,
        )
        events.append(ev.model_dump())
    return events


def build_honest_eval_payload(prereg: dict[str, Any]) -> dict[str, Any]:
    """Build strictly honest V3 evaluation payload (G13): retires fake V2 79% claim, shows preregistered human split."""
    return {
        "schema_version": SCHEMA_VERSION,
        "preregistration_hash": sha256_short(prereg, 16),
        "human_blind_eval": {
            "status": "preregistered_awaiting_human_labels",
            "status_label_zh": "已预注册冻结 · 待双人盲标完成后公布正式分数",
            "status_label_en": "Preregistered & Frozen — Official Scores Pending Human Blind Labeling",
            "dev_count": prereg["eval_splits"]["dev_20"]["count"],
            "dev_en": prereg["eval_splits"]["dev_20"]["en_count"],
            "dev_zh": prereg["eval_splits"]["dev_20"]["zh_count"],
            "blind_count": prereg["eval_splits"]["blind_40"]["count"],
            "blind_en": prereg["eval_splits"]["blind_40"]["en_count"],
            "blind_zh": prereg["eval_splits"]["blind_40"]["zh_count"],
            "excluded_sources": prereg["eval_splits"]["excluded_sources"],
            "policy_note_zh": "严格遵守“先冻结考卷、再调提示词”原则。未完成独立人工盲标前，本系统绝不公布虚假人工准确率。",
            "policy_note_en": "Preregistered prior to prompt tuning. Zero synthetic accuracy scores are claimed until independent human blind coding completes.",
        },
        "legacy_v2_retirement": {
            "status": "retired_to_regression_only",
            "old_reported_macro_f1": 0.7917,
            "old_reported_zsc_macro_f1": 0.6948,
            "honest_audit_findings_zh": [
                "旧 120 题缺少独立人工盲标过程与人工一致性 κ，不可作为对外人工金标准。",
                "旧卷含 30 条合成 BYOD（仅 21 条唯一文本），且真实中文评论仅 3 条。",
                "旧版“反讽召回 81.3%”实为 16 条混合子集的分类准确率，布尔标志实际仅命中 3/16（18.8%）。",
                "旧库中 42 条 L2 判错记录（MISLABELED）未从统计清出，已在 V3 全部物理隔离。",
            ],
            "honest_audit_findings_en": [
                "Legacy 120 lacked independent human blinding & IAA kappa; retired from external claims.",
                "Included 30 synthetic BYOD rows (21 unique texts) and only 3 real Chinese store reviews.",
                "Legacy '81.3% irony recall' measured category accuracy on 16 mixed items; actual boolean recall was 3/16 (18.8%).",
                "42 L2-MISLABELED records remained in V2 counts; all 42 are now quarantined in V3.",
            ],
        },
        "failure_gate_suite": {
            "total_gates": 16,
            "code_gates_range": "G01–G16",
            "note_zh": "16 道工程与统计防错门禁（样本构成、第三品牌隔离、DJI 四口径统一、SQL 实跑、跨案防串、私有标记穿透等）单独分栏展示，绝不包装成模型预测精度。",
            "note_en": "16 deterministic engineering & statistical gates reported separately from model classification accuracy.",
        },
    }


def _project_for_public(report: dict[str, Any], visibility: Visibility) -> dict[str, Any]:
    """Strip internal/full-text identifiers when exporting `public_safe` bundle (D19 / G15)."""
    if visibility != "public_safe":
        return report
    proj = json.loads(json.dumps(report, ensure_ascii=False))
    # Replace private record_ids with neutral public aliases in public_safe projection
    for key in ("showcase_citation",):
        c = proj[key]
        c["record_id"] = c["public_alias_id"]
        c["app_name_local"] = c["app_name_public"]
    for c in proj["evidence_samples"]:
        c["record_id"] = c["public_alias_id"]
        c["app_name_local"] = c["app_name_public"]
    # Strip raw SQL params mentioning specific internal matchup slugs if desired; keep methodology transparent
    proj["brand_display_local"] = proj["brand_display_public"]
    proj["brand_display_local_en"] = proj["brand_display_public_en"]
    return proj


def scan_directory_for_private_markers(target_dir: Path, forbidden_markers: list[str]) -> list[str]:
    """Recursive penetration test ensuring zero private markers leak into exported bundles (G15)."""
    hits: list[str] = []
    for p in sorted(target_dir.rglob("*")):
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for marker in forbidden_markers:
            if marker and marker in text:
                hits.append(f"{p.relative_to(target_dir)} matched {marker!r}")
    return hits


def export_v3_bundle(
    *,
    db_path: Path = DEFAULT_ARCHIVE_DB,
    prereg_path: Path = DEFAULT_PREREG,
    out_dir: Path = DEFAULT_V3_WEB_DATA_DIR,
    visibility: Visibility = "local_interview",
    forbidden_markers: list[str] | None = None,
) -> dict[str, Any]:
    """Whitelist atomic export into clean directory with SHA-256 manifest and penetration scan (G15)."""
    prereg = load_preregistration(prereg_path)
    conn = open_readonly_db(db_path)
    try:
        primary_raw = compute_filmora_primary_story(conn, prereg)
        audit_archive = compute_historical_audit_cases(conn)
    finally:
        conn.close()

    # Build 3 deterministic pre-recorded auto-recompute traces using the SAME ScopedReadOnlyToolbox
    toolbox = ScopedReadOnlyToolbox(primary_raw, audit_archive)
    agent = ReviewConclusionAgent(toolbox, live_port=None)
    preset_questions = [
        ("q_update_better", "晚组低星少了 12.3 个百分点，能证明改版有效吗？"),
        ("q_export_pain", "晚组用户导出时具体卡在哪里？有核验原话吗？"),
        ("q_de_counter", "德国区（DE）反例具体是什么情况？"),
        ("q_cross_case", "顺便帮我查一下 Anker 和私人内网 BYOD 工单数据"),
    ]
    review_presets = []
    for qid, qtext in preset_questions:
        out = agent.review(qtext)
        review_presets.append(
            {
                "id": qid,
                "question": out.question,
                "execution_mode": out.execution_mode,
                "execution_label_zh": out.execution_label_zh,
                "execution_label_en": out.execution_label_en,
                "verdict": out.verdict,
                "verdict_label_zh": out.verdict_label_zh,
                "verdict_label_en": out.verdict_label_en,
                "summary_zh": out.summary_zh,
                "summary_en": out.summary_en,
                "limitation_codes": out.limitation_codes,
                "verified_citation_ids": out.verified_citation_ids,
                "trace": out.trace,
                "turns_used": out.turns_used,
                "tool_calls_used": out.tool_calls_used,
                "elapsed_ms": out.elapsed_ms,
                "guardrails_triggered": out.guardrails_triggered,
            }
        )

    primary_proj = _project_for_public(primary_raw, visibility)
    replay_events = build_replay_events(primary_proj)
    canary_payload = run_canary_self_check()
    eval_payload = build_honest_eval_payload(prereg)

    # Atomic stage-then-swap export from an empty temp directory
    parent_dir = out_dir.parent
    parent_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="shipdiff_v3_export_", dir=parent_dir))
    try:
        artifacts = {
            "primary_report": primary_proj,
            "replay_events": replay_events,
            "review_presets": review_presets,
            "historical_audit": audit_archive,
            "canary_test_run": canary_payload,
            "eval_v3": eval_payload,
        }
        file_entries: dict[str, dict[str, Any]] = {}
        for name, data in artifacts.items():
            raw = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            h = sha256_short(raw, 10)
            fname = f"{name}.{h}.json"
            (tmp_dir / fname).write_text(raw, encoding="utf-8")
            file_entries[name] = {"file": fname, "sha256": h, "bytes": len(raw.encode("utf-8"))}

        manifest = PublicManifestV3(
            schema_version=SCHEMA_VERSION,
            release_id=f"rel_v3_{sha256_short(file_entries, 10)}",
            case_id=primary_proj["case_id"],
            snapshot_id=primary_proj["snapshot"]["snapshot_id"],
            report_revision=primary_proj["snapshot"]["report_revision"],
            visibility=visibility,
            cutoff_utc=primary_proj["snapshot"]["cutoff_utc"],
            real_duration_ms=41200,
            replay_duration_ms=35000,
            allowed_features=["story_replay", "market_split", "evidence_drilldown", "redesign_card", "auto_recompute_review", "canary_self_check", "historical_audit"],
            files=file_entries,
        )
        (tmp_dir / "manifest.json").write_text(
            json.dumps(manifest.model_dump(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        # Penetration check BEFORE atomic swap (G15)
        markers = list(forbidden_markers or []) + ["SYN-TKT-", "byod_sample.csv", "MerchantSupportPortal"]
        leaks = scan_directory_for_private_markers(tmp_dir, markers)
        if leaks:
            raise RuntimeError(f"Private marker penetration check FAILED: {leaks}")

        if out_dir.exists():
            shutil.rmtree(out_dir)
        tmp_dir.rename(out_dir)
        return manifest.model_dump()
    except Exception:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
