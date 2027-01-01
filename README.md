<div align="center">

# ShipDiff

**把竞品与版本差评，变成可核验的证据**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](engine/pyproject.toml)
[![React 19 + Vite](https://img.shields.io/badge/Frontend-React%2019%20%2B%20Vite-61dafb.svg)](web/package.json)
[![MCP 2.x Ready](https://img.shields.io/badge/MCP-stdio%20只读工具-248a3d.svg)](engine/shipdiff/v3/mcp_server.py)

**简体中文** | [English](README_EN.md)

</div>

---

> **ShipDiff 是一个帮助产品与商业团队复查「版本口碑变化值不值得信」的跨平台 AI 证据审计与改版决策台。**
>
> 它先拆穿抽样与时间窗带来的统计假象，再通过逐字验钞与跨模型抽审锁定真实用户痛点，最后落到可交互验证的产品改版假设。

---

## 为什么做 ShipDiff？

企业在用传统应用情报软件或直接把评论丢给大模型写总结时，常踩进两个隐蔽大坑：

1. **只看汇总星级折线，容易错误庆功**：表面看到新版本 1–2★ 差评率降了 `12.3 个百分点`，其实可能是因为高活跃市场评论太密、翻页上限只抓到近 100 天，导致美区样本占比从 `1.1%` 激增到 `92.2%`，而同区域德国老用户差评反而从 `48.6%` 涨到了 `53.7%`。
2. **直接让大模型总结评论，容易产生幻觉**：模型既可能心算错账，也可能编造原文里没有的抱怨、把英文否定词（如 `does not allow`）翻漏或翻反，还会顺着有偏的提问拍马屁。

**ShipDiff 的核心思路：把「确定性算账」与「大模型理解」彻底解耦。**

- **不让 AI 碰计算器**：所有核心数字都由只读 SQLite 参数化 SQL 实跑算死，并做分组可加性校验与前端浏览器复算。
- **不让 AI 手抄原话（L1 逐字验钞）**：`n ≤ 8` 微批抽取 + 多重集 ID 对账 + **UTF-16 全局/局部双偏移居中切窗**（解决长评超 160 字截断与 Emoji 代理对劈裂）+ **译文数字/版本号/币种/否定极性守恒核查** + 恶意指令注入隔离。
- **跨家族双模型背靠背抽审**：对展示引证、星级文本错位高风险样本与随机对照包，强制由不同模型家族独立复核（拒绝同家族自审），分歧项自动进入 `disputed` 争议区，严格满足 `N = A + U + D + E` 守恒。
- **有界复查 Agent + 本地 stdio FastMCP**：前半段流水线完全确定性跑死，仅在“复查这句结论”环节放置 1 个有界 Agent（仅 3 个只读工具 `get_stat / search_evidence / verify_quote`，硬上限 ≤3 轮、≤4 次工具、15s 熔断、重复调用拦截与程序级因果禁令），并按官方 `mcp` v2.x 协议封装为本地只读 MCP 服务。
- **双层产品体验（人话商业报告 + 一键掀开技术引擎盖）**：
  - **日光大搜索启动台 → 关灯飞卡收集舱**：支持选择官方合规平台（`Google Play / App Store / GitHub`）或导入企业合规导出的社媒/工单 `BYOD CSV`，切换 `⚡ 现场快速 Demo（~100 条 · 约 30 秒）` 与 `🔬 深度全量审计`。
  - **默认「商业报告视图」**：零代码黑话，3 秒看懂体检结论、3 步地区/时间窗拆解、中英对照核验原声、可点击两态产品改版原型与当面追问复查。
  - **一键切换「技术引擎盖视图」**：展开 9 大互动工程实验室（3,339 点阵 5 拍拆解、三商店时间窗断层、因果闸门测试、UTF-16/Emoji/译文/注入 5 合 1 验钞、双模型抽审守恒、Agent 脉冲图与 FastMCP、点数字重算 SQL、60 封盲测封条与历史排雷账本）。

---

## 系统架构

```mermaid
flowchart TD
    A["启动台：官方合规源 (Play / App Store / GitHub) + BYOD 合规 CSV"] --> B["隔离运行快照 (只读归档库 / 独立 WAL SQLite)"]
    B --> C["确定性统计引擎 (参数化 SQL + 时间窗与范围闸门)"]
    B --> D["单一 OpenAICompatPort (能力探针 + 微批 n<=8 + 预算锁)"]
    D --> E["L1 逐字验钞门 (UTF-16 居中切窗 + 译文守恒 + 注入隔离)"]
    E --> F["跨家族双模型抽审 (引证 + 高风险 + 随机对照 -> N=A+U+D+E)"]
    C --> G["白名单静态导出器 (public_safe / local_interview + 私有标记穿透扫描)"]
    F --> G
    C --> H["3 个严格只读工具 (get_stat / search_evidence / verify_quote)"]
    H --> I["有界复查 Agent (<=3轮 / <=4工具 / 15s / 确定性因果禁令)"]
    H --> J["本地 stdio FastMCP 服务 (Claude / Codex / Antigravity)"]
    G --> K["双层前端工作台 (默认人话商业报告 + 一键掀开技术引擎盖)"]
    I --> K
```

---

## 真实数据排雷实证（全部可复算）

以下数据均基于冻结只读历史快照确定性复算得出，并由 [engine/tests/test_v3_gates.py](engine/tests/test_v3_gates.py) 全量自动化门禁回归覆盖：

| 真实案例 | 表面假象 / 发现的口径漏洞 | 根因定位与确定性修复 |
| :--- | :--- | :--- |
| **Filmora 版本口碑复盘** | 26 个合资格版本（`1,461` 条）汇总 1–2★ 低星率由 `45.8% → 33.5%`（`−12.3 pp`） | 同样翻页上限在美区仅回溯 **100 天**、德区 **2.3 年**、日区 **10.9 年**；美区占比从 `1.1% (4/380)` 飙升至 `92.2% (997/1,081)`，而德区切片反向升高 `48.6% → 53.7%`。系统**主动撤回**“归功于新版”结论。 |
| **CapCut vs Filmora** | 双品牌未回复低星总数曾报 `1,887` 条，并包含回复时效 SLA 断言 | 物理隔离混入的第三品牌 `Wink` `131` 条 → 精确双品牌 **`1,756`** 条；定位 `620` 条 Google Play 逆序回复时间戳（`replied_at < created_at`）后熔断暂停 SLA 耗时宣称。 |
| **DJI vs Insta360** | 未回复低星在统计、按钮、筛选与证据间出现 `132 / 267 / 874 / 15` 四口径打架 | 将 GitHub（`577` issue + `30` release）与 Apple RSS 从 Google Play 消费者分母彻底隔离 → 统一为 **`132` Play 全量 / `15` 已抽取**，零跨人群混入。 |
| **诚实评测与错标隔离** | 旧版 120 题评测含 30 条合成 BYOD 且缺双人盲标一致率 κ | 主动退役旧 `0.7917` F1 仅作内部回归；移出 `42` 条 L2 错标记录；预注册冻结 **`20 开发 + 40 盲测`** 真实无泄漏人工盲测集（[v3_preregistration.json](engine/eval/v3_preregistration.json)），独立盲标完成前**绝不公布虚假人工准确率**。 |
| **产品改版假设原型** | 晚组美区 `15.7.50` 1★ 核验原评：用户已付费登录，导出时仍被弹窗要求升级 | 转化为可点击的两态导出权益诊断原型《为什么我已经付费，却还不能导出？》+ 3 条免重复付费安全出口与可用性验证指标（显式标注*待验证设计假设*）。 |

---

## 本地一键运行（零托管 Token 消耗）

> **设计原则**：公网作品集静态产物 100% 离线运行、零游客 API 费用。如需在本地对任意竞品运行实时发现、`⚡ 30秒快速 Demo` 或真实大模型抽取/复查，请克隆仓库并在本机配置你自己的 OpenAI 兼容 API Key（如 `DEEPSEEK_API_KEY` 或 `DASHSCOPE_API_KEY`）。

### 1. 启动后端引擎与本机实时 SSE 服务（仅监听 `127.0.0.1:8787`）

```bash
cd engine
uv sync --extra dev          # 或: python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

# 可选：配置你自己的大模型 Key 用于本机实时抽取与 Agent 复查
export DEEPSEEK_API_KEY="your-key"
# export DASHSCOPE_API_KEY="your-qwen-key"

# 运行前自检
uv run shipdiff doctor-v3

# 启动仅本机回环访问的实时 Demo HTTP/SSE 服务
uv run shipdiff serve-v3 --port 8787
```

### 2. 启动前端工作台（React 19 + Vite）

```bash
cd web
npm install
npm run dev                  # 自动探测本机 127.0.0.1:8787；未启动后端时自动进入离线模式
```

### 3. 启动本地 stdio MCP 服务（接入 Claude Code / Codex / Antigravity）

```bash
cd engine
uv run shipdiff mcp-v3
```

MCP 客户端配置示例：

```json
{
  "mcpServers": {
    "shipdiff-v3-evidence": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/shipdiff/engine", "shipdiff", "mcp-v3"]
    }
  }
}
```

仅暴露 3 个带只读安全注解（`readOnlyHint=true, destructiveHint=false, idempotentHint=true, openWorldHint=false`）的工具：
- `get_stat(metric_id, group_by)`：查询锁定快照内的整数计数、组成与限制码（禁止任意 SQL）
- `search_evidence(scope_id, market, version, rating_max, keywords, limit)`：先过滤再分页的精确版本与关键词检索
- `verify_quote(citation_id, revision, candidate_text)`：UTF-16 锚点与修订号确定性核验（不泄漏越界相邻原文）

### 4. 运行自动化门禁测试

```bash
# 后端 52 项测试（统计口径、UTF-16、双模型抽审、盲测评测、实时 SSE 服务、stdio MCP 握手）
cd engine && uv run pytest -q

# 前端测试（UTF-16/Emoji、防串案 G09、精确版本 G10、乱序流安全 G11、双层商业/技术视图）
cd web && npm test
```

---

## 目录结构

```text
shipdiff/
├── engine/
│   ├── shipdiff/
│   │   ├── cli.py                 # Typer CLI（serve-v3 / export-v3 / run-fresh-v3 / eval-v3 / mcp-v3 / doctor-v3）
│   │   ├── fetchers/              # 官方 Apple RSS、Google Play、GitHub API 与 BYOD CSV 适配器
│   │   └── v3/
│   │       ├── contracts.py       # 严格 Pydantic V3 契约与 taxonomy v1.1
│   │       ├── stats_engine.py    # 只读 SQLite 确定性分层统计与 SQL 实跑校验
│   │       ├── verifier_v3.py     # UTF-16 居中切窗、译文守恒与指令注入隔离
│   │       ├── model_port.py      # 单一 OpenAICompatPort、能力探针、预算锁与 WAL 运行库
│   │       ├── audit_v3.py        # 跨家族双模型抽审与 N=A+U+D+E 守恒
│   │       ├── eval_v3.py         # 预注册盲标表导出与 Cohen's κ 评测器
│   │       ├── tools_and_agent.py # 3 只读工具与有界 ReviewConclusionAgent
│   │       ├── mcp_server.py      # 官方 mcp 2.x stdio FastMCP 服务
│   │       ├── exporter.py        # 白名单原子导出器与私有标记穿透扫描
│   │       ├── gates_reporter.py  # 真实 pytest 门禁报告导出
│   │       └── live_server.py     # 仅回环 127.0.0.1 的实时 Demo HTTP/SSE 服务
│   ├── eval/v3_preregistration.json
│   └── tests/test_v3_gates.py
├── web/
│   └── src/v3/                    # 日光启动台、飞卡收集舱、默认商业报告与技术引擎盖 9 实验室
├── DATA_SOURCES_VERIFIED.yaml
├── README_EN.md
└── LICENSE
```

---

## 数据合规与诚实边界声明

- **仓库零语料入库**：`.gitignore` 严格排除 `*.sqlite`、`raw/`、`runs/`、`private/`、`blind_sheets/` 与含评论片段的静态生成包。
- **数据源解耦与合规边界**：在线直连仅采用公开商店与 GitHub 官方入口（不绕过反爬验证码、不违规抓取社媒）。需分析小红书、抖音、X 或客服工单时，可通过隔离的 `BYOD CSV` 通道导入合规导出数据，复用同一套 AI 核验引擎。
- **绝对诚实标识**：离线历史回放与本机实时抓取、Fixture 契约演练与真实模型推理、待验证设计假设与实测业务指标，在代码中与界面上均严格区分标注。

---

## 开源协议

MIT © [SHANG Xu (Carrot5081)](https://github.com/Carrot5081)
