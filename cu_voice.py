"""Voz local: micrófono -> detector de voz -> Whisper local -> texto.

Privacidad: el audio solo existe en memoria (búferes numpy y un WAV en BytesIO que se
envía a un whisper-server propio en 127.0.0.1). No se escribe a disco, no sale de la
máquina y se descarta al transcribir. Solo se conserva el texto.
"""
import io
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
import uuid
import wave

import gi
import numpy as np

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

RATE = 16000
FRAME = 480  # 30 ms


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_model():
    env = os.environ.get("CU_WHISPER_MODEL")
    if env:
        return env
    d = os.path.expanduser("~/.local/share/whisper/models")
    if os.path.isdir(d):
        # para órdenes cortas manda la velocidad: base, luego small, luego lo que haya
        names = sorted(os.listdir(d), key=lambda n: (("base" not in n), ("small" not in n), n))
        for n in names:
            if n.endswith(".bin"):
                return os.path.join(d, n)
    raise RuntimeError("sin modelo Whisper: define CU_WHISPER_MODEL=/ruta/modelo.bin")


class Whisper:
    """whisper-server local con el modelo cargado una sola vez."""

    def __init__(self, lang=None):
        exe = shutil.which("whisper-server")
        if not exe:
            raise RuntimeError("falta whisper-server (whisper.cpp) en el PATH")
        self.port = free_port()
        self.lang = lang or os.environ.get("CU_LANG", "es")
        self.proc = subprocess.Popen(
            [exe, "-m", find_model(), "--host", "127.0.0.1", "--port", str(self.port),
             "-l", self.lang, "-nt", "-ac", "512", "-t", str(min(8, os.cpu_count() or 4))],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd="/")
        end = time.time() + 60
        while time.time() < end:
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.5).close()
                return
            except OSError:
                time.sleep(0.2)
        raise RuntimeError("whisper-server no arrancó")

    def transcribe(self, pcm: np.ndarray) -> str:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
            w.writeframes(pcm.astype(np.int16).tobytes())
        b = uuid.uuid4().hex
        body = b""
        for k, v in (("response_format", "json"), ("temperature", "0.0")):
            body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        body += (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                 f'Content-Type: audio/wav\r\n\r\n').encode() + buf.getvalue() + f"\r\n--{b}--\r\n".encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/inference", data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()).get("text", "").strip()

    def close(self):
        self.proc.terminate()


class Listener:
    """Escucha el micrófono; por cada frase llama on_text(texto, segundos_de_transcripción)."""

    def __init__(self, on_text, whisper):
        self.on_text, self.whisper = on_text, whisper
        self.buf = np.zeros(0, dtype=np.int16)
        self.lock = threading.Lock()
        self.running = False
        self.pipe = None

    def start(self):
        Gst.init(None)
        caps = f"audio/x-raw,format=S16LE,rate={RATE},channels=1"
        for src in ("pulsesrc", "pipewiresrc"):
            try:
                self.pipe = Gst.parse_launch(
                    f"{src} ! audioconvert ! audioresample ! {caps} ! "
                    "appsink name=mic emit-signals=true max-buffers=50 drop=true sync=false")
                break
            except Exception:
                continue
        self.pipe.get_by_name("mic").connect("new-sample", self._on_audio)
        self.running = True
        self.pipe.set_state(Gst.State.PLAYING)
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self.running = False
        if self.pipe:
            self.pipe.set_state(Gst.State.NULL)
        with self.lock:
            self.buf = np.zeros(0, dtype=np.int16)

    def _on_audio(self, sink):
        s = sink.emit("pull-sample")
        b = s.get_buffer()
        ok, info = b.map(Gst.MapFlags.READ)
        if ok:
            chunk = np.frombuffer(bytes(info.data), dtype=np.int16)
            b.unmap(info)
            with self.lock:
                self.buf = np.concatenate([self.buf, chunk])
        return Gst.FlowReturn.OK

    def _frames(self):
        with self.lock:
            n = len(self.buf) // FRAME
            if n == 0:
                return []
            out = self.buf[: n * FRAME].reshape(n, FRAME).copy()
            self.buf = self.buf[n * FRAME:]
        return out

    def _loop(self):
        floor, speech, silent, pre, utt = 200.0, 0, 0, [], []
        in_utt = False
        while self.running:
            frames = self._frames()
            if len(frames) == 0:
                time.sleep(0.01)
                continue
            for f in frames:
                rms = float(np.sqrt(np.mean(f.astype(np.float32) ** 2)))
                loud = rms > max(floor * 3.0, 350.0)
                if not loud:
                    floor = 0.98 * floor + 0.02 * rms
                if not in_utt:
                    pre.append(f); pre = pre[-10:]
                    speech = speech + 1 if loud else 0
                    if speech >= 3:
                        in_utt, utt, silent = True, list(pre), 0
                else:
                    utt.append(f)
                    silent = 0 if loud else silent + 1
                    if silent >= 20 or len(utt) > 330:  # 600 ms de silencio o ~10 s
                        pcm = np.concatenate(utt)
                        in_utt, speech, pre, utt = False, 0, [], []
                        if len(pcm) > RATE * 0.4:
                            threading.Thread(target=self._send, args=(pcm,), daemon=True).start()

    def _send(self, pcm):
        t = time.monotonic()
        try:
            text = self.whisper.transcribe(pcm)
        except Exception as e:  # noqa: BLE001
            text = ""
            print(f"[voz] error: {e}", flush=True)
        del pcm  # el audio se descarta aquí
        if text:
            self.on_text(text, time.monotonic() - t)
