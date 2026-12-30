"""Tiered Routing Engine for ShipDiff.

Deterministically filters uninformative short 5-star praise, prioritizes 100% of
1-3 star high-signal records (with diversity-aware capping if above budget), and
adds stratified informative 4-5 star records (weighted toward Play developer-replied
items and longer text). Every routing decision is persisted to `routed_queue` so
excluded records remain transparently auditable.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from shipdiff import db

# Patterns matching generic, low-information praise when rating == 5 and len < 15.
GENERIC_PRAISE_PATTERNS = [
    r"^(good|great|nice|awesome|amazing|perfect|excellent|cool|ok|okay|fine|best|love|super|toll|top|bravo|wow)(\s+(app|one|job|tool|product|work|ever|it|so\s+far))?[\s!.,👍👏🔥❤️⭐✨🎉]*$",
    r"^love\s+it[\s!.,👍👏❤️]*$",
    r"^5\s*stars?[\s!.,⭐]*$",
    r"^very\s+(good|nice|useful|helpful)[\s!.,👍]*$",
    r"^so\s+(good|great|nice)[\s!.,👍]*$",
    r"^sehr\s+gut[\s!.,👍]*$",
    r"^(好用|不错|赞|很棒|棒|可以|很好|非常好|满意|满分|给力|挺好的|厉害|喜欢|牛|强|好评|五星|五星好评|优秀|绝了|完美)[\s!！。.,，👍👏🔥❤️⭐✨]*$",
    r"^(最高|良い|いい|便利|使いやすい|素晴らしい)[\s!！。.,👍]*$",
    r"^[\s👍👏🔥❤️😍🥰🤩👌💯⭐✨🎉😊😁🙏]+$",
]

_GENERIC_PRAISE_RE = [re.compile(p, re.IGNORECASE) for p in GENERIC_PRAISE_PATTERNS]


@dataclass
class RouteDecision:
    record_id: str
    matchup_id: str
    tier: str
    route_reason: str
    selected: int
    created_at: str


def _field(rec: Any, name: str, default: Any = None) -> Any:
    if isinstance(rec, dict):
        return rec.get(name, default)
    return getattr(rec, name, default)


def is_short_generic_5star_praise(rating: int | None, full_text: str) -> bool:
    """Return True if record is a 5-star review under 15 chars matching generic praise."""
    if rating != 5:
        return False
    stripped = (full_text or "").strip()
    if len(stripped) >= 15:
        return False
    if not stripped:
        return True
    return any(rx.match(stripped) for rx in _GENERIC_PRAISE_RE)


def _signal_score(rec: Any) -> float:
    text = (_field(rec, "full_text") or "").strip()
    text_len = len(text)
    thumbs = int(_field(rec, "thumbs_up") or 0)
    has_reply = 1.0 if (_field(rec, "reply_content") or "").strip() else 0.0
    created_at = str(_field(rec, "created_at") or "")
    # Recent year bonus gently favors fresher release signal
    recency_bonus = 0.0
    if created_at[:4].isdigit():
        recency_bonus = max(0.0, (int(created_at[:4]) - 2020) * 0.4)
    return (
        min(text_len, 800) / 100.0
        + math.log1p(max(0, thumbs)) * 1.5
        + has_reply * 2.5
        + recency_bonus
    )


def _diverse_cap_select(records: Sequence[Any], cap: int) -> tuple[list[Any], list[Any]]:
    """Select up to `cap` records preserving diversity across (market, brand, version)."""
    if len(records) <= cap:
        return list(records), []

    buckets: dict[tuple[str, str, str], list[Any]] = defaultdict(list)
    for rec in records:
        key = (
            str(_field(rec, "market") or "unk"),
            str(_field(rec, "brand_id") or "unk"),
            str(_field(rec, "version") or "unk"),
        )
        buckets[key].append(rec)

    # Sort each bucket by descending signal score, then deterministic record_id
    for key in buckets:
        buckets[key].sort(
            key=lambda r: (-_signal_score(r), str(_field(r, "created_at") or ""), str(_field(r, "record_id"))),
        )

    # Round-robin across largest buckets first (deterministic key order tie-break)
    bucket_keys = sorted(buckets.keys(), key=lambda k: (-len(buckets[k]), k))
    selected: list[Any] = []
    cursors = {k: 0 for k in bucket_keys}

    while len(selected) < cap:
        progressed = False
        for k in bucket_keys:
            idx = cursors[k]
            if idx < len(buckets[k]):
                selected.append(buckets[k][idx])
                cursors[k] = idx + 1
                progressed = True
                if len(selected) >= cap:
                    break
        if not progressed:
            break

    selected_ids = {str(_field(r, "record_id")) for r in selected}
    deferred = [r for r in records if str(_field(r, "record_id")) not in selected_ids]
    return selected, deferred


def _stratified_4_5_select(records: Sequence[Any], budget: int) -> tuple[list[Any], list[Any]]:
    """Select up to `budget` 4-5 star records, stratified by (brand, market) and weighted by signal."""
    if budget <= 0:
        return [], list(records)
    if len(records) <= budget:
        return list(records), []

    buckets: dict[tuple[str, str], list[Any]] = defaultdict(list)
    for rec in records:
        key = (
            str(_field(rec, "brand_id") or "unk"),
            str(_field(rec, "market") or "unk"),
        )
        buckets[key].append(rec)

    for key in buckets:
        buckets[key].sort(
            key=lambda r: (
                -1 if (_field(r, "reply_content") or "").strip() else 0,
                -_signal_score(r),
                str(_field(r, "record_id")),
            )
        )

    # Proportional allocation with minimum 1 per non-empty bucket if budget permits
    total = len(records)
    alloc: dict[tuple[str, str], int] = {}
    remainders: list[tuple[float, tuple[str, str]]] = []
    for k, items in sorted(buckets.items()):
        exact = budget * (len(items) / total)
        base = min(len(items), int(exact))
        alloc[k] = base
        remainders.append((exact - int(exact), k))

    used = sum(alloc.values())
    for _, k in sorted(remainders, key=lambda x: (-x[0], x[1])):
        if used >= budget:
            break
        if alloc[k] < len(buckets[k]):
            alloc[k] += 1
            used += 1

    selected: list[Any] = []
    selected_ids: set[str] = set()
    for k in sorted(buckets.keys()):
        chosen = buckets[k][: alloc[k]]
        for r in chosen:
            selected.append(r)
            selected_ids.add(str(_field(r, "record_id")))

    deferred = [r for r in records if str(_field(r, "record_id")) not in selected_ids]
    return selected, deferred


def route_records(
    records: Sequence[Any],
    matchup_id: str,
    target_cap: int = 2000,
    min_4_5_share: float = 0.20,
    select_all: bool = False,
) -> tuple[list[RouteDecision], dict[str, int]]:
    """Deterministically route records for a matchup.

    Returns `(decisions, summary_counts)`.
    """
    now = datetime.now(timezone.utc).isoformat()
    decisions: list[RouteDecision] = []

    if select_all or matchup_id == "byod_internal_tickets":
        for rec in records:
            rid = str(_field(rec, "record_id"))
            text = (_field(rec, "full_text") or "").strip()
            if not text:
                decisions.append(
                    RouteDecision(rid, matchup_id, "excluded_empty", "empty_full_text", 0, now)
                )
            else:
                decisions.append(
                    RouteDecision(rid, matchup_id, "tier1_byod_all", "byod_full_cohort", 1, now)
                )
        return decisions, _summarize_decisions(decisions)

    tier1_1_3: list[Any] = []
    tier2_unrated_or_issues: list[Any] = []  # e.g. GitHub issues (rating is None)
    tier3_4_5_informative: list[Any] = []

    for rec in records:
        rid = str(_field(rec, "record_id"))
        text = (_field(rec, "full_text") or "").strip()
        rating = _field(rec, "rating")
        source = str(_field(rec, "source") or "")

        if not text:
            decisions.append(
                RouteDecision(rid, matchup_id, "excluded_empty", "empty_full_text", 0, now)
            )
            continue

        if is_short_generic_5star_praise(rating, text):
            decisions.append(
                RouteDecision(
                    rid,
                    matchup_id,
                    "excluded_short_praise",
                    "5star_lt15_generic_praise",
                    0,
                    now,
                )
            )
            continue

        if rating is None or source in ("github_api", "github_issue"):
            tier2_unrated_or_issues.append(rec)
        elif int(rating) <= 3:
            tier1_1_3.append(rec)
        else:
            tier3_4_5_informative.append(rec)

    # Reserve a modest stratified slice for informative 4-5★ reviews so praise/irony/baseline
    # remain well represented, while guaranteeing strong coverage of 1-3★ pain and GitHub issues.
    reserve_4_5 = min(len(tier3_4_5_informative), int(target_cap * min_4_5_share))
    cap_for_1_3_and_issues = max(0, target_cap - reserve_4_5)

    # Prioritize GitHub issues (usually modest count & ultra high technical signal)
    if len(tier2_unrated_or_issues) >= cap_for_1_3_and_issues:
        sel_issues, def_issues = _diverse_cap_select(tier2_unrated_or_issues, cap_for_1_3_and_issues)
        sel_1_3, def_1_3 = [], tier1_1_3
    else:
        sel_issues, def_issues = list(tier2_unrated_or_issues), []
        rem_for_1_3 = cap_for_1_3_and_issues - len(sel_issues)
        sel_1_3, def_1_3 = _diverse_cap_select(tier1_1_3, rem_for_1_3)

    # If 1-3★ + issues did not consume their budget, allocate remaining budget to 4-5★.
    rem_budget = max(0, target_cap - len(sel_issues) - len(sel_1_3))
    sel_4_5, def_4_5 = _stratified_4_5_select(tier3_4_5_informative, rem_budget)

    for rec in sel_1_3:
        rid = str(_field(rec, "record_id"))
        rating = int(_field(rec, "rating") or 0)
        tier = "tier1_critical_1_2" if rating <= 2 else "tier1_rational_3"
        decisions.append(RouteDecision(rid, matchup_id, tier, f"rating_{rating}_high_signal", 1, now))

    for rec in def_1_3:
        rid = str(_field(rec, "record_id"))
        decisions.append(
            RouteDecision(rid, matchup_id, "deferred_cap_1_3", "exceeded_cap_lower_signal", 0, now)
        )

    for rec in sel_issues:
        rid = str(_field(rec, "record_id"))
        decisions.append(
            RouteDecision(rid, matchup_id, "tier2_technical_issue", "github_or_unrated_issue", 1, now)
        )

    for rec in def_issues:
        rid = str(_field(rec, "record_id"))
        decisions.append(
            RouteDecision(rid, matchup_id, "deferred_cap_issue", "exceeded_cap_lower_signal", 0, now)
        )

    for rec in sel_4_5:
        rid = str(_field(rec, "record_id"))
        has_reply = bool((_field(rec, "reply_content") or "").strip())
        reason = "4_5_stratified_with_reply" if has_reply else "4_5_stratified_informative"
        decisions.append(RouteDecision(rid, matchup_id, "tier3_stratified_4_5", reason, 1, now))

    for rec in def_4_5:
        rid = str(_field(rec, "record_id"))
        decisions.append(
            RouteDecision(rid, matchup_id, "deferred_cap_4_5", "exceeded_stratified_budget", 0, now)
        )

    return decisions, _summarize_decisions(decisions)


def _summarize_decisions(decisions: Sequence[RouteDecision]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for d in decisions:
        counts[d.tier] += 1
        if d.selected:
            counts["total_selected"] += 1
        else:
            counts["total_excluded"] += 1
    counts["total_input"] = len(decisions)
    return dict(sorted(counts.items()))


def route_matchup_in_db(
    matchup_id: str,
    db_path: str | Path = db.DEFAULT_DB_PATH,
    target_cap: int = 2000,
    min_4_5_share: float = 0.20,
    select_all: bool = False,
) -> dict[str, int]:
    """Load records for `matchup_id` from SQLite, route them, and persist `routed_queue`."""
    conn = db.init_db(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM records WHERE matchup_id = ? ORDER BY created_at DESC, record_id ASC",
            (matchup_id,),
        ).fetchall()
        records = [dict(r) for r in rows]
        decisions, summary = route_records(
            records,
            matchup_id=matchup_id,
            target_cap=target_cap,
            min_4_5_share=min_4_5_share,
            select_all=select_all,
        )
        conn.execute("DELETE FROM routed_queue WHERE matchup_id = ?", (matchup_id,))
        conn.commit()
        db.upsert_routed_queue(
            conn,
            [
                {
                    "record_id": d.record_id,
                    "matchup_id": d.matchup_id,
                    "tier": d.tier,
                    "route_reason": d.route_reason,
                    "selected": d.selected,
                    "created_at": d.created_at,
                }
                for d in decisions
            ],
        )
        return summary
    finally:
        conn.close()
