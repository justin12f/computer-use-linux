#!/usr/bin/env python3
"""Servidor MCP de Computer Use para Linux (Wayland/GNOME).

Captura: portal ScreenCast + PipeWire, solo en RAM (JPEG en memoria, nunca a disco).
Entrada: mouse/teclado virtuales por uinput.
Las coordenadas son las de la imagen que devuelve `screenshot`.
"""
import atexit
import collections
import io
import os
import re
import threading
import subprocess
import sys
import time

from mcp.server.mcpserver import Image, MCPServer
from PIL import Image as PILImage

import gi

gi.require_version('Gst', '1.0')
from gi.repository import Gst  # noqa: E402

from cu_commands import parse
from cu_input import Input
from cu_screen import Stream

MAX_W = 1280
SETTLE = 0.35

def open_stream():
    """Abre la captura. Si el permiso guardado ya no sirve (no llegan fotogramas),
    lo borra y pide uno nuevo una sola vez."""
    from cu_screen import TOKEN_FILE
    for attempt in (1, 2):
        st = Stream()
        try:
            st.start()
            st.begin()
            st.frame(timeout=6.0)
            return st
        except Exception:  # noqa: BLE001
            if getattr(st, "pipe", None):
                st.pipe.set_state(Gst.State.NULL)
            if attempt == 2:
                raise
            print("[cu] permiso guardado sin fotogramas; se pedirá de nuevo", file=sys.stderr)
            try:
                os.remove(TOKEN_FILE)
            except OSError:
                pass


stream = open_stream()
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


def _type(text: str):
    """Escribe texto: teclas si es ASCII simple; si no, portapapeles + ctrl+v."""
    if text.isascii():
        try:
            inp.type_text(text)
            return
        except ValueError:
            pass
    subprocess.run(["wl-copy"], input=text.encode(), check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.15)  # que el compositor registre la selección antes de pegar
    inp.key("ctrl+v")


@mcp.tool()
def type_text(text: str) -> list:
    """Escribe texto en el elemento enfocado. ASCII simple va por teclas; con acentos o
    símbolos se pega vía portapapeles (wl-copy + ctrl+v)."""
    mark = stream.version
    _type(text)
    return after(mark)


# ---------------------------------------------------------------- voz local
voice = {"listener": None, "whisper": None, "wake": "claude"}
inbox = collections.deque(maxlen=20)
WAKE_VARIANTS = r"(?:claude|clode|claud|cloud|clod|clau|cló|clo)"


def run_local(action, arg):
    if action == "key":
        inp.key(arg)
    elif action == "scroll":
        inp.scroll(arg)
    elif action == "type":
        _type(arg)
    elif action == "open":
        inp.key("super"); time.sleep(0.6)
        _type(arg); time.sleep(0.7)
        inp.key("enter")
    elif action == "stop":
        voice["listener"].stop()


def on_voice(text: str, secs: float):
    wake = voice["wake"]
    rest = text.strip()
    if wake:
        m = re.match(rf"^\W*(?:oye|hey|ok|okay)?\W*{WAKE_VARIANTS}\b\W*", rest, re.IGNORECASE)
        if not m:
            return  # sin palabra de activación: se ignora y no se guarda
        rest = rest[m.end():]
    act = parse(rest)
    if act:
        t0 = time.monotonic()
        try:
            run_local(*act)
        except Exception as e:  # noqa: BLE001
            print(f"[voz] error ejecutando {act}: {e}", file=sys.stderr)
        print(f"[voz] {act} transcripción={secs*1000:.0f}ms ejecución={(time.monotonic()-t0)*1000:.0f}ms",
              file=sys.stderr)
    elif rest.strip():
        inbox.append(rest.strip())
        print("[voz] para Claude (bandeja)", file=sys.stderr)


@mcp.tool()
def voice_start(wake_word: str = "claude") -> str:
    """Activa el micrófono con Whisper local (audio solo en RAM). Con palabra de
    activación (por defecto 'claude'): las frases que no la lleven se ignoran. Las
    órdenes simples (baja, sube, copia, pega, abre X, escribe X...) se ejecutan al
    instante sin modelo; el resto llega a `voice_inbox`. wake_word='' la desactiva."""
    from cu_voice import Listener, Whisper
    if voice["listener"] and voice["listener"].running:
        return "ya está escuchando"
    voice["wake"] = wake_word.strip()
    if not voice["whisper"]:
        voice["whisper"] = Whisper()
    voice["listener"] = Listener(on_voice, voice["whisper"])
    voice["listener"].start()
    return f"escuchando (palabra de activación: {voice['wake'] or 'ninguna'})"


@mcp.tool()
def voice_stop() -> str:
    """Apaga el micrófono y descarta el audio pendiente."""
    if voice["listener"]:
        voice["listener"].stop()
    return "micrófono apagado"


@mcp.tool()
def voice_inbox() -> list:
    """Frases dichas por el usuario que no eran una orden local (solo texto)."""
    out = list(inbox)
    inbox.clear()
    return out


def _stop_voice():
    if voice["listener"]:
        voice["listener"].stop()
    if voice["whisper"]:
        voice["whisper"].close()


atexit.register(_stop_voice)


if __name__ == "__main__":
    print(f"computer-use-linux listo: pantalla {W}x{H}", file=sys.stderr)
    mcp.run()
