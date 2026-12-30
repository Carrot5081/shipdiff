import type { ManifestMatchup, UiLang, ViewMode } from '../types/shipdiff';

export function formatInt(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–';
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(value);
}

export function formatPct(rate: number | null | undefined, digits = 1): string {
  if (rate === null || rate === undefined || Number.isNaN(rate)) return '–';
  return `${(rate * 100).toFixed(digits)}%`;
}

export function formatDeltaPp(deltaPp: number | null | undefined): string {
  if (deltaPp === null || deltaPp === undefined || Number.isNaN(deltaPp)) return '–';
  const sign = deltaPp > 0 ? '+' : '';
  return `${sign}${deltaPp.toFixed(1)} pp`;
}

export function formatHumanDelta(deltaPp: number | null | undefined, lang: UiLang = 'zh'): string {
  if (deltaPp === null || deltaPp === undefined || Number.isNaN(deltaPp)) return '–';
  const absVal = Math.abs(deltaPp).toFixed(1);
  if (Math.abs(deltaPp) < 0.1) return lang === 'zh' ? '基本持平' : 'Roughly tied';
  if (lang === 'zh') {
    return deltaPp > 0 ? `高出 ${absVal} 个百分点` : `低 ${absVal} 个百分点`;
  }
  return deltaPp > 0 ? `${absVal} pp higher` : `${absVal} pp lower`;
}

export function formatPValue(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '–';
  if (val < 0.0001) return '<0.0001';
  if (val < 0.001) return val.toFixed(4);
  return val.toFixed(3);
}

export function formatHours(hours: number | null | undefined, digits = 1, lang: UiLang = 'zh'): string {
  if (hours === null || hours === undefined || Number.isNaN(hours)) return '–';
  if (hours < 1 && hours > 0) {
    const mins = Math.round(hours * 60);
    return lang === 'zh' ? `${mins} 分钟` : `${mins}m`;
  }
  if (hours >= 48) {
    const days = (hours / 24).toFixed(1);
    return lang === 'zh' ? `${days} 天` : `${days}d`;
  }
  return lang === 'zh' ? `${hours.toFixed(digits)} 小时` : `${hours.toFixed(digits)}h`;
}

export function formatDateShort(iso: string | null | undefined): string {
  if (!iso) return '–';
  return iso.slice(0, 10);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '–';
  return iso.replace('T', ' ').slice(0, 16);
}

export function formatCi(ci: [number, number] | null | undefined, digits = 1): string {
  if (!ci) return '–';
  return `[${(ci[0] * 100).toFixed(digits)}%, ${(ci[1] * 100).toFixed(digits)}%]`;
}

export function shortHash(hash: string | null | undefined, len = 10): string {
  if (!hash) return '–';
  return hash.slice(0, len);
}

export const CATEGORY_LABELS: Record<string, { en: string; zh: string }> = {
  connectivity_hardware: { en: 'Connectivity & Hardware', zh: '连接与硬件' },
  stability_performance: { en: 'Stability & Performance', zh: '稳定与性能' },
  pricing_paywall: { en: 'Pricing & Paywall', zh: '定价与付费墙' },
  ux_workflow: { en: 'UX & Workflow', zh: '交互与工作流' },
  feature_gap: { en: 'Feature Gap', zh: '功能缺口' },
  customer_support_trust: { en: 'Support & Trust', zh: '客服与信任' },
  praise_strength: { en: 'Positive Feedback', zh: '正向口碑' },
  other_non_actionable: { en: 'General / Low Signal', zh: '一般反馈' },
  ABSTAIN: { en: 'Needs Review', zh: '存疑待核' },
};

export const SUB_ISSUE_LABELS: Record<string, { en: string; zh: string }> = {
  bluetooth_disconnect: { en: 'Wireless / Link Disconnect', zh: '无线或图传断连' },
  wifi_pairing_failure: { en: 'Wi-Fi Pairing Failure', zh: 'Wi-Fi 配对失败' },
  firmware_update_brick: { en: 'Firmware Update Failure', zh: '固件升级失败' },
  battery_charging_drain: { en: 'Battery & Charging Drain', zh: '续航与充电异常' },
  sensor_gimbal_error: { en: 'Sensor / Gimbal Error', zh: '传感器或云台异常' },
  app_crash_startup: { en: 'Startup Crash', zh: '启动闪退' },
  export_crash: { en: 'Export Crash', zh: '导出崩溃' },
  freeze_lag_perf: { en: 'Freeze & Lag', zh: '卡顿与掉帧' },
  login_auth_failure: { en: 'Login / Auth Failure', zh: '登录鉴权失败' },
  free_to_pro_paywall: { en: 'Free-to-Pro Paywall', zh: '免费转付费墙' },
  auto_renew_billing: { en: 'Auto-Renew / Billing', zh: '自动续费与扣费' },
  watermark_export_lock: { en: 'Export Watermark Lock', zh: '导出水印限制' },
  price_hike_value: { en: 'Price Value Concern', zh: '性价比与涨价争议' },
  ui_confusing_layout: { en: 'Confusing Navigation', zh: '界面布局困惑' },
  workflow_regression: { en: 'Workflow Regression', zh: '操作流程退化' },
  missing_feature: { en: 'Missing Feature', zh: '核心功能缺失' },
  slow_no_reply: { en: 'Slow / No Support Reply', zh: '客服响应慢或未回复' },
  warranty_refund_trust: { en: 'Warranty & Refund Trust', zh: '售后与退款信任' },
  account_data_loss: { en: 'Data / Draft Loss', zh: '草稿或数据丢失' },
  general_praise: { en: 'General Praise', zh: '综合好评' },
  unclear_or_short: { en: 'Too Short / Low Signal', zh: '信息过短' },
};

export function getCategoryLabel(category: string, lang: UiLang = 'zh'): string {
  const entry = CATEGORY_LABELS[category];
  if (!entry) return category.replace(/_/g, ' ');
  return lang === 'zh' ? entry.zh : entry.en;
}

export function getSubIssueLabel(subIssue: string, lang: UiLang = 'zh', fallbackZh?: string, fallbackEn?: string): string {
  if (lang === 'zh' && fallbackZh) return fallbackZh;
  if (lang === 'en' && fallbackEn) return fallbackEn;
  const entry = SUB_ISSUE_LABELS[subIssue];
  if (entry) return lang === 'zh' ? entry.zh : entry.en;
  return lang === 'zh' ? '具体体验问题' : subIssue.replace(/_/g, ' ');
}

export const MARKET_LABELS: Record<string, { zh: string; en: string }> = {
  us: { zh: '美区', en: 'US' },
  cn: { zh: '国区', en: 'CN' },
  jp: { zh: '日区', en: 'JP' },
  de: { zh: '德区', en: 'DE' },
  uk: { zh: '英区', en: 'UK' },
  gb: { zh: '英区', en: 'UK' },
  global: { zh: '全球', en: 'Global' },
  internal: { zh: '内部', en: 'Internal' },
};

export function getMarketLabel(market: string, lang: UiLang = 'zh'): string {
  const key = (market || '').toLowerCase();
  const base = key.split('_')[0];
  const entry = MARKET_LABELS[key] ?? MARKET_LABELS[base];
  if (entry) return lang === 'zh' ? entry.zh : entry.en;
  return key.toUpperCase();
}

export function getSourceLabel(source: string, lang: UiLang = 'zh'): string {
  switch (source) {
    case 'google_play':
      return lang === 'zh' ? 'Google Play' : 'Google Play';
    case 'apple_rss':
    case 'app_store':
      return lang === 'zh' ? 'App Store' : 'App Store';
    case 'github_api':
      return lang === 'zh' ? 'GitHub Issues' : 'GitHub Issues';
    case 'byod_csv':
      return lang === 'zh' ? '企业工单示例' : 'BYOD CSV';
    default:
      return source.replace(/_/g, ' ');
  }
}

export function getComplianceTierLabel(
  tier: string,
  lang: UiLang = 'zh'
): { label: string; shortLabel: string; tone: 'green' | 'blue' | 'amber' } {
  switch (tier) {
    case 'official_public_api':
      return {
        label: lang === 'zh' ? '官方公开 API' : 'Official Public API',
        shortLabel: lang === 'zh' ? '官方 API' : 'Official API',
        tone: 'green',
      };
    case 'enterprise_byod_csv':
      return {
        label: lang === 'zh' ? '企业自有 CSV（已脱敏）' : 'BYOD Enterprise CSV (Hashed)',
        shortLabel: lang === 'zh' ? '脱敏示例' : 'BYOD CSV',
        tone: 'blue',
      };
    case 'public_store_unofficial_research':
    default:
      return {
        label: lang === 'zh' ? '公开应用商店研究样本' : 'Public Store Research Stream',
        shortLabel: lang === 'zh' ? '公开样本' : 'Public Store',
        tone: 'amber',
      };
  }
}

export function getDiffStrategyLabel(strategy: string, lang: UiLang = 'zh'): string {
  if (lang === 'zh') {
    switch (strategy) {
      case 'cross_region_scissors_and_sdk_issues':
        return '跨区剪刀差与开发者议题';
      case 'longitudinal_play_versions_and_paywall_cohort':
        return '版本纵向对比与付费墙核查';
      case 'longitudinal_play_versions_and_support_reply_audit':
        return '多品牌对比与官方回复时效';
      case 'internal_release_sprint_diff':
        return '内部迭代对比（脱敏示例）';
      default:
        return '竞品与版本对比';
    }
  }
  switch (strategy) {
    case 'cross_region_scissors_and_sdk_issues':
      return 'Cross-Region & SDK Issues';
    case 'longitudinal_play_versions_and_paywall_cohort':
      return 'Version Cohorts & Paywall Audit';
    case 'longitudinal_play_versions_and_support_reply_audit':
      return 'Multi-Brand & Reply SLA Audit';
    case 'internal_release_sprint_diff':
      return 'Internal Sprint Diff (BYOD)';
    default:
      return strategy.replace(/_/g, ' ');
  }
}

export const TEAM_LABELS: Record<
  string,
  { labelZh: string; labelEn: string; shortZh: string; shortEn: string; ownerZh: string; ownerEn: string }
> = {
  rd_qa: {
    labelZh: '研发缺陷',
    labelEn: 'R&D / QA',
    shortZh: '研发缺陷',
    shortEn: 'R&D / QA',
    ownerZh: '工程团队',
    ownerEn: 'Engineering',
  },
  conversion_paywall: {
    labelZh: '转化与付费墙',
    labelEn: 'Conversion & Paywall',
    shortZh: '转化与付费墙',
    shortEn: 'Paywall',
    ownerZh: '增长与产品',
    ownerEn: 'Growth & PM',
  },
  support_ops: {
    labelZh: '客服响应',
    labelEn: 'Support Ops',
    shortZh: '客服响应',
    shortEn: 'Support Ops',
    ownerZh: '客服运营',
    ownerEn: 'CX / Ops',
  },
  competitive_intel: {
    labelZh: '竞品洞察',
    labelEn: 'Competitive Intel',
    shortZh: '竞品洞察',
    shortEn: 'Comp Intel',
    ownerZh: '产品策略',
    ownerEn: 'Strategy',
  },
};

export function getMatchupShortLabel(
  m: ManifestMatchup,
  mode: ViewMode,
  lang: UiLang
): string {
  if (mode === 'neutral') {
    if (lang === 'zh' && m.short_label_neutral_zh) return m.short_label_neutral_zh;
    if (lang === 'en' && m.short_label_neutral_en) return m.short_label_neutral_en;
    switch (m.id) {
      case 'anker_vs_ecoflow':
        return lang === 'zh' ? '硬件生态对比' : 'Hardware A vs B';
      case 'byod_internal_tickets':
        return lang === 'zh' ? '内部工单示例' : 'Internal Tickets';
      case 'capcut_vs_filmora':
        return lang === 'zh' ? '视频剪辑对比' : 'Video Editors';
      case 'dji_vs_insta360':
        return lang === 'zh' ? '影像设备对比' : 'Imaging A vs B';
      default:
        return m.display_name_neutral.slice(0, 14);
    }
  }
  if (lang === 'zh' && m.short_label_real_zh) return m.short_label_real_zh;
  if (lang === 'en' && m.short_label_real_en) return m.short_label_real_en;
  switch (m.id) {
    case 'anker_vs_ecoflow':
      return 'Anker vs EcoFlow';
    case 'byod_internal_tickets':
      return lang === 'zh' ? 'BYOD 工单流' : 'BYOD Tickets';
    case 'capcut_vs_filmora':
      return 'CapCut vs Filmora';
    case 'dji_vs_insta360':
      return 'DJI vs Insta360';
    default:
      return m.display_name_real.slice(0, 16);
  }
}

export function getFallbackNeutralAppLabel(
  appName: string,
  brandId: string,
  mode: ViewMode,
  lang: UiLang
): string {
  if (mode === 'real') return appName || brandId;
  const lower = (appName || '').toLowerCase();
  if (brandId.includes('anker') || lower.includes('anker') || lower.includes('soundcore') || lower.includes('eufy')) {
    if (lower.includes('soundcore')) return lang === 'zh' ? '硬件生态 A · 声学' : 'Ecosystem A · Audio';
    if (lower.includes('eufy')) return lang === 'zh' ? '硬件生态 A · 安防' : 'Ecosystem A · Security';
    return lang === 'zh' ? '硬件生态 A · 电源' : 'Ecosystem A · Power';
  }
  if (brandId.includes('ecoflow') || lower.includes('ecoflow')) {
    return lang === 'zh' ? '能源品牌 B · 主应用' : 'Energy Brand B · Main App';
  }
  if (brandId.includes('dji') || lower.includes('dji')) {
    return lang === 'zh' ? '航拍应用 A' : 'Aerial App A';
  }
  if (brandId.includes('insta360') || lower.includes('insta360')) {
    return lang === 'zh' ? '全景应用 B' : 'Action App B';
  }
  if (brandId.includes('capcut') || lower.includes('capcut')) {
    return lang === 'zh' ? '剪辑应用 A' : 'Editor A';
  }
  if (brandId.includes('filmora') || lower.includes('filmora')) {
    return lang === 'zh' ? '剪辑应用 B' : 'Editor B';
  }
  if (brandId.includes('wink') || lower.includes('wink')) {
    return lang === 'zh' ? '修图应用 C' : 'Portrait App C';
  }
  return lang === 'zh' ? '匿名应用' : 'App Slice';
}

export function trimWordBoundary(text: string, maxLen = 110): string {
  if (!text) return '';
  const cleaned = text.replace(/\s+/g, ' ').trim();
  if (cleaned.length <= maxLen) return cleaned;
  const slice = cleaned.slice(0, maxLen).replace(/…+$/, '');
  const lastSpace = slice.lastIndexOf(' ');
  // If Latin text has a space near the end, snap cleanly to a word boundary
  if (lastSpace > maxLen * 0.65 && !/[\u4e00-\u9fff]/.test(slice.slice(-4))) {
    return `${slice.slice(0, lastSpace).replace(/[,.;:…]+$/, '')}…`;
  }
  return `${slice.replace(/[,.;:，。；：…]+$/, '')}…`;
}

export function sanitizeEmDash(text: string): string {
  return text.replace(/\s*—\s*/g, '：');
}
