"""Honest Pytest Gate Reporter for ShipDiff V3 Bundle (Phase 2 / B7).

Refuses to fabricate synthetic green gate lights when pytest has not been executed
for the current git commit. Executes real pytest with `--junitxml`, parses every
testcase timing and status, caches `_latest_gates_report.json` under `engine/data/runs/`,
and atomically updates `gates_report.<sha10>.json` + `manifest.json` in `data-v3`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shipdiff.v3.contracts import SCHEMA_VERSION, sha256_short

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_V3_WEB_DATA_DIR = PROJECT_ROOT / "web" / "public-v3" / "data-v3"
_DEFAULT_LATEST_GATES_CACHE_PATH = PROJECT_ROOT / "engine" / "data" / "runs" / "_latest_gates_report.json"
LATEST_GATES_CACHE_PATH = _DEFAULT_LATEST_GATES_CACHE_PATH

_GATE_RE = re.compile(r"(?:^|_)g(\d{2})(?:_|$)", re.IGNORECASE)
_T_RE = re.compile(r"(?:^|_)t(\d{2})(?:_|$)", re.IGNORECASE)
_TASK_RE = re.compile(r"(?:^|_)task_?(\d+)(?:_|$)", re.IGNORECASE)
_BLOCK_B_RE = re.compile(r"(?:^|_)b(\d{1,2})(?:_|$)", re.IGNORECASE)


def get_current_git_commit(cwd: Path | None = None) -> str | None:
    """Return short git HEAD SHA in PROJECT_ROOT, or None if unavailable."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(cwd or PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    sha = (proc.stdout or "").strip()
    return sha or None


def build_unrun_gates_report(git_commit: str | None = None) -> dict[str, Any]:
    """Return honest ungenerated gates_report payload (refuses synthetic green lights)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "not_generated",
        "is_measured_run": False,
        "all_passed": None,
        "git_commit": git_commit,
        "executed_at_utc": None,
        "total_tests": 0,
        "passed_tests": 0,
        "failed_tests": 0,
        "skipped_tests": 0,
        "total_duration_ms": 0,
        "note_zh": "尚未运行 export-gates-report-v3 实测 pytest，拒绝展示虚假绿灯。",
        "note_en": "Pytest gates have not been executed for this build; refusing to render synthetic green lights.",
        "cases": [],
    }


def get_or_build_gates_report_payload(cache_path: Path | None = None) -> dict[str, Any]:
    """Return cached measured pytest report if matching current git commit, else honest unrun payload."""
    current_commit = get_current_git_commit()
    resolved_cache = Path(cache_path) if cache_path is not None else LATEST_GATES_CACHE_PATH

    # Keep pytest runs hermetic against leftover global cache unless explicitly overridden/monkeypatched
    using_default_global_cache = (cache_path is None and resolved_cache == _DEFAULT_LATEST_GATES_CACHE_PATH)
    if using_default_global_cache and os.environ.get("PYTEST_CURRENT_TEST"):
        return build_unrun_gates_report(current_commit)

    if resolved_cache.exists():
        try:
            cached = json.loads(resolved_cache.read_text(encoding="utf-8"))
            if (
                isinstance(cached, dict)
                and cached.get("status") == "measured_pytest_run"
                and current_commit is not None
                and cached.get("git_commit") == current_commit
            ):
                return cached
        except Exception:
            pass

    return build_unrun_gates_report(current_commit)


def _infer_gate_ids(name: str, classname: str) -> list[str]:
    gate_ids: list[str] = []
    for m in _GATE_RE.findall(name):
        gid = f"G{m}"
        if gid not in gate_ids:
            gate_ids.append(gid)
    for m in _T_RE.findall(name):
        tid = f"T{m}"
        if tid not in gate_ids:
            gate_ids.append(tid)
    for m in _TASK_RE.findall(name):
        tkid = f"TASK{m}"
        if tkid not in gate_ids:
            gate_ids.append(tkid)
    for m in _BLOCK_B_RE.findall(name):
        num = int(m)
        if 1 <= num <= 11:
            bid = f"B{num}"
            if bid not in gate_ids:
                gate_ids.append(bid)
            if "PHASE2" not in gate_ids:
                gate_ids.append("PHASE2")

    low_name = name.lower()
    if any(
        kw in low_name
        for kw in (
            "phase2",
            "phase_2",
            "block_a",
            "block_b",
            "cohort_atoms",
            "capture_window",
            "sql_projection",
            "card_flight",
            "corpus_stats",
            "gates_report",
            "live_server",
            "live_app",
        )
    ):
        if "PHASE2" not in gate_ids:
            gate_ids.append("PHASE2")

    if not gate_ids:
        low_cls = classname.lower()
        if "test_utf16_l1" in low_cls:
            gate_ids.append("L1_UTF16")
        elif "test_stats" in low_cls:
            gate_ids.append("STATS_CORE")
        elif "test_fetchers" in low_cls:
            gate_ids.append("FETCHERS")
        elif "test_pipeline_eval" in low_cls:
            gate_ids.append("PIPELINE_CORE")
        else:
            gate_ids.append("V3_GATE")

    return gate_ids


def _parse_junit_xml(xml_path: Path) -> list[dict[str, Any]]:
    if not xml_path.exists():
        return []
    tree = ET.parse(xml_path)
    root = tree.getroot()
    cases: list[dict[str, Any]] = []
    for tc in root.iter("testcase"):
        name = str(tc.attrib.get("name") or "")
        classname = str(tc.attrib.get("classname") or "")
        try:
            duration_ms = round(float(tc.attrib.get("time") or 0.0) * 1000.0, 3)
        except ValueError:
            duration_ms = 0.0

        if tc.find("failure") is not None or tc.find("error") is not None:
            status = "failed"
        elif tc.find("skipped") is not None:
            status = "skipped"
        else:
            status = "passed"

        gate_ids = _infer_gate_ids(name, classname)
        cases.append(
            {
                "name": name,
                "classname": classname,
                "status": status,
                "duration_ms": duration_ms,
                "gate_id": gate_ids[0],
                "gate_ids": gate_ids,
            }
        )
    return cases


def run_and_export_gates_report_v3(
    *,
    out_dir: Path | None = None,
    pytest_targets: list[str] | None = None,
    cache_path: Path | None = None,
) -> dict[str, Any]:
    """Execute pytest with JUnit XML, cache measured report, and update V3 bundle + manifest atomically."""
    resolved_out_dir = Path(out_dir) if out_dir is not None else DEFAULT_V3_WEB_DATA_DIR
    targets = list(pytest_targets) if pytest_targets is not None else [str(PROJECT_ROOT / "engine" / "tests")]
    resolved_cache = Path(cache_path) if cache_path is not None else LATEST_GATES_CACHE_PATH

    child_env = dict(os.environ)
    child_env.pop("PYTEST_CURRENT_TEST", None)

    with tempfile.TemporaryDirectory(prefix="shipdiff_gates_junit_") as td:
        tmp_xml = Path(td) / "pytest_junit.xml"
        cmd = [sys.executable, "-m", "pytest", *targets, f"--junitxml={tmp_xml}", "-q"]
        t0 = time.perf_counter()
        proc = subprocess.run(
            cmd,
            cwd=str(PROJECT_ROOT),
            env=child_env,
            capture_output=True,
            text=True,
            check=False,
        )
        total_duration_ms = max(1, round((time.perf_counter() - t0) * 1000))
        cases = _parse_junit_xml(tmp_xml)

    total_tests = len(cases)
    passed_tests = sum(1 for c in cases if c["status"] == "passed")
    failed_tests = sum(1 for c in cases if c["status"] == "failed")
    skipped_tests = sum(1 for c in cases if c["status"] == "skipped")
    all_passed = bool(proc.returncode == 0 and total_tests > 0 and failed_tests == 0)
    git_commit = get_current_git_commit()
    executed_at_utc = datetime.now(timezone.utc).isoformat()

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "status": "measured_pytest_run",
        "is_measured_run": True,
        "all_passed": all_passed,
        "pytest_exit_code": int(proc.returncode),
        "git_commit": git_commit,
        "executed_at_utc": executed_at_utc,
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "failed_tests": failed_tests,
        "skipped_tests": skipped_tests,
        "total_duration_ms": total_duration_ms,
        "note_zh": (
            f"实测 pytest 完成：{passed_tests}/{total_tests} 通过（commit {git_commit or 'unknown'}）。"
            if all_passed
            else f"实测 pytest 未全通过：失败 {failed_tests} / 总计 {total_tests}。"
        ),
        "note_en": (
            f"Measured pytest run complete: {passed_tests}/{total_tests} passed (commit {git_commit or 'unknown'})."
            if all_passed
            else f"Measured pytest run failed: {failed_tests} failed out of {total_tests}."
        ),
        "cases": cases,
    }

    raw_json = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    raw_bytes = raw_json.encode("utf-8")
    h = sha256_short(raw_json, 10)
    fname = f"gates_report.{h}.json"

    # 1. Save latest measured cache (gitignored under engine/data/runs/)
    resolved_cache.parent.mkdir(parents=True, exist_ok=True)
    tmp_cache = resolved_cache.parent / f".{resolved_cache.name}.tmp"
    tmp_cache.write_text(raw_json, encoding="utf-8")
    tmp_cache.replace(resolved_cache)

    # 2. Write gates_report.<sha10>.json into out_dir and clean stale gates_report.*.json
    resolved_out_dir.mkdir(parents=True, exist_ok=True)
    target_path = resolved_out_dir / fname
    tmp_out = resolved_out_dir / f".{fname}.tmp"
    tmp_out.write_text(raw_json, encoding="utf-8")
    tmp_out.replace(target_path)
    for existing in resolved_out_dir.glob("gates_report.*.json"):
        if existing.name != fname:
            existing.unlink(missing_ok=True)

    # 3. Atomically update manifest.json if present in out_dir
    manifest_path = resolved_out_dir / "manifest.json"
    manifest_updated = False
    if manifest_path.exists():
        manifest_obj = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(manifest_obj, dict):
            files_map = dict(manifest_obj.get("files") or {})
            files_map["gates_report"] = {
                "file": fname,
                "sha256": h,
                "bytes": len(raw_bytes),
            }
            manifest_obj["files"] = files_map
            manifest_obj["release_id"] = f"rel_v3_{sha256_short(files_map, 10)}"
            manifest_raw = json.dumps(manifest_obj, ensure_ascii=False, indent=2) + "\n"
            tmp_manifest = resolved_out_dir / ".manifest.json.tmp"
            tmp_manifest.write_text(manifest_raw, encoding="utf-8")
            tmp_manifest.replace(manifest_path)
            manifest_updated = True

    return {
        **payload,
        "exported_file": str(target_path),
        "sha256": h,
        "bytes": len(raw_bytes),
        "manifest_updated": manifest_updated,
    }
