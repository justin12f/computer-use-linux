#!/usr/bin/env python3
"""Captura de pantalla en Wayland/GNOME vía xdg-desktop-portal ScreenCast + PipeWire.

Uso: python cu_screen.py salida.png
GNOME muestra un diálogo de compartir pantalla la primera vez.
"""
import os
import sys
import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst

TOKEN_FILE = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
    "computer-use-linux", "screencast_restore_token")
PORTAL = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
SC = "org.freedesktop.portal.ScreenCast"


class Capture:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.loop = GLib.MainLoop()
        self.n = 0
        self.sender = self.bus.get_unique_name()[1:].replace(".", "_")
        self.session = None
        self.node = None
        self.fd = None

    def _token(self):
        self.n += 1
        return f"cu{os.getpid()}_{self.n}"

    def call(self, method, params_fn):
        """Llama un método del portal que responde por Request.Response."""
        token = self._token()
        req = f"/org/freedesktop/portal/desktop/request/{self.sender}/{token}"
        result = {}

        def on_resp(_c, _s, _p, _i, _sig, params):
            result["r"] = params.unpack()
            self.loop.quit()

        sub = self.bus.signal_subscribe(
            PORTAL, "org.freedesktop.portal.Request", "Response", req,
            None, Gio.DBusSignalFlags.NONE, on_resp)
        self.bus.call_sync(PORTAL, PATH, SC, method, params_fn(token), None,
                           Gio.DBusCallFlags.NONE, -1)
        self.loop.run()
        self.bus.signal_unsubscribe(sub)
        code, data = result["r"]
        if code != 0:
            raise RuntimeError(f"{method} cancelado/fallido (code {code})")
        return data

    def start(self):
        d = self.call("CreateSession", lambda t: GLib.Variant("(a{sv})", ({
            "handle_token": GLib.Variant("s", t),
            "session_handle_token": GLib.Variant("s", "s" + t)},)))
        self.session = d["session_handle"]
        opts = {
            "types": GLib.Variant("u", 1),          # monitor
            "cursor_mode": GLib.Variant("u", 2),    # cursor incrustado
            "persist_mode": GLib.Variant("u", 2)}   # recordar permiso
        try:
            tok = open(TOKEN_FILE).read().strip()
            import re
            if re.fullmatch(r"[0-9a-fA-F-]{36}", tok):
                opts["restore_token"] = GLib.Variant("s", tok)
        except OSError:
            pass
        self.call("SelectSources", lambda t: GLib.Variant("(oa{sv})", (self.session, {
            "handle_token": GLib.Variant("s", t), **opts})))
        d = self.call("Start", lambda t: GLib.Variant("(osa{sv})", (self.session, "", {
            "handle_token": GLib.Variant("s", t)})))
        self.node = d["streams"][0][0]
        self.restore = d.get("restore_token")
        if self.restore:  # solo un identificador del permiso, no contiene imagen alguna
            os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
            with open(TOKEN_FILE, "w") as f:
                f.write(self.restore)
            os.chmod(TOKEN_FILE, 0o600)
        fdl = Gio.UnixFDList()
        res, out_fds = self.bus.call_with_unix_fd_list_sync(
            PORTAL, PATH, SC, "OpenPipeWireRemote",
            GLib.Variant("(oa{sv})", (self.session, {})), None,
            Gio.DBusCallFlags.NONE, -1, fdl)
        self.fd = out_fds.get(res.unpack()[0])

    def snapshot(self, out):
        Gst.init(None)
        pipe = Gst.parse_launch(
            f"pipewiresrc fd={self.fd} path={self.node} num-buffers=3 ! "
            f"videoconvert ! pngenc snapshot=true ! filesink location={out}")
        pipe.set_state(Gst.State.PLAYING)
        msg = pipe.get_bus().timed_pop_filtered(
            10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        pipe.set_state(Gst.State.NULL)
        if msg is None or msg.type == Gst.MessageType.ERROR:
            raise RuntimeError(f"GStreamer: {msg.parse_error() if msg else 'timeout'}")


class Stream(Capture):
    """Stream continuo. Todo vive en RAM: el último fotograma y una miniatura en
    gris (96x60) para detectar cambios. Nada se escribe a disco."""

    SMALL_W, SMALL_H = 96, 60
    CELL_DELTA = 14   # diferencia de gris (0-255) para contar una celda como cambiada
    MIN_CELLS = 4     # celdas cambiadas para decir "la pantalla cambió" (ignora parpadeos)

    def begin(self):
        import threading
        import numpy as np
        self.np = np
        Gst.init(None)
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.last = None          # (ancho, alto, bytes RGB)
        self.prev_small = None
        self.version = 0          # sube cada vez que la pantalla cambia de verdad
        self.last_change = 0.0    # time.monotonic() del último cambio
        self.pipe = Gst.parse_launch(
            f"pipewiresrc fd={self.fd} path={self.node} keepalive-time=250 ! tee name=t "
            "t. ! queue leaky=2 max-size-buffers=1 ! videoconvert ! video/x-raw,format=RGB ! "
            "appsink name=sink emit-signals=true max-buffers=1 drop=true sync=false "
            "t. ! queue leaky=2 max-size-buffers=1 ! videoconvert ! videoscale ! "
            f"video/x-raw,format=GRAY8,width={self.SMALL_W},height={self.SMALL_H} ! "
            "appsink name=small emit-signals=true max-buffers=1 drop=true sync=false")
        self.pipe.get_by_name("sink").connect("new-sample", self._on_sample)
        self.pipe.get_by_name("small").connect("new-sample", self._on_small)
        self.pipe.set_state(Gst.State.PLAYING)

    @staticmethod
    def _bytes(sample):
        buf = sample.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return None
        data = bytes(info.data)
        buf.unmap(info)
        return data

    def _on_sample(self, sink):
        sample = sink.emit("pull-sample")
        caps = sample.get_caps().get_structure(0)
        data = self._bytes(sample)
        if data:
            with self.lock:
                self.last = (caps.get_value("width"), caps.get_value("height"), data)
        return Gst.FlowReturn.OK

    def _on_small(self, sink):
        import time
        data = self._bytes(sink.emit("pull-sample"))
        if not data:
            return Gst.FlowReturn.OK
        cur = self.np.frombuffer(data, dtype=self.np.uint8).astype(self.np.int16)
        with self.cond:
            if self.prev_small is not None and cur.shape == self.prev_small.shape:
                cells = int((self.np.abs(cur - self.prev_small) > self.CELL_DELTA).sum())
                if cells >= self.MIN_CELLS:
                    self.version += 1
                    self.last_change = time.monotonic()
                    self.cond.notify_all()
            self.prev_small = cur
        return Gst.FlowReturn.OK

    def frame(self, timeout=5.0):
        import time
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if self.last:
                    return self.last
            time.sleep(0.02)
        raise RuntimeError("sin fotograma de PipeWire")

    def wait_change(self, since, timeout):
        """Espera a que la pantalla cambie respecto a la versión `since`."""
        import time
        end = time.monotonic() + timeout
        with self.cond:
            while self.version == since:
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self.cond.wait(left)
            return True

    def wait_stable(self, quiet=0.15, timeout=1.5):
        """Espera a que pasen `quiet` s sin cambios (o `timeout` en total)."""
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self.lock:
                idle = time.monotonic() - self.last_change
            if idle >= quiet:
                return True
            time.sleep(0.02)
        return False


if __name__ == "__main__":
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "captura.png")
    c = Capture()
    c.start()
    c.snapshot(out)
    print("OK", out, os.path.getsize(out), "bytes")
