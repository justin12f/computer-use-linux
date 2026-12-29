"""Intérprete local de órdenes simples (español e inglés), sin modelo.

parse(texto) -> None | ("key", combo) | ("scroll", clicks) | ("type", texto)
              | ("open", app) | ("stop", None)
Lo que no se reconoce devuelve None y se deja en la bandeja para Claude.
"""
import re
import unicodedata

KEYS = {
    "enter": "enter", "intro": "enter", "entrar": "enter",
    "escape": "esc", "cancela": "esc", "cancelar": "esc",
    "tab": "tab", "tabulador": "tab",
    "copia": "ctrl+c", "copiar": "ctrl+c", "copy": "ctrl+c",
    "pega": "ctrl+v", "pegar": "ctrl+v", "paste": "ctrl+v",
    "corta": "ctrl+x", "cortar": "ctrl+x", "cut": "ctrl+x",
    "deshaz": "ctrl+z", "deshacer": "ctrl+z", "undo": "ctrl+z",
    "rehaz": "ctrl+shift+z", "rehacer": "ctrl+shift+z", "redo": "ctrl+shift+z",
    "selecciona todo": "ctrl+a", "seleccionar todo": "ctrl+a", "select all": "ctrl+a",
    "guarda": "ctrl+s", "guardar": "ctrl+s", "save": "ctrl+s",
    "busca": "ctrl+f", "buscar": "ctrl+f", "find": "ctrl+f",
    "nueva pestana": "ctrl+t", "new tab": "ctrl+t",
    "cierra pestana": "ctrl+w", "close tab": "ctrl+w",
    "cierra esto": "alt+f4", "cierra la ventana": "alt+f4", "cierra ventana": "alt+f4",
    "close window": "alt+f4",
    "cambia de ventana": "alt+tab", "siguiente ventana": "alt+tab", "switch window": "alt+tab",
    "actividades": "super", "inicio": "super", "activities": "super",
    "recarga": "f5", "recargar": "f5", "actualiza": "f5", "reload": "f5", "refresh": "f5",
    "atras": "alt+left", "back": "alt+left",
    "adelante": "alt+right", "forward": "alt+right",
    "pantalla completa": "f11", "fullscreen": "f11",
}

SCROLL = {
    "baja": -5, "bajar": -5, "abajo": -5, "scroll down": -5, "down": -5,
    "baja mucho": -15, "baja un poco": -2, "baja poco": -2, "mas abajo": -5,
    "sube": 5, "subir": 5, "arriba": 5, "scroll up": 5, "up": 5,
    "sube mucho": 15, "sube un poco": 2, "sube poco": 2, "mas arriba": 5,
}

STOP = {"para", "parar", "detente", "stop", "basta", "silencio", "deja de escuchar"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ ]+", " ", s).strip()


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s)


def parse(text: str):
    raw = text.strip()
    t = squash(norm(raw))
    if not t:
        return None
    if t in STOP:
        return ("stop", None)
    if t in KEYS:
        return ("key", KEYS[t])
    if t in SCROLL:
        return ("scroll", SCROLL[t])
    m = re.match(r"^(escribe|escribir|teclea|type|dicta)\s+(.+)$", t)
    if m:
        # conserva mayúsculas y signos tal como salieron de la transcripción
        orig = re.sub(r"^\W*(escribe|escribir|teclea|type|dicta)\W*\s*", "", raw,
                      flags=re.IGNORECASE)
        return ("type", orig.strip() or m.group(2))
    m = re.match(r"^(abre|abrir|open|lanza|ejecuta)\s+(?:la |el |una |un |the )?(.+)$", t)
    if m:
        return ("open", m.group(2))
    return None
