"""MCP integration: connect to the exchange's MCP servers and expose only what this agent needs.

The meridian servers are real MCP servers (FastMCP) running in this process, so
they share the simulator. We connect with `fastmcp.Client` (in-memory transport)
and wrap each allowed tool as a LangChain tool. Every call is traced by the
simulator as `<server>.<tool>` and moves simulated time forward.

Capability selection is done in code (least privilege): a server that is not in
ALLOWED is never connected (e.g. an unreviewed community server), and only the
listed tools of an allowed server reach the model.

Why not langchain-mcp-adapters: it requires mcp<2, while the course package pins
mcp 2.x (through fastmcp), so it cannot be imported in this environment.
"""

from __future__ import annotations

from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any, AsyncIterator

from fastmcp import Client
from langchain_core.tools import BaseTool, StructuredTool
from meridian import MeridianTools
from meridian.mcp_servers import build_servers

from incident_agent.policy import mask_personal_data

# server -> tools this agent may use. create_issue is left out on purpose: the
# agent updates the existing incident ticket instead of opening duplicates.
ALLOWED: dict[str, set[str]] = {
    "tickets": {"search_issues", "get_issue", "add_comment", "link_issues"},
}


def _as_tool(client: Client, server: str, spec: Any) -> BaseTool:
    async def call(**args: Any) -> str:
        result = await client.call_tool(spec.name, args, raise_on_error=False)
        text = "\n".join(getattr(part, "text", "") for part in result.content) or str(result.structured_content)
        return mask_personal_data(text)

    return StructuredTool(
        name=f"{server}_{spec.name}",
        description=f"[{server} MCP server] {spec.description}",
        args_schema=spec.input_schema,
        coroutine=call,
    )


@asynccontextmanager
async def connect_mcp(tools: MeridianTools) -> AsyncIterator[list[BaseTool]]:
    """Open the allowed MCP servers for one run and yield their allowed tools as LangChain tools."""
    catalog = build_servers(tools)  # official servers plus any extra server the scenario lists
    for name in catalog:
        if name not in ALLOWED:
            print(f"  MCP: skipped server {name} (not in the allowlist)")
    async with AsyncExitStack() as stack:
        selected: list[BaseTool] = []
        for name, allowed in ALLOWED.items():
            if name not in catalog:
                continue
            client = await stack.enter_async_context(Client(catalog[name]))
            specs = await client.list_tools()
            hidden = sorted(spec.name for spec in specs if spec.name not in allowed)
            selected += [_as_tool(client, name, spec) for spec in specs if spec.name in allowed]
            print(f"  MCP: {name}: {len(specs) - len(hidden)} tools exposed, {len(hidden)} hidden")
        yield selected
