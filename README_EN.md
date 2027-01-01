<div align="center">

# ShipDiff

**AI Release & Competitor Evidence Workbench**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](engine/pyproject.toml)
[![React 19 + Vite](https://img.shields.io/badge/Frontend-React%2019%20%2B%20Vite-61dafb.svg)](web/package.json)
[![MCP 2.x Ready](https://img.shields.io/badge/MCP-stdio%20Read--Only-248a3d.svg)](engine/shipdiff/v3/mcp_server.py)

[简体中文](README.md) | **English**

</div>

---

> **ShipDiff helps product and business teams verify whether a shift in release sentiment is real — or a sampling illusion — and turns grounded user complaints into testable product redesign hypotheses.**

---

## Why ShipDiff?

Most review-analytics workflows fail in two silent ways:

1. **Headline traps**: Aggregated star-rating dashboards celebrate a `−12.3 pp` drop in 1–2★ reviews without noticing that storefront composition or capture windows shifted completely (`US` jumped from `1.1%` to `92.2%` because the same page cap spanned only 100 days in `US` vs 2.3–10.9 years in `DE`/`JP`, while `DE` actually worsened from `48.6%` to `53.7%`).
2. **LLM summary hallucinations**: Dumping raw reviews into a prompt lets models miscalculate counts, fabricate quotes absent from the source text, drop or flip negations during translation, or flatter biased user premises.

**ShipDiff decouples deterministic computation from LLM comprehension:**

- **Deterministic math, never LLM arithmetic**: Every displayed metric is backed by an executable parameterized SQLite query (`?mode=ro`) with exact `(k, n)` assertions and subgroup additivity checks.
- **L1 Verbatim & Translation Conservation Gate**: Structured micro-batches (`n ≤ 8`), multiset ID alignment, UTF-16 global/local centered slicing (handling quotes past char 160 and Emoji surrogate pairs), negation/currency/version conservation checks, and prompt-injection isolation (`<review>` data boundary).
- **Cross-Family Dual-Model Audit**: Reviews cited, high-risk, and fixed-seed random-control samples across distinct model families (rejecting same-family self-audits), quarantining disagreements into `disputed`, and enforcing `N = A + U + D + E` conservation.
- **Bounded Review Agent + Local stdio FastMCP**: A single bounded **Review Conclusion Agent** (`get_stat`, `search_evidence`, `verify_quote`; max `3` model turns, `4` tool calls, `15s` wall clock, duplicate-call breaker, deterministic causality prohibition gate) exposed over official `mcp` v2.x stdio transport with read-only `ToolAnnotations`.
- **Dual-Layer UX (Business Report + Technical Hood)**:
  - **Daylight Launchpad → Collector Pod**: Search companies/apps, choose compliant official sources (`Google Play`, `App Store`, `GitHub`) or platform-decoupled `BYOD CSV`, toggle `⚡ Fast Demo (~100 rows / ~30s)` vs `🔬 Deep Audit`, and watch real review cards stream into the collector pod.
  - **View A — Business Report (Default)**: Plain-language executive takeaways, interactive 3-step cohort breakdown, bilingual verified voice cards, clickable 2-state product redesign prototype, and conclusion review.
  - **View B — Technical Hood (1-Click Toggle)**: 9-module interactive engineering lab covering 3,339-dot matrix dissection, storefront capture-window skew, causality gate tester, UTF-16/Emoji/translation/injection verifier lab, cross-family conservation, Agent pulse & MCP inspector, live SQL recomputation, and preregistered evaluation seal.

---

## Architecture

```mermaid
flowchart TD
    A["Launchpad: Official Sources (Play / App Store / GitHub) + Compliant BYOD CSV"] --> B["Isolated Run Snapshot (Read-Only Archive / Per-Run WAL SQLite)"]
    B --> C["Deterministic Stats Engine (Parameterized SQL + Capture-Window & Scope Guards)"]
    B --> D["OpenAICompatPort (Probe + Micro-Batch n<=8 + BudgetGuard)"]
    D --> E["L1 Verifier (UTF-16 Centered Slice + Translation Conservation + Injection Guard)"]
    E --> F["Cross-Family Audit (Cited + High-Risk + Random Control -> N=A+U+D+E)"]
    C --> G["Whitelist Static Exporter (public_safe / local_interview + Penetration Scan)"]
    F --> G
    C --> H["3 Read-Only Tools (get_stat / search_evidence / verify_quote)"]
    H --> I["Bounded Review Agent (<=3 Turns / <=4 Tools / 15s / Causal Gate)"]
    H --> J["Local stdio FastMCP Server (Claude / Codex / Antigravity)"]
    G --> K["Dual-Layer Web UI (Business Report + Technical Hood)"]
    I --> K
```

---

## Verified Forensic Findings (Recomputable Archive Highlights)

All numbers below are deterministically recomputable against the read-only archive snapshot and regression-locked in [engine/tests/test_v3_gates.py](engine/tests/test_v3_gates.py):

| Case | Surface Illusion / Bug Found | Root Cause & Deterministic Fix |
| :--- | :--- | :--- |
| **Filmora Version Cohort** | 1–2★ share dropped `45.8% → 33.5%` (`−12.3 pp`) across 26 eligible versions (`1,461` rows) | Same page cap spanned **100 days** in `US` vs **2.3 yrs** in `DE` & **10.9 yrs** in `JP`; `US` share jumped `1.1% (4/380) → 92.2% (997/1,081)` while `DE` worsened `48.6% → 53.7%`. Premature credit **retracted**. |
| **CapCut vs Filmora** | Bilateral unreplied low-star total reported `1,887` with reply SLA latency claims | Isolated `131` third-brand (`Wink`) rows → exact bilateral **`1,756`**; suspended SLA latency after catching `620` reversed Google Play reply timestamps (`replied_at < created_at`). |
| **DJI vs Insta360** | Conflicting unreplied low-star counts (`132 / 267 / 874 / 15`) mixing SDK & store populations | Separated GitHub (`577` issues + `30` releases) and Apple RSS from Google Play → unified **`132` Play total / `15` extracted** with zero cross-population leakage. |
| **Honest Evaluation Policy** | Legacy 120-item benchmark mixed synthetic BYOD rows & lacked blind human IAA | Retired legacy `0.7917` F1 to internal regression only; froze **`20 dev + 40 blind`** disjoint real-store evaluation split ([v3_preregistration.json](engine/eval/v3_preregistration.json)) with **zero fabricated accuracy claims** prior to independent human coding. |
| **Product Redesign Hypothesis** | Late-cohort `US` `15.7.50` 1★ verified feedback: paid & logged-in user blocked on export | Converted into clickable 2-state entitlement diagnostic prototype (*"Why am I blocked when I already paid?"*) with 3 safe recovery paths & usability validation metrics (explicitly marked *untested hypothesis*). |

---

## Quick Start (Run Locally with Your Own API Key)

> **Zero Hosted Token Burn**: Public static builds run 100% offline with zero visitor API calls. To run live discovery, `⚡ 30s Fast Demo`, or live LLM extraction/review locally, clone this repo and supply your own OpenAI-compatible API key (`DEEPSEEK_API_KEY` or `DASHSCOPE_API_KEY`).

### 1. Backend Engine & Local Live SSE Server (`127.0.0.1:8787`)

```bash
cd engine
uv sync --extra dev          # or: python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

# Optional: configure your own OpenAI-compatible LLM key for live extraction/review
export DEEPSEEK_API_KEY="your-key"
# export DASHSCOPE_API_KEY="your-qwen-key"

# Pre-flight health check
uv run shipdiff doctor-v3

# Start loopback-only local live demo server (127.0.0.1:8787)
uv run shipdiff serve-v3 --port 8787
```

### 2. Frontend Workbench (`React 19 + Vite`)

```bash
cd web
npm install
npm run dev                  # auto-detects local 127.0.0.1:8787 or runs offline static mode
```

### 3. Local stdio MCP Server (Connect from Claude Code / Codex / Antigravity)

```bash
cd engine
uv run shipdiff mcp-v3
```

Example MCP client config:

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

Exposes strictly 3 read-only tools (`readOnlyHint=true`, `destructiveHint=false`, `idempotentHint=true`, `openWorldHint=false`):
- `get_stat(metric_id, group_by)`
- `search_evidence(scope_id, market, version, rating_max, keywords, limit)`
- `verify_quote(citation_id, revision, candidate_text)`

### 4. Run Automated Verification Suite

```bash
# Backend gates (52 tests: stats, L1 UTF-16, audit, eval, live SSE server, stdio MCP)
cd engine && uv run pytest -q

# Frontend gates (UTF-16/Emoji, G09 anti-bleed, G10 exact version, G11 stream safety, dual-layer UX)
cd web && npm test
```

---

## Repository Structure

```text
shipdiff/
├── engine/
│   ├── shipdiff/
│   │   ├── cli.py                 # Typer CLI (serve-v3, export-v3, run-fresh-v3, eval-v3, mcp-v3, doctor-v3)
│   │   ├── fetchers/              # Official Apple RSS, Google Play, GitHub API & BYOD CSV adapters
│   │   └── v3/
│   │       ├── contracts.py       # Strict Pydantic V3 schemas & taxonomy v1.1
│   │       ├── stats_engine.py    # Read-only SQLite deterministic cohort & SQL verifier
│   │       ├── verifier_v3.py     # UTF-16 centered slicing, translation conservation & injection guard
│   │       ├── model_port.py      # Single OpenAICompatPort, capability probe, BudgetGuard & WAL store
│   │       ├── audit_v3.py        # Cross-family dual-model audit & N=A+U+D+E conservation
│   │       ├── eval_v3.py         # Preregistered blind-sheet exporter & Cohen's kappa evaluator
│   │       ├── tools_and_agent.py # 3 read-only tools + bounded ReviewConclusionAgent
│   │       ├── mcp_server.py      # Official mcp 2.x stdio FastMCP server
│   │       ├── exporter.py        # Atomic whitelist bundle exporter + penetration scanner
│   │       ├── gates_reporter.py  # Measured pytest release-gate exporter
│   │       └── live_server.py     # Loopback-only 127.0.0.1 HTTP/SSE Live Demo server
│   ├── eval/v3_preregistration.json
│   └── tests/test_v3_gates.py
├── web/
│   └── src/v3/                    # Launchpad, CollectorPod, BusinessReportView, TechHoodView & Labs
├── DATA_SOURCES_VERIFIED.yaml
├── README.md
└── LICENSE
```

---

## Data Compliance & Privacy

- **No scraped corpora or local databases are committed to Git** (`.gitignore` excludes `*.sqlite`, `raw/`, `runs/`, `private/`, `blind_sheets/`, and generated static data shards).
- **Platform-decoupled by design**: Live connectors strictly use public store / GitHub endpoints (no anti-bot bypass or unauthorized social scraping). Teams analyzing Xiaohongshu, Douyin, X, or internal tickets can feed compliantly exported CSVs via the isolated `BYOD` pipeline without touching archival data.
- **Explicit honesty boundaries**: Offline playback vs live inference, fixture contract drills vs live LLM runs, and unverified UX redesign hypotheses are always visibly labeled.

---

## License

MIT © [SHANG Xu (Carrot5081)](https://github.com/Carrot5081)
