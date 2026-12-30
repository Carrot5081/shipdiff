"""Fixed, versioned 3-axis taxonomy for ShipDiff (Enterpret arXiv:2610.08036 aligned)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

TAXONOMY_VERSION = "v1.0.0"

CATEGORIES: tuple[str, ...] = (
    "connectivity_hardware",
    "stability_performance",
    "pricing_paywall",
    "ux_workflow",
    "feature_gap",
    "customer_support_trust",
    "praise_strength",
    "other_non_actionable",
    "ABSTAIN",
)

SUB_ISSUES: tuple[str, ...] = (
    "firmware_pairing_fail",
    "export_crash",
    "free_to_pro_paywall",
    "subscription_billing_trap",
    "post_update_bug",
    "bluetooth_disconnect",
    "battery_drain_overheat",
    "sdk_api_breaking",
    "support_unresponsive",
    "watermark_export_block",
    "login_forced_friction",
    "privacy_cloud_concern",
    "ui_regression",
    "device_incompatibility",
    "slow_rendering",
    "refund_denied",
    "ai_quality_poor",
    "merchant_settlement_delay",
    "pos_sync_timeout",
    "ticket_sla_breach",
    "positive_workflow",
    "positive_hardware",
    "unactionable_noise",
    "abstain_ambiguous",
)

SEVERITIES: tuple[str, ...] = (
    "critical",
    "high",
    "medium",
    "low",
)

LIFECYCLE_STAGES: tuple[str, ...] = (
    "onboarding_pairing",
    "core_usage",
    "paywall_checkout",
    "post_update_regression",
    "support_aftersales",
    "general",
)

SENTIMENTS: tuple[str, ...] = (
    "negative",
    "mixed",
    "neutral",
    "positive",
)

SUB_ISSUE_TO_CATEGORY: dict[str, str] = {
    "firmware_pairing_fail": "connectivity_hardware",
    "bluetooth_disconnect": "connectivity_hardware",
    "battery_drain_overheat": "connectivity_hardware",
    "device_incompatibility": "connectivity_hardware",
    "pos_sync_timeout": "connectivity_hardware",
    "export_crash": "stability_performance",
    "post_update_bug": "stability_performance",
    "sdk_api_breaking": "stability_performance",
    "slow_rendering": "stability_performance",
    "free_to_pro_paywall": "pricing_paywall",
    "subscription_billing_trap": "pricing_paywall",
    "watermark_export_block": "pricing_paywall",
    "refund_denied": "pricing_paywall",
    "login_forced_friction": "ux_workflow",
    "ui_regression": "ux_workflow",
    "ai_quality_poor": "feature_gap",
    "support_unresponsive": "customer_support_trust",
    "privacy_cloud_concern": "customer_support_trust",
    "merchant_settlement_delay": "customer_support_trust",
    "ticket_sla_breach": "customer_support_trust",
    "positive_workflow": "praise_strength",
    "positive_hardware": "praise_strength",
    "unactionable_noise": "other_non_actionable",
    "abstain_ambiguous": "ABSTAIN",
}

CATEGORY_LABELS: dict[str, dict[str, str]] = {
    "connectivity_hardware": {"zh": "连接与硬件", "en": "Connectivity & Hardware"},
    "stability_performance": {"zh": "稳定性与性能", "en": "Stability & Performance"},
    "pricing_paywall": {"zh": "定价与付费墙", "en": "Pricing & Paywall"},
    "ux_workflow": {"zh": "交互与工作流", "en": "UX & Workflow"},
    "feature_gap": {"zh": "功能与效果短板", "en": "Feature & Quality Gap"},
    "customer_support_trust": {"zh": "客服与信任边界", "en": "Support & Trust"},
    "praise_strength": {"zh": "正向口碑与亮点", "en": "Praise & Strengths"},
    "other_non_actionable": {"zh": "非可执行噪音", "en": "Non-Actionable / Noise"},
    "ABSTAIN": {"zh": "拒答/待人工复核", "en": "ABSTAIN / Ambiguous"},
}

SUB_ISSUE_LABELS: dict[str, dict[str, str]] = {
    "firmware_pairing_fail": {"zh": "固件升级与配网失败", "en": "Firmware / Pairing Failure"},
    "export_crash": {"zh": "导出崩溃/闪退", "en": "Export Crash"},
    "free_to_pro_paywall": {"zh": "免费功能转 Pro 付费墙", "en": "Free-to-Pro Paywall"},
    "subscription_billing_trap": {"zh": "订阅扣费/续费争议", "en": "Subscription Billing Trap"},
    "post_update_bug": {"zh": "更新后回归故障", "en": "Post-Update Regression"},
    "bluetooth_disconnect": {"zh": "蓝牙/Wi-Fi 断连", "en": "Bluetooth / Wi-Fi Disconnect"},
    "battery_drain_overheat": {"zh": "掉电过快与发热", "en": "Battery Drain & Overheat"},
    "sdk_api_breaking": {"zh": "SDK / API 兼容性破坏", "en": "SDK / API Breaking Change"},
    "support_unresponsive": {"zh": "客服响应慢/无回复", "en": "Unresponsive Support"},
    "watermark_export_block": {"zh": "水印与导出限制", "en": "Watermark / Export Block"},
    "login_forced_friction": {"zh": "强制登录阻力", "en": "Forced Login Friction"},
    "privacy_cloud_concern": {"zh": "隐私与云端合规担忧", "en": "Privacy & Cloud Concern"},
    "ui_regression": {"zh": "界面改版退化", "en": "UI Regression"},
    "device_incompatibility": {"zh": "机型/系统不兼容", "en": "Device Incompatibility"},
    "slow_rendering": {"zh": "渲染/加载卡顿", "en": "Slow Rendering / Lag"},
    "refund_denied": {"zh": "退款被拒/渠道推诿", "en": "Refund Denied"},
    "ai_quality_poor": {"zh": "AI 生成效果不佳", "en": "Poor AI Quality"},
    "merchant_settlement_delay": {"zh": "商家结算延迟", "en": "Merchant Settlement Delay"},
    "pos_sync_timeout": {"zh": "POS/设备同步超时", "en": "POS Sync Timeout"},
    "ticket_sla_breach": {"zh": "工单 SLA 超时", "en": "Ticket SLA Breach"},
    "positive_workflow": {"zh": "工作流效率好评", "en": "Positive Workflow"},
    "positive_hardware": {"zh": "硬件体验好评", "en": "Positive Hardware"},
    "unactionable_noise": {"zh": "无实质信息/灌水", "en": "Unactionable Noise"},
    "abstain_ambiguous": {"zh": "语义模糊/反讽拒答", "en": "Ambiguous / Abstain"},
}

SEVERITY_LABELS: dict[str, dict[str, str]] = {
    "critical": {"zh": "致命", "en": "Critical"},
    "high": {"zh": "高危", "en": "High"},
    "medium": {"zh": "中度", "en": "Medium"},
    "low": {"zh": "轻微", "en": "Low"},
}

LIFECYCLE_LABELS: dict[str, dict[str, str]] = {
    "onboarding_pairing": {"zh": "新手引导与配网", "en": "Onboarding & Pairing"},
    "core_usage": {"zh": "核心创作/使用", "en": "Core Usage"},
    "paywall_checkout": {"zh": "付费墙与结账", "en": "Paywall & Checkout"},
    "post_update_regression": {"zh": "发版更新后", "en": "Post-Update Regression"},
    "support_aftersales": {"zh": "售后与客服", "en": "Support & Aftersales"},
    "general": {"zh": "通用场景", "en": "General"},
}

SENTIMENT_LABELS: dict[str, dict[str, str]] = {
    "negative": {"zh": "负向", "en": "Negative"},
    "mixed": {"zh": "混合", "en": "Mixed"},
    "neutral": {"zh": "中性", "en": "Neutral"},
    "positive": {"zh": "正向", "en": "Positive"},
}

CATEGORY_SET = frozenset(CATEGORIES)
SUB_ISSUE_SET = frozenset(SUB_ISSUES)
SEVERITY_SET = frozenset(SEVERITIES)
LIFECYCLE_STAGE_SET = frozenset(LIFECYCLE_STAGES)
SENTIMENT_SET = frozenset(SENTIMENTS)

assert set(SUB_ISSUE_TO_CATEGORY.keys()) == SUB_ISSUE_SET, "SUB_ISSUE_TO_CATEGORY mismatch"
assert all(v in CATEGORY_SET for v in SUB_ISSUE_TO_CATEGORY.values()), "Invalid default category"


def _compute_taxonomy_hash() -> str:
    canonical = json.dumps(
        {
            "version": TAXONOMY_VERSION,
            "categories": CATEGORIES,
            "sub_issues": SUB_ISSUES,
            "severities": SEVERITIES,
            "lifecycle_stages": LIFECYCLE_STAGES,
            "sentiments": SENTIMENTS,
            "sub_issue_to_category": SUB_ISSUE_TO_CATEGORY,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


TAXONOMY_HASH = _compute_taxonomy_hash()


def validate_taxonomy_values(
    category: str,
    sub_issue: str,
    severity: str,
    lifecycle_stage: str,
    sentiment: str,
) -> list[str]:
    """Return a list of validation error strings (empty if valid)."""
    errors: list[str] = []
    if category not in CATEGORY_SET:
        errors.append(f"invalid category: {category!r}")
    if sub_issue not in SUB_ISSUE_SET:
        errors.append(f"invalid sub_issue: {sub_issue!r}")
    if severity not in SEVERITY_SET:
        errors.append(f"invalid severity: {severity!r}")
    if lifecycle_stage not in LIFECYCLE_STAGE_SET:
        errors.append(f"invalid lifecycle_stage: {lifecycle_stage!r}")
    if sentiment not in SENTIMENT_SET:
        errors.append(f"invalid sentiment: {sentiment!r}")
    return errors


def get_taxonomy_payload() -> dict[str, Any]:
    """Export taxonomy metadata for static JSON bundles and audit drawers."""
    return {
        "version": TAXONOMY_VERSION,
        "hash": TAXONOMY_HASH,
        "categories": [
            {"id": c, **CATEGORY_LABELS[c]} for c in CATEGORIES
        ],
        "sub_issues": [
            {
                "id": s,
                "default_category": SUB_ISSUE_TO_CATEGORY[s],
                **SUB_ISSUE_LABELS[s],
            }
            for s in SUB_ISSUES
        ],
        "severities": [{"id": s, **SEVERITY_LABELS[s]} for s in SEVERITIES],
        "lifecycle_stages": [{"id": s, **LIFECYCLE_LABELS[s]} for s in LIFECYCLE_STAGES],
        "sentiments": [{"id": s, **SENTIMENT_LABELS[s]} for s in SENTIMENTS],
    }
