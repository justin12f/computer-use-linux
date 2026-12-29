"""Comprueba la detección de cambios: tecla Super (abre/cierra Actividades de GNOME)."""
import asyncio, os, sys, time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def call(s, name, args):
    t = time.monotonic(); r = await s.call_tool(name, args)
    txt = [c.text for c in r.content if c.type == "text"]
    print(f"{name}{args} -> {txt} total={round((time.monotonic()-t)*1000)}ms err={r.is_error}")
async def main():
    p = StdioServerParameters(command=sys.executable, args=["cu_mcp.py"], env=dict(os.environ))
    async with stdio_client(p) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            await call(s, "screenshot", {})
            await call(s, "move", {"x": 640, "y": 400})   # quizá sin cambios si ya estaba ahí
            await call(s, "move", {"x": 640, "y": 400})   # sin cambios seguro
            await call(s, "key", {"combo": "super"})      # abre Actividades
            await call(s, "key", {"combo": "super"})      # la cierra
            await call(s, "wait_for_change", {"timeout": 1.0})
asyncio.run(main())
