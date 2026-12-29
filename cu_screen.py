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
        self.call("SelectSources", lambda t: GLib.Variant("(oa{sv})", (self.session, {
            "handle_token": GLib.Variant("s", t),
            "types": GLib.Variant("u", 1),          # monitor
            "cursor_mode": GLib.Variant("u", 2),    # cursor incrustado
            "persist_mode": GLib.Variant("u", 2)})))  # recordar permiso
        d = self.call("Start", lambda t: GLib.Variant("(osa{sv})", (self.session, "", {
            "handle_token": GLib.Variant("s", t)})))
        self.node = d["streams"][0][0]
        self.restore = d.get("restore_token")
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
    """Stream continuo: el último fotograma vive solo en RAM, nada va a disco."""

    def begin(self):
        import threading
        Gst.init(None)
        self.lock = threading.Lock()
        self.last = None  # (ancho, alto, bytes RGB)
        self.pipe = Gst.parse_launch(
            f"pipewiresrc fd={self.fd} path={self.node} ! videoconvert ! "
            "video/x-raw,format=RGB ! appsink name=sink emit-signals=true "
            "max-buffers=1 drop=true sync=false")
        self.pipe.get_by_name("sink").connect("new-sample", self._on_sample)
        self.pipe.set_state(Gst.State.PLAYING)

    def _on_sample(self, sink):
        sample = sink.emit("pull-sample")
        caps = sample.get_caps().get_structure(0)
        buf = sample.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        if ok:
            data = bytes(info.data)
            buf.unmap(info)
            with self.lock:
                self.last = (caps.get_value("width"), caps.get_value("height"), data)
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


if __name__ == "__main__":
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "captura.png")
    c = Capture()
    c.start()
    c.snapshot(out)
    print("OK", out, os.path.getsize(out), "bytes")
