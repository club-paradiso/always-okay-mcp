"""Protocol-level smoke test with the installed Python environment."""
import sys

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from protocol_checks import verify


async def main():
    params = StdioServerParameters(command=sys.executable, args=["-m", "always_okay_mcp.server"])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await verify(session)


if __name__ == "__main__":
    anyio.run(main)
