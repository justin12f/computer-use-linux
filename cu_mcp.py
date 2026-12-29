#!/usr/bin/env python3
"""Servidor MCP de Computer Use para Linux (Wayland/GNOME).

Captura: portal ScreenCast + PipeWire, solo en RAM (JPEG en memoria, nunca a disco).
Entrada: mouse/teclado virtuales por uinput.
Las coordenadas son las de la imagen que devuelve `screenshot`.
"""
import atexit
import io
import subprocess
import sys
import time

from mcp.server.mcpserver import Image, MCPServer
from PIL import Image as PILImage

import gi

gi.require_version('Gst', '1.0')
from gi.repository import Gst  # noqa: E402

from cu_input import Input
from cu_screen import Stream

MAX_W = 1280
SETTLE = 0.35

stream = Stream()
stream.start()
stream.begin()
W, H, _ = stream.frame()
inp = Input(W, H)
mcp = MCPServer("computer-use-linux")


def _cleanup():
    try:
        stream.pipe.set_state(Gst.State.NULL)
        inp.close()
    except Exception:
        pass


atexit.register(_cleanup)


def shot() -> Image:
    w, h, data = stream.frame()
    im = PILImage.frombytes("RGB", (w, h), data)
    if w > MAX_W:
        im = im.resize((MAX_W, round(h * MAX_W / w)), PILImage.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=72)
    shot.scale = w / im.width
    return Image(data=out.getvalue(), format="jpeg")


shot.scale = 1.0


def px(x, y):
    return x * shot.scale, y * shot.scale


def after(mark: int):
    """Espera a que la pantalla reaccione (máx. 0.6 s) y se asiente (máx. 1.5 s)
    en vez de una pausa fija. Devuelve la captura y si hubo cambio."""
    t0 = time.monotonic()
    changed = stream.wait_change(mark, 0.6)
    stream.wait_stable(0.15, 1.5)
    ms = round((time.monotonic() - t0) * 1000)
    print(f"[cu] changed={changed} wait={ms}ms", file=sys.stderr)
    note = f"pantalla {'cambió' if changed else 'SIN cambios'} ({ms} ms)"
    return [note, shot()]


@mcp.tool()
def screenshot() -> Image:
    """Captura actual de la pantalla (solo en memoria). Úsala antes de actuar."""
    return shot()


@mcp.tool()
def wait_for_change(timeout: float = 5.0) -> list:
    """Espera hasta `timeout` s a que la pantalla cambie y se asiente (p. ej. tras
    abrir una página). Devuelve la captura y si hubo cambio."""
    changed = stream.wait_change(stream.version, min(timeout, 30.0))
    stream.wait_stable(0.2, 2.0)
    return [f"pantalla {'cambió' if changed else 'SIN cambios'}", shot()]


@mcp.tool()
def click(x: int, y: int, button: str = "left", count: int = 1) -> list:
    """Clic en (x, y) de la imagen. button: left|right|middle. count=2 es doble clic."""
    mark = stream.version
    inp.click(*px(x, y), button=button, count=count)
    return after(mark)


@mcp.tool()
def move(x: int, y: int) -> list:
    """Mueve el puntero a (x, y) sin hacer clic."""
    mark = stream.version
    inp.move(*px(x, y))
    return after(mark)


@mcp.tool()
def drag(x1: int, y1: int, x2: int, y2: int) -> list:
    """Arrastra con el botón izquierdo de (x1, y1) a (x2, y2)."""
    mark = stream.version
    inp.drag(*px(x1, y1), *px(x2, y2))
    return after(mark)


@mcp.tool()
def scroll(clicks: int, x: int | None = None, y: int | None = None) -> list:
    """Rueda: positivo sube, negativo baja. Opcionalmente sobre (x, y)."""
    mark = stream.version
    if x is not None and y is not None:
        inp.move(*px(x, y))
        time.sleep(0.15)
    inp.scroll(clicks)
    return after(mark)


@mcp.tool()
def key(combo: str) -> list:
    """Tecla o combinación, p. ej. 'enter', 'ctrl+l', 'super', 'alt+tab', 'f5'."""
    mark = stream.version
    inp.key(combo)
    return after(mark)


@mcp.tool()
def type_text(text: str) -> list:
    """Escribe texto en el elemento enfocado. ASCII va por teclas; con acentos o
    Unicode se pega vía portapapeles (wl-copy + ctrl+v)."""
    mark = stream.version
    if text.isascii():
        try:
            inp.type_text(text)
            return after(mark)
        except ValueError:
            pass
    subprocess.run(["wl-copy"], input=text.encode(), check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.15)  # que el compositor registre la selección antes de pegar
    inp.key("ctrl+v")
    return after(mark)


if __name__ == "__main__":
    print(f"computer-use-linux listo: pantalla {W}x{H}", file=sys.stderr)
    mcp.run()
