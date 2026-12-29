#!/usr/bin/env python3
"""Mouse y teclado virtuales por /dev/uinput (Wayland, sin sudo: grupo uinput).

Coordenadas en píxeles de la pantalla (mismo sistema que la captura).
El puntero usa dispositivo absoluto 0..32767 escalado a (ancho, alto).
"""
import time
from evdev import UInput, AbsInfo, ecodes as e

ABS_MAX = 32767

KEYS = {
    "enter": e.KEY_ENTER, "return": e.KEY_ENTER, "esc": e.KEY_ESC, "escape": e.KEY_ESC,
    "tab": e.KEY_TAB, "space": e.KEY_SPACE, "backspace": e.KEY_BACKSPACE,
    "delete": e.KEY_DELETE, "up": e.KEY_UP, "down": e.KEY_DOWN, "left": e.KEY_LEFT,
    "right": e.KEY_RIGHT, "home": e.KEY_HOME, "end": e.KEY_END,
    "pageup": e.KEY_PAGEUP, "pagedown": e.KEY_PAGEDOWN,
    "ctrl": e.KEY_LEFTCTRL, "shift": e.KEY_LEFTSHIFT, "alt": e.KEY_LEFTALT,
    "super": e.KEY_LEFTMETA, "meta": e.KEY_LEFTMETA,
}
for c in "abcdefghijklmnopqrstuvwxyz":
    KEYS[c] = getattr(e, f"KEY_{c.upper()}")
for d in "0123456789":
    KEYS[d] = getattr(e, f"KEY_{d}")
for i in range(1, 13):
    KEYS[f"f{i}"] = getattr(e, f"KEY_F{i}")

BUTTONS = {"left": e.BTN_LEFT, "right": e.BTN_RIGHT, "middle": e.BTN_MIDDLE}


class Input:
    def __init__(self, width=1920, height=1200):
        self.w, self.h = width, height
        self.mouse = UInput(
            {e.EV_KEY: list(BUTTONS.values()),
             e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, ABS_MAX, 0, 0, 0)),
                        (e.ABS_Y, AbsInfo(0, 0, ABS_MAX, 0, 0, 0))],
             e.EV_REL: [e.REL_WHEEL, e.REL_HWHEEL]},
            name="cu-linux-mouse")
        self.kbd = UInput({e.EV_KEY: sorted(set(KEYS.values()))}, name="cu-linux-kbd")
        time.sleep(0.3)  # deja que el compositor registre los dispositivos

    def close(self):
        self.mouse.close()
        self.kbd.close()

    # ---- ratón
    def move(self, x, y):
        self.mouse.write(e.EV_ABS, e.ABS_X, round(max(0, min(x, self.w - 1)) * ABS_MAX / (self.w - 1)))
        self.mouse.write(e.EV_ABS, e.ABS_Y, round(max(0, min(y, self.h - 1)) * ABS_MAX / (self.h - 1)))
        self.mouse.syn()

    def click(self, x, y, button="left", count=1):
        self.move(x, y)
        time.sleep(0.15)  # el compositor debe aplicar el movimiento antes del clic
        for _ in range(count):
            self.mouse.write(e.EV_KEY, BUTTONS[button], 1); self.mouse.syn()
            self.mouse.write(e.EV_KEY, BUTTONS[button], 0); self.mouse.syn()
            time.sleep(0.04)

    def drag(self, x1, y1, x2, y2, steps=12):
        self.move(x1, y1); time.sleep(0.05)
        self.mouse.write(e.EV_KEY, e.BTN_LEFT, 1); self.mouse.syn()
        for i in range(1, steps + 1):
            self.move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
            time.sleep(0.01)
        self.mouse.write(e.EV_KEY, e.BTN_LEFT, 0); self.mouse.syn()

    def scroll(self, clicks):
        """clicks > 0 sube, < 0 baja."""
        self.mouse.write(e.EV_REL, e.REL_WHEEL, int(clicks)); self.mouse.syn()

    # ---- teclado
    def key(self, combo):
        """'ctrl+shift+t', 'enter', 'f5'."""
        codes = [KEYS[p.strip().lower()] for p in combo.split("+")]
        for c in codes:
            self.kbd.write(e.EV_KEY, c, 1)
        self.kbd.syn()
        for c in reversed(codes):
            self.kbd.write(e.EV_KEY, c, 0)
        self.kbd.syn()

    def type_text(self, text):
        """Solo ASCII básico por teclas; para acentos/Unicode usar el portapapeles + ctrl+v."""
        shifted = '~!@#$%^&*()_+{}|:"<>?'
        plain = {" ": "space", "\n": "enter", "\t": "tab", "-": None}
        for ch in text:
            if ch.isascii() and ch.isalnum():
                combo = ("shift+" if ch.isupper() else "") + ch.lower()
            elif ch in plain and plain[ch]:
                combo = plain[ch]
            else:
                raise ValueError(f"carácter no soportado por teclas: {ch!r}")
            self.key(combo)
            time.sleep(0.004)
        _ = shifted
