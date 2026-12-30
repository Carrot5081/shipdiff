"""Preregistered Zero-Leakage Blind Sheet Exporter & Honest V3 Evaluation Engine (Task 5A & 5B).

Enforces strict scientific integrity:
- Exports 20 `dev_20` + 40 `blind_40` blind coding sheets from read-only SQLite `records` ONLY
  (zero `extractions` join, zero model predictions, zero legacy gold labels, zero BYOD, zero showcase/fresh-16 overlap).
- Refuses to fabricate or emit placeholder evaluation scores when human blind annotations are missing or unfilled.
- Keeps `dev_20`, `blind_40`, and optional `legacy_120_internal_regression` strictly separated (never pooled).
- Reports alignment, overall accuracy, fixed-taxonomy per-class & macro-F1, selective risk/coverage
  (false abstain vs false answer), first-pass vs post-repair L1 verbatim quote grounding, exact dual-annotator
  Cohen's kappa, and measured cost/latency.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from shipdiff.v3.contracts import (
    BUSINESS_CATEGORIES_V3,
    SCHEMA_VERSION,
    TAXONOMY_VERSION_V3,
    sha256_short,
)
from shipdiff.v3.stats_engine import (
    DEFAULT_ARCHIVE_DB,
    DEFAULT_PREREG,
    PROJECT_ROOT,
    derive_reply_state,
    load_preregistration,
    open_readonly_db,
)

CANONICAL_9: tuple[str, ...] = (*BUSINESS_CATEGORIES_V3, "ABSTAIN")

BLIND_ROW_COLUMNS: tuple[str, ...] = (
    "blind_item_id",
    "split",
    "record_id",
    "source",
    "market",
    "lang",
    "rating",
    "version",
    "created_at",
    "reply_state",
    "full_text",
    "human_decision",
    "human_category",
    "human_sub_issue",
    "human_verbatim_quote",
    "human_is_sarcastic",
    "annotator_id",
    "human_notes",
)

FORBIDDEN_NON_HUMAN_KEY_FRAGMENTS: tuple[str, ...] = (
    "pred",
    "gold",
    "model",
    "l1_",
    "l2_",
    "confidence",
    "summary_zh",
    "category",
    "sub_issue",
    "verbatim_quote",
)

REFUSAL_MSG = "Refusing to emit V3 evaluation scores: complete human blind annotations are required."


def _load_jsonl_record_ids(path: Path) -> set[str]:
    ids: set[str] = set()
    with path.open("r", encoding="utf-8-sig") as fh:
        for line_no, raw in enumerate(fh, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            if not isinstance(obj, dict) or not obj.get("record_id"):
                raise ValueError(f"Malformed JSONL record missing 'record_id' at {path}:{line_no}")
            ids.add(str(obj["record_id"]))
    return ids


def _assert_zero_leakage_keys(rows: list[dict[str, Any]]) -> None:
    expected_keys = set(BLIND_ROW_COLUMNS)
    for row in rows:
        keys = set(row.keys())
        if keys != expected_keys:
            extra = sorted(keys - expected_keys)
            missing = sorted(expected_keys - keys)
            raise ValueError(f"Blind row key mismatch (extra={extra}, missing={missing})")
        for key in keys:
            if key.startswith("human_"):
                continue
            low_k = key.lower()
            for frag in FORBIDDEN_NON_HUMAN_KEY_FRAGMENTS:
                if frag in low_k:
                    raise ValueError(f"Forbidden model/gold key {key!r} leaked into blind sheet")


def _write_blind_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(BLIND_ROW_COLUMNS), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            csv_row = {
                col: ("" if row[col] is None else row[col])
                for col in BLIND_ROW_COLUMNS
            }
            writer.writerow(csv_row)


def _write_blind_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            ordered = {col: row[col] for col in BLIND_ROW_COLUMNS}
            fh.write(json.dumps(ordered, ensure_ascii=False) + "\n")


def export_blind_sheets_v3(
    *,
    db_path: Path = DEFAULT_ARCHIVE_DB,
    prereg_path: Path = DEFAULT_PREREG,
    out_dir: Path | None = None,
    legacy_gold_path: Path | None = None,
    legacy_candidates_path: Path | None = None,
) -> dict[str, Any]:
    """Export zero-leakage `dev_20` and `blind_40` blind human coding sheets (CSV + JSONL + manifest)."""
    resolved_db = Path(db_path)
    resolved_prereg = Path(prereg_path)
    resolved_out_dir = Path(out_dir) if out_dir is not None else (PROJECT_ROOT / "engine" / "eval" / "blind_sheets")
    resolved_legacy_gold = (
        Path(legacy_gold_path)
        if legacy_gold_path is not None
        else (PROJECT_ROOT / "engine" / "eval" / "golden_set.jsonl")
    )
    resolved_legacy_candidates = (
        Path(legacy_candidates_path)
        if legacy_candidates_path is not None
        else (PROJECT_ROOT / "engine" / "eval" / "golden_candidates.jsonl")
    )

    prereg = load_preregistration(resolved_prereg)
    eval_splits = prereg.get("eval_splits") or {}
    dev_ids: list[str] = [str(x) for x in (eval_splits.get("dev_20") or {}).get("record_ids", [])]
    blind_ids: list[str] = [str(x) for x in (eval_splits.get("blind_40") or {}).get("record_ids", [])]
    fresh_16: set[str] = {str(x) for x in prereg.get("fresh_16_live_ids", [])}
    showcase_id = str((prereg.get("primary_story") or {}).get("showcase_record_id") or "")

    # 1. Exact counts & uniqueness check
    if len(dev_ids) != 20 or len(set(dev_ids)) != 20:
        raise ValueError(
            f"Leakage/prereg violation: dev_20 must contain 20 unique record_ids, got len={len(dev_ids)} unique={len(set(dev_ids))}"
        )
    if len(blind_ids) != 40 or len(set(blind_ids)) != 40:
        raise ValueError(
            f"Leakage/prereg violation: blind_40 must contain 40 unique record_ids, got len={len(blind_ids)} unique={len(set(blind_ids))}"
        )

    dev_set = set(dev_ids)
    blind_set = set(blind_ids)
    all_eval_ids = dev_ids + blind_ids
    all_eval_set = dev_set | blind_set

    # 2. Zero dev_20 ∩ blind_40 overlap
    split_overlap = sorted(dev_set & blind_set)
    if split_overlap:
        raise ValueError(f"Leakage violation: dev_20 and blind_40 overlap on {split_overlap}")

    # 3. Zero overlap with legacy 120 golden_set.jsonl and golden_candidates.jsonl
    legacy_gold_ids: set[str] = set()
    legacy_gold_checked = resolved_legacy_gold.exists()
    if legacy_gold_checked:
        legacy_gold_ids = _load_jsonl_record_ids(resolved_legacy_gold)
        gold_overlap = sorted(all_eval_set & legacy_gold_ids)
        if gold_overlap:
            raise ValueError(f"Leakage violation: blind splits overlap legacy golden_set.jsonl on {gold_overlap}")

    legacy_candidates_ids: set[str] = set()
    legacy_candidates_checked = resolved_legacy_candidates.exists()
    if legacy_candidates_checked:
        legacy_candidates_ids = _load_jsonl_record_ids(resolved_legacy_candidates)
        cand_overlap = sorted(all_eval_set & legacy_candidates_ids)
        if cand_overlap:
            raise ValueError(f"Leakage violation: blind splits overlap golden_candidates.jsonl on {cand_overlap}")

    # 4. Zero showcase_id or IDs ending in "79e0c7d4"
    showcase_hits = [
        rid
        for rid in all_eval_ids
        if (showcase_id and rid == showcase_id) or rid.endswith("79e0c7d4")
    ]
    if showcase_hits:
        raise ValueError(f"Leakage violation: showcase record leaked into blind splits: {showcase_hits}")

    # 5. Zero overlap with fresh_16_live_ids
    fresh_overlap = sorted(all_eval_set & fresh_16)
    if fresh_overlap:
        raise ValueError(f"Leakage violation: blind splits overlap fresh_16_live_ids on {fresh_overlap}")

    # Query read-only archive DB strictly from `records` table ONLY (NEVER JOIN `extractions`!)
    placeholders = ",".join("?" * len(all_eval_ids))
    sql = (
        "SELECT record_id, matchup_id, brand_id, app_name, source, market, lang, "
        "rating, version, created_at, reply_content, full_text "
        f"FROM records WHERE record_id IN ({placeholders})"
    )
    conn = open_readonly_db(resolved_db)
    try:
        fetched_rows = conn.execute(sql, all_eval_ids).fetchall()
    finally:
        conn.close()

    rows_by_id = {str(r["record_id"]): r for r in fetched_rows}
    missing_db_ids = [rid for rid in all_eval_ids if rid not in rows_by_id]
    if missing_db_ids:
        raise ValueError(f"Missing preregistered blind record_ids in records table: {missing_db_ids}")

    def _build_split_rows(record_ids: list[str], *, split_name: str, prefix: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for idx, rid in enumerate(record_ids, start=1):
            db_row = rows_by_id[rid]
            source = str(db_row["source"] or "")
            matchup_id = str(db_row["matchup_id"] or "")
            full_text = str(db_row["full_text"] or "")

            # Strict zero-BYOD assertions
            if (
                source == "byod_csv"
                or matchup_id == "byod_internal_tickets"
                or "byod" in rid.lower()
                or "byod" in source.lower()
                or "byod" in matchup_id.lower()
                or "SYN-TKT-" in full_text
            ):
                raise ValueError(f"Leakage violation: BYOD/synthetic record detected in {split_name}: {rid!r}")

            rating_val = int(db_row["rating"]) if db_row["rating"] is not None else None
            blind_row: dict[str, Any] = {
                "blind_item_id": f"{prefix}-{idx:02d}",
                "split": split_name,
                "record_id": rid,
                "source": source,
                "market": str(db_row["market"] or ""),
                "lang": str(db_row["lang"] or ""),
                "rating": rating_val,
                "version": str(db_row["version"]) if db_row["version"] is not None else "",
                "created_at": str(db_row["created_at"]) if db_row["created_at"] is not None else "",
                "reply_state": derive_reply_state(source, db_row["reply_content"]),
                "full_text": full_text,
                "human_decision": "",
                "human_category": "",
                "human_sub_issue": "",
                "human_verbatim_quote": "",
                "human_is_sarcastic": "",
                "annotator_id": "",
                "human_notes": "",
            }
            out.append(blind_row)
        return out

    dev_rows = _build_split_rows(dev_ids, split_name="dev_20", prefix="DEV")
    blind_rows = _build_split_rows(blind_ids, split_name="blind_40", prefix="BLIND")

    # Programmatic assertion: zero model prediction or legacy label keys
    _assert_zero_leakage_keys(dev_rows)
    _assert_zero_leakage_keys(blind_rows)

    resolved_out_dir.mkdir(parents=True, exist_ok=True)
    dev_csv_path = resolved_out_dir / "dev_20_blind.csv"
    dev_jsonl_path = resolved_out_dir / "dev_20_blind.jsonl"
    blind_csv_path = resolved_out_dir / "blind_40_blind.csv"
    blind_jsonl_path = resolved_out_dir / "blind_40_blind.jsonl"
    manifest_path = resolved_out_dir / "blind_export_manifest.json"

    _write_blind_csv(dev_csv_path, dev_rows)
    _write_blind_jsonl(dev_jsonl_path, dev_rows)
    _write_blind_csv(blind_csv_path, blind_rows)
    _write_blind_jsonl(blind_jsonl_path, blind_rows)

    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "taxonomy_version": TAXONOMY_VERSION_V3,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": prereg.get("seed", 20261231),
        "out_dir": str(resolved_out_dir),
        "columns": list(BLIND_ROW_COLUMNS),
        "splits": {
            "dev_20": {
                "count": len(dev_rows),
                "record_ids_sha256": sha256_short(dev_ids, 32),
                "lang_counts": dict(sorted(Counter(r["lang"] for r in dev_rows).items())),
                "source_counts": dict(sorted(Counter(r["source"] for r in dev_rows).items())),
                "csv_path": str(dev_csv_path),
                "jsonl_path": str(dev_jsonl_path),
            },
            "blind_40": {
                "count": len(blind_rows),
                "record_ids_sha256": sha256_short(blind_ids, 32),
                "lang_counts": dict(sorted(Counter(r["lang"] for r in blind_rows).items())),
                "source_counts": dict(sorted(Counter(r["source"] for r in blind_rows).items())),
                "csv_path": str(blind_csv_path),
                "jsonl_path": str(blind_jsonl_path),
            },
        },
        "leakage_checks": {
            "all_passed": True,
            "dev_20_exact_unique_count": True,
            "blind_40_exact_unique_count": True,
            "zero_dev_blind_overlap": True,
            "zero_legacy_golden_set_overlap": True,
            "legacy_golden_set_checked": legacy_gold_checked,
            "legacy_golden_set_size": len(legacy_gold_ids),
            "zero_legacy_candidates_overlap": True,
            "legacy_candidates_checked": legacy_candidates_checked,
            "legacy_candidates_size": len(legacy_candidates_ids),
            "zero_showcase_79e0c7d4_overlap": True,
            "zero_fresh_16_overlap": True,
            "zero_byod_contamination": True,
            "zero_extractions_table_joined": True,
            "zero_model_or_gold_keys": True,
            "zero_review_text_in_manifest": True,
        },
        "files": {
            "dev_20_csv": str(dev_csv_path),
            "dev_20_jsonl": str(dev_jsonl_path),
            "blind_40_csv": str(blind_csv_path),
            "blind_40_jsonl": str(blind_jsonl_path),
            "manifest": str(manifest_path),
        },
    }

    manifest_json = json.dumps(manifest, ensure_ascii=False, indent=2)
    if "full_text" in manifest["splits"]["dev_20"] or "full_text" in manifest["splits"]["blind_40"]:
        raise ValueError("Manifest must never contain review text")
    manifest_path.write_text(manifest_json + "\n", encoding="utf-8")
    return manifest


def _first_nonempty_str(row: dict[str, Any], keys: tuple[str, ...]) -> str:
    for k in keys:
        if k in row and row[k] is not None:
            val = str(row[k]).strip()
            if val != "":
                return val
    return ""


def _load_human_rows(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            return [dict(r) for r in csv.DictReader(fh)]

    raw_text = path.read_text(encoding="utf-8-sig").strip()
    if not raw_text:
        raise ValueError(f"{REFUSAL_MSG} (empty human annotations file: {path})")

    if suffix == ".jsonl":
        rows: list[dict[str, Any]] = []
        for line_no, line in enumerate(raw_text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            if not isinstance(obj, dict):
                raise ValueError(f"Expected JSON object at {path}:{line_no}")
            rows.append(obj)
        return rows

    obj = json.loads(raw_text)
    if isinstance(obj, list):
        if not all(isinstance(x, dict) for x in obj):
            raise ValueError(f"Expected list of JSON objects in {path}")
        return list(obj)
    if isinstance(obj, dict):
        for list_key in ("items", "annotations", "rows"):
            if isinstance(obj.get(list_key), list):
                return list(obj[list_key])
            if isinstance(obj.get(list_key), dict):
                return [
                    ({**v, "record_id": v.get("record_id") or k})
                    for k, v in obj[list_key].items()
                    if isinstance(v, dict)
                ]
        if all(isinstance(v, dict) for v in obj.values()):
            return [({**v, "record_id": v.get("record_id") or k}) for k, v in obj.items()]
    raise ValueError(f"Unsupported human annotations structure in {path}")


def _load_predictions_with_meta(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    raw_text = path.read_text(encoding="utf-8-sig").strip()
    if not raw_text:
        return [], {}

    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        rows: list[dict[str, Any]] = []
        for line_no, line in enumerate(raw_text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            if not isinstance(obj, dict):
                raise ValueError(f"Expected JSON object at {path}:{line_no}")
            rows.append(obj)
        return rows, {}

    obj = json.loads(raw_text)
    if isinstance(obj, list):
        if not all(isinstance(x, dict) for x in obj):
            raise ValueError(f"Expected list of prediction dicts in {path}")
        return list(obj), {}
    if isinstance(obj, dict):
        meta = {
            k: obj[k]
            for k in ("wall_clock_ms", "tokens_in", "tokens_out", "usd_spent", "is_live_model")
            if k in obj
        }
        if "predictions" in obj:
            preds_val = obj["predictions"]
            if isinstance(preds_val, dict):
                rows = [
                    ({**v, "record_id": v.get("record_id") or k})
                    for k, v in preds_val.items()
                    if isinstance(v, dict)
                ]
                return rows, meta
            if isinstance(preds_val, list):
                return list(preds_val), meta
        if isinstance(obj.get("items"), list):
            return list(obj["items"]), meta
        if "record_id" in obj and ("decision" in obj or "category" in obj):
            return [obj], meta
        if all(isinstance(v, dict) for v in obj.values()):
            rows = [({**v, "record_id": v.get("record_id") or k}) for k, v in obj.items()]
            return rows, meta
    raise ValueError(f"Unsupported predictions structure in {path}")


def _normalize_human_row(row: dict[str, Any], *, require_human_columns_Priority: bool = True) -> tuple[str, str]:
    """Normalize a human row into `(canonical_label, canonical_decision)` or raise ValueError."""
    rid = str(row.get("record_id") or "<missing_id>")
    raw_dec = _first_nonempty_str(row, ("human_decision", "decision"))
    raw_cat = _first_nonempty_str(row, ("human_category", "gold_category", "category"))
    _ = require_human_columns_Priority

    if raw_dec == "" and raw_cat == "":
        raise ValueError(f"{REFUSAL_MSG} (unfilled human annotation for record_id={rid!r})")

    low_dec = raw_dec.lower()
    if low_dec not in ("", "classified", "abstain"):
        raise ValueError(f"Invalid human_decision {raw_dec!r} for record_id={rid!r}")

    if low_dec == "abstain" or raw_cat.lower() == "abstain":
        if low_dec == "abstain" and raw_cat != "" and raw_cat.lower() != "abstain":
            raise ValueError(
                f"Contradictory human annotation for record_id={rid!r}: human_decision='abstain' with human_category={raw_cat!r}"
            )
        return "ABSTAIN", "abstain"

    if raw_cat == "":
        raise ValueError(f"{REFUSAL_MSG} (blank human_category on classified row record_id={rid!r})")
    if raw_cat not in BUSINESS_CATEGORIES_V3:
        raise ValueError(
            f"Invalid human_category {raw_cat!r} for record_id={rid!r}; expected one of {BUSINESS_CATEGORIES_V3} or 'ABSTAIN'"
        )
    return raw_cat, "classified"


def _classify_prediction_outcome(pred: dict[str, Any]) -> tuple[str, str]:
    """Map a unique prediction dict into `(effective_bucket, predicted_label)`.

    `effective_bucket` is one of: `"classified"`, `"abstain"`, `"disputed"`, `"technical_failure"`.
    `predicted_label` is in `CANONICAL_9` ONLY for `"classified"` and `"abstain"`;
    `"disputed"` and `"technical_failure"` NEVER match `"ABSTAIN"` or any business category.
    """
    raw_dec = str(pred.get("decision") or "").strip().lower()
    raw_cat = str(pred.get("category") or "").strip()
    audit_st = str(pred.get("audit_status") or "").strip().lower()

    if raw_dec == "disputed" or audit_st in ("disputed", "mislabeled"):
        return "disputed", "__DISPUTED__"
    if raw_dec == "technical_failure":
        return "technical_failure", "__TECHNICAL_FAILURE__"
    if raw_dec == "abstain" or (raw_dec == "" and raw_cat.upper() == "ABSTAIN"):
        return "abstain", "ABSTAIN"
    if raw_dec in ("classified", ""):
        l1_ok = pred.get("l1_verified") is not False
        if raw_cat in BUSINESS_CATEGORIES_V3 and l1_ok:
            return "classified", raw_cat
        return "technical_failure", "__TECHNICAL_FAILURE__"
    return "technical_failure", "__TECHNICAL_FAILURE__"


def _fetch_readonly_texts(db_path: Path | None, record_ids: list[str]) -> dict[str, str]:
    if db_path is None or not Path(db_path).exists() or not record_ids:
        return {}
    placeholders = ",".join("?" * len(record_ids))
    conn = open_readonly_db(Path(db_path))
    try:
        rows = conn.execute(
            f"SELECT record_id, full_text FROM records WHERE record_id IN ({placeholders})",
            record_ids,
        ).fetchall()
    finally:
        conn.close()
    return {str(r["record_id"]): str(r["full_text"] or "") for r in rows}


def _compute_cohens_kappa_v3(
    expected_ids: list[str],
    labels_a: dict[str, str],
    labels_b: dict[str, str],
) -> dict[str, Any]:
    n = len(expected_ids)
    if n == 0:
        raise ValueError("Cannot compute inter-annotator agreement on empty split")

    agree_count = 0
    disagreed_ids: list[str] = []
    counts_a: Counter[str] = Counter()
    counts_b: Counter[str] = Counter()

    for rid in expected_ids:
        la = labels_a[rid]
        lb = labels_b[rid]
        counts_a[la] += 1
        counts_b[lb] += 1
        if la == lb:
            agree_count += 1
        else:
            disagreed_ids.append(rid)

    p_o = agree_count / n
    p_e = sum(counts_a[c] * counts_b[c] for c in CANONICAL_9) / (n * n)

    if agree_count == n:
        kappa = 1.0
    elif 1.0 - p_e == 0.0:
        kappa = 0.0
    else:
        kappa = (p_o - p_e) / (1.0 - p_e)

    return {
        "status": "dual_annotator_computed",
        "n": n,
        "agree_count": agree_count,
        "disagreement_count": len(disagreed_ids),
        "disagreed_record_ids": disagreed_ids,
        "raw_agreement_rate": p_o,
        "chance_agreement_rate": p_e,
        "cohens_kappa": kappa,
    }


def _evaluate_single_split(
    *,
    split_name: str,
    expected_ids: list[str],
    human_a_rows_by_id: dict[str, dict[str, Any]],
    human_a_labels: dict[str, str],
    split_pred_rows: list[dict[str, Any]],
    human_b_labels: dict[str, str] | None,
    db_texts: dict[str, str],
    run_summary_obj: dict[str, Any] | None,
    pred_wrapper_meta: dict[str, Any],
) -> dict[str, Any]:
    expected_count = len(expected_ids)
    expected_set = set(expected_ids)

    # Alignment & multiset duplicate accounting
    pred_counts: Counter[str] = Counter()
    first_seen_pred: dict[str, dict[str, Any]] = {}
    for prow in split_pred_rows:
        rid = str(prow.get("record_id") or "").strip()
        if not rid:
            continue
        pred_counts[rid] += 1
        if rid not in first_seen_pred:
            first_seen_pred[rid] = prow

    missing_prediction_ids = [rid for rid in expected_ids if pred_counts.get(rid, 0) == 0]
    unexpected_prediction_ids = sorted(rid for rid in pred_counts if rid not in expected_set)
    duplicate_prediction_ids = sorted(rid for rid, cnt in pred_counts.items() if cnt > 1)

    unique_valid_preds: dict[str, dict[str, Any]] = {
        rid: first_seen_pred[rid]
        for rid in expected_ids
        if pred_counts.get(rid, 0) == 1
    }
    prediction_present_count = sum(1 for rid in expected_ids if pred_counts.get(rid, 0) > 0)
    human_labeled_count = len(expected_ids)
    is_complete_alignment = (
        len(missing_prediction_ids) == 0
        and len(unexpected_prediction_ids) == 0
        and len(duplicate_prediction_ids) == 0
        and human_labeled_count == expected_count
    )

    alignment = {
        "expected_count": expected_count,
        "human_labeled_count": human_labeled_count,
        "prediction_present_count": prediction_present_count,
        "missing_prediction_ids": missing_prediction_ids,
        "unexpected_prediction_ids": unexpected_prediction_ids,
        "duplicate_prediction_ids": duplicate_prediction_ids,
        "is_complete_alignment": is_complete_alignment,
    }

    # Resolve model outcome per expected_id
    effective_buckets: dict[str, str] = {}
    pred_labels: dict[str, str] = {}
    for rid in expected_ids:
        if rid in unique_valid_preds:
            bucket, plabel = _classify_prediction_outcome(unique_valid_preds[rid])
        elif pred_counts.get(rid, 0) > 1:
            # Duplicate IDs are strictly isolated as technical failures (G07)
            bucket, plabel = "technical_failure", "__DUPLICATE_ISOLATED__"
        else:
            bucket, plabel = "missing", "__MISSING__"
        effective_buckets[rid] = bucket
        pred_labels[rid] = plabel

    # (b) Overall accuracy: disputed / technical_failure / missing NEVER match ABSTAIN or business classes
    correct_count = sum(1 for rid in expected_ids if pred_labels[rid] == human_a_labels[rid])
    overall_accuracy = {
        "correct_count": correct_count,
        "denominator": expected_count,
        "accuracy": (correct_count / expected_count) if expected_count > 0 else 0.0,
    }

    # (c) Fixed category metrics over CANONICAL_9 and fixed 8 BUSINESS_CATEGORIES_V3
    per_class: dict[str, dict[str, Any]] = {}
    for c in CANONICAL_9:
        support = sum(1 for rid in expected_ids if human_a_labels[rid] == c)
        predicted_count = sum(1 for rid in expected_ids if pred_labels[rid] == c)
        tp = sum(1 for rid in expected_ids if human_a_labels[rid] == c and pred_labels[rid] == c)
        precision = (tp / predicted_count) if predicted_count > 0 else 0.0
        recall = (tp / support) if support > 0 else 0.0
        f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0.0 else 0.0
        per_class[c] = {
            "support": support,
            "predicted_count": predicted_count,
            "tp": tp,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    present_9 = [c for c in CANONICAL_9 if per_class[c]["support"] > 0]
    present_biz = [c for c in BUSINESS_CATEGORIES_V3 if per_class[c]["support"] > 0]
    zero_support_classes = [c for c in CANONICAL_9 if per_class[c]["support"] == 0]

    macro_f1_present_classes = (
        sum(per_class[c]["f1"] for c in present_9) / len(present_9) if present_9 else 0.0
    )
    macro_f1_fixed_8_business = (
        sum(per_class[c]["f1"] for c in BUSINESS_CATEGORIES_V3) / len(BUSINESS_CATEGORIES_V3)
    )
    macro_f1_present_business_classes = (
        sum(per_class[c]["f1"] for c in present_biz) / len(present_biz) if present_biz else 0.0
    )

    fixed_category_metrics = {
        "per_class": per_class,
        "macro_f1_present_classes": macro_f1_present_classes,
        "macro_f1_fixed_8_business": macro_f1_fixed_8_business,
        "macro_f1_present_business_classes": macro_f1_present_business_classes,
        "zero_support_classes": zero_support_classes,
    }

    # (d) Selective metrics (risk / coverage / false abstain / false answer)
    accepted_ids = [rid for rid in expected_ids if effective_buckets[rid] == "classified"]
    accepted_count = len(accepted_ids)
    accepted_coverage_rate = (accepted_count / expected_count) if expected_count > 0 else 0.0
    accepted_correct_count = sum(1 for rid in accepted_ids if pred_labels[rid] == human_a_labels[rid])
    accepted_error_count = accepted_count - accepted_correct_count
    accepted_error_rate = (accepted_error_count / accepted_count) if accepted_count > 0 else 0.0

    abstained_count = sum(1 for rid in expected_ids if effective_buckets[rid] == "abstain")
    disputed_count = sum(1 for rid in expected_ids if effective_buckets[rid] == "disputed")
    technical_failure_count = sum(1 for rid in expected_ids if effective_buckets[rid] == "technical_failure")
    missing_count = sum(1 for rid in expected_ids if effective_buckets[rid] == "missing")

    human_classifiable_count = sum(1 for rid in expected_ids if human_a_labels[rid] != "ABSTAIN")
    false_abstain_count = sum(
        1
        for rid in expected_ids
        if human_a_labels[rid] != "ABSTAIN" and effective_buckets[rid] == "abstain"
    )
    false_abstain_rate = (
        (false_abstain_count / human_classifiable_count) if human_classifiable_count > 0 else 0.0
    )
    false_abstain_rate_over_total = (
        (false_abstain_count / expected_count) if expected_count > 0 else 0.0
    )

    false_accept_on_abstain_count = sum(1 for rid in accepted_ids if human_a_labels[rid] == "ABSTAIN")
    wrong_category_on_accepted_count = sum(
        1
        for rid in accepted_ids
        if human_a_labels[rid] != "ABSTAIN" and pred_labels[rid] != human_a_labels[rid]
    )
    false_answer_count = accepted_error_count
    assert false_answer_count == false_accept_on_abstain_count + wrong_category_on_accepted_count
    false_answer_rate = (false_answer_count / expected_count) if expected_count > 0 else 0.0

    selective_metrics = {
        "accepted_count": accepted_count,
        "accepted_coverage_rate": accepted_coverage_rate,
        "accepted_correct_count": accepted_correct_count,
        "accepted_error_count": accepted_error_count,
        "accepted_error_rate": accepted_error_rate,
        "abstained_count": abstained_count,
        "disputed_count": disputed_count,
        "technical_failure_count": technical_failure_count,
        "missing_prediction_count": missing_count,
        "human_classifiable_count": human_classifiable_count,
        "false_abstain_count": false_abstain_count,
        "false_abstain_rate": false_abstain_rate,
        "false_abstain_rate_over_total": false_abstain_rate_over_total,
        "false_accept_on_abstain_count": false_accept_on_abstain_count,
        "wrong_category_on_accepted_count": wrong_category_on_accepted_count,
        "false_answer_count": false_answer_count,
        "false_answer_rate": false_answer_rate,
    }

    # (e) L1 quote grounding metrics (first-pass vs post-repair) on classified attempts
    quote_eval_denominator = 0
    first_pass_l1_pass_count = 0
    post_repair_l1_pass_count = 0
    rescued_by_repair_count = 0

    for rid in expected_ids:
        pred = unique_valid_preds.get(rid)
        if pred is None:
            if pred_counts.get(rid, 0) > 1:
                # Duplicate prediction failed L1 multiset integrity
                quote_eval_denominator += 1
            continue

        bucket = effective_buckets[rid]
        if bucket == "abstain":
            continue
        if bucket == "disputed":
            has_primary_class_attempt = (
                pred.get("category") not in (None, "", "ABSTAIN")
                or bool(str(pred.get("verbatim_quote") or "").strip())
            )
            if not has_primary_class_attempt:
                continue

        quote_eval_denominator += 1

        # Resolve ground-truth full_text from read-only DB first, then human sheet fallback
        source_text: str | None = db_texts.get(rid)
        if source_text is None:
            h_row = human_a_rows_by_id.get(rid) or {}
            if h_row.get("full_text") is not None and str(h_row.get("full_text")) != "":
                source_text = str(h_row["full_text"])
            elif pred.get("full_text") is not None and str(pred.get("full_text")) != "":
                source_text = str(pred["full_text"])

        quote_val = pred.get("verbatim_quote")
        has_nonempty_quote = isinstance(quote_val, str) and bool(quote_val.strip())
        l1_flag_ok = pred.get("l1_verified") is not False and str(pred.get("decision") or "").lower() != "technical_failure"
        if source_text is not None:
            substring_ok = has_nonempty_quote and (str(quote_val) in source_text)
        else:
            substring_ok = has_nonempty_quote and bool(pred.get("l1_verified"))

        post_repair_ok = bool(l1_flag_ok and substring_ok)
        attempt_num = int(pred.get("attempt") or 1)
        fp_field = pred.get("first_pass_l1_verified")
        if isinstance(fp_field, bool):
            # If attempt == 1, first pass IS the final output so it must also satisfy post_repair_ok
            first_pass_ok = bool(fp_field and (post_repair_ok if attempt_num == 1 else True))
        else:
            first_pass_ok = bool(post_repair_ok and attempt_num == 1)

        if first_pass_ok:
            first_pass_l1_pass_count += 1
        if post_repair_ok:
            post_repair_l1_pass_count += 1
        if (not first_pass_ok) and post_repair_ok:
            rescued_by_repair_count += 1

    l1_quote_metrics = {
        "quote_eval_denominator": quote_eval_denominator,
        "first_pass_l1_pass_count": first_pass_l1_pass_count,
        "first_pass_l1_pass_rate": (
            (first_pass_l1_pass_count / quote_eval_denominator) if quote_eval_denominator > 0 else 0.0
        ),
        "post_repair_l1_pass_count": post_repair_l1_pass_count,
        "post_repair_l1_pass_rate": (
            (post_repair_l1_pass_count / quote_eval_denominator) if quote_eval_denominator > 0 else 0.0
        ),
        "rescued_by_repair_count": rescued_by_repair_count,
    }

    # (f) Inter-annotator agreement (Cohen's kappa)
    if human_b_labels is not None:
        inter_annotator_agreement = _compute_cohens_kappa_v3(expected_ids, human_a_labels, human_b_labels)
    else:
        inter_annotator_agreement = {
            "status": "single_annotator_only",
            "cohens_kappa": None,
        }

    # (g) Cost and latency aggregation
    present_pred_list = [unique_valid_preds[rid] for rid in expected_ids if rid in unique_valid_preds]
    sum_latency_ms = sum(int(p.get("latency_ms") or 0) for p in present_pred_list)
    mean_latency_ms = (sum_latency_ms / len(present_pred_list)) if present_pred_list else 0.0
    pred_tokens_in = sum(int(p.get("tokens_in") or 0) for p in present_pred_list)
    pred_tokens_out = sum(int(p.get("tokens_out") or 0) for p in present_pred_list)

    item_live_flags: list[bool] = []
    for p in present_pred_list:
        if isinstance(p.get("is_live_model"), bool):
            item_live_flags.append(bool(p["is_live_model"]))
        elif p.get("model_revision"):
            rev_low = str(p["model_revision"]).lower()
            item_live_flags.append(not ("fixture" in rev_low or "stub" in rev_low))
    inferred_is_live: bool | None = (all(item_live_flags) if item_live_flags else None)

    meta_src = run_summary_obj if run_summary_obj is not None else pred_wrapper_meta
    wall_clock_ms = meta_src.get("wall_clock_ms")
    tokens_in = int(meta_src["tokens_in"]) if meta_src.get("tokens_in") is not None else pred_tokens_in
    tokens_out = int(meta_src["tokens_out"]) if meta_src.get("tokens_out") is not None else pred_tokens_out
    is_live_model = (
        bool(meta_src["is_live_model"])
        if isinstance(meta_src.get("is_live_model"), bool)
        else inferred_is_live
    )
    if meta_src.get("usd_spent") is not None:
        usd_spent: float | None = float(meta_src["usd_spent"])
    elif is_live_model is False:
        usd_spent = 0.0
    else:
        usd_spent = None

    cost_and_latency = {
        "wall_clock_ms": wall_clock_ms,
        "sum_latency_ms": sum_latency_ms,
        "mean_latency_ms": mean_latency_ms,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "total_tokens": tokens_in + tokens_out,
        "usd_spent": usd_spent,
        "is_live_model": is_live_model,
    }

    return {
        "split": split_name,
        "alignment": alignment,
        "overall_accuracy": overall_accuracy,
        "fixed_category_metrics": fixed_category_metrics,
        "selective_metrics": selective_metrics,
        "l1_quote_metrics": l1_quote_metrics,
        "inter_annotator_agreement": inter_annotator_agreement,
        "cost_and_latency": cost_and_latency,
    }


def _extract_split_human_annotations(
    rows: list[dict[str, Any]],
    *,
    split_name: str,
    expected_ids: list[str] | None,
    other_prereg_ids: set[str],
    annotator_tag: str,
) -> tuple[list[str], dict[str, dict[str, Any]], dict[str, str]]:
    """Validate and extract `(resolved_expected_ids, rows_by_id, canonical_labels_by_id)` for one split."""
    if not rows:
        raise ValueError(f"{REFUSAL_MSG} ({annotator_tag} file contains 0 rows)")

    if expected_ids is not None:
        expected_set = set(expected_ids)
        filtered: list[dict[str, Any]] = []
        for r in rows:
            rid = str(r.get("record_id") or "").strip()
            if not rid:
                raise ValueError(f"Human row in {annotator_tag} missing record_id")
            row_split = str(r.get("split") or "").strip()
            if row_split and row_split != split_name and rid not in expected_set:
                continue
            if row_split == split_name and rid not in expected_set:
                raise ValueError(
                    f"Split leakage in {annotator_tag}: record_id={rid!r} tagged split={split_name!r} is not in preregistered {split_name}"
                )
            if not row_split and rid not in expected_set:
                if rid in other_prereg_ids:
                    continue
                raise ValueError(
                    f"Unexpected non-preregistered record_id={rid!r} in {annotator_tag} while enforce_prereg_ids=True"
                )
            if row_split and row_split != split_name and rid in expected_set:
                raise ValueError(
                    f"Split mismatch in {annotator_tag}: preregistered {split_name} record_id={rid!r} tagged split={row_split!r}"
                )
            filtered.append(r)

        rows_by_id: dict[str, dict[str, Any]] = {}
        for r in filtered:
            rid = str(r["record_id"]).strip()
            if rid in rows_by_id:
                raise ValueError(f"Duplicate record_id={rid!r} in {annotator_tag} for split {split_name}")
            rows_by_id[rid] = r

        missing_human = [rid for rid in expected_ids if rid not in rows_by_id]
        if missing_human:
            raise ValueError(
                f"{REFUSAL_MSG} ({annotator_tag} missing {len(missing_human)} preregistered {split_name} rows: {missing_human[:5]})"
            )

        labels_by_id: dict[str, str] = {}
        for rid in expected_ids:
            label, _ = _normalize_human_row(rows_by_id[rid])
            labels_by_id[rid] = label
        return list(expected_ids), rows_by_id, labels_by_id

    # enforce_prereg_ids=False branch
    has_any_split_tag = any(str(r.get("split") or "").strip() != "" for r in rows)
    if has_any_split_tag:
        selected = [r for r in rows if str(r.get("split") or "").strip() in (split_name, "")]
    else:
        selected = list(rows)

    if not selected:
        raise ValueError(f"{REFUSAL_MSG} ({annotator_tag} has 0 rows for split={split_name!r})")

    resolved_ids: list[str] = []
    rows_by_id = {}
    labels_by_id = {}
    for r in selected:
        rid = str(r.get("record_id") or "").strip()
        if not rid:
            raise ValueError(f"Human row in {annotator_tag} missing record_id")
        if rid in rows_by_id:
            raise ValueError(f"Duplicate record_id={rid!r} in {annotator_tag} for split {split_name}")
        label, _ = _normalize_human_row(r)
        resolved_ids.append(rid)
        rows_by_id[rid] = r
        labels_by_id[rid] = label

    return resolved_ids, rows_by_id, labels_by_id


def evaluate_v3(
    *,
    human_a_path: Path | None,
    predictions_path: Path | None,
    split: Literal["dev_20", "blind_40", "both"] = "blind_40",
    human_b_path: Path | None = None,
    prereg_path: Path = DEFAULT_PREREG,
    db_path: Path = DEFAULT_ARCHIVE_DB,
    out_path: Path | None = None,
    run_summary_path: Path | None = None,
    legacy_gold_path: Path | None = None,
    legacy_preds_path: Path | None = None,
    enforce_prereg_ids: bool = True,
) -> dict[str, Any]:
    """Honest V3 evaluation engine over human blind annotations (never fabricates missing scores)."""
    if split not in ("dev_20", "blind_40", "both"):
        raise ValueError(f"Invalid split {split!r}: expected 'dev_20', 'blind_40', or 'both'")

    if human_a_path is None or not Path(human_a_path).exists():
        raise ValueError(f"{REFUSAL_MSG} (missing human_a_path)")
    if predictions_path is None or not Path(predictions_path).exists():
        raise ValueError(f"{REFUSAL_MSG} (missing predictions_path)")
    if human_b_path is not None and not Path(human_b_path).exists():
        raise ValueError(f"{REFUSAL_MSG} (human_b_path does not exist: {human_b_path})")
    if run_summary_path is not None and not Path(run_summary_path).exists():
        raise ValueError(f"run_summary_path does not exist: {run_summary_path}")

    human_a_rows = _load_human_rows(Path(human_a_path))
    human_b_rows = _load_human_rows(Path(human_b_path)) if human_b_path is not None else None
    all_pred_rows, pred_wrapper_meta = _load_predictions_with_meta(Path(predictions_path))
    run_summary_obj = (
        json.loads(Path(run_summary_path).read_text(encoding="utf-8"))
        if run_summary_path is not None
        else None
    )

    target_splits: list[str] = ["dev_20", "blind_40"] if split == "both" else [split]

    prereg_ids_by_split: dict[str, list[str] | None] = {"dev_20": None, "blind_40": None}
    if enforce_prereg_ids:
        prereg = load_preregistration(Path(prereg_path))
        dev_prereg = [str(x) for x in prereg["eval_splits"]["dev_20"]["record_ids"]]
        blind_prereg = [str(x) for x in prereg["eval_splits"]["blind_40"]["record_ids"]]
        if len(dev_prereg) != 20 or len(set(dev_prereg)) != 20:
            raise ValueError("Preregistered dev_20 must contain exact 20 unique record_ids")
        if len(blind_prereg) != 40 or len(set(blind_prereg)) != 40:
            raise ValueError("Preregistered blind_40 must contain exact 40 unique record_ids")
        if set(dev_prereg) & set(blind_prereg):
            raise ValueError("Leakage violation: preregistered dev_20 and blind_40 overlap")
        prereg_ids_by_split["dev_20"] = dev_prereg
        prereg_ids_by_split["blind_40"] = blind_prereg

    # First resolve human annotations per target split and ensure zero cross-split leakage
    split_expected_ids: dict[str, list[str]] = {}
    split_human_a_rows: dict[str, dict[str, dict[str, Any]]] = {}
    split_human_a_labels: dict[str, dict[str, str]] = {}
    split_human_b_labels: dict[str, dict[str, str] | None] = {}

    for s in target_splits:
        other_name = "blind_40" if s == "dev_20" else "dev_20"
        other_prereg_set = set(prereg_ids_by_split.get(other_name) or [])
        if split == "both" and not enforce_prereg_ids:
            # When split="both" without prereg enforcement, rows must carry explicit split tags
            s_rows_a = [r for r in human_a_rows if str(r.get("split") or "").strip() == s]
            exp_ids, rows_a_map, labels_a_map = _extract_split_human_annotations(
                s_rows_a,
                split_name=s,
                expected_ids=None,
                other_prereg_ids=set(),
                annotator_tag="human_a",
            )
        else:
            exp_ids, rows_a_map, labels_a_map = _extract_split_human_annotations(
                human_a_rows,
                split_name=s,
                expected_ids=prereg_ids_by_split[s],
                other_prereg_ids=other_prereg_set,
                annotator_tag="human_a",
            )

        split_expected_ids[s] = exp_ids
        split_human_a_rows[s] = rows_a_map
        split_human_a_labels[s] = labels_a_map

        if human_b_rows is not None:
            _, _, labels_b_map = _extract_split_human_annotations(
                human_b_rows,
                split_name=s,
                expected_ids=exp_ids,
                other_prereg_ids=(
                    other_prereg_set
                    if enforce_prereg_ids
                    else {
                        str(r.get("record_id") or "").strip()
                        for r in human_a_rows
                        if str(r.get("split") or "").strip() not in ("", s)
                    }
                ),
                annotator_tag="human_b",
            )
            if not enforce_prereg_ids:
                # Ensure human_b did not smuggle extra unexpected rows for this split
                b_split_rows = [
                    r
                    for r in human_b_rows
                    if str(r.get("split") or "").strip() in ("", s)
                    and (split != "both" or str(r.get("split") or "").strip() == s)
                ]
                extra_b = sorted({str(r.get("record_id") or "").strip() for r in b_split_rows} - set(exp_ids))
                if extra_b:
                    raise ValueError(f"Annotator B contains unexpected record_ids not in Annotator A: {extra_b}")
            split_human_b_labels[s] = labels_b_map
        else:
            split_human_b_labels[s] = None

    if len(target_splits) == 2:
        overlap_ab = sorted(set(split_expected_ids["dev_20"]) & set(split_expected_ids["blind_40"]))
        if overlap_ab:
            raise ValueError(f"Leakage violation: dev_20 and blind_40 share record_ids: {overlap_ab}")

    all_needed_ids = [rid for s in target_splits for rid in split_expected_ids[s]]
    db_texts = _fetch_readonly_texts(db_path, all_needed_ids)

    splits_report: dict[str, Any] = {}
    for s in target_splits:
        other_split_ids = (
            set(split_expected_ids["blind_40" if s == "dev_20" else "dev_20"])
            if len(target_splits) == 2
            else set()
        )
        s_preds: list[dict[str, Any]] = []
        for prow in all_pred_rows:
            p_split = str(prow.get("split") or "").strip()
            rid = str(prow.get("record_id") or "").strip()
            if p_split and p_split != s:
                continue
            if not p_split and rid in other_split_ids:
                continue
            s_preds.append(prow)

        splits_report[s] = _evaluate_single_split(
            split_name=s,
            expected_ids=split_expected_ids[s],
            human_a_rows_by_id=split_human_a_rows[s],
            human_a_labels=split_human_a_labels[s],
            split_pred_rows=s_preds,
            human_b_labels=split_human_b_labels[s],
            db_texts=db_texts,
            run_summary_obj=run_summary_obj,
            pred_wrapper_meta=pred_wrapper_meta,
        )

    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "taxonomy_version": TAXONOMY_VERSION_V3,
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_split": split,
        "enforce_prereg_ids": enforce_prereg_ids,
        "splits_never_pooled": True,
        "splits": splits_report,
    }

    # When evaluating a single split ("blind_40" or "dev_20"), also expose its sections at top level
    # for ergonomic access while keeping "both" strictly unpooled.
    if len(target_splits) == 1:
        single = splits_report[target_splits[0]]
        for sec_key in (
            "alignment",
            "overall_accuracy",
            "fixed_category_metrics",
            "selective_metrics",
            "l1_quote_metrics",
            "inter_annotator_agreement",
            "cost_and_latency",
        ):
            report[sec_key] = single[sec_key]

    # Optional isolated legacy 120 internal regression (NEVER pooled with blind benchmarks!)
    if legacy_gold_path is not None or legacy_preds_path is not None:
        if legacy_gold_path is None or legacy_preds_path is None:
            raise ValueError("Both legacy_gold_path and legacy_preds_path must be provided together")
        if not Path(legacy_gold_path).exists() or not Path(legacy_preds_path).exists():
            raise ValueError("legacy_gold_path or legacy_preds_path does not exist on disk")

        leg_gold_rows = _load_human_rows(Path(legacy_gold_path))
        leg_pred_rows, leg_meta = _load_predictions_with_meta(Path(legacy_preds_path))
        leg_ids, leg_rows_map, leg_labels_map = _extract_split_human_annotations(
            leg_gold_rows,
            split_name="legacy_120_internal_regression",
            expected_ids=None,
            other_prereg_ids=set(),
            annotator_tag="legacy_gold",
        )
        blind_evaluated_set = set(all_needed_ids)
        leg_overlap = sorted(blind_evaluated_set & set(leg_ids))
        if leg_overlap:
            raise ValueError(f"Leakage violation: legacy_120 overlaps evaluated blind split on {leg_overlap}")

        leg_db_texts = _fetch_readonly_texts(db_path, leg_ids)
        leg_eval = _evaluate_single_split(
            split_name="legacy_120_internal_regression",
            expected_ids=leg_ids,
            human_a_rows_by_id=leg_rows_map,
            human_a_labels=leg_labels_map,
            split_pred_rows=leg_pred_rows,
            human_b_labels=None,
            db_texts=leg_db_texts,
            run_summary_obj=None,
            pred_wrapper_meta=leg_meta,
        )
        report["legacy_120_internal_regression"] = {
            "for_internal_regression_only": True,
            "not_human_blind_benchmark": True,
            **leg_eval,
        }

    if out_path is not None:
        dest = Path(out_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return report
