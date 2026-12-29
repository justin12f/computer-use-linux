"""Ventana de prueba a pantalla completa: un botón central y un campo de texto.
Imprime en stdout cada clic y el texto al pulsar Enter. Se cierra sola a los 25 s."""
import gi, sys
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib

def on_activate(app):
    win = Gtk.ApplicationWindow(application=app)
    win.fullscreen()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
    btn = Gtk.Button(label="CLIC AQUI")
    btn.set_vexpand(True)
    btn.connect("clicked", lambda b: print("CLICKED", flush=True))
    ent = Gtk.Entry()
    ent.connect("activate", lambda e: print("TEXT=" + e.get_text(), flush=True))
    box.append(btn); box.append(ent)
    win.set_child(box); win.present()
    GLib.timeout_add_seconds(25, app.quit)

app = Gtk.Application(application_id="test.cu.target")
app.connect("activate", on_activate)
app.run(None)
