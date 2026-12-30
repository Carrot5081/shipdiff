"""Local stdio MCP Server exposing ShipDiff V3's 3 strict read-only tools (T08 / D13 / PM-3).

Uses official `mcp` v2.x `MCPServer` + explicit `ToolAnnotations`:
  - `get_stat`: integer counts, composition & limitations within locked snapshot
  - `search_evidence`: scoped evidence search with exact version filter & pointer IDs
  - `verify_quote`: UTF-16 & revision pointer verifier (never leaks unauthorized text)

Explicitly FORBIDS arbitrary SQL, file paths, BYOD private data, web scraping, or paid runs.
Run via: `uv run shipdiff mcp-v3` or `python -m shipdiff.v3.mcp_server`
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from shipdiff.v3.stats_engine import (
    DEFAULT_ARCHIVE_DB,
    compute_filmora_primary_story,
    open_readonly_db,
)
from shipdiff.v3.tools_and_agent import ScopedReadOnlyToolbox

READ_ONLY_ANNOTATIONS = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)


def create_mcp_server(db_path: Path = DEFAULT_ARCHIVE_DB) -> tuple[MCPServer, ScopedReadOnlyToolbox]:
    conn = open_readonly_db(db_path)
    try:
        report = compute_filmora_primary_story(conn)
    finally:
        conn.close()

    toolbox = ScopedReadOnlyToolbox(report, db_path=db_path)
    server = MCPServer("shipdiff-v3-evidence")

    @server.tool(
        name="get_stat",
        description="Get verified integer counts (k, n), storefront composition, and limitation codes within the locked Filmora snapshot. No arbitrary SQL.",
        annotations=READ_ONLY_ANNOTATIONS,
    )
    def tool_get_stat(metric_id: str = "filmora_cohort_overview", group_by: str = "market") -> str:
        res = toolbox.get_stat(metric_id, group_by)
        return json.dumps(res, ensure_ascii=False, indent=2)

    @server.tool(
        name="search_evidence",
        description="Search approved cohort evidence records using structured filters (scope_id, market, exact version, rating_max, keywords). Returns at most 5 citation pointers for illustration only.",
        annotations=READ_ONLY_ANNOTATIONS,
    )
    def tool_search_evidence(
        scope_id: str = "scope_filmora_late",
        market: str = "",
        version: str = "",
        rating_max: int = 2,
        keywords: str = "",
        limit: int = 5,
    ) -> str:
        kw_list = [k for k in keywords.split() if k.strip()] if keywords else []
        res = toolbox.search_evidence(
            scope_id,
            market=market or None,
            version=version or None,
            rating_max=rating_max,
            keywords=kw_list,
            limit=limit,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)

    @server.tool(
        name="verify_quote",
        description="Deterministically verify a citation_id + record_revision UTF-16 anchor. Returns match/stale/mismatch/unavailable without leaking unauthorized text.",
        annotations=READ_ONLY_ANNOTATIONS,
    )
    def tool_verify_quote(citation_id: str, revision: str, candidate_text: str = "") -> str:
        res = toolbox.verify_quote(
            citation_id,
            revision,
            candidate_text if candidate_text else None,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)

    return server, toolbox


def main() -> None:
    server, _ = create_mcp_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
