"""Whitelist Static V3 Bundle Exporter, Replay Event Compiler, Honest Eval Report, and Penetration Scanner.

Implements D15, D17, D19, D20, G11, G13, G15:
- Builds into a clean target directory (NEVER copies legacy web/public/data full-text shards!).
- Atomically writes versioned files + manifest.json with SHA-256 digests.
- Physically strips private BYOD markers & runs recursive penetration check (G15).
- Separates real measured compute wall-clock milliseconds strictly from the 35s choreographed replay timeline.
- Compiles 3+ pre-recorded deterministic auto-recompute traces, independent Canary Self-Check test_run,
  complete public_safe anonymization (including historical_audit), and honest V3 evaluation status.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import time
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

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_PUBLIC_REPLACEMENTS_ZH: tuple[tuple[str, str], ...] = (
    ("com.wondershare.filmorago", "leading_video_editor_pkg"),
    ("com.arashivision.insta360akiko", "panoramic_action_cam_pkg"),
    ("CapCut vs Filmora", "头部短视频剪辑竞品 vs 某头部出海视频剪辑应用"),
    ("wink_benchmark", "人像精修参照应用"),
    ("Filmora", "某头部出海视频剪辑应用"),
    ("CapCut", "头部短视频剪辑竞品"),
    ("Wink", "人像精修参照应用"),
    ("Insta360", "某头部全景运动相机应用"),
    ("DJI", "某头部航拍影像生态应用"),
    ("EcoFlow", "某户外移动储能品牌"),
    ("正浩", "某户外移动储能品牌"),
    ("Anker", "某出海充电储能品牌"),
    ("安克", "某出海充电储能品牌"),
)

_PUBLIC_REPLACEMENTS_EN: tuple[tuple[str, str], ...] = (
    ("com.wondershare.filmorago", "leading_video_editor_pkg"),
    ("com.arashivision.insta360akiko", "panoramic_action_cam_pkg"),
    ("CapCut vs Filmora", "Short-Form Video Editor Peer vs Leading Global Video Editor App"),
    ("wink_benchmark", "portrait_retouch_reference"),
    ("Filmora", "Leading Global Video Editor App"),
    ("CapCut", "Short-Form Video Editor Peer"),
    ("Wink", "Portrait Retouch Reference App"),
    ("Insta360", "Leading Panoramic Action Cam App"),
    ("DJI", "Leading Aerial Imaging Ecosystem App"),
    ("EcoFlow", "Outdoor Portable Power Brand"),
    ("正浩", "Outdoor Portable Power Brand"),
    ("Anker", "Global Charging & Power Brand"),
    ("安克", "Global Charging & Power Brand"),
)


def _scrub_public_text(text: str, *, lang: str = "auto") -> str:
    if not text:
        return text
    resolved_lang = lang
    if resolved_lang == "auto":
        resolved_lang = "zh" if _CJK_RE.search(text) else "en"
    table = _PUBLIC_REPLACEMENTS_ZH if resolved_lang == "zh" else _PUBLIC_REPLACEMENTS_EN
    out = text
    for target, repl in table:
        if target in out:
            out = out.replace(target, repl)
    return out


def build_replay_events(
    primary_report: dict[str, Any],
    *,
    measured_compute_ms: int = 1,
    stage_real_ms: list[int] | None = None,
    choreographed_replay_duration_ms: int = 35000,
) -> list[dict[str, Any]]:
    """Compile honest 35s choreographed replay event stream paired with real measured stage compute ms."""
    run_id = primary_report["snapshot"]["run_id"]
    agg = primary_report["aggregate"]
    sc = primary_report["showcase_citation"]
    redesign = primary_report["redesign_card"]

    total_real_ms = max(1, int(measured_compute_ms))
    choreo_total_ms = max(1, int(choreographed_replay_duration_ms))

    base_choreo = [0, 1200, 4500, 9500, 15000, 24000, 35000]
    if choreo_total_ms == 35000:
        choreo_steps = base_choreo
    else:
        choreo_steps = [round(t * choreo_total_ms / 35000) for t in base_choreo[:-1]] + [choreo_total_ms]

    raw_stages = stage_real_ms if stage_real_ms is not None else primary_report.get("stage_compute_ms")
    if isinstance(raw_stages, list) and len(raw_stages) >= 6:
        real_steps: list[int] = [0]
        for val in raw_stages[1:6]:
            clamped = max(real_steps[-1], min(int(val), total_real_ms))
            real_steps.append(clamped)
        real_steps.append(total_real_ms)
    else:
        real_steps = [0]
        for idx in range(1, 6):
            clamped = max(real_steps[-1], min(round(total_real_ms * idx / 6), total_real_ms))
            real_steps.append(clamped)
        real_steps.append(total_real_ms)

    step_specs: list[tuple[str, dict[str, Any]]] = [
        (
            "stage.snapshot_locked",
            {
                "stage": "snapshot",
                "title_zh": "锁定历史快照与 26 个合资格版本清单",
                "title_en": "Locked frozen snapshot & 26 eligible versions",
                "snapshot_id": primary_report["snapshot"]["snapshot_id"],
                "in_cohort": agg["in_cohort_total"],
                "excluded": agg["excluded_records"],
            },
        ),
        (
            "metric.aggregate_ready",
            {
                "stage": "aggregate",
                "title_zh": "低星占比表面降了 12.3 个百分点（45.8% → 33.5%），能庆功吗？",
                "title_en": "Aggregate 1–2★ dropped 12.3pp (45.8% -> 33.5%) — can we celebrate?",
                "early": agg["early"],
                "late": agg["late"],
                "display_delta_pp": agg["display_delta_pp"],
            },
        ),
        (
            "metric.market_composition_split",
            {
                "stage": "composition",
                "title_zh": "拆开商店请求地区构成：美区样本从 4 条激增至 997 条（占比 1.1% → 92.2%）",
                "title_en": "Split storefront composition: US surged 4 -> 997 rows (1.1% -> 92.2%)",
                "markets": primary_report["markets"],
            },
        ),
        (
            "claim.retracted_by_gate",
            {
                "stage": "retract",
                "title_zh": "德区反向升高（48.6% → 53.7%）· 系统主动撤回“归功于新版”推断",
                "title_en": "DE moved opposite (48.6% -> 53.7%) · Retracting premature update credit",
                "support_status": "insufficient_retract",
                "limitation_codes": primary_report["claims"][0]["limitation_codes"],
            },
        ),
        (
            "citation.verified_highlight",
            {
                "stage": "evidence",
                "title_zh": "定位晚组真实反馈（US · 15.7.50 · 1★）：UTF-16 原文逐字核验通过",
                "title_en": "Located verified late-cohort review (US · 15.7.50 · 1★): UTF-16 anchor matched",
                "citation_id": sc["citation_id"],
                "local_utf16_range": [sc["local_utf16_start"], sc["local_utf16_end"]],
                "reply_state": sc["reply_state"],
            },
        ),
        (
            "action.redesign_hypothesis_ready",
            {
                "stage": "redesign",
                "title_zh": "转为可验证设计假设：《为什么我已经付费，却还不能导出？》两态改版卡",
                "title_en": "Converted into testable UX hypothesis: 2-state Paid Export Entitlement card",
                "card_id": redesign["card_id"],
                "status": redesign["status"],
            },
        ),
        (
            "run.completed",
            {
                "stage": "completed",
                "status": "completed",
                "real_duration_ms": total_real_ms,
                "measured_compute_ms": total_real_ms,
                "choreographed_replay_duration_ms": choreo_total_ms,
                "replay_duration_ms": choreo_total_ms,
                "total_compressed_wait_ms": 0,
                "snapshot_id": primary_report["snapshot"]["snapshot_id"],
            },
        ),
    ]

    events: list[dict[str, Any]] = []
    for seq, (elapsed, real_ms, (etype, payload)) in enumerate(
        zip(choreo_steps, real_steps, step_specs, strict=True),
        start=1,
    ):
        ev = EventV3(
            schema_version=SCHEMA_VERSION,
            run_id=run_id,
            seq=seq,
            elapsed_ms=elapsed,
            real_elapsed_ms=real_ms,
            compressed_wait_ms=0,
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


def _neutralize_citation_for_public(citation: dict[str, Any], neutral_brand_id: str) -> None:
    """Anonymize citation metadata in-place while preserving segment_text/verbatim_quote UTF-16 invariants."""
    citation["record_id"] = citation["public_alias_id"]
    citation["brand_id"] = neutral_brand_id
    citation["app_name_local"] = citation["app_name_public"]
    citation["source_url"] = None
    if isinstance(citation.get("ai_summary_zh"), str):
        citation["ai_summary_zh"] = _scrub_public_text(citation["ai_summary_zh"], lang="zh")


def _project_for_public(payload: dict[str, Any], visibility: Visibility) -> dict[str, Any]:
    """Project `primary_report` or `historical_audit` dicts into `public_safe` form (D19 / G15).

    Leaves `local_interview` (and `private`) 100% real-named and untouched.
    NEVER mutates `segment_text` or `verbatim_quote` so UTF-16 offsets remain 100% valid.
    """
    if visibility != "public_safe":
        return payload

    proj: dict[str, Any] = json.loads(json.dumps(payload, ensure_ascii=False))

    # 1. Primary Story Report projection
    if "showcase_citation" in proj or "evidence_samples" in proj:
        if "brand_display_public" in proj:
            proj["brand_display_local"] = proj["brand_display_public"]
        if "brand_display_public_en" in proj:
            proj["brand_display_local_en"] = proj["brand_display_public_en"]

        if isinstance(proj.get("showcase_citation"), dict):
            _neutralize_citation_for_public(proj["showcase_citation"], "leading_video_editor")

        for c in proj.get("evidence_samples", []):
            if isinstance(c, dict):
                _neutralize_citation_for_public(c, "leading_video_editor")

        for sc_obj in proj.get("scopes", {}).values():
            if not isinstance(sc_obj, dict):
                continue
            sc_obj["brand_ids"] = ["leading_video_editor"]
            sc_obj["reference_only_excluded"] = ["short_video_editor_peer", "portrait_retouch_reference"]
            params = sc_obj.get("member_query_params")
            if isinstance(params, list) and len(params) >= 2:
                sc_obj["member_query_params"] = [
                    "video_editor_matchup",
                    "leading_video_editor",
                    *params[2:],
                ]
            if isinstance(sc_obj.get("excluded_reason_zh"), str):
                sc_obj["excluded_reason_zh"] = _scrub_public_text(sc_obj["excluded_reason_zh"], lang="zh")
            if isinstance(sc_obj.get("excluded_reason_en"), str):
                sc_obj["excluded_reason_en"] = _scrub_public_text(sc_obj["excluded_reason_en"], lang="en")

        for m_obj in proj.get("metrics", {}).values():
            if not isinstance(m_obj, dict):
                continue
            m_obj["copyable"] = False
            params = m_obj.get("sql_params")
            if isinstance(params, list) and len(params) >= 2:
                m_obj["sql_params"] = [
                    "video_editor_matchup",
                    "leading_video_editor",
                    *params[2:],
                ]
            for fk, flang in (
                ("group_label_zh", "zh"),
                ("group_label_en", "en"),
                ("eligibility_note_zh", "zh"),
                ("eligibility_note_en", "en"),
            ):
                if isinstance(m_obj.get(fk), str):
                    m_obj[fk] = _scrub_public_text(m_obj[fk], lang=flang)

        for cl_obj in proj.get("claims", []):
            if not isinstance(cl_obj, dict):
                continue
            for fk, flang in (
                ("rendered_title_zh", "zh"),
                ("rendered_title_en", "en"),
                ("rendered_body_zh", "zh"),
                ("rendered_body_en", "en"),
            ):
                if isinstance(cl_obj.get(fk), str):
                    cl_obj[fk] = _scrub_public_text(cl_obj[fk], lang=flang)

    # 2. Historical Audit Archive projection
    if "dji_vs_insta360" in proj or "capcut_vs_filmora" in proj or "honest_fix_log" in proj:
        cf = proj.get("capcut_vs_filmora")
        if isinstance(cf, dict):
            cf["primary_brands"] = ["short_video_editor_peer", "leading_video_editor"]
            cf["reference_only"] = ["portrait_retouch_reference"]
            cf["sql_params"] = [
                "video_editor_matchup",
                "google_play",
                "short_video_editor_peer",
                "leading_video_editor",
            ]

        dji = proj.get("dji_vs_insta360")
        if isinstance(dji, dict):
            for c in dji.get("extracted_citations", []):
                if isinstance(c, dict):
                    _neutralize_citation_for_public(c, "panoramic_action_cam_app")
            dji["sql_params"] = [
                "action_cam_matchup",
                "google_play",
                "panoramic_action_cam_app",
            ]

        ae = proj.get("anker_vs_ecoflow")
        if isinstance(ae, dict):
            if isinstance(ae.get("note_zh"), str):
                ae["note_zh"] = _scrub_public_text(ae["note_zh"], lang="zh")
            if isinstance(ae.get("note_en"), str):
                ae["note_en"] = _scrub_public_text(ae["note_en"], lang="en")

        lq = proj.get("l2_quarantine")
        if isinstance(lq, dict):
            if isinstance(lq.get("note_zh"), str):
                lq["note_zh"] = _scrub_public_text(lq["note_zh"], lang="zh")
            if isinstance(lq.get("note_en"), str):
                lq["note_en"] = _scrub_public_text(lq["note_en"], lang="en")

        for item in proj.get("honest_fix_log", []):
            if not isinstance(item, dict):
                continue
            for fk, flang in (
                ("title_zh", "zh"),
                ("before_zh", "zh"),
                ("after_zh", "zh"),
                ("title_en", "en"),
                ("before_en", "en"),
                ("after_en", "en"),
            ):
                if isinstance(item.get(fk), str):
                    item[fk] = _scrub_public_text(item[fk], lang=flang)

    return proj


def _project_review_presets_for_public(
    presets: list[dict[str, Any]],
    visibility: Visibility,
) -> list[dict[str, Any]]:
    if visibility != "public_safe":
        return presets
    proj: list[dict[str, Any]] = json.loads(json.dumps(presets, ensure_ascii=False))
    for item in proj:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("question"), str):
            item["question"] = _scrub_public_text(item["question"], lang="auto")
        if isinstance(item.get("summary_zh"), str):
            item["summary_zh"] = _scrub_public_text(item["summary_zh"], lang="zh")
        if isinstance(item.get("summary_en"), str):
            item["summary_en"] = _scrub_public_text(item["summary_en"], lang="en")
        for step in item.get("trace", []):
            if not isinstance(step, dict):
                continue
            if isinstance(step.get("summary_zh"), str):
                step["summary_zh"] = _scrub_public_text(step["summary_zh"], lang="zh")
            if isinstance(step.get("summary_en"), str):
                step["summary_en"] = _scrub_public_text(step["summary_en"], lang="en")
    return proj


def _project_eval_for_public(
    eval_payload: dict[str, Any],
    visibility: Visibility,
) -> dict[str, Any]:
    if visibility != "public_safe":
        return eval_payload
    proj: dict[str, Any] = json.loads(json.dumps(eval_payload, ensure_ascii=False))
    fgs = proj.get("failure_gate_suite")
    if isinstance(fgs, dict):
        if isinstance(fgs.get("note_zh"), str):
            fgs["note_zh"] = _scrub_public_text(fgs["note_zh"], lang="zh")
        if isinstance(fgs.get("note_en"), str):
            fgs["note_en"] = _scrub_public_text(fgs["note_en"], lang="en")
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
    t_pipeline_start = time.perf_counter()
    prereg = load_preregistration(prereg_path)
    conn = open_readonly_db(db_path)
    try:
        t_story_start = time.perf_counter()
        primary_raw = compute_filmora_primary_story(conn, prereg)
        measured_story_compute_ms = max(1, round((time.perf_counter() - t_story_start) * 1000))
        audit_archive = compute_historical_audit_cases(conn)
    finally:
        conn.close()

    # Build deterministic pre-recorded auto-recompute traces using the SAME ScopedReadOnlyToolbox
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

    canary_payload = run_canary_self_check()
    eval_raw = build_honest_eval_payload(prereg)

    primary_proj = _project_for_public(primary_raw, visibility)
    audit_proj = _project_for_public(audit_archive, visibility)
    presets_proj = _project_review_presets_for_public(review_presets, visibility)
    eval_proj = _project_eval_for_public(eval_raw, visibility)

    measured_compute_ms = max(
        measured_story_compute_ms,
        max(1, round((time.perf_counter() - t_pipeline_start) * 1000)),
    )
    choreographed_replay_duration_ms = 35000
    replay_events = build_replay_events(
        primary_proj,
        measured_compute_ms=measured_compute_ms,
        stage_real_ms=primary_raw.get("stage_compute_ms"),
        choreographed_replay_duration_ms=choreographed_replay_duration_ms,
    )

    # Atomic stage-then-swap export from an empty temp directory
    parent_dir = out_dir.parent
    parent_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="shipdiff_v3_export_", dir=parent_dir))
    try:
        artifacts = {
            "primary_report": primary_proj,
            "replay_events": replay_events,
            "review_presets": presets_proj,
            "historical_audit": audit_proj,
            "canary_test_run": canary_payload,
            "eval_v3": eval_proj,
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
            real_duration_ms=measured_compute_ms,
            replay_duration_ms=choreographed_replay_duration_ms,
            measured_compute_ms=measured_compute_ms,
            measured_story_compute_ms=measured_story_compute_ms,
            choreographed_replay_duration_ms=choreographed_replay_duration_ms,
            allowed_features=[
                "story_replay",
                "market_split",
                "evidence_drilldown",
                "redesign_card",
                "auto_recompute_review",
                "canary_self_check",
                "historical_audit",
            ],
            files=file_entries,
        )
        (tmp_dir / "manifest.json").write_text(
            json.dumps(manifest.model_dump(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        # Penetration check BEFORE atomic swap (G15)
        markers = list(forbidden_markers or []) + ["SYN-TKT-", "byod_sample.csv", "MerchantSupportPortal"]
        if visibility == "public_safe":
            markers.extend(
                [
                    "gplay:",
                    "apple:",
                    "79e0c7d4",
                    "com.wondershare.filmorago",
                    "com.arashivision.insta360akiko",
                    "wink_benchmark",
                ]
            )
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
