"""Swarm Mode A Batch Exporter, L1-Gated Ingester, and L2 Audit Loop.

Supports zero-marginal-cost parallel extraction and independent semantic faithfulness
auditing inside Antigravity `/swarm`, with full deterministic Python L1 verification
and automatic repair-queue export on any failure.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from shipdiff import db, taxonomy
from shipdiff.verifier import verify_extraction

L2_VERDICTS = ("SUPPORTED", "OVER_INFERRED", "AMBIGUOUS_ABSTAIN", "MISLABELED")


def _schema_instructions_md(matchup_id: str) -> str:
    categories = "\n".join(
        f"- `{c}` ({taxonomy.CATEGORY_LABELS[c]['en']} / {taxonomy.CATEGORY_LABELS[c]['zh']})"
        for c in taxonomy.CATEGORIES
    )
    sub_issues = "\n".join(
        f"- `{s}` -> default `{taxonomy.SUB_ISSUE_TO_CATEGORY[s]}` ({taxonomy.SUB_ISSUE_LABELS[s]['en']} / {taxonomy.SUB_ISSUE_LABELS[s]['zh']})"
        for s in taxonomy.SUB_ISSUES
    )
    return f"""# ShipDiff Extraction Instructions — `{matchup_id}` (Taxonomy `{taxonomy.TAXONOMY_VERSION}` · hash `{taxonomy.TAXONOMY_HASH}`)

Output one valid JSON object per input record (JSONL format: one JSON object per line, NO markdown fences, NO commentary).

## Required Output Keys
```json
{{
  "record_id": "<exact input record_id>",
  "category": "<one of CATEGORIES>",
  "sub_issue": "<one of SUB_ISSUES>",
  "severity": "critical|high|medium|low",
  "lifecycle_stage": "onboarding_pairing|core_usage|paywall_checkout|post_update_regression|support_aftersales|general",
  "sentiment": "negative|mixed|neutral|positive",
  "verbatim_quote": "<EXACT contiguous substring copied character-for-character from full_text>",
  "summary_zh": "<1 concise neutral factual Chinese sentence>",
  "summary_en": "<1 concise neutral factual English sentence>",
  "confidence": 0.0,
  "is_ironic_or_implicit": false
}}
```

## Strict Grounding Rules (L1 Code-Level Gate Will Reject Violations)
1. `verbatim_quote` MUST appear verbatim as an exact contiguous substring of `full_text` — zero paraphrasing, zero ellipses (`...`), zero translation, zero altered casing/punctuation.
2. Preserve emojis exactly if present inside the quoted span.
3. If the review is ambiguous, ironic without a clear root cause, or lacks actionable substance, set `category="ABSTAIN"` and `sub_issue="abstain_ambiguous"`.
4. Set `is_ironic_or_implicit=true` when sentiment is sarcastic/ironic or an implicit complaint (e.g., 5★ rating praising how nicely it crashed).
5. Use neutral, objective language — NO attack slang (no 崩盘/背刺/挖角/暴雷/割韭菜/碾压).

## Fixed Categories (`{taxonomy.TAXONOMY_VERSION}`)
{categories}

## Fixed Sub-Issues (`{taxonomy.TAXONOMY_VERSION}`)
{sub_issues}
"""


def _l2_instructions_md(matchup_id: str) -> str:
    return f"""# ShipDiff Independent L2 Semantic Faithfulness Audit — `{matchup_id}`

You are an **independent L2 reviewer** checking whether each extracted label and summary is
faithfully supported by the original `full_text` and `verbatim_quote` (preventing "real quote,
forced misinterpretation").

Output one valid JSON object per input record (JSONL format):
```json
{{
  "record_id": "<exact record_id>",
  "l2_verdict": "SUPPORTED|OVER_INFERRED|AMBIGUOUS_ABSTAIN|MISLABELED",
  "l2_note": "<brief factual justification in EN/ZH>"
}}
```

Verdict rubric:
- `SUPPORTED`: Category, sub-issue, sentiment, and summaries accurately reflect the verbatim text.
- `OVER_INFERRED`: Quote is real, but the label/summary asserts something stronger or unsupported. (Will be flipped to `ABSTAIN` automatically.)
- `AMBIGUOUS_ABSTAIN`: Too vague, ironic without clear cause, or genuinely borderline. (Will be flipped to `ABSTAIN` automatically.)
- `MISLABELED`: Clearly wrong taxonomy category/sub-issue/sentiment relative to the quote.
"""


def prepare_batches(
    matchup_id: str,
    batch_size: int = 25,
    out_dir: str | Path | None = None,
    db_path: str | Path = db.DEFAULT_DB_PATH,
    only_selected: bool = True,
    only_unextracted: bool = True,
) -> dict[str, Any]:
    """Export routed records for `matchup_id` into clean JSONL micro-batches + instructions."""
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    dest = Path(out_dir) if out_dir is not None else Path("engine/data/batches_tmp") / matchup_id
    dest.mkdir(parents=True, exist_ok=True)

    conn = db.init_db(db_path)
    try:
        if only_selected:
            sql = """
                SELECT r.record_id, r.source, r.market, r.lang, r.rating, r.version, r.created_at, r.full_text
                FROM records r
                JOIN routed_queue q ON r.record_id = q.record_id
                WHERE r.matchup_id = ? AND q.selected = 1
            """
        else:
            sql = """
                SELECT r.record_id, r.source, r.market, r.lang, r.rating, r.version, r.created_at, r.full_text
                FROM records r
                WHERE r.matchup_id = ?
            """
        if only_unextracted:
            sql += " AND r.record_id NOT IN (SELECT record_id FROM extractions WHERE matchup_id = ? AND l1_verified = 1)"
            params: tuple[Any, ...] = (matchup_id, matchup_id)
        else:
            params = (matchup_id,)
        sql += " ORDER BY r.record_id ASC"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()

    (dest / "SCHEMA_INSTRUCTIONS.md").write_text(
        _schema_instructions_md(matchup_id), encoding="utf-8"
    )

    batch_files: list[str] = []
    for idx in range(0, len(rows), batch_size):
        chunk = rows[idx : idx + batch_size]
        bfile = dest / f"batch_{idx // batch_size + 1:04d}.jsonl"
        with bfile.open("w", encoding="utf-8") as fh:
            for item in chunk:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
        batch_files.append(str(bfile))

    return {
        "matchup_id": matchup_id,
        "records_exported": len(rows),
        "batch_size": batch_size,
        "num_batches": len(batch_files),
        "out_dir": str(dest),
        "batch_files": batch_files,
    }


def _iter_jsonl_dicts(in_dir: Path) -> list[tuple[str, int, dict[str, Any] | None, str | None]]:
    items: list[tuple[str, int, dict[str, Any] | None, str | None]] = []
    files = sorted(p for p in in_dir.glob("*.jsonl") if p.name != "repair_queue.jsonl")
    for fp in files:
        with fp.open("r", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    obj = json.loads(stripped)
                    if isinstance(obj, dict):
                        items.append((fp.name, lineno, obj, None))
                    else:
                        items.append((fp.name, lineno, None, "json_line_not_object"))
                except json.JSONDecodeError as exc:
                    items.append((fp.name, lineno, None, f"json_decode_error: {exc}"))
    return items


def ingest_batches(
    matchup_id: str,
    in_dir: str | Path,
    backend_name: str = "swarm_mode_a",
    db_path: str | Path = db.DEFAULT_DB_PATH,
    repair_queue_path: str | Path | None = None,
) -> dict[str, Any]:
    """Read extraction JSONL outputs, enforce L1 gate, persist valid rows, export repair queue."""
    src_dir = Path(in_dir)
    if not src_dir.exists():
        raise FileNotFoundError(f"Batch output directory not found: {src_dir}")

    repair_path = Path(repair_queue_path) if repair_queue_path else src_dir / "repair_queue.jsonl"
    conn = db.init_db(db_path)
    try:
        rec_rows = conn.execute(
            "SELECT record_id, source, market, lang, rating, version, created_at, full_text "
            "FROM records WHERE matchup_id = ?",
            (matchup_id,),
        ).fetchall()
        rec_map = {str(r["record_id"]): dict(r) for r in rec_rows}

        valid_to_upsert: list[dict[str, Any]] = []
        repair_items: list[dict[str, Any]] = []
        parse_errors = 0
        unknown_ids = 0
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        for fname, lineno, payload, err in _iter_jsonl_dicts(src_dir):
            if err is not None or payload is None:
                parse_errors += 1
                repair_items.append(
                    {
                        "source_file": fname,
                        "line": lineno,
                        "record_id": None,
                        "error": err,
                        "repair_hint": "Fix malformed JSON syntax and re-emit valid single-line JSON object.",
                    }
                )
                continue

            rid = str(payload.get("record_id") or "")
            rec = rec_map.get(rid)
            if rec is None:
                unknown_ids += 1
                repair_items.append(
                    {
                        "source_file": fname,
                        "line": lineno,
                        "record_id": rid,
                        "error": f"unknown_record_id_for_matchup({matchup_id})",
                        "repair_hint": "Use exact record_id from input batch file.",
                    }
                )
                continue

            outcome = verify_extraction(str(rec["full_text"]), payload)
            if not outcome.ok:
                repair_items.append(
                    {
                        "record_id": rid,
                        "source": rec["source"],
                        "market": rec["market"],
                        "lang": rec["lang"],
                        "rating": rec["rating"],
                        "version": rec["version"],
                        "created_at": rec["created_at"],
                        "full_text": rec["full_text"],
                        "failed_quote": payload.get("verbatim_quote"),
                        "error": outcome.error,
                        "repair_hint": outcome.repair_hint,
                    }
                )
                continue

            valid_to_upsert.append(
                {
                    "record_id": rid,
                    "matchup_id": matchup_id,
                    "model_backend": backend_name,
                    "taxonomy_version": taxonomy.TAXONOMY_VERSION,
                    "category": str(payload["category"]),
                    "sub_issue": str(payload["sub_issue"]),
                    "severity": str(payload["severity"]),
                    "lifecycle_stage": str(payload["lifecycle_stage"]),
                    "sentiment": str(payload["sentiment"]),
                    "verbatim_quote": str(payload["verbatim_quote"]),
                    "quote_start_py": outcome.quote_start_py,
                    "quote_end_py": outcome.quote_end_py,
                    "quote_start_utf16": outcome.quote_start_utf16,
                    "quote_end_utf16": outcome.quote_end_utf16,
                    "summary_zh": str(payload.get("summary_zh") or ""),
                    "summary_en": str(payload.get("summary_en") or ""),
                    "confidence": float(payload["confidence"]),
                    "is_ironic_or_implicit": 1 if payload.get("is_ironic_or_implicit") else 0,
                    "l1_verified": 1,
                    "l1_error": None,
                    "l2_audited": 0,
                    "l2_verdict": None,
                    "l2_note": None,
                    "raw_json": json.dumps(payload, ensure_ascii=False),
                    "extracted_at": now,
                }
            )

        upserted = db.upsert_extractions(conn, valid_to_upsert)
    finally:
        conn.close()

    if repair_items:
        repair_path.parent.mkdir(parents=True, exist_ok=True)
        with repair_path.open("w", encoding="utf-8") as fh:
            for item in repair_items:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    elif repair_path.exists():
        repair_path.unlink()

    return {
        "matchup_id": matchup_id,
        "l1_passed": upserted,
        "l1_failed": len(repair_items),
        "parse_errors": parse_errors,
        "unknown_ids": unknown_ids,
        "repair_queue_path": str(repair_path) if repair_items else None,
    }


def prepare_l2_audit_batches(
    matchup_id: str,
    out_dir: str | Path,
    sample_frac: float = 0.15,
    cited_ids: Sequence[str] | None = None,
    batch_size: int = 30,
    seed: int = 42,
    db_path: str | Path = db.DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Export 100% of cited record_ids + deterministic stratified sample for independent L2 audit."""
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    cited_set = {str(x) for x in (cited_ids or [])}

    conn = db.init_db(db_path)
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT e.record_id, e.category, e.sub_issue, e.severity, e.lifecycle_stage,
                       e.sentiment, e.verbatim_quote, e.summary_zh, e.summary_en, e.confidence,
                       e.is_ironic_or_implicit,
                       r.market, r.lang, r.rating, r.version, r.source, r.full_text
                FROM extractions e
                JOIN records r ON e.record_id = r.record_id
                WHERE e.matchup_id = ? AND e.l1_verified = 1
                ORDER BY e.record_id ASC
                """,
                (matchup_id,),
            ).fetchall()
        ]
    finally:
        conn.close()

    rng = random.Random(seed)
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()

    # 1. Include 100% of cited IDs first
    for row in rows:
        if str(row["record_id"]) in cited_set:
            row["audit_reason"] = "cited_evidence"
            selected.append(row)
            selected_ids.add(str(row["record_id"]))

    # 2. Deterministic stratified sample by category across remaining records
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if str(row["record_id"]) not in selected_ids:
            by_cat[str(row["category"])].append(row)

    for cat in sorted(by_cat.keys()):
        bucket = by_cat[cat]
        rng.shuffle(bucket)
        take = max(1, int(round(len(bucket) * sample_frac))) if bucket else 0
        for row in bucket[:take]:
            row["audit_reason"] = "stratified_sample"
            selected.append(row)
            selected_ids.add(str(row["record_id"]))

    selected.sort(key=lambda r: str(r["record_id"]))
    (dest / "L2_AUDIT_INSTRUCTIONS.md").write_text(
        _l2_instructions_md(matchup_id), encoding="utf-8"
    )

    batch_files: list[str] = []
    for idx in range(0, len(selected), batch_size):
        chunk = selected[idx : idx + batch_size]
        bfile = dest / f"l2_batch_{idx // batch_size + 1:04d}.jsonl"
        with bfile.open("w", encoding="utf-8") as fh:
            for item in chunk:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
        batch_files.append(str(bfile))

    return {
        "matchup_id": matchup_id,
        "total_verified": len(rows),
        "cited_included": sum(1 for r in selected if r.get("audit_reason") == "cited_evidence"),
        "sample_included": sum(1 for r in selected if r.get("audit_reason") == "stratified_sample"),
        "total_exported": len(selected),
        "num_batches": len(batch_files),
        "out_dir": str(dest),
    }


def ingest_l2_audit(
    matchup_id: str,
    in_dir: str | Path,
    db_path: str | Path = db.DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Ingest L2 audit verdicts; auto-flip AMBIGUOUS_ABSTAIN/OVER_INFERRED to ABSTAIN."""
    src_dir = Path(in_dir)
    if not src_dir.exists():
        raise FileNotFoundError(f"L2 audit directory not found: {src_dir}")

    conn = db.init_db(db_path)
    counts: dict[str, int] = defaultdict(int)
    flipped_to_abstain = 0
    invalid_verdicts = 0

    try:
        for _, _, payload, err in _iter_jsonl_dicts(src_dir):
            if err is not None or payload is None:
                invalid_verdicts += 1
                continue
            rid = str(payload.get("record_id") or "")
            verdict = str(payload.get("l2_verdict") or "").upper()
            note = str(payload.get("l2_note") or "")
            if not rid or verdict not in L2_VERDICTS:
                invalid_verdicts += 1
                continue

            if verdict in ("AMBIGUOUS_ABSTAIN", "OVER_INFERRED"):
                cur = conn.execute(
                    """
                    UPDATE extractions
                    SET l2_audited = 1,
                        l2_verdict = ?,
                        l2_note = ?,
                        category = 'ABSTAIN',
                        sub_issue = 'abstain_ambiguous'
                    WHERE matchup_id = ? AND record_id = ?
                    """,
                    (verdict, note, matchup_id, rid),
                )
                if cur.rowcount:
                    flipped_to_abstain += 1
                    counts[verdict] += 1
            else:
                cur = conn.execute(
                    """
                    UPDATE extractions
                    SET l2_audited = 1,
                        l2_verdict = ?,
                        l2_note = ?
                    WHERE matchup_id = ? AND record_id = ?
                    """,
                    (verdict, note, matchup_id, rid),
                )
                if cur.rowcount:
                    counts[verdict] += 1
        conn.commit()
    finally:
        conn.close()

    return {
        "matchup_id": matchup_id,
        "updated_total": sum(counts.values()),
        "flipped_to_abstain": flipped_to_abstain,
        "invalid_verdicts": invalid_verdicts,
        "by_verdict": dict(sorted(counts.items())),
    }
