import asyncio, os, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    p=StdioServerParameters(command=sys.executable,args=["cu_mcp.py"],env=dict(os.environ))
    async with stdio_client(p) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            await s.call_tool("screenshot",{})
            await s.call_tool("click",{"x":640,"y":780})
            await s.call_tool("type_text",{"text":"Ñandú año @ 5"})
            await s.call_tool("key",{"combo":"enter"})
asyncio.run(main())
