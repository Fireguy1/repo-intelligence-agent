"""Check MCP discovery and tool invocation using a real stdio subprocess."""

import asyncio
import os
import sys
from datetime import timedelta
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def verify(command, args, env):
    params = StdioServerParameters(command=command, args=args, env=env)
    async with stdio_client(params) as streams:
        async with ClientSession(*streams, read_timeout_seconds=timedelta(minutes=5)) as client:
            await client.initialize()
            tools = await client.list_tools()
            assert [item.name for item in tools.tools] == ["search_code"]
            result = await client.call_tool("search_code", {"query": "normalize_label"})
            assert not result.isError and "normalize_label" in str(result.content)
            print("MCP search_code discovered and invoked.")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        env = {k: os.environ[k] for k in ("PYTHONPATH", "REPO_AGENT_SMOKE_MODEL_CACHE")
               if k in os.environ}
        env["REPO_AGENT_DATA_DIR"] = folder
        asyncio.run(verify(sys.executable, ["-m", "repo_agent.mcp_server"], env))
