"""Static JSON Shard Exporter for ShipDiff (`web/public/data/`).

Reads SQLite + DuckDB deterministic stats + 4-team ticket compiler and writes:
  - `manifest.json`
  - `{matchup_id}/summary.json`
  - `{matchup_id}/evidence.json`

Enforces hard compile-time invariants:
  1. Every exported `l1_verified=True` record passes exact UTF-16 slice roundtrip.
  2. Every `[#STAT-...]` reference in verdicts and tickets resolves in `stats_registry`.
  3. Zero attack slang in neutral or real copy.
  4. Hero selection strictly excludes non-actionable noise, praise, and ABSTAIN;
     negative verdicts strictly exclude 4–5★ praise badges.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from shipdiff import db, stats_duckdb, taxonomy, tickets, verifier

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCES_YAML = PROJECT_ROOT / "DATA_SOURCES_VERIFIED.yaml"
DEFAULT_WEB_DATA_DIR = PROJECT_ROOT / "web" / "public" / "data"

NON_ACTIONABLE_CATEGORIES = frozenset({
    "other_non_actionable",
    "praise_strength",
    "ABSTAIN",
})

BRAND_META: dict[str, dict[str, str]] = {
    "dji": {
        "neutral_zh": "航拍生态 A",
        "neutral_en": "Ecosystem A (Aerial)",
        "real_zh": "DJI (Fly / Mimo / SDK)",
        "real_en": "DJI (Fly / Mimo / SDK)",
    },
    "insta360": {
        "neutral_zh": "全景生态 B",
        "neutral_en": "Ecosystem B (Action)",
        "real_zh": "Insta360",
        "real_en": "Insta360",
    },
    "capcut": {
        "neutral_zh": "剪辑应用 A",
        "neutral_en": "Editor A",
        "real_zh": "CapCut / 剪映",
        "real_en": "CapCut / 剪映",
    },
    "filmora": {
        "neutral_zh": "剪辑应用 B",
        "neutral_en": "Editor B",
        "real_zh": "Filmora / 万兴喵影",
        "real_en": "Filmora / 万兴喵影",
    },
    "wink_benchmark": {
        "neutral_zh": "人像应用 C",
        "neutral_en": "Portrait App C",
        "real_zh": "美图 Wink",
        "real_en": "Meitu Wink",
    },
    "anker": {
        "neutral_zh": "硬件生态 A",
        "neutral_en": "Hardware Ecosystem A",
        "real_zh": "Anker（电源 / 声学 / 安防）",
        "real_en": "Anker (Power / soundcore / eufy)",
    },
    "ecoflow": {
        "neutral_zh": "能源品牌 B",
        "neutral_en": "Energy Brand B",
        "real_zh": "EcoFlow",
        "real_en": "EcoFlow",
    },
    "internal_ops": {
        "neutral_zh": "内网工单队列",
        "neutral_en": "Internal Support Queue",
        "real_zh": "内网商家工单 (BYOD)",
        "real_en": "Internal Merchant Tickets (BYOD)",
    },
    "merchant_v1": {
        "neutral_zh": "商家队列 A",
        "neutral_en": "Merchant Queue A",
        "real_zh": "商家运营 A (BYOD)",
        "real_en": "Merchant Ops A (BYOD)",
    },
    "merchant_v2": {
        "neutral_zh": "商家队列 B",
        "neutral_en": "Merchant Queue B",
        "real_zh": "商家运营 B (BYOD)",
        "real_en": "Merchant Ops B (BYOD)",
    },
}

# Keep backward-compatible lookup for any external callers
BRAND_LABELS: dict[str, dict[str, str]] = {
    k: {"neutral": v["neutral_en"], "real": v["real_en"]} for k, v in BRAND_META.items()
}

SOURCE_LABELS: dict[str, dict[str, str]] = {
    "apple_rss": {"zh": "App Store", "en": "App Store"},
    "google_play": {"zh": "Google Play", "en": "Google Play"},
    "github_api": {"zh": "GitHub Issue", "en": "GitHub Issue"},
    "byod_csv": {"zh": "企业工单 CSV", "en": "Internal CSV"},
}

SUB_BRAND_APP_LABELS: dict[str, dict[str, str]] = {
    "Anker Power": {
        "neutral_zh": "硬件生态 A · 电源",
        "neutral_en": "Hardware Ecosystem A · Power",
        "real_zh": "Anker Power",
        "real_en": "Anker Power",
    },
    "soundcore": {
        "neutral_zh": "硬件生态 A · 声学",
        "neutral_en": "Hardware Ecosystem A · Audio",
        "real_zh": "soundcore",
        "real_en": "soundcore",
    },
    "eufy Security": {
        "neutral_zh": "硬件生态 A · 安防",
        "neutral_en": "Hardware Ecosystem A · Security",
        "real_zh": "eufy Security",
        "real_en": "eufy Security",
    },
    "EcoFlow": {
        "neutral_zh": "能源品牌 B · 主应用",
        "neutral_en": "Energy Brand B · Main App",
        "real_zh": "EcoFlow",
        "real_en": "EcoFlow",
    },
}

MATCHUP_META: dict[str, dict[str, str]] = {
    "dji_vs_insta360": {
        "display_name_neutral_zh": "航拍生态 A 对比 全景生态 B",
        "display_name_neutral_en": "Aerial Imaging App A vs. Action Camera App B",
        "display_name_real_zh": "DJI (Fly / Mimo / SDK) 对比 Insta360",
        "display_name_real_en": "DJI (Fly / Mimo / SDK) vs. Insta360",
        "short_label_neutral_zh": "航拍 A vs 全景 B",
        "short_label_neutral_en": "Aerial A vs Action B",
        "short_label_real_zh": "DJI vs Insta360",
        "short_label_real_en": "DJI vs Insta360",
        "hero_hook_zh": "跨区口碑剪刀差与 SDK 稳定性拆解",
        "hero_hook_en": "Cross-region gap & SDK issue breakdown",
    },
    "capcut_vs_filmora": {
        "display_name_neutral_zh": "剪辑应用 A 对比 剪辑应用 B（含人像应用 C）",
        "display_name_neutral_en": "Mobile Video Editor A vs. Editor B (+ Portrait App C)",
        "display_name_real_zh": "CapCut / 剪映 对比 Filmora / 万兴喵影（含 Wink）",
        "display_name_real_en": "CapCut / 剪映 vs. Filmora / 万兴喵影 (+ Wink Slice)",
        "short_label_neutral_zh": "剪辑 A vs 剪辑 B",
        "short_label_neutral_en": "Editor A vs Editor B",
        "short_label_real_zh": "CapCut vs Filmora",
        "short_label_real_en": "CapCut vs Filmora",
        "hero_hook_zh": "付费墙持平下的官方回复率悬殊",
        "hero_hook_en": "Paywall parity vs Play reply-rate gap",
    },
    "anker_vs_ecoflow": {
        "display_name_neutral_zh": "硬件生态 A 对比 能源品牌 B",
        "display_name_neutral_en": "Smart Power & Hardware Ecosystem A vs. Energy Brand B",
        "display_name_real_zh": "Anker（电源 / 声学 / 安防）对比 EcoFlow",
        "display_name_real_en": "Anker (Power / soundcore / eufy) vs. EcoFlow",
        "short_label_neutral_zh": "硬件 A vs 能源 B",
        "short_label_neutral_en": "Power A vs Energy B",
        "short_label_real_zh": "Anker vs EcoFlow",
        "short_label_real_en": "Anker vs EcoFlow",
        "hero_hook_zh": "多子品牌配网痛点与客服 SLA 审计",
        "hero_hook_en": "Sub-brand connectivity & support SLA audit",
    },
    "byod_internal_tickets": {
        "display_name_neutral_zh": "企业内网工单示例（v4.2.0 对比 v4.1.0）",
        "display_name_neutral_en": "Enterprise Internal Support Queue (BYOD Demo)",
        "display_name_real_zh": "企业内网工单与商家反馈演示（BYOD）",
        "display_name_real_en": "BYOD Internal Merchant Support Demo",
        "short_label_neutral_zh": "企业工单示例",
        "short_label_neutral_en": "Internal BYOD",
        "short_label_real_zh": "BYOD 工单示例",
        "short_label_real_en": "BYOD Demo",
        "hero_hook_zh": "发版迭代前后工单回归变化",
        "hero_hook_en": "Sprint-over-sprint ticket regression diff",
    },
}

_VER_COHORT_RE = re.compile(r"^(?P<brand>[a-z0-9_]+)_(?P<win>recent|earlier)\((?P<range>[^)]+)\)$")


def _load_sources_config(yaml_path: Path = DEFAULT_SOURCES_YAML) -> dict[str, Any]:
    if not yaml_path.exists():
        return {}
    return yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}


def _brand_meta(brand_id: str) -> dict[str, str]:
    if brand_id in BRAND_META:
        return BRAND_META[brand_id]
    clean = brand_id.replace("_", " ").title()
    return {
        "neutral_zh": f"队列 {clean}",
        "neutral_en": f"Cohort {clean}",
        "real_zh": clean,
        "real_en": clean,
    }


def _brand_label(brand_id: str) -> dict[str, str]:
    bm = _brand_meta(brand_id)
    return {"neutral": bm["neutral_en"], "real": bm["real_en"]}


def _source_label(source: str) -> dict[str, str]:
    return SOURCE_LABELS.get(source, {"zh": source, "en": source})


def _group_label(group_raw: str) -> dict[str, str]:
    """Localize stat group tokens (brand IDs, market codes, version windows, sprint IDs)."""
    g = (group_raw or "").strip()
    if g in BRAND_META:
        return BRAND_META[g]
    if g in tickets.MARKET_LABELS:
        ml = tickets.MARKET_LABELS[g]
        return {
            "neutral_zh": ml["zh"],
            "neutral_en": ml["en"],
            "real_zh": ml["zh"],
            "real_en": ml["en"],
        }
    m = _VER_COHORT_RE.match(g)
    if m:
        bm = _brand_meta(m.group("brand"))
        win = m.group("win")
        rng = m.group("range")
        win_zh = "近期版本" if win == "recent" else "早期版本"
        win_en = "Recent" if win == "recent" else "Earlier"
        return {
            "neutral_zh": f"{bm['neutral_zh']} {win_zh}（{rng}）",
            "neutral_en": f"{bm['neutral_en']} {win_en} ({rng})",
            "real_zh": f"{bm['real_zh']} {win_zh}（{rng}）",
            "real_en": f"{bm['real_en']} {win_en} ({rng})",
        }
    if g.startswith("v") and "." in g:
        return {
            "neutral_zh": f"版本 {g}",
            "neutral_en": f"Release {g}",
            "real_zh": f"版本 {g}",
            "real_en": f"Release {g}",
        }
    return {
        "neutral_zh": g or "组 A",
        "neutral_en": g or "Group A",
        "real_zh": g or "组 A",
        "real_en": g or "Group A",
    }


def _direction_copy(
    rate_a: float,
    rate_b: float,
    delta_pp: float,
    ga: dict[str, str],
    gb: dict[str, str],
) -> dict[str, str]:
    abs_d = abs(delta_pp)
    if abs_d < 0.05:
        return {
            "direction_zh": f"{ga['neutral_zh']} 与 {gb['neutral_zh']} 基本持平（{rate_a*100:.1f}% vs {rate_b*100:.1f}%）",
            "direction_en": f"{ga['neutral_en']} and {gb['neutral_en']} are nearly tied ({rate_a*100:.1f}% vs {rate_b*100:.1f}%)",
            "direction_real_zh": f"{ga['real_zh']} 与 {gb['real_zh']} 基本持平（{rate_a*100:.1f}% vs {rate_b*100:.1f}%）",
            "direction_real_en": f"{ga['real_en']} and {gb['real_en']} are nearly tied ({rate_a*100:.1f}% vs {rate_b*100:.1f}%)",
        }
    cmp_zh = "高" if delta_pp > 0 else "低"
    cmp_en = "higher than" if delta_pp > 0 else "lower than"
    return {
        "direction_zh": f"{ga['neutral_zh']} 较 {gb['neutral_zh']} {cmp_zh} {abs_d:.1f} 个百分点",
        "direction_en": f"{ga['neutral_en']} is {abs_d:.1f} pp {cmp_en} {gb['neutral_en']}",
        "direction_real_zh": f"{ga['real_zh']} 较 {gb['real_zh']} {cmp_zh} {abs_d:.1f} 个百分点",
        "direction_real_en": f"{ga['real_en']} is {abs_d:.1f} pp {cmp_en} {gb['real_en']}",
    }


def _map_stat_entry(raw: dict[str, Any]) -> dict[str, Any]:
    """Convert `stats_duckdb.StatEntry.model_dump()` to V2 bilingual frontend contract."""
    extra = raw.get("extra") or {}
    group_a_raw = str(extra.get("group_a") or extra.get("val_a") or "Group A")
    group_b_raw = str(extra.get("group_b") or extra.get("val_b") or "Group B")
    ga = _group_label(group_a_raw)
    gb = _group_label(group_b_raw)
    rate_a = float(raw.get("rate_a") or 0.0)
    rate_b = float(raw.get("rate_b") or 0.0)
    delta_pp = float(raw.get("delta_pp") or 0.0)
    metric = str(raw.get("metric_group") or raw.get("dimension") or "")
    dim = str(raw.get("dimension") or "")
    q_val = raw.get("q_value")
    sig_zh = "显著" if raw.get("significant") else "未达显著阈值"
    sig_en = "significant" if raw.get("significant") else "not significant"
    q_zh = (
        ("q < 0.001" if q_val < 0.001 else f"q={q_val:.4f}")
        if isinstance(q_val, (int, float))
        else "样本不足"
    )
    q_en = (
        ("q < 0.001" if q_val < 0.001 else f"q={q_val:.4f}")
        if isinstance(q_val, (int, float))
        else "underpowered"
    )

    if metric == "play_reply_rate_diff":
        label_zh = "Google Play 官方回复率对比"
        label_en = "Google Play Official Reply Rate"
    elif metric == "play_version_cohort_diff":
        if "low_1_2_share" in dim:
            label_zh = "近期 vs 早期版本 1–2★ 差评率"
            label_en = "Recent vs Earlier Versions 1–2★ Share"
        else:
            label_zh = "近期 vs 早期版本付费墙占比"
            label_en = "Recent vs Earlier Versions Paywall Share"
    elif dim in taxonomy.CATEGORY_LABELS:
        label_zh = taxonomy.CATEGORY_LABELS[dim]["zh"]
        label_en = taxonomy.CATEGORY_LABELS[dim]["en"]
    elif dim in taxonomy.SUB_ISSUE_LABELS:
        label_zh = taxonomy.SUB_ISSUE_LABELS[dim]["zh"]
        label_en = taxonomy.SUB_ISSUE_LABELS[dim]["en"]
    else:
        label_zh = str(raw.get("label_zh") or dim or metric)
        label_en = str(raw.get("label_en") or dim or metric)

    plain_zh = (
        f"{label_zh}：{ga['neutral_zh']} 为 {rate_a*100:.1f}%，{gb['neutral_zh']} 为 {rate_b*100:.1f}%"
        f"（差值 {delta_pp:+.1f} 个百分点，{q_zh}，{sig_zh}）"
    )
    plain_en = (
        f"{label_en}: {ga['neutral_en']} {rate_a*100:.1f}% vs {gb['neutral_en']} {rate_b*100:.1f}% "
        f"(Δ {delta_pp:+.1f} pp, {q_en}, {sig_en})"
    )

    return {
        "stat_id": str(raw["stat_id"]),
        "metric": metric,
        "group_a": group_a_raw,
        "group_b": group_b_raw,
        "group_a_neutral_zh": ga["neutral_zh"],
        "group_a_neutral_en": ga["neutral_en"],
        "group_a_real_zh": ga["real_zh"],
        "group_a_real_en": ga["real_en"],
        "group_b_neutral_zh": gb["neutral_zh"],
        "group_b_neutral_en": gb["neutral_en"],
        "group_b_real_zh": gb["real_zh"],
        "group_b_real_en": gb["real_en"],
        "label_zh": label_zh,
        "label_en": label_en,
        "plain_explainer_zh": plain_zh,
        "plain_explainer_en": plain_en,
        "n_a": int(raw.get("n_a") or 0),
        "n_b": int(raw.get("n_b") or 0),
        "rate_a": rate_a,
        "ci_a": [float(raw.get("ci_a_low") or 0.0), float(raw.get("ci_a_high") or 0.0)],
        "rate_b": rate_b,
        "ci_b": [float(raw.get("ci_b_low") or 0.0), float(raw.get("ci_b_high") or 0.0)],
        "delta_pp": delta_pp,
        "z_stat": raw.get("z_stat"),
        "p_value": raw.get("p_value"),
        "q_value": q_val,
        "is_significant": bool(raw.get("significant")),
        "underpowered": bool(raw.get("underpowered")),
        "sql_provenance": str(raw.get("sql_provenance") or ""),
    }


def _format_j_curve(raw_j: dict[str, Any]) -> dict[str, Any]:
    ov = raw_j.get("overall") or {}
    hist = ov.get("histogram") or {}
    shares = ov.get("shares") or {}
    overall_arr = [
        {
            "rating": r,
            "count": int(hist.get(str(r), 0)),
            "share": float(shares.get(str(r), 0.0)),
        }
        for r in range(1, 6)
    ]
    by_brand_out: dict[str, list[dict[str, Any]]] = {}
    for bid, bdata in (raw_j.get("by_brand") or {}).items():
        bhist = bdata.get("histogram") or {}
        bshares = bdata.get("shares") or {}
        by_brand_out[bid] = [
            {
                "rating": r,
                "count": int(bhist.get(str(r), 0)),
                "share": float(bshares.get(str(r), 0.0)),
            }
            for r in range(1, 6)
        ]
    return {
        "overall": overall_arr,
        "by_brand": by_brand_out,
        "rational_pain_2_3_count": int(ov.get("rational_pain_count") or 0),
        "rational_pain_2_3_share": float(ov.get("rational_pain_share") or 0.0),
    }


def _format_reply_audit(raw_audit: dict[str, Any]) -> dict[str, Any]:
    if not raw_audit.get("available"):
        return {
            "available": False,
            "overall_reply_rate": None,
            "overall_ci": None,
            "median_latency_hours": None,
            "p90_latency_hours": None,
            "unreplied_1_2_count": 0,
            "by_brand": [],
        }
    ov = raw_audit.get("overall") or {}
    by_brand_arr = []
    for bid, bdata in sorted((raw_audit.get("by_brand") or {}).items()):
        bm = _brand_meta(bid)
        by_brand_arr.append(
            {
                "brand_id": bid,
                "brand_label_neutral": bm["neutral_en"],
                "brand_label_real": bm["real_en"],
                "brand_label_neutral_zh": bm["neutral_zh"],
                "brand_label_neutral_en": bm["neutral_en"],
                "brand_label_real_zh": bm["real_zh"],
                "brand_label_real_en": bm["real_en"],
                "total_play": int(bdata.get("total") or 0),
                "replied_count": int(bdata.get("replied") or 0),
                "reply_rate": float(bdata.get("reply_rate") or 0.0),
                "ci": [float(bdata.get("ci_low") or 0.0), float(bdata.get("ci_high") or 0.0)],
                "median_latency_hours": bdata.get("median_latency_hours"),
                "p90_latency_hours": bdata.get("p90_latency_hours"),
                "unreplied_1_2_count": int(bdata.get("unreplied_1_2_star") or 0),
            }
        )
    return {
        "available": True,
        "overall_reply_rate": float(ov.get("reply_rate") or 0.0),
        "overall_ci": [float(ov.get("ci_low") or 0.0), float(ov.get("ci_high") or 0.0)],
        "median_latency_hours": ov.get("median_latency_hours"),
        "p90_latency_hours": ov.get("p90_latency_hours"),
        "unreplied_1_2_count": int(ov.get("unreplied_1_2_star") or 0),
        "by_brand": by_brand_arr,
    }


def _format_secondary_diffs(
    matchup_id: str,
    raw_sec: dict[str, Any],
    stats_registry: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if matchup_id == "dji_vs_insta360":
        rows: list[dict[str, Any]] = []
        for bid, mkts in sorted((raw_sec.get("region_scissors_us_vs_cn") or {}).items()):
            bm = _brand_meta(bid)
            for mkt, vals in sorted(mkts.items()):
                ml = tickets.market_label(mkt)
                rows.append(
                    {
                        "brand_neutral": bm["neutral_en"],
                        "brand_neutral_zh": bm["neutral_zh"],
                        "brand_neutral_en": bm["neutral_en"],
                        "brand_real": bm["real_en"],
                        "brand_real_zh": bm["real_zh"],
                        "brand_real_en": bm["real_en"],
                        "market": mkt,
                        "market_zh": ml["zh"],
                        "market_en": ml["en"],
                        "n": vals.get("n"),
                        "mean_rating": vals.get("mean_rating"),
                        "low_1_2_share": vals.get("low_1_2_share"),
                        "ci_95": f"[{vals.get('ci_low', 0)*100:.1f}%, {vals.get('ci_high', 0)*100:.1f}%]",
                    }
                )
        for repo, stats in sorted((raw_sec.get("github_sdk_summary") or {}).items()):
            ml = tickets.market_label("GLOBAL")
            rows.append(
                {
                    "brand_neutral": "SDK Repo (GitHub)",
                    "brand_neutral_zh": "SDK 官方仓库（GitHub）",
                    "brand_neutral_en": "SDK Repo (GitHub)",
                    "brand_real": repo,
                    "brand_real_zh": repo,
                    "brand_real_en": repo,
                    "market": "GLOBAL",
                    "market_zh": ml["zh"],
                    "market_en": ml["en"],
                    "n": sum(stats.values()),
                    "mean_rating": None,
                    "low_1_2_share": None,
                    "ci_95": ", ".join(f"{k}:{v}" for k, v in sorted(stats.items())),
                }
            )
        us_cn = raw_sec.get("us_vs_cn_category_diffs") or {}
        for item in us_cn.get("categories", []):
            mapped = _map_stat_entry(item)
            stats_registry[mapped["stat_id"]] = mapped
        for item in us_cn.get("sub_issues", []):
            mapped = _map_stat_entry(item)
            stats_registry[mapped["stat_id"]] = mapped
        return {
            "type": "region_scissors",
            "title_neutral": "Cross-Region Scissors (US vs CN) & Official SDK Issues",
            "title_neutral_en": "Cross-Region Scissors (US vs CN) & Official SDK Issues",
            "title_neutral_zh": "美区对比国区口碑剪刀差与官方 SDK 议题",
            "title_real": "US vs CN Scissors & DJI GitHub SDK Issues",
            "title_real_en": "US vs CN Scissors & DJI GitHub SDK Issues",
            "title_real_zh": "美区/国区剪刀差与 DJI GitHub SDK 议题",
            "note": "Apple RSS capped at 500/country; DJI Fly not listed on Google Play (skipped cleanly).",
            "note_en": "Apple RSS capped at 500/country; DJI Fly not listed on Google Play (skipped cleanly).",
            "note_zh": "App Store RSS 每个市场最多返回最新 500 条；DJI Fly 未上架 Google Play，已诚实跳过。",
            "rows": rows,
        }

    if matchup_id == "capcut_vs_filmora":
        rows = []
        for bid, cohorts in sorted((raw_sec.get("play_version_cohorts") or {}).items()):
            bm = _brand_meta(bid)
            for c in cohorts:
                rows.append(
                    {
                        "brand_neutral": bm["neutral_en"],
                        "brand_neutral_zh": bm["neutral_zh"],
                        "brand_neutral_en": bm["neutral_en"],
                        "brand_real": bm["real_en"],
                        "brand_real_zh": bm["real_zh"],
                        "brand_real_en": bm["real_en"],
                        "app_name": c.get("app_name"),
                        "version": c.get("version"),
                        "n": c.get("n"),
                        "mean_rating": c.get("mean_rating"),
                        "low_1_2_share": c.get("low_1_2_share"),
                        "date_window": f"{(c.get('min_date') or '')[:10]} ~ {(c.get('max_date') or '')[:10]}",
                    }
                )
        return {
            "type": "version_cohort",
            "title_neutral": "Google Play Longitudinal Version Cohorts (n >= 20)",
            "title_neutral_en": "Google Play Longitudinal Version Cohorts (n >= 20)",
            "title_neutral_zh": "Google Play 纵向版本队列追踪（样本 ≥ 20）",
            "title_real": "CapCut / Filmora / Wink Play Version Cohorts (n >= 20)",
            "title_real_en": "CapCut / Filmora / Wink Play Version Cohorts (n >= 20)",
            "title_real_zh": "CapCut / Filmora / Wink 版本队列追踪（样本 ≥ 20）",
            "note": "Only versions with >= 20 sampled reviews included in longitudinal view.",
            "note_en": "Only versions with >= 20 sampled reviews included in longitudinal view.",
            "note_zh": "仅纳入样本量不少于 20 条的版本切片，避免小样本波动误导。",
            "rows": rows,
        }

    if matchup_id == "anker_vs_ecoflow":
        rows = []
        for item in raw_sec.get("sub_brand_breakdown") or []:
            bid = str(item.get("brand_id") or "")
            app_name = str(item.get("app_name") or "")
            src = str(item.get("source") or "")
            bm = _brand_meta(bid)
            app_lbl = SUB_BRAND_APP_LABELS.get(
                app_name,
                {
                    "neutral_zh": f"{bm['neutral_zh']} · {app_name}",
                    "neutral_en": f"{bm['neutral_en']} · {app_name}",
                    "real_zh": app_name,
                    "real_en": app_name,
                },
            )
            src_lbl = _source_label(src)
            rows.append(
                {
                    "brand_neutral": app_lbl["neutral_en"],
                    "brand_neutral_zh": app_lbl["neutral_zh"],
                    "brand_neutral_en": app_lbl["neutral_en"],
                    "brand_real": app_lbl["real_en"],
                    "brand_real_zh": app_lbl["real_zh"],
                    "brand_real_en": app_lbl["real_en"],
                    "app_name": app_name,
                    "app_label_real": app_name,
                    "source": src,
                    "source_zh": src_lbl["zh"],
                    "source_en": src_lbl["en"],
                    "n": item.get("n"),
                    "mean_rating": item.get("mean_rating"),
                    "low_1_2_share": item.get("low_1_2_share"),
                    "ci_95": f"[{item.get('ci_low', 0)*100:.1f}%, {item.get('ci_high', 0)*100:.1f}%]",
                }
            )
        return {
            "type": "sub_brand_audit",
            "title_neutral": "Multi-Sub-Brand Unified Taxonomy Breakdown",
            "title_neutral_en": "Multi-Sub-Brand Unified Taxonomy Breakdown",
            "title_neutral_zh": "多子品牌统一口径拆解（电源 / 声学 / 安防）",
            "title_real": "Anker Sub-Brands (Power / soundcore / eufy) vs EcoFlow",
            "title_real_en": "Anker Sub-Brands (Power / soundcore / eufy) vs EcoFlow",
            "title_real_zh": "Anker 子品牌（Power / soundcore / eufy）对比 EcoFlow",
            "note": "Each sub-brand app and store channel is tracked separately under the locked taxonomy v1.0.0.",
            "note_en": "Each sub-brand app and store channel is tracked separately under the locked taxonomy v1.0.0.",
            "note_zh": "各子品牌应用与分发渠道独立统计，统一沿用固定分类体系 v1.0.0。",
            "rows": rows,
        }

    # BYOD sprint diff
    rows = []
    spr = raw_sec.get("sprint_diffs_v41_vs_v42") or {}
    for item in spr.get("sub_issues", []):
        mapped = _map_stat_entry(item)
        stats_registry[mapped["stat_id"]] = mapped
    for item in spr.get("categories", []):
        mapped = _map_stat_entry(item)
        stats_registry[mapped["stat_id"]] = mapped
        cat_id = str(item.get("dimension") or "")
        cat_lbl = taxonomy.CATEGORY_LABELS.get(cat_id, {"zh": cat_id, "en": item.get("label_en") or cat_id})
        rows.append(
            {
                "stat_id": mapped["stat_id"],
                "category": cat_lbl["en"],
                "category_id": cat_id,
                "category_zh": cat_lbl["zh"],
                "category_en": cat_lbl["en"],
                "n_v42": mapped["n_a"],
                "rate_v42": mapped["rate_a"],
                "n_v41": mapped["n_b"],
                "rate_v41": mapped["rate_b"],
                "delta_pp": mapped["delta_pp"],
                "q_value": mapped["q_value"],
                "significant": mapped["is_significant"],
            }
        )
    return {
        "type": "sprint_diff",
        "title_neutral": "Internal Release Sprint Diff (v4.2.0 vs v4.1.0)",
        "title_neutral_en": "Internal Release Sprint Diff (v4.2.0 vs v4.1.0)",
        "title_neutral_zh": "发版前后工单回归对比（v4.2.0 对比 v4.1.0）",
        "title_real": "BYOD Merchant Ticket Sprint Diff (v4.2.0 vs v4.1.0)",
        "title_real_en": "BYOD Merchant Ticket Sprint Diff (v4.2.0 vs v4.1.0)",
        "title_real_zh": "BYOD 商家工单迭代对比（v4.2.0 对比 v4.1.0）",
        "note": "Synthetic de-identified enterprise CSV demo demonstrating Day-1 internal onboarding.",
        "note_en": "Synthetic de-identified enterprise CSV demo demonstrating Day-1 internal onboarding.",
        "note_zh": "演示数据为脱敏合成企业工单 CSV，仅用于展示本地 CLI 接入与回归对比能力。",
        "rows": rows,
    }


def _build_known_limitations(
    matchup_id: str,
    health_rows: list[dict[str, Any]],
    is_byod: bool,
) -> tuple[list[str], list[str]]:
    en: list[str] = []
    zh: list[str] = []
    if is_byod:
        en.append(
            "BYOD demonstration uses synthetic de-identified merchant support tickets processed through PII SHA-256 hashing and text redaction."
        )
        zh.append(
            "企业工单演示采用脱敏合成 CSV 数据，入库前已完成个人标识 SHA-256 哈希与敏感文本遮蔽。"
        )
        return en, zh
    en.append(
        "Source compliance tiers clearly distinguish official APIs (GitHub REST / iTunes Lookup) from public store unofficial feeds collected locally at low frequency."
    )
    zh.append(
        "数据源严格区分官方 API（GitHub REST / iTunes Lookup）与低频本地采集的公开商店反馈流。"
    )
    if any(r.get("source") == "apple_rss" for r in health_rows):
        en.append(
            "Apple iTunes RSS enforces a 500-review recency cap per app/country; cross-version Z-tests are automatically gated when version depth is insufficient."
        )
        zh.append(
            "App Store RSS 单市场单应用最多返回最新 500 条评论；版本深度不足时自动禁用跨版本显著性检验。"
        )
    if matchup_id == "dji_vs_insta360":
        en.append(
            "DJI Fly is sideload-only and not listed on Google Play; Google Play longitudinal diff is intentionally skipped for DJI Fly."
        )
        zh.append(
            "DJI Fly 为安卓官网直装应用，未上架 Google Play，因此未对 DJI Fly 执行 Play 纵向版本对比。"
        )
    return en, zh


def _build_verdicts(
    matchup_id: str,
    display_neutral_en: str,
    display_neutral_zh: str,
    display_real_en: str,
    display_real_zh: str,
    category_diffs: list[dict[str, Any]],
    j_curve: dict[str, Any],
    reply_audit: dict[str, Any],
    extracted_records: list[dict[str, Any]],
    stats_registry: dict[str, dict[str, Any]] | None = None,
    play_reply_diffs: list[dict[str, Any]] | None = None,
    version_cohort_diffs: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    verdicts: list[dict[str, Any]] = []
    reg = stats_registry or {}

    def _pick_badges(
        target_cats: set[str],
        limit: int = 3,
        allowed_ratings: set[int] | None = None,
        negative_only: bool = False,
        brand_id_filter: str | None = None,
        require_unreplied: bool = False,
    ) -> list[dict[str, Any]]:
        matches = [
            r
            for r in extracted_records
            if r.get("l1_verified")
            and (not target_cats or r.get("category") in target_cats)
            and (brand_id_filter is None or r.get("brand_id") == brand_id_filter)
            and (not require_unreplied or not (r.get("reply_content") or "").strip())
            and (
                not negative_only
                or r.get("source") == "github_api"
                or (r.get("rating") is not None and int(r["rating"]) <= 3)
            )
            and (
                allowed_ratings is None
                or (r.get("rating") is not None and int(r["rating"]) in allowed_ratings)
            )
        ]
        # Graceful fallback if brand/unreplied filter leaves fewer than limit, while NEVER relaxing negative_only!
        if len(matches) < limit and (brand_id_filter is not None or require_unreplied):
            seen = {str(r["record_id"]) for r in matches}
            extras = [
                r
                for r in extracted_records
                if r.get("l1_verified")
                and str(r["record_id"]) not in seen
                and (not target_cats or r.get("category") in target_cats)
                and (
                    not negative_only
                    or r.get("source") == "github_api"
                    or (r.get("rating") is not None and int(r["rating"]) <= 3)
                )
            ]
            matches.extend(extras)
        matches.sort(
            key=lambda r: (
                1 if r.get("l2_audited") and r.get("l2_verdict") == "SUPPORTED" else 0,
                1 if r.get("severity") in ("critical", "high") else 0,
                int(r.get("thumbs_up") or 0),
                -(int(r.get("rating") or 5)),
            ),
            reverse=True,
        )
        return [tickets.format_evidence_badge(r, brand_meta_lookup=BRAND_META) for r in matches[:limit]]

    # Partition actionable category diffs (strictly exclude noise, praise, ABSTAIN!)
    actionable_diffs = [
        d for d in category_diffs if d.get("category") not in NON_ACTIONABLE_CATEGORIES
    ]
    sig_actionable = sorted(
        [d for d in actionable_diffs if d.get("is_significant")],
        key=lambda d: abs(float(d.get("delta_pp") or 0.0)),
        reverse=True,
    )
    sig_rep = sorted(
        [d for d in (play_reply_diffs or []) if d.get("significant")],
        key=lambda d: abs(float(d.get("delta_pp") or 0.0)),
        reverse=True,
    )
    sig_ver = sorted(
        [d for d in (version_cohort_diffs or []) if d.get("significant")],
        key=lambda d: abs(float(d.get("delta_pp") or 0.0)),
        reverse=True,
    )

    def _make_category_verdict(top: dict[str, Any], *, is_hero: bool) -> dict[str, Any]:
        stat_id = str(top["stat_id"])
        cat_zh = str(top["category_label_zh"])
        cat_en = str(top["category_label_en"])
        delta_pp = float(top["delta_pp"])
        q_val = top.get("q_value")
        sig_en = (
            ("BH-FDR q < 0.001" if q_val < 0.001 else f"BH-FDR q={q_val:.4f}")
            if isinstance(q_val, (int, float))
            else "underpowered slice"
        )
        sig_zh = (
            ("经 BH-FDR 检验 q < 0.001" if q_val < 0.001 else f"经 BH-FDR 检验 q={q_val:.4f}")
            if isinstance(q_val, (int, float))
            else "样本量不足"
        )
        rate_a_pct = float(top["rate_a"]) * 100.0
        rate_b_pct = float(top["rate_b"]) * 100.0
        ga = _group_label(str(top["group_a"]))
        gb = _group_label(str(top["group_b"]))
        dirs = _direction_copy(float(top["rate_a"]), float(top["rate_b"]), delta_pp, ga, gb)

        if matchup_id == "byod_internal_tickets":
            title_n_en = f"Sprint Shift: {cat_en} ({delta_pp:+.1f} pp)"
            title_r_en = title_n_en
            title_n_zh = f"发版回归：{cat_zh}占比上升 {abs(delta_pp):.1f} 个百分点" if delta_pp > 0 else f"发版变化：{cat_zh}占比下降 {abs(delta_pp):.1f} 个百分点"
            title_r_zh = title_n_zh
            body_n_en = (
                f"In v4.2.0 vs v4.1.0, {cat_en} moved from {rate_b_pct:.1f}% to {rate_a_pct:.1f}% "
                f"({dirs['direction_en']}, [#{stat_id}], {sig_en})."
            )
            body_r_en = body_n_en
            body_n_zh = (
                f"对比 v4.1.0，v4.2.0 的{cat_zh}占比由 {rate_b_pct:.1f}% 变为 {rate_a_pct:.1f}%，"
                f"{dirs['direction_zh']} [#{stat_id}]（{sig_zh}）。"
            )
            body_r_zh = body_n_zh
        else:
            title_n_en = f"Primary Gap: {cat_en} ({dirs['direction_en']})"
            title_r_en = f"Primary Gap: {cat_en} ({dirs['direction_real_en']})"
            title_n_zh = f"核心痛点差异：{cat_zh}（{dirs['direction_zh']}）"
            title_r_zh = f"核心痛点差异：{cat_zh}（{dirs['direction_real_zh']}）"
            body_n_en = (
                f"Across {display_neutral_en}, {cat_en} stands at {rate_a_pct:.1f}% for {ga['neutral_en']} "
                f"vs {rate_b_pct:.1f}% for {gb['neutral_en']} ({delta_pp:+.1f} pp, [#{stat_id}], {sig_en})."
            )
            body_r_en = (
                f"Across {display_real_en}, {cat_en} stands at {rate_a_pct:.1f}% for {ga['real_en']} "
                f"vs {rate_b_pct:.1f}% for {gb['real_en']} ({delta_pp:+.1f} pp, [#{stat_id}], {sig_en})."
            )
            body_n_zh = (
                f"在{display_neutral_zh}的已核验反馈中，{cat_zh}占比分别为 {ga['neutral_zh']} {rate_a_pct:.1f}% 与 "
                f"{gb['neutral_zh']} {rate_b_pct:.1f}%，差值 {delta_pp:+.1f} 个百分点 [#{stat_id}]（{sig_zh}）。"
            )
            body_r_zh = (
                f"在{display_real_zh}的已核验反馈中，{cat_zh}占比分别为 {ga['real_zh']} {rate_a_pct:.1f}% 与 "
                f"{gb['real_zh']} {rate_b_pct:.1f}%，差值 {delta_pp:+.1f} 个百分点 [#{stat_id}]（{sig_zh}）。"
            )

        is_sig = bool(top.get("is_significant"))
        severity = (
            ("critical" if abs(delta_pp) >= 10 else "high")
            if is_sig
            else "medium"
        )
        return {
            "id": f"verdict_{matchup_id}_top_gap",
            "verdict_kind": "category_gap" if is_sig else "category_parity",
            "is_hero": is_hero,
            "title_neutral": title_n_en,
            "title_real": title_r_en,
            "title_neutral_en": title_n_en,
            "title_real_en": title_r_en,
            "title_neutral_zh": title_n_zh,
            "title_real_zh": title_r_zh,
            "body_neutral": body_n_en,
            "body_real": body_r_en,
            "body_neutral_en": body_n_en,
            "body_real_en": body_r_en,
            "body_neutral_zh": body_n_zh,
            "body_real_zh": body_r_zh,
            "direction_zh": dirs["direction_zh"],
            "direction_en": dirs["direction_en"],
            "direction_real_zh": dirs["direction_real_zh"],
            "direction_real_en": dirs["direction_real_en"],
            "severity": severity,
            "stat_refs": [stat_id],
            "evidence_badges": _pick_badges({str(top["category"])}, limit=3, negative_only=True),
        }

    def _make_reply_verdict(top_rep: dict[str, Any] | None, *, is_hero: bool) -> dict[str, Any]:
        rate_pct = (reply_audit.get("overall_reply_rate") or 0.0) * 100.0
        unrep = int(reply_audit.get("unreplied_1_2_count") or 0)
        med = reply_audit.get("median_latency_hours")
        med_en = f"median {med:.1f}h" if med is not None else "latency pending"
        med_zh = f"中位耗时 {med:.1f} 小时" if med is not None else "耗时待补充"
        rep_refs: list[str] = []
        if top_rep and str(top_rep.get("stat_id") or "") in reg:
            rep_sid = str(top_rep["stat_id"])
            rep_refs.append(rep_sid)
            extra = top_rep.get("extra") or {}
            ga = _group_label(str(extra.get("val_a") or extra.get("group_a") or "Group A"))
            gb = _group_label(str(extra.get("val_b") or extra.get("group_b") or "Group B"))
            ra = float(top_rep.get("rate_a") or 0.0)
            rb = float(top_rep.get("rate_b") or 0.0)
            delta = float(top_rep.get("delta_pp") or 0.0)
            dirs = _direction_copy(ra, rb, delta, ga, gb)
            q_val = top_rep.get("q_value")
            q_txt = "q < 0.001" if isinstance(q_val, (int, float)) and q_val < 0.001 else f"q={q_val:.4f}"
            low_brand = str(extra.get("val_a") if ra <= rb else extra.get("val_b"))

            if is_hero:
                title_n_en = f"Play Reply-Rate Gap: {ra*100:.1f}% vs {rb*100:.1f}% ({delta:+.1f} pp)"
                title_r_en = f"Play Reply-Rate Gap: {ga['real_en']} {ra*100:.1f}% vs {gb['real_en']} {rb*100:.1f}%"
                title_n_zh = f"客服响应率悬殊：{ga['neutral_zh']} {ra*100:.1f}% 对比 {gb['neutral_zh']} {rb*100:.1f}%"
                title_r_zh = f"客服响应率悬殊：{ga['real_zh']} {ra*100:.1f}% 对比 {gb['real_zh']} {rb*100:.1f}%"
            else:
                title_n_en = f"Official Play Reply Coverage: {rate_pct:.1f}% ({unrep:,} Unreplied 1–2★)"
                title_r_en = title_n_en
                title_n_zh = f"Google Play 官方回复覆盖率 {rate_pct:.1f}%（{unrep:,} 条 1–2★ 未回复）"
                title_r_zh = title_n_zh

            body_n_en = (
                f"Core pain categories show no FDR-significant gap, yet official Google Play support response diverges sharply: "
                f"{dirs['direction_en']} ({ra*100:.1f}% vs {rb*100:.1f}%, [#{rep_sid}], {q_txt}), leaving {unrep:,} critical 1–2★ reviews unreplied."
                if is_hero
                else f"Google Play official reply audit records {rate_pct:.1f}% coverage ({med_en}), leaving {unrep:,} critical 1–2★ complaints unreplied. "
                f"Brand Z-test [#{rep_sid}]: {dirs['direction_en']} ({q_txt})."
            )
            body_r_en = body_n_en.replace(ga["neutral_en"], ga["real_en"]).replace(gb["neutral_en"], gb["real_en"])
            body_n_zh = (
                f"核心痛点占比在两大品牌间无统计显著差距，但 Google Play 官方回复率悬殊：{dirs['direction_zh']}"
                f"（{ra*100:.1f}% 对比 {rb*100:.1f}%，[#{rep_sid}]，{q_txt}），共留存 {unrep:,} 条未回复 1–2★ 差评。"
                if is_hero
                else f"Google Play 官方回复审计显示整体覆盖率为 {rate_pct:.1f}%（{med_zh}），仍有 {unrep:,} 条 1–2★ 严重差评未获回复。"
                f"品牌间检验 [#{rep_sid}]：{dirs['direction_zh']}（{q_txt}）。"
            )
            body_r_zh = body_n_zh.replace(ga["neutral_zh"], ga["real_zh"]).replace(gb["neutral_zh"], gb["real_zh"])
            badges = _pick_badges(
                {"customer_support_trust", "pricing_paywall", "stability_performance"},
                limit=3 if is_hero else 2,
                negative_only=True,
                brand_id_filter=low_brand,
                require_unreplied=True,
            )
            severity = "critical" if is_hero and abs(delta) >= 20 else "high"
            return {
                "id": f"verdict_{matchup_id}_support_audit",
                "verdict_kind": "support_gap",
                "is_hero": is_hero,
                "title_neutral": title_n_en,
                "title_real": title_r_en,
                "title_neutral_en": title_n_en,
                "title_real_en": title_r_en,
                "title_neutral_zh": title_n_zh,
                "title_real_zh": title_r_zh,
                "body_neutral": body_n_en,
                "body_real": body_r_en,
                "body_neutral_en": body_n_en,
                "body_real_en": body_r_en,
                "body_neutral_zh": body_n_zh,
                "body_real_zh": body_r_zh,
                "direction_zh": dirs["direction_zh"],
                "direction_en": dirs["direction_en"],
                "direction_real_zh": dirs["direction_real_zh"],
                "direction_real_en": dirs["direction_real_en"],
                "severity": severity,
                "stat_refs": rep_refs,
                "evidence_badges": badges,
            }

        return {
            "id": f"verdict_{matchup_id}_support_audit",
            "verdict_kind": "support_gap",
            "is_hero": is_hero,
            "title_neutral": f"Official Play Reply Coverage: {rate_pct:.1f}% ({unrep:,} Unreplied 1–2★)",
            "title_real": f"Official Play Reply Coverage: {rate_pct:.1f}% ({unrep:,} Unreplied 1–2★)",
            "title_neutral_en": f"Official Play Reply Coverage: {rate_pct:.1f}% ({unrep:,} Unreplied 1–2★)",
            "title_real_en": f"Official Play Reply Coverage: {rate_pct:.1f}% ({unrep:,} Unreplied 1–2★)",
            "title_neutral_zh": f"Google Play 官方回复覆盖率 {rate_pct:.1f}%（{unrep:,} 条 1–2★ 未回复）",
            "title_real_zh": f"Google Play 官方回复覆盖率 {rate_pct:.1f}%（{unrep:,} 条 1–2★ 未回复）",
            "body_neutral": f"Google Play official reply audit records {rate_pct:.1f}% coverage ({med_en}), leaving {unrep:,} critical 1–2★ complaints unreplied.",
            "body_real": f"Google Play official reply audit records {rate_pct:.1f}% coverage ({med_en}), leaving {unrep:,} critical 1–2★ complaints unreplied.",
            "body_neutral_en": f"Google Play official reply audit records {rate_pct:.1f}% coverage ({med_en}), leaving {unrep:,} critical 1–2★ complaints unreplied.",
            "body_real_en": f"Google Play official reply audit records {rate_pct:.1f}% coverage ({med_en}), leaving {unrep:,} critical 1–2★ complaints unreplied.",
            "body_neutral_zh": f"Google Play 官方回复审计显示整体覆盖率为 {rate_pct:.1f}%（{med_zh}），仍有 {unrep:,} 条 1–2★ 严重差评未获得官方回复。",
            "body_real_zh": f"Google Play 官方回复审计显示整体覆盖率为 {rate_pct:.1f}%（{med_zh}），仍有 {unrep:,} 条 1–2★ 严重差评未获得官方回复。",
            "direction_zh": f"未回复 1–2★ 严重差评共 {unrep:,} 条",
            "direction_en": f"{unrep:,} critical 1–2★ reviews remain unreplied",
            "direction_real_zh": f"未回复 1–2★ 严重差评共 {unrep:,} 条",
            "direction_real_en": f"{unrep:,} critical 1–2★ reviews remain unreplied",
            "severity": "high" if unrep >= 20 else "medium",
            "stat_refs": [],
            "evidence_badges": _pick_badges(
                {"customer_support_trust"},
                limit=2,
                negative_only=True,
                require_unreplied=True,
            ),
        }

    def _make_version_verdict(lead_ver: dict[str, Any], *, is_hero: bool) -> dict[str, Any]:
        ver_sid = str(lead_ver["stat_id"])
        extra = lead_ver.get("extra") or {}
        brand_id = str(extra.get("brand_id") or "")
        bm = _brand_meta(brand_id)
        ra = float(lead_ver.get("rate_a") or 0.0)
        rb = float(lead_ver.get("rate_b") or 0.0)
        ver_delta = float(lead_ver.get("delta_pp") or 0.0)
        ver_q = lead_ver.get("q_value")
        q_txt = f"q={ver_q:.4f}" if isinstance(ver_q, (int, float)) else "underpowered"
        trend_zh = "下降" if ver_delta < 0 else "上升"
        trend_en = "dropped" if ver_delta < 0 else "rose"
        dir_zh = f"{bm['neutral_zh']} 近期版本 1–2★ 差评率较早期版本{trend_zh} {abs(ver_delta):.1f} 个百分点"
        dir_en = f"{bm['neutral_en']} recent 1–2★ share {trend_en} {abs(ver_delta):.1f} pp vs earlier cohort"
        dir_r_zh = f"{bm['real_zh']} 近期版本 1–2★ 差评率较早期版本{trend_zh} {abs(ver_delta):.1f} 个百分点"
        dir_r_en = f"{bm['real_en']} recent 1–2★ share {trend_en} {abs(ver_delta):.1f} pp vs earlier cohort"
        return {
            "id": f"verdict_{matchup_id}_version_cohort",
            "verdict_kind": "version_cohort",
            "is_hero": is_hero,
            "title_neutral": f"Version Cohort Shift: {bm['neutral_en']} 1–2★ Share {ver_delta:+.1f} pp ({q_txt})",
            "title_real": f"Version Cohort Shift: {bm['real_en']} 1–2★ Share {ver_delta:+.1f} pp ({q_txt})",
            "title_neutral_en": f"Version Cohort Shift: {bm['neutral_en']} 1–2★ Share {ver_delta:+.1f} pp ({q_txt})",
            "title_real_en": f"Version Cohort Shift: {bm['real_en']} 1–2★ Share {ver_delta:+.1f} pp ({q_txt})",
            "title_neutral_zh": f"版本纵向趋势：{bm['neutral_zh']} 1–2★ 差评率{trend_zh} {abs(ver_delta):.1f} 个百分点",
            "title_real_zh": f"版本纵向趋势：{bm['real_zh']} 1–2★ 差评率{trend_zh} {abs(ver_delta):.1f} 个百分点",
            "body_neutral": (
                f"Comparing recent vs earlier Google Play release cohorts for {bm['neutral_en']}, "
                f"1–2★ review share moved from {rb*100:.1f}% to {ra*100:.1f}% ({ver_delta:+.1f} pp, [#{ver_sid}], {q_txt})."
            ),
            "body_real": (
                f"Comparing recent vs earlier Google Play release cohorts for {bm['real_en']}, "
                f"1–2★ review share moved from {rb*100:.1f}% to {ra*100:.1f}% ({ver_delta:+.1f} pp, [#{ver_sid}], {q_txt})."
            ),
            "body_neutral_en": (
                f"Comparing recent vs earlier Google Play release cohorts for {bm['neutral_en']}, "
                f"1–2★ review share moved from {rb*100:.1f}% to {ra*100:.1f}% ({ver_delta:+.1f} pp, [#{ver_sid}], {q_txt})."
            ),
            "body_real_en": (
                f"Comparing recent vs earlier Google Play release cohorts for {bm['real_en']}, "
                f"1–2★ review share moved from {rb*100:.1f}% to {ra*100:.1f}% ({ver_delta:+.1f} pp, [#{ver_sid}], {q_txt})."
            ),
            "body_neutral_zh": (
                f"对比 Google Play 早期与近期版本队列，{bm['neutral_zh']} 的 1–2★ 差评率从 "
                f"{rb*100:.1f}% 变为 {ra*100:.1f}%（差值 {ver_delta:+.1f} 个百分点，[#{ver_sid}]，{q_txt}）。"
            ),
            "body_real_zh": (
                f"对比 Google Play 早期与近期版本队列，{bm['real_zh']} 的 1–2★ 差评率从 "
                f"{rb*100:.1f}% 变为 {ra*100:.1f}%（差值 {ver_delta:+.1f} 个百分点，[#{ver_sid}]，{q_txt}）。"
            ),
            "direction_zh": dir_zh,
            "direction_en": dir_en,
            "direction_real_zh": dir_r_zh,
            "direction_real_en": dir_r_en,
            "severity": "medium",
            "stat_refs": [ver_sid],
            "evidence_badges": _pick_badges(
                {"pricing_paywall", "stability_performance"},
                limit=2,
                negative_only=True,
                brand_id_filter=brand_id or None,
            ),
        }

    def _make_rational_pain_verdict() -> dict[str, Any]:
        rp_count = j_curve["rational_pain_2_3_count"]
        rp_share = j_curve["rational_pain_2_3_share"] * 100.0
        return {
            "id": f"verdict_{matchup_id}_rational_pain",
            "verdict_kind": "rational_pain",
            "is_hero": False,
            "title_neutral": f"2–3★ Rational Pain Accounts for {rp_share:.1f}% of Rated Corpus",
            "title_real": f"2–3★ Rational Pain Accounts for {rp_share:.1f}% of Rated Corpus",
            "title_neutral_en": f"2–3★ Rational Pain Accounts for {rp_share:.1f}% of Rated Corpus",
            "title_real_en": f"2–3★ Rational Pain Accounts for {rp_share:.1f}% of Rated Corpus",
            "title_neutral_zh": f"2–3★ 理性改进建议占已评分反馈 {rp_share:.1f}%",
            "title_real_zh": f"2–3★ 理性改进建议占已评分反馈 {rp_share:.1f}%",
            "body_neutral": (
                f"Beneath bimodal 1★/5★ extremes, {rp_count} records fall into the 2–3★ rational-critique band "
                "where concrete, fixable workflow and expectation issues cluster."
            ),
            "body_real": (
                f"Beneath bimodal 1★/5★ extremes, {rp_count} records fall into the 2–3★ rational-critique band "
                "where concrete, fixable workflow and expectation issues cluster."
            ),
            "body_neutral_en": (
                f"Beneath bimodal 1★/5★ extremes, {rp_count} records fall into the 2–3★ rational-critique band "
                "where concrete, fixable workflow and expectation issues cluster."
            ),
            "body_real_en": (
                f"Beneath bimodal 1★/5★ extremes, {rp_count} records fall into the 2–3★ rational-critique band "
                "where concrete, fixable workflow and expectation issues cluster."
            ),
            "body_neutral_zh": (
                f"在 1★ 与 5★ 极端情绪之外，共有 {rp_count} 条反馈落在 2–3★ 理性建议区间，"
                "集中记录了最具体、最易复现的产品改进点。"
            ),
            "body_real_zh": (
                f"在 1★ 与 5★ 极端情绪之外，共有 {rp_count} 条反馈落在 2–3★ 理性建议区间，"
                "集中记录了最具体、最易复现的产品改进点。"
            ),
            "direction_zh": f"共 {rp_count} 条 2–3★ 理性反馈值得优先精读",
            "direction_en": f"{rp_count} rational 2–3★ reviews merit priority triage",
            "direction_real_zh": f"共 {rp_count} 条 2–3★ 理性反馈值得优先精读",
            "direction_real_en": f"{rp_count} rational 2–3★ reviews merit priority triage",
            "severity": "medium",
            "stat_refs": [],
            "evidence_badges": _pick_badges(
                {
                    "ux_workflow",
                    "pricing_paywall",
                    "feature_gap",
                    "stability_performance",
                    "connectivity_hardware",
                    "customer_support_trust",
                },
                limit=3,
                allowed_ratings={2, 3},
                negative_only=True,
            ),
        }

    # --- Hero selection & deterministic card ordering ---
    if sig_actionable:
        # Case A: Strongest BH-FDR significant actionable category diff becomes Hero
        verdicts.append(_make_category_verdict(sig_actionable[0], is_hero=True))
        verdicts.append(_make_rational_pain_verdict())
        if reply_audit.get("available"):
            verdicts.append(_make_reply_verdict(sig_rep[0] if sig_rep else None, is_hero=False))
        if sig_ver:
            verdicts.append(_make_version_verdict(sig_ver[0], is_hero=False))
    elif sig_rep and reply_audit.get("available"):
        # Case B (e.g. capcut_vs_filmora): No significant actionable category diff ->
        # promote strongest significant Play reply-rate gap as Hero!
        verdicts.append(_make_reply_verdict(sig_rep[0], is_hero=True))
        if sig_ver:
            verdicts.append(_make_version_verdict(sig_ver[0], is_hero=False))
        if actionable_diffs:
            top_non_sig = max(actionable_diffs, key=lambda d: float(d.get("rate_a") or 0.0) + float(d.get("rate_b") or 0.0))
            verdicts.append(_make_category_verdict(top_non_sig, is_hero=False))
        verdicts.append(_make_rational_pain_verdict())
    elif sig_ver:
        # Case C: Promote longitudinal version shift as Hero
        verdicts.append(_make_version_verdict(sig_ver[0], is_hero=True))
        verdicts.append(_make_rational_pain_verdict())
        if reply_audit.get("available"):
            verdicts.append(_make_reply_verdict(None, is_hero=False))
    else:
        if actionable_diffs:
            top_act = max(actionable_diffs, key=lambda d: abs(float(d.get("delta_pp") or 0.0)))
            verdicts.append(_make_category_verdict(top_act, is_hero=True))
        verdicts.append(_make_rational_pain_verdict())
        if reply_audit.get("available"):
            verdicts.append(_make_reply_verdict(None, is_hero=False))

    # Guarantee strictly index 0 is Hero and all others are False
    for idx, v in enumerate(verdicts):
        v["is_hero"] = idx == 0
        tickets.assert_no_attack_slang(
            "\n".join(
                [
                    v["title_neutral"],
                    v["title_neutral_zh"],
                    v["body_neutral"],
                    v["body_neutral_zh"],
                    v["title_real"],
                    v["title_real_zh"],
                    v["body_real"],
                    v["body_real_zh"],
                ]
            )
        )
    return verdicts


def compile_matchup(
    matchup_id: str,
    conn: Any,
    out_root: Path,
    matchup_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Compile `summary.json` and `evidence.json` for a single matchup; return manifest entry."""
    bundle = stats_duckdb.build_matchup_stats_bundle(conn, matchup_id)
    is_byod = matchup_id == "byod_internal_tickets"
    mmeta = MATCHUP_META.get(matchup_id, {})

    display_neutral_en = str(
        mmeta.get("display_name_neutral_en")
        or matchup_cfg.get("display_name_neutral")
        or ("Enterprise Internal Support (BYOD)" if is_byod else matchup_id.replace("_", " ").title())
    )
    display_real_en = str(
        mmeta.get("display_name_real_en")
        or matchup_cfg.get("display_name_real")
        or display_neutral_en
    )
    display_neutral_zh = str(mmeta.get("display_name_neutral_zh") or display_neutral_en)
    display_real_zh = str(mmeta.get("display_name_real_zh") or display_real_en)
    short_neutral_zh = str(mmeta.get("short_label_neutral_zh") or display_neutral_zh)
    short_neutral_en = str(mmeta.get("short_label_neutral_en") or display_neutral_en)
    short_real_zh = str(mmeta.get("short_label_real_zh") or display_real_zh)
    short_real_en = str(mmeta.get("short_label_real_en") or display_real_en)
    hero_hook_zh = str(mmeta.get("hero_hook_zh") or "")
    hero_hook_en = str(mmeta.get("hero_hook_en") or "")
    diff_strategy = str(matchup_cfg.get("diff_strategy") or "cross_brand_diff")

    stats_registry: dict[str, dict[str, Any]] = {}
    category_diffs_out: list[dict[str, Any]] = []
    for raw_cat in (bundle.get("primary_brand_diffs") or {}).get("categories", []):
        mapped = _map_stat_entry(raw_cat)
        cat_id = str(raw_cat.get("dimension") or "")
        stats_registry[mapped["stat_id"]] = mapped
        cat_labels = taxonomy.CATEGORY_LABELS.get(cat_id, {"zh": cat_id, "en": cat_id})
        ga = _group_label(mapped["group_a"])
        gb = _group_label(mapped["group_b"])
        dirs = _direction_copy(mapped["rate_a"], mapped["rate_b"], mapped["delta_pp"], ga, gb)
        category_diffs_out.append(
            {
                **mapped,
                "category": cat_id,
                "category_label_zh": cat_labels["zh"],
                "category_label_en": cat_labels["en"],
                "is_actionable": cat_id not in NON_ACTIONABLE_CATEGORIES,
                "direction_zh": dirs["direction_zh"],
                "direction_en": dirs["direction_en"],
            }
        )
    for raw_sub in (bundle.get("primary_brand_diffs") or {}).get("sub_issues", []):
        mapped = _map_stat_entry(raw_sub)
        stats_registry[mapped["stat_id"]] = mapped
    for raw_rep in bundle.get("play_reply_diffs") or []:
        mapped = _map_stat_entry(raw_rep)
        stats_registry[mapped["stat_id"]] = mapped
    for raw_ver in bundle.get("version_cohort_diffs") or []:
        mapped = _map_stat_entry(raw_ver)
        stats_registry[mapped["stat_id"]] = mapped

    secondary_diffs_out = _format_secondary_diffs(
        matchup_id, bundle.get("secondary_diffs") or {}, stats_registry
    )
    j_curve_out = _format_j_curve(bundle.get("j_curve") or {})
    reply_audit_out = _format_reply_audit(bundle.get("play_reply_audit") or {})

    health_out = []
    for h in bundle.get("data_health") or []:
        bm = _brand_meta(str(h.get("brand_id") or ""))
        ml = tickets.market_label(str(h.get("market") or ""))
        src_lbl = _source_label(str(h.get("source") or ""))
        health_out.append(
            {
                "brand_id": str(h.get("brand_id") or ""),
                "brand_label_neutral": bm["neutral_en"],
                "brand_label_real": bm["real_en"],
                "brand_label_neutral_zh": bm["neutral_zh"],
                "brand_label_neutral_en": bm["neutral_en"],
                "brand_label_real_zh": bm["real_zh"],
                "brand_label_real_en": bm["real_en"],
                "app_name": str(h.get("app_name") or ""),
                "source": str(h.get("source") or ""),
                "source_zh": src_lbl["zh"],
                "source_en": src_lbl["en"],
                "source_compliance_tier": str(h.get("source_compliance_tier") or ""),
                "market": str(h.get("market") or ""),
                "market_zh": ml["zh"],
                "market_en": ml["en"],
                "min_date": h.get("min_date"),
                "max_date": h.get("max_date"),
                "count": int(h.get("count") or 0),
                "unique_versions": int(h.get("unique_versions") or 0),
                "can_run_version_diff": bool(h.get("can_run_version_diff")),
                "note": h.get("cap_warning") or "",
            }
        )

    joined_rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT r.record_id, r.brand_id, r.app_name, r.source, r.source_compliance_tier,
                   r.market, r.lang, r.rating, r.version, r.created_at, r.thumbs_up,
                   r.full_text, r.reply_content, r.replied_at, r.reply_latency_hours,
                   e.category, e.sub_issue, e.severity, e.lifecycle_stage, e.sentiment,
                   e.verbatim_quote, e.quote_start_utf16, e.quote_end_utf16,
                   e.summary_zh, e.summary_en, e.confidence, e.is_ironic_or_implicit,
                   e.l1_verified, e.l2_audited, e.l2_verdict, e.l2_note
            FROM extractions e
            JOIN records r ON e.record_id = r.record_id
            WHERE e.matchup_id = ?
            ORDER BY e.record_id ASC
            """,
            (matchup_id,),
        ).fetchall()
    ]

    for row in joined_rows:
        if row.get("l1_verified"):
            verifier.assert_utf16_roundtrip(
                str(row["full_text"]),
                str(row["verbatim_quote"]),
                int(row["quote_start_utf16"]),
                int(row["quote_end_utf16"]),
            )

    routed_row = conn.execute(
        "SELECT COUNT(*) FROM routed_queue WHERE matchup_id = ? AND selected = 1",
        (matchup_id,),
    ).fetchone()
    total_routed = int(routed_row[0]) if routed_row else len(joined_rows)

    # Beeswarm lane key: brand-prefixed versions for capcut_vs_filmora!
    if matchup_id == "capcut_vs_filmora":
        lane_key_fn = lambda r: f"{r.get('brand_id')}:{r.get('version') or 'unknown'}"
    elif matchup_id == "byod_internal_tickets":
        lane_key_fn = lambda r: str(r.get("version") or "unknown")
    else:
        lane_key_fn = lambda r: f"{r.get('brand_id')}:{r.get('market')}"

    bee_input = [
        {
            "record_id": r["record_id"],
            "lane": lane_key_fn(r),
            "rating": r["rating"] if r["rating"] is not None else 3,
        }
        for r in joined_rows
    ]
    coords = stats_duckdb.compute_beeswarm_coords(bee_input, max_lanes=8)
    coord_map = {c["record_id"]: c for c in coords}

    lane_stats: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "dates": []})
    for r in joined_rows:
        lid = str(coord_map.get(r["record_id"], {}).get("lane") or "unknown")
        lane_stats[lid]["count"] += 1
        if r.get("created_at"):
            lane_stats[lid]["dates"].append(str(r["created_at"])[:10])

    lanes_meta = []
    ordered_lane_ids = sorted(
        {str(c["lane"]): int(c["lane_idx"]) for c in coords}.items(),
        key=lambda kv: kv[1],
    )
    for lid, _ in ordered_lane_ids:
        cnt = lane_stats[lid]["count"]
        if cnt == 0:
            # Dynamically omit any empty lane!
            continue
        dates = sorted(lane_stats[lid]["dates"])
        label_n_zh = lid
        label_n_en = lid
        label_r_zh = lid
        label_r_en = lid
        if lid == "other":
            label_n_zh = "其他版本" if matchup_id == "capcut_vs_filmora" else "其他分组"
            label_n_en = "Other versions" if matchup_id == "capcut_vs_filmora" else "Other cohorts"
            label_r_zh = label_n_zh
            label_r_en = label_n_en
        elif ":" in lid:
            bid, suffix = lid.split(":", 1)
            bm = _brand_meta(bid)
            if matchup_id == "capcut_vs_filmora":
                ver_zh = "版本未知" if suffix == "unknown" else suffix
                ver_en = "Unknown" if suffix == "unknown" else suffix
                label_n_zh = f"{bm['neutral_zh']} · {ver_zh}"
                label_n_en = f"{bm['neutral_en']} · {ver_en}"
                label_r_zh = f"{bm['real_zh']} · {ver_zh}"
                label_r_en = f"{bm['real_en']} · {ver_en}"
            else:
                ml = tickets.market_label(suffix)
                label_n_zh = f"{bm['neutral_zh']} · {ml['zh']}"
                label_n_en = f"{bm['neutral_en']} · {suffix}"
                label_r_zh = f"{bm['real_zh']} · {ml['zh']}"
                label_r_en = f"{bm['real_en']} · {suffix}"
        elif matchup_id == "byod_internal_tickets":
            label_n_zh = f"版本 {lid}"
            label_n_en = lid
            label_r_zh = f"版本 {lid}"
            label_r_en = lid

        lanes_meta.append(
            {
                "id": lid,
                "label_neutral": label_n_en,
                "label_real": label_r_en,
                "label_neutral_zh": label_n_zh,
                "label_neutral_en": label_n_en,
                "label_real_zh": label_r_zh,
                "label_real_en": label_r_en,
                "count": cnt,
                "min_date": dates[0] if dates else None,
                "max_date": dates[-1] if dates else None,
            }
        )

    evidence_records = []
    for r in joined_rows:
        bm = _brand_meta(str(r.get("brand_id") or ""))
        ml = tickets.market_label(str(r.get("market") or ""))
        cat_id = str(r["category"])
        sub_id = str(r["sub_issue"])
        cat_lbl = taxonomy.CATEGORY_LABELS.get(cat_id, {"zh": cat_id, "en": cat_id})
        sub_lbl = taxonomy.SUB_ISSUE_LABELS.get(sub_id, {"zh": sub_id, "en": sub_id})
        c = coord_map.get(r["record_id"], {"bx": 0.5, "by": 0.0, "lane": "unknown"})
        evidence_records.append(
            {
                "record_id": str(r["record_id"]),
                "brand_id": str(r["brand_id"]),
                "brand_label_neutral": bm["neutral_en"],
                "brand_label_real": bm["real_en"],
                "brand_label_neutral_zh": bm["neutral_zh"],
                "brand_label_neutral_en": bm["neutral_en"],
                "brand_label_real_zh": bm["real_zh"],
                "brand_label_real_en": bm["real_en"],
                "app_name": str(r["app_name"]),
                "source": str(r["source"]),
                "source_compliance_tier": str(r["source_compliance_tier"]),
                "market": str(r["market"]),
                "market_zh": ml["zh"],
                "market_en": ml["en"],
                "lang": str(r["lang"]),
                "rating": r["rating"],
                "version": r["version"],
                "created_at": str(r["created_at"] or ""),
                "thumbs_up": int(r["thumbs_up"] or 0),
                "full_text": str(r["full_text"]),
                "reply_content": r["reply_content"],
                "replied_at": r["replied_at"],
                "reply_latency_hours": r["reply_latency_hours"],
                "category": cat_id,
                "category_label_zh": cat_lbl["zh"],
                "category_label_en": cat_lbl["en"],
                "sub_issue": sub_id,
                "sub_issue_label_zh": sub_lbl["zh"],
                "sub_issue_label_en": sub_lbl["en"],
                "severity": str(r["severity"]),
                "lifecycle_stage": str(r["lifecycle_stage"]),
                "sentiment": str(r["sentiment"]),
                "verbatim_quote": str(r["verbatim_quote"]),
                "quote_start_utf16": int(r["quote_start_utf16"]),
                "quote_end_utf16": int(r["quote_end_utf16"]),
                "summary_zh": str(r["summary_zh"] or ""),
                "summary_en": str(r["summary_en"] or ""),
                "confidence": float(r["confidence"] or 0.0),
                "is_ironic_or_implicit": bool(r["is_ironic_or_implicit"]),
                "l1_verified": bool(r["l1_verified"]),
                "l2_audited": bool(r["l2_audited"]),
                "l2_verdict": r["l2_verdict"],
                "l2_note": r["l2_note"],
                "beeswarm_x": float(c["bx"]),
                "beeswarm_y": float(c["by"]),
                "lane_id": str(c["lane"]),
            }
        )

    xs = [r["beeswarm_x"] for r in evidence_records] or [0.0, 1.0]
    ys = [r["beeswarm_y"] for r in evidence_records] or [0.0, 1.0]

    verdicts_out = _build_verdicts(
        matchup_id,
        display_neutral_en,
        display_neutral_zh,
        display_real_en,
        display_real_zh,
        category_diffs_out,
        j_curve_out,
        reply_audit_out,
        evidence_records,
        stats_registry=stats_registry,
        play_reply_diffs=bundle.get("play_reply_diffs") or [],
        version_cohort_diffs=bundle.get("version_cohort_diffs") or [],
    )
    tickets_out = tickets.compile_tickets(
        matchup_id,
        display_neutral_en,
        display_real_en,
        stats_registry,
        category_diffs_out,
        reply_audit_out,
        evidence_records,
        display_name_neutral_zh=display_neutral_zh,
        display_name_real_zh=display_real_zh,
        brand_meta_lookup=BRAND_META,
    )

    for v in verdicts_out:
        missing = verifier.verify_stat_bindings(
            v["body_neutral"] + " " + v["body_real"] + " " + v["body_neutral_zh"] + " " + v["body_real_zh"],
            stats_registry,
        )
        if missing:
            raise ValueError(f"Dangling [#STAT_ID] in verdict {v['id']}: {missing}")
    for t in tickets_out:
        missing = verifier.verify_stat_bindings(
            " ".join(
                [
                    t["summary_neutral"],
                    t["summary_real"],
                    t["summary_neutral_zh"],
                    t["summary_real_zh"],
                    t["markdown_neutral"],
                    t["markdown_real"],
                    t["markdown_neutral_zh"],
                    t["markdown_real_zh"],
                ]
            ),
            stats_registry,
        )
        if missing:
            raise ValueError(f"Dangling [#STAT_ID] in ticket {t['id']}: {missing}")

    total_extracted = len(evidence_records)
    l1_verified_count = sum(1 for r in evidence_records if r["l1_verified"])
    l2_audited_count = sum(1 for r in evidence_records if r["l2_audited"])
    l2_supported = sum(1 for r in evidence_records if r["l2_audited"] and r["l2_verdict"] == "SUPPORTED")
    abstain_count = sum(1 for r in evidence_records if r["category"] == "ABSTAIN")
    sig_count = sum(1 for s in stats_registry.values() if s.get("is_significant"))

    lim_en, lim_zh = _build_known_limitations(matchup_id, health_out, is_byod)
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    summary_payload = {
        "matchup_id": matchup_id,
        "display_name_neutral": display_neutral_en,
        "display_name_real": display_real_en,
        "display_name_neutral_zh": display_neutral_zh,
        "display_name_neutral_en": display_neutral_en,
        "display_name_real_zh": display_real_zh,
        "display_name_real_en": display_real_en,
        "diff_strategy": diff_strategy,
        "is_byod_demo": is_byod,
        "generated_at": now_iso,
        "taxonomy_version": taxonomy.TAXONOMY_VERSION,
        "corpus_sha256": bundle["corpus_sha256"],
        "data_health": health_out,
        "known_limitations": lim_en,
        "known_limitations_en": lim_en,
        "known_limitations_zh": lim_zh,
        "kpis": {
            "total_raw": int(bundle["total_records"]),
            "total_routed": total_routed,
            "total_extracted": total_extracted,
            "l1_verified_count": l1_verified_count,
            "l1_verified_rate": round(l1_verified_count / total_extracted, 4) if total_extracted else 0.0,
            "l2_audited_count": l2_audited_count,
            "l2_faithfulness_rate": round(l2_supported / l2_audited_count, 4) if l2_audited_count else 0.0,
            "abstain_count": abstain_count,
            "abstain_rate": round(abstain_count / total_extracted, 4) if total_extracted else 0.0,
            "net_hours": 2.5,
            "human_audit_hours": 2.0,
            "significant_diffs_count": sig_count,
        },
        "verdicts": verdicts_out,
        "stats_registry": stats_registry,
        "category_diffs": category_diffs_out,
        "secondary_diffs": secondary_diffs_out,
        "j_curve": j_curve_out,
        "support_reply_audit": reply_audit_out,
        "tickets": tickets_out,
    }

    evidence_payload = {
        "matchup_id": matchup_id,
        "beeswarm_meta": {
            "lanes": lanes_meta,
            "x_min": min(xs),
            "x_max": max(xs),
            "y_min": min(ys),
            "y_max": max(ys),
        },
        "records": evidence_records,
    }

    dest_dir = out_root / matchup_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    (dest_dir / "summary.json").write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (dest_dir / "evidence.json").write_text(
        json.dumps(evidence_payload, ensure_ascii=False), encoding="utf-8"
    )

    return {
        "id": matchup_id,
        "display_name_neutral": display_neutral_en,
        "display_name_real": display_real_en,
        "display_name_neutral_zh": display_neutral_zh,
        "display_name_neutral_en": display_neutral_en,
        "display_name_real_zh": display_real_zh,
        "display_name_real_en": display_real_en,
        "short_label_neutral_zh": short_neutral_zh,
        "short_label_neutral_en": short_neutral_en,
        "short_label_real_zh": short_real_zh,
        "short_label_real_en": short_real_en,
        "hero_hook_zh": hero_hook_zh,
        "hero_hook_en": hero_hook_en,
        "diff_strategy": diff_strategy,
        "total_raw": int(bundle["total_records"]),
        "total_extracted": total_extracted,
        "l1_verified_rate": summary_payload["kpis"]["l1_verified_rate"],
        "l2_faithfulness_rate": summary_payload["kpis"]["l2_faithfulness_rate"],
        "abstain_rate": summary_payload["kpis"]["abstain_rate"],
        "significant_diffs_count": sig_count,
        "is_byod_demo": is_byod,
    }


def compile_all(
    db_path: str | Path = db.DEFAULT_DB_PATH,
    out_dir: str | Path = DEFAULT_WEB_DATA_DIR,
    matchup_ids: list[str] | None = None,
    sources_yaml: Path = DEFAULT_SOURCES_YAML,
) -> dict[str, Any]:
    """Compile static JSON shards + `manifest.json` for all requested matchups."""
    cfg = _load_sources_config(sources_yaml).get("matchups") or {}
    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    conn = db.init_db(db_path)
    try:
        targets = matchup_ids or db.list_matchups(conn)
        manifest_entries = []
        for mid in targets:
            entry = compile_matchup(mid, conn, out_root, cfg.get(mid) or {})
            manifest_entries.append(entry)

        manifest = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "taxonomy_version": taxonomy.TAXONOMY_VERSION,
            "corpus_sha256": db.compute_corpus_sha256(conn),
            "matchups": manifest_entries,
        }
        (out_root / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return manifest
    finally:
        conn.close()
