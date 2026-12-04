import asyncio
from time import perf_counter
from mcp import Client
import asyncio

# Use the same MCP_URL as the application.
MCP_URL = "https://maimcpext.worldbank.org/ext/data360/mcp"

# Tools our application permits Qwen to request.
ALLOWED_TOOLS = {
    "data360_search_indicators",
    "data360_get_metadata",
    "data360_get_disaggregation",
    "data360_get_data",
}


async def test_mcp():
    start = perf_counter()

    print("[MCP] Connecting...", flush=True)

    async with Client(MCP_URL, mode="legacy") as client:
        print(
            f"[MCP] Connected in "
            f"{perf_counter() - start:.3f}s",
            flush=True,
        )

        tools = await client.list_tools()
        print(tools)


asyncio.run(test_mcp())

async def test_mcp_connection() -> None:
    """Check MCP connectivity and discover advertised tools."""

    async with Client(MCP_URL, mode="legacy") as client:

        response = await client.list_tools()

        available = {
            tool.name
            for tool in response.tools
        }

        print("Available permitted tools:")

        for name in sorted(available & ALLOWED_TOOLS):
            print(f"- {name}")

        if "data360_search_indicators" not in available:
            raise RuntimeError("Indicator search tool unavailable.")


asyncio.run(test_mcp_connection())