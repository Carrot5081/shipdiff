"""Whitelist Static V3 Bundle Exporter, SQL Projection Builder, Replay Event Compiler, and Penetration Scanner.

Implements D15, D17, D19, D20, G11, G13, G15, and Phase 2 Block A (B1–B11):
- Builds into a clean target directory (NEVER copies legacy web/public/data full-text shards!).
- Atomically writes versioned JSONs + text-free `sql_projection.<sha10>.sqlite` + `manifest.json` with SHA-256 digests.
- Automatically re-executes EVERY Metric & Audit SQL against `sql_projection.sqlite` before swap, asserting 100% (k, n) parity in BOTH `local_interview` and `public_safe`.
- Physically strips private BYOD markers & runs recursive byte + UTF-8 penetration check (G15).
- Separates real measured compute wall-clock milliseconds strictly from the 35s choreographed replay timeline.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any

from shipdiff.v3.contracts import EventV3, PublicManifestV3, SCHEMA_VERSION, Visibility, sha256_short
from shipdiff.v3.mcp_server import build_mcp_transcript_payload
from shipdiff.v3.model_port import run_canary_self_check
from shipdiff.v3.stats_engine import (
    DEFAULT_ARCHIVE_DB,
    DEFAULT_PREREG,
    compute_card_flight_samples,
    compute_corpus_stats,
    compute_filmora_capture_windows,
    compute_filmora_cohort_atoms,
    compute_filmora_primary_story,
    compute_historical_audit_cases,
    execute_metric_sql,
    load_preregistration,
    open_readonly_db,
    to_iso_day,
    to_iso_week,
)
from shipdiff.v3.tools_and_agent import (
    ReviewConclusionAgent,
    ScopedReadOnlyToolbox,
    build_tool_golden_cases,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_V3_WEB_DATA_DIR = PROJECT_ROOT / "web" / "public-v3" / "data-v3"

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Consistent neutral slugs shared across sql_projection.sqlite and public_safe SQL params (B4)
_PUBLIC_SQL_MATCHUP_MAP: dict[str, str] = {
    "capcut_vs_filmora": "case_video_editors",
    "dji_vs_insta360": "case_action_cameras",
    "anker_vs_ecoflow": "case_portable_power",
}
_PUBLIC_SQL_BRAND_MAP: dict[str, str] = {
    "filmora": "leading_video_editor",
    "capcut": "peer_short_video_editor",
    "wink_benchmark": "portrait_reference_app",
    "insta360": "panoramic_action_cam_app",
    "dji": "aerial_imaging_app",
    "anker": "charging_power_brand_a",
    "ecoflow": "portable_power_brand_b",
}

_PUBLIC_REPLACEMENTS_ZH: tuple[tuple[str, str], ...] = (
    ("com.wondershare.filmorago", "leading_video_editor_pkg"),
    ("com.arashivision.insta360akiko", "panoramic_action_cam_pkg"),
    ("CapCut vs Filmora", "头部短视频剪辑竞品 vs 某头部出海视频剪辑应用"),
    ("CapCut + Filmora", "头部短视频剪辑竞品 + 某头部出海视频剪辑应用"),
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
    ("CapCut + Filmora", "Short-Form Video Editor Peer + Leading Global Video Editor App"),
    ("wink_benchmark", "portrait_reference_app"),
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

_EXCERPT_CI_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"com\.wondershare\.filmorago", re.IGNORECASE), "leading_video_editor_pkg", "leading_video_editor_pkg"),
    (re.compile(r"com\.arashivision\.insta360akiko", re.IGNORECASE), "panoramic_action_cam_pkg", "panoramic_action_cam_pkg"),
    (re.compile(r"wink_benchmark", re.IGNORECASE), "人像精修参照应用", "Portrait Reference App"),
    (re.compile(r"filmora", re.IGNORECASE), "某视频剪辑应用", "Video Editor App"),
    (re.compile(r"capcut", re.IGNORECASE), "短视频剪辑竞品", "Short-Form Video Peer"),
    (re.compile(r"\bwink\b", re.IGNORECASE), "人像精修参照应用", "Portrait Reference App"),
    (re.compile(r"insta360", re.IGNORECASE), "全景运动相机应用", "Panoramic Action Cam App"),
    (re.compile(r"\bdji\b", re.IGNORECASE), "航拍影像应用", "Aerial Imaging App"),
    (re.compile(r"ecoflow|正浩", re.IGNORECASE), "户外移动储能品牌", "Outdoor Power Brand"),
    (re.compile(r"anker|安克", re.IGNORECASE), "出海充电储能品牌", "Charging Power Brand"),
)


def _scrub_public_text(text: str, *, lang: str = "auto", case_insensitive_brands: bool = False) -> str:
    if not text:
        return text
    resolved_lang = lang
    if resolved_lang == "auto":
        resolved_lang = "zh" if _CJK_RE.search(text) else "en"
    out = text
    if case_insensitive_brands:
        for pat, repl_zh, repl_en in _EXCERPT_CI_PATTERNS:
            out = pat.sub(repl_zh if resolved_lang == "zh" else repl_en, out)
    table = _PUBLIC_REPLACEMENTS_ZH if resolved_lang == "zh" else _PUBLIC_REPLACEMENTS_EN
    for target, repl in table:
        if target in out:
            out = out.replace(target, repl)
    return out


def _map_sql_param_for_public(param: Any) -> Any:
    if not isinstance(param, str):
        return param
    if param in _PUBLIC_SQL_MATCHUP_MAP:
        return _PUBLIC_SQL_MATCHUP_MAP[param]
    if param in _PUBLIC_SQL_BRAND_MAP:
        return _PUBLIC_SQL_BRAND_MAP[param]
    return param


def _neutralize_fetch_target(target: str) -> str:
    parts = str(target).split(":")
    locale = parts[-1] if parts else "en_us"
    return f"leading_video_editor:{locale}"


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


def _project_capture_window_entry_for_public(win: dict[str, Any]) -> None:
    if isinstance(win.get("target"), str):
        win["target"] = _neutralize_fetch_target(win["target"])
    if isinstance(win.get("earliest_created_at"), str):
        win["earliest_created_at"] = to_iso_week(win["earliest_created_at"]) or win["earliest_created_at"]
    if isinstance(win.get("latest_created_at"), str):
        win["latest_created_at"] = to_iso_week(win["latest_created_at"]) or win["latest_created_at"]


def _project_for_public(payload: dict[str, Any], visibility: Visibility) -> dict[str, Any]:
    """Project V3 bundle payloads (`primary_report`, `historical_audit`, `cohort_atoms`, `capture_windows`, `card_flight_samples`, etc.) into `public_safe` form.

    Leaves `local_interview` (and `private`) 100% real-named and untouched.
    NEVER mutates `segment_text` or `verbatim_quote` on citations so UTF-16 offsets remain 100% valid.
    Maps SQL parameters to consistent neutral slugs matching `sql_projection.sqlite` so `copyable=True` & `sql_executable=True` hold in `public_safe`.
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
            _neutralize_citation_for_public(proj["showcase_citation"], _PUBLIC_SQL_BRAND_MAP["filmora"])

        for c in proj.get("evidence_samples", []):
            if isinstance(c, dict):
                _neutralize_citation_for_public(c, _PUBLIC_SQL_BRAND_MAP["filmora"])

        for win in proj.get("capture_windows_summary", []):
            if isinstance(win, dict):
                _project_capture_window_entry_for_public(win)

        for sc_obj in proj.get("scopes", {}).values():
            if not isinstance(sc_obj, dict):
                continue
            sc_obj["brand_ids"] = [_map_sql_param_for_public(b) for b in sc_obj.get("brand_ids", [])]
            sc_obj["reference_only_excluded"] = [
                _map_sql_param_for_public(b) for b in sc_obj.get("reference_only_excluded", [])
            ]
            params = sc_obj.get("member_query_params")
            if isinstance(params, list):
                sc_obj["member_query_params"] = [_map_sql_param_for_public(p) for p in params]
            if isinstance(sc_obj.get("excluded_reason_zh"), str):
                sc_obj["excluded_reason_zh"] = _scrub_public_text(sc_obj["excluded_reason_zh"], lang="zh")
            if isinstance(sc_obj.get("excluded_reason_en"), str):
                sc_obj["excluded_reason_en"] = _scrub_public_text(sc_obj["excluded_reason_en"], lang="en")

        for m_obj in proj.get("metrics", {}).values():
            if not isinstance(m_obj, dict):
                continue
            params = m_obj.get("sql_params")
            if isinstance(params, list):
                m_obj["sql_params"] = [_map_sql_param_for_public(p) for p in params]
            m_obj["copyable"] = True
            m_obj["sql_executable"] = True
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
            cf["primary_brands"] = [_map_sql_param_for_public(b) for b in cf.get("primary_brands", [])]
            cf["reference_only"] = [_map_sql_param_for_public(b) for b in cf.get("reference_only", [])]
            if isinstance(cf.get("sql_params"), list):
                cf["sql_params"] = [_map_sql_param_for_public(p) for p in cf["sql_params"]]

        dji = proj.get("dji_vs_insta360")
        if isinstance(dji, dict):
            for c in dji.get("extracted_citations", []):
                if isinstance(c, dict):
                    _neutralize_citation_for_public(c, _PUBLIC_SQL_BRAND_MAP["insta360"])
            if isinstance(dji.get("sql_params"), list):
                dji["sql_params"] = [_map_sql_param_for_public(p) for p in dji["sql_params"]]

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
            nb = item.get("numeric_breakdown")
            if isinstance(nb, dict):
                for part in nb.get("parts", []):
                    if not isinstance(part, dict):
                        continue
                    if isinstance(part.get("label_zh"), str):
                        part["label_zh"] = _scrub_public_text(part["label_zh"], lang="zh")
                    if isinstance(part.get("label_en"), str):
                        part["label_en"] = _scrub_public_text(part["label_en"], lang="en")

    # 3. B1 cohort_atoms projection (week-coarsen created_day)
    if "atoms" in proj and isinstance(proj.get("atoms"), list):
        proj["date_granularity"] = "iso_week"
        for atom in proj["atoms"]:
            if isinstance(atom, dict) and isinstance(atom.get("created_day"), str):
                atom["created_day"] = to_iso_week(atom["created_day"]) or atom["created_day"]

    # 4. B2 capture_windows projection (neutralize target & week-coarsen review dates)
    if "windows" in proj and isinstance(proj.get("windows"), list):
        proj["date_granularity"] = "iso_week"
        for win in proj["windows"]:
            if isinstance(win, dict):
                _project_capture_window_entry_for_public(win)
        by_mkt = proj.get("by_market")
        if isinstance(by_mkt, dict):
            for win in by_mkt.values():
                if isinstance(win, dict):
                    _project_capture_window_entry_for_public(win)

    # 5. B6 card_flight_samples projection (week-coarsen created_day & neutralize brand mentions in excerpts)
    if "cards" in proj and isinstance(proj.get("cards"), list):
        proj["date_granularity"] = "iso_week"
        for card in proj["cards"]:
            if not isinstance(card, dict):
                continue
            if isinstance(card.get("created_day"), str):
                card["created_day"] = to_iso_week(card["created_day"]) or card["created_day"]
            if isinstance(card.get("excerpt"), str):
                scrubbed = _scrub_public_text(
                    card["excerpt"],
                    lang="auto",
                    case_insensitive_brands=True,
                )
                if len(scrubbed) > 120:
                    scrubbed = scrubbed[:117].rstrip() + "…"
                card["excerpt"] = scrubbed

    return proj


def _scrub_json_tree_for_public(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _scrub_json_tree_for_public(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_scrub_json_tree_for_public(x) for x in node]
    if isinstance(node, str):
        return _scrub_public_text(node, lang="auto")
    return node


def _project_review_presets_for_public(
    presets: list[dict[str, Any]],
    visibility: Visibility,
) -> list[dict[str, Any]]:
    if visibility != "public_safe":
        return presets
    return _scrub_json_tree_for_public(json.loads(json.dumps(presets, ensure_ascii=False)))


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


def _project_mcp_or_golden_for_public(
    payload: dict[str, Any],
    visibility: Visibility,
) -> dict[str, Any]:
    if visibility != "public_safe":
        return payload
    return _scrub_json_tree_for_public(json.loads(json.dumps(payload, ensure_ascii=False)))


def build_sql_projection_sqlite(
    archive_conn: sqlite3.Connection,
    dest_path: Path,
    visibility: Visibility,
) -> int:
    """Build text-free, raw-ID-free SQLite projection for browser sql.js verification (B4).

    Contains ONLY metadata columns needed by Metric & Audit SQLs:
    - `record_id`: `aid = sha256_short(raw_record_id, 12)` (zero raw `gplay:`/`apple:` IDs)
    - `has_reply`: `0` or `1`
    - `reply_content`: `'1'` when `has_reply == 1` else `NULL` (1-byte boolean sentinel, zero real reply text)
    - `matchup_id`, `brand_id`: mapped to deterministic neutral slugs in `public_safe`
    """
    rows = archive_conn.execute(
        """
        SELECT record_id, matchup_id, brand_id, source, market, version, rating, created_at, reply_content
        FROM records
        WHERE (matchup_id = 'capcut_vs_filmora' AND source = 'google_play')
           OR (matchup_id = 'dji_vs_insta360' AND source = 'google_play' AND brand_id = 'insta360')
        ORDER BY record_id ASC
        """
    ).fetchall()

    if dest_path.exists():
        dest_path.unlink()

    pconn = sqlite3.connect(str(dest_path))
    try:
        pconn.execute("PRAGMA journal_mode=DELETE;")
        pconn.execute("PRAGMA synchronous=OFF;")
        pconn.execute(
            """
            CREATE TABLE records (
                record_id TEXT PRIMARY KEY,
                matchup_id TEXT NOT NULL,
                brand_id TEXT NOT NULL,
                source TEXT NOT NULL,
                market TEXT,
                version TEXT,
                rating INTEGER,
                created_at TEXT,
                created_day TEXT,
                has_reply INTEGER NOT NULL,
                reply_content TEXT
            );
            """
        )
        pconn.execute(
            "CREATE INDEX idx_proj_matchup_brand_src ON records(matchup_id, brand_id, source);"
        )

        is_pub = visibility == "public_safe"
        batch_tuples: list[tuple[Any, ...]] = []
        for r in rows:
            aid = sha256_short(str(r["record_id"]), 12)
            raw_m = str(r["matchup_id"])
            raw_b = str(r["brand_id"])
            m_id = _PUBLIC_SQL_MATCHUP_MAP.get(raw_m, raw_m) if is_pub else raw_m
            b_id = _PUBLIC_SQL_BRAND_MAP.get(raw_b, raw_b) if is_pub else raw_b
            c_day = to_iso_week(r["created_at"]) if is_pub else to_iso_day(r["created_at"])
            has_rep = 1 if (r["reply_content"] is not None and str(r["reply_content"]).strip() != "") else 0
            rep_sentinel = "1" if has_rep == 1 else None
            batch_tuples.append(
                (
                    aid,
                    m_id,
                    b_id,
                    str(r["source"]),
                    r["market"],
                    r["version"],
                    r["rating"],
                    c_day,
                    c_day,
                    has_rep,
                    rep_sentinel,
                )
            )

        pconn.executemany(
            """
            INSERT INTO records (
                record_id, matchup_id, brand_id, source, market, version, rating,
                created_at, created_day, has_reply, reply_content
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            batch_tuples,
        )
        pconn.commit()
        pconn.execute("VACUUM;")
        pconn.commit()
    finally:
        pconn.close()

    return len(rows)


def verify_sql_projection_parity(
    proj_sqlite_path: Path,
    primary_report: dict[str, Any],
    historical_audit: dict[str, Any],
) -> None:
    """Open `sql_projection.sqlite` read-only and verify schema safety + 100% (k, n) parity across all SQLs."""
    ro_conn = open_readonly_db(proj_sqlite_path)
    try:
        cols = {
            str(r[1])
            for r in ro_conn.execute("PRAGMA table_info(records)").fetchall()
        }
        forbidden_cols = {"full_text", "body", "title", "author_hash", "extra_json", "source_record_id"}
        leaked_cols = cols & forbidden_cols
        if leaked_cols:
            raise RuntimeError(f"sql_projection.sqlite leaked forbidden columns: {sorted(leaked_cols)}")

        # Verify reply_content holds ONLY NULL or '1' (zero real reply text!)
        distinct_replies = {
            r[0] for r in ro_conn.execute("SELECT DISTINCT reply_content FROM records").fetchall()
        }
        if not distinct_replies.issubset({None, "1"}):
            raise RuntimeError(f"sql_projection.sqlite leaked non-sentinel reply_content: {distinct_replies}")

        # 1. Re-execute every Metric SQL in primary_report
        for mid, m_obj in primary_report.get("metrics", {}).items():
            pk, pn = execute_metric_sql(ro_conn, m_obj["sql_query"], m_obj["sql_params"])
            if (pk, pn) != (m_obj["k"], m_obj["n"]):
                raise RuntimeError(
                    f"sql_projection parity mismatch on metric {mid}: projection={(pk, pn)} vs archive={(m_obj['k'], m_obj['n'])}"
                )

        # 2. Re-execute Scope member_query_sql row counts
        agg = primary_report["aggregate"]
        expected_scope_counts = {
            "scope_filmora_early": agg["early"]["n"],
            "scope_filmora_late": agg["late"]["n"],
            "scope_filmora_all_cohorts": agg["in_cohort_total"],
        }
        for sid, sc_obj in primary_report.get("scopes", {}).items():
            if sid in expected_scope_counts:
                rows = ro_conn.execute(sc_obj["member_query_sql"], sc_obj["member_query_params"]).fetchall()
                if len(rows) != expected_scope_counts[sid]:
                    raise RuntimeError(
                        f"sql_projection scope count mismatch on {sid}: {len(rows)} vs {expected_scope_counts[sid]}"
                    )

        # 3. Re-execute historical_audit bilateral & DJI/Insta360 SQLs
        cf = historical_audit["capcut_vs_filmora"]
        cf_k, _ = execute_metric_sql(ro_conn, cf["sql_query"], cf["sql_params"])
        if cf_k != cf["primary_unreplied_low_star"]:
            raise RuntimeError(
                f"sql_projection CapCut/Filmora parity mismatch: {cf_k} vs {cf['primary_unreplied_low_star']}"
            )

        dji = historical_audit["dji_vs_insta360"]
        dji_k, dji_n = execute_metric_sql(ro_conn, dji["sql_query"], dji["sql_params"])
        if (dji_k, dji_n) != (dji["insta360_play_unreplied_low_total"], dji["insta360_play_total"]):
            raise RuntimeError(
                f"sql_projection Insta360 parity mismatch: {(dji_k, dji_n)} vs {(dji['insta360_play_unreplied_low_total'], dji['insta360_play_total'])}"
            )
    finally:
        ro_conn.close()


def _load_gates_report_payload(visibility: Visibility) -> dict[str, Any]:
    try:
        from shipdiff.v3.gates_reporter import get_or_build_gates_report_payload

        payload = get_or_build_gates_report_payload()
    except Exception:
        payload = {
            "schema_version": SCHEMA_VERSION,
            "status": "not_generated",
            "is_measured_run": False,
            "all_passed": None,
            "git_commit": None,
            "executed_at_utc": None,
            "total_tests": 0,
            "passed_tests": 0,
            "failed_tests": 0,
            "skipped_tests": 0,
            "total_duration_ms": 0,
            "cases": [],
        }
    if visibility == "public_safe":
        return _scrub_json_tree_for_public(json.loads(json.dumps(payload, ensure_ascii=False)))
    return payload


def scan_directory_for_private_markers(target_dir: Path, forbidden_markers: list[str]) -> list[str]:
    """Recursive penetration test across text & binary files (incl. .sqlite) ensuring zero private leaks (G15)."""
    hits: list[str] = []
    for p in sorted(target_dir.rglob("*")):
        if not p.is_file():
            continue
        try:
            raw_bytes = p.read_bytes()
        except Exception:
            continue
        text = raw_bytes.decode("utf-8", errors="ignore")
        for marker in forbidden_markers:
            if not marker:
                continue
            if marker.encode("utf-8") in raw_bytes or marker in text:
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
    """Whitelist atomic export into clean directory with SHA-256 manifest, SQLite projection verification, and penetration scan (G15)."""
    t_pipeline_start = time.perf_counter()
    prereg = load_preregistration(prereg_path)
    seed = int(prereg.get("seed", 20261231))

    # Atomic stage-then-swap export from an empty temp directory
    parent_dir = out_dir.parent
    parent_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="shipdiff_v3_export_", dir=parent_dir))

    try:
        conn = open_readonly_db(db_path)
        try:
            t_story_start = time.perf_counter()
            primary_raw = compute_filmora_primary_story(conn, prereg)
            measured_story_compute_ms = max(1, round((time.perf_counter() - t_story_start) * 1000))
            audit_archive = compute_historical_audit_cases(conn)
            cohort_atoms_raw = compute_filmora_cohort_atoms(conn, primary_raw, prereg)
            capture_windows_raw = compute_filmora_capture_windows(
                conn,
                prereg,
                snapshot_id=primary_raw["snapshot"]["snapshot_id"],
                cutoff_utc=primary_raw["snapshot"]["cutoff_utc"],
            )
            card_flight_raw = compute_card_flight_samples(conn, seed=seed, per_platform=12)
            corpus_stats_payload = compute_corpus_stats(conn)

            tmp_sqlite_stage = tmp_dir / "_sql_projection_stage.sqlite"
            build_sql_projection_sqlite(conn, tmp_sqlite_stage, visibility)
        finally:
            conn.close()

        # Build deterministic pre-recorded auto-recompute traces against bundled static pool so 100% of verified_citation_ids resolve!
        toolbox_raw = ScopedReadOnlyToolbox(primary_raw, audit_archive)
        agent = ReviewConclusionAgent(toolbox_raw, live_port=None)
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
        cohort_atoms_proj = _project_for_public(cohort_atoms_raw, visibility)
        capture_windows_proj = _project_for_public(capture_windows_raw, visibility)
        card_flight_proj = _project_for_public(card_flight_raw, visibility)
        presets_proj = _project_review_presets_for_public(review_presets, visibility)
        eval_proj = _project_eval_for_public(eval_raw, visibility)

        # Build tool_golden_cases directly against projected primary_report so TS/Python toolbox parity holds bit-for-bit!
        toolbox_proj = ScopedReadOnlyToolbox(primary_proj, audit_proj)
        tool_golden_raw = build_tool_golden_cases(toolbox_proj)
        tool_golden_proj = _project_mcp_or_golden_for_public(tool_golden_raw, visibility)

        mcp_transcript_raw = build_mcp_transcript_payload(db_path=db_path, primary_report=primary_raw)
        mcp_transcript_proj = _project_mcp_or_golden_for_public(mcp_transcript_raw, visibility)

        gates_report_proj = _load_gates_report_payload(visibility)

        # Hard invariant (§7.1): Every verified_citation_id in review_presets MUST resolve inside primary_report!
        known_cids = {
            primary_proj["showcase_citation"]["citation_id"],
            *(c["citation_id"] for c in primary_proj["evidence_samples"]),
        }
        for preset in presets_proj:
            for cid in preset["verified_citation_ids"]:
                if cid not in known_cids:
                    raise RuntimeError(f"Preset {preset['id']} references unbundled citation_id {cid}")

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

        # Finalize binary sql_projection.<sha10>.sqlite digest & run mandatory SQL parity re-execution!
        sqlite_bytes = tmp_sqlite_stage.read_bytes()
        sqlite_sha10 = hashlib.sha256(sqlite_bytes).hexdigest()[:10]
        sqlite_fname = f"sql_projection.{sqlite_sha10}.sqlite"
        sqlite_final_path = tmp_dir / sqlite_fname
        tmp_sqlite_stage.rename(sqlite_final_path)

        verify_sql_projection_parity(sqlite_final_path, primary_proj, audit_proj)

        json_artifacts = {
            "primary_report": primary_proj,
            "replay_events": replay_events,
            "review_presets": presets_proj,
            "historical_audit": audit_proj,
            "canary_test_run": canary_payload,
            "eval_v3": eval_proj,
            "cohort_atoms": cohort_atoms_proj,
            "capture_windows": capture_windows_proj,
            "mcp_transcript": mcp_transcript_proj,
            "tool_golden_cases": tool_golden_proj,
            "card_flight_samples": card_flight_proj,
            "gates_report": gates_report_proj,
            "corpus_stats": corpus_stats_payload,
        }
        file_entries: dict[str, dict[str, Any]] = {}
        for name, data in json_artifacts.items():
            raw = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            h = sha256_short(raw, 10)
            fname = f"{name}.{h}.json"
            (tmp_dir / fname).write_text(raw, encoding="utf-8")
            file_entries[name] = {"file": fname, "sha256": h, "bytes": len(raw.encode("utf-8"))}

        file_entries["sql_projection"] = {
            "file": sqlite_fname,
            "sha256": sqlite_sha10,
            "bytes": len(sqlite_bytes),
        }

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
                "capture_windows",
                "cohort_atoms",
                "sql_projection",
                "evidence_drilldown",
                "redesign_card",
                "auto_recompute_review",
                "mcp_transcript",
                "tool_golden_cases",
                "card_flight_samples",
                "canary_self_check",
                "historical_audit",
                "gates_report",
                "corpus_stats",
            ],
            files=file_entries,
        )
        (tmp_dir / "manifest.json").write_text(
            json.dumps(manifest.model_dump(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        # Penetration check BEFORE atomic swap across ALL JSONs and raw SQLite bytes (G15)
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
