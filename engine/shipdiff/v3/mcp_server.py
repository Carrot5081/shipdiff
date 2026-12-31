"""Local stdio MCP Server exposing ShipDiff V3's 3 strict read-only tools (T08 / D13 / PM-3).

Uses official `mcp` v2.x `MCPServer` + explicit `ToolAnnotations`:
  - `get_stat`: integer counts, composition & limitations within locked snapshot
  - `search_evidence`: scoped evidence search with exact version filter & pointer IDs
  - `verify_quote`: UTF-16 & revision pointer verifier (never leaks unauthorized text)

Explicitly FORBIDS arbitrary SQL, file paths, BYOD private data, web scraping, or paid runs.
Run via: `uv run shipdiff mcp-v3` or `python -m shipdiff.v3.mcp_server`
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from typing import Any

import anyio
from mcp import ClientSession
from mcp.server.mcpserver import MCPServer
from mcp.shared.memory import create_context_streams
from mcp.types import ToolAnnotations

from shipdiff.v3.contracts import SCHEMA_VERSION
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


def create_mcp_server(
    db_path: Path = DEFAULT_ARCHIVE_DB,
    *,
    primary_report: dict[str, Any] | None = None,
) -> tuple[MCPServer, ScopedReadOnlyToolbox]:
    if primary_report is not None:
        report = primary_report
    else:
        conn = open_readonly_db(db_path)
        try:
            report = compute_filmora_primary_story(conn)
        finally:
            conn.close()

    toolbox = ScopedReadOnlyToolbox(report, db_path=db_path)
    server = MCPServer("shipdiff-v3-evidence")

    @server.tool(
        name="get_stat",
        description="Get verified integer counts (k, n), storefront composition, and limitation codes within the locked version-cohort snapshot. No arbitrary SQL.",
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


def build_mcp_transcript_payload(
    db_path: Path = DEFAULT_ARCHIVE_DB,
    *,
    primary_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Capture a real in-memory MCP `ClientSession` <-> `MCPServer` JSON-RPC 2.0 transcript & `tools/list` metadata (B5)."""
    t0 = time.perf_counter()
    server, toolbox = create_mcp_server(db_path=db_path, primary_report=primary_report)

    async def _capture() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        wire_messages: list[dict[str, Any]] = []
        c2s_send, c2s_raw_recv = create_context_streams(32)
        c2s_srv_send, c2s_srv_recv = create_context_streams(32)
        s2c_raw_send, s2c_raw_recv = create_context_streams(32)
        s2c_cli_send, s2c_cli_recv = create_context_streams(32)

        async def _tap_c2s() -> None:
            async with c2s_raw_recv, c2s_srv_send:
                async for item in c2s_raw_recv:
                    if hasattr(item, "message"):
                        wire_messages.append(
                            {
                                "seq": len(wire_messages) + 1,
                                "direction": "client_to_server",
                                "message": item.message.model_dump(by_alias=True, exclude_none=True),
                            }
                        )
                    await c2s_srv_send.send(item)

        async def _tap_s2c() -> None:
            async with s2c_raw_recv, s2c_cli_send:
                async for item in s2c_raw_recv:
                    if hasattr(item, "message"):
                        wire_messages.append(
                            {
                                "seq": len(wire_messages) + 1,
                                "direction": "server_to_client",
                                "message": item.message.model_dump(by_alias=True, exclude_none=True),
                            }
                        )
                    await s2c_cli_send.send(item)

        async def _run_srv() -> None:
            async with c2s_srv_recv, s2c_raw_send:
                await server._lowlevel_server.run(
                    c2s_srv_recv,
                    s2c_raw_send,
                    server._lowlevel_server.create_initialization_options(),
                )

        async with anyio.create_task_group() as tg:
            tg.start_soon(_tap_c2s)
            tg.start_soon(_tap_s2c)
            tg.start_soon(_run_srv)
            async with s2c_cli_recv, c2s_send:
                async with ClientSession(s2c_cli_recv, c2s_send) as session:
                    await session.initialize()
                    tools_resp = await session.list_tools()
                    await session.call_tool(
                        "get_stat",
                        {"metric_id": "filmora_cohort_overview", "group_by": "market"},
                    )
                    se_resp = await session.call_tool(
                        "search_evidence",
                        {
                            "scope_id": "scope_filmora_late",
                            "market": "US",
                            "version": "15.7.50",
                            "rating_max": 1,
                            "keywords": "export",
                            "limit": 3,
                        },
                    )
                    se_obj = json.loads(se_resp.content[0].text)
                    first_item = se_obj["items"][0]
                    await session.call_tool(
                        "verify_quote",
                        {
                            "citation_id": first_item["citation_id"],
                            "revision": first_item["record_revision"],
                        },
                    )
                    await session.call_tool(
                        "verify_quote",
                        {
                            "citation_id": first_item["citation_id"],
                            "revision": "deadbeef0000",
                        },
                    )
            tg.cancel_scope.cancel()

        tools_meta = [t.model_dump(by_alias=True, exclude_none=True) for t in tools_resp.tools]
        return tools_meta, wire_messages

    try:
        asyncio.get_running_loop()
        running_in_loop = True
    except RuntimeError:
        running_in_loop = False

    if running_in_loop:
        with ThreadPoolExecutor(max_workers=1) as pool:
            tools_meta, wire_messages = pool.submit(anyio.run, _capture).result()
    else:
        tools_meta, wire_messages = anyio.run(_capture)

    # Pair JSON-RPC 2.0 requests and responses by request `id`
    responses_by_id: dict[Any, dict[str, Any]] = {}
    for entry in wire_messages:
        if entry["direction"] == "server_to_client" and "id" in entry["message"]:
            responses_by_id[entry["message"]["id"]] = entry["message"]

    roundtrips: list[dict[str, Any]] = []
    for entry in wire_messages:
        msg = entry["message"]
        if entry["direction"] != "client_to_server" or "id" not in msg or "method" not in msg:
            continue
        req_id = msg["id"]
        resp_msg = responses_by_id.get(req_id, {})
        method = str(msg["method"])
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        tool_name = str(params["name"]) if (method == "tools/call" and "name" in params) else None

        parsed_tool_output: dict[str, Any] | None = None
        if method == "tools/call":
            content_list = ((resp_msg.get("result") or {}).get("content")) or []
            if content_list and isinstance(content_list[0], dict) and isinstance(content_list[0].get("text"), str):
                try:
                    parsed_tool_output = json.loads(content_list[0]["text"])
                except json.JSONDecodeError:
                    parsed_tool_output = None

        if method == "tools/call" and tool_name == "verify_quote" and isinstance(parsed_tool_output, dict):
            label = f"tools/call:{tool_name}:{parsed_tool_output.get('status', 'done')}"
        elif tool_name:
            label = f"tools/call:{tool_name}"
        else:
            label = method

        roundtrips.append(
            {
                "step": len(roundtrips) + 1,
                "label": label,
                "method": method,
                "tool_name": tool_name,
                "request": msg,
                "response": resp_msg,
                "parsed_tool_output": parsed_tool_output,
            }
        )

    measured_ms = max(1, round((time.perf_counter() - t0) * 1000))
    return {
        "schema_version": SCHEMA_VERSION,
        "server_name": "shipdiff-v3-evidence",
        "protocol": "jsonrpc-2.0",
        "transport": "in_memory_mcp_session",
        "snapshot_id": toolbox.snapshot_id,
        "cli_command": "uv run shipdiff mcp-v3",
        "client_config": {
            "mcpServers": {
                "shipdiff-v3-evidence": {
                    "command": "uv",
                    "args": ["run", "shipdiff", "mcp-v3"],
                }
            }
        },
        "measured_capture_ms": measured_ms,
        "tools": tools_meta,
        "roundtrips": roundtrips,
        "messages": wire_messages,
    }


def main() -> None:
    server, _ = create_mcp_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
