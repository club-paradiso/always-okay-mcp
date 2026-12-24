"""Streamable HTTP against an existing server, default http://localhost:8765/mcp."""
import sys

import anyio
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from protocol_checks import verify


async def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765/mcp"
    async with streamable_http_client(url) as streams, ClientSession(*streams[:2]) as session:
        await verify(session)


if __name__ == "__main__":
    anyio.run(main)
