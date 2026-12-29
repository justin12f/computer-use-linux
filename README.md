# computer-use-linux

**Give an AI agent eyes and hands on a Linux desktop.** An MCP server for Wayland/GNOME:
screenshots, mouse, keyboard, change detection and optional local voice. Free, offline,
and nothing is ever written to disk.

```sh
git clone https://github.com/justin12f/computer-use-linux && cd computer-use-linux && ./install.sh
```

Then open a new Claude Code session (or any MCP client) and ask it to look at your screen.

- **Sees the screen** through the `xdg-desktop-portal` ScreenCast portal and PipeWire.
  GNOME shows its normal share-screen prompt once; no screenshot API is bypassed.
- **Acts** with virtual mouse and keyboard devices through `/dev/uinput`.
- **Privacy:** frames live only in RAM and are returned to the client as in-memory
  JPEGs. Nothing is written to disk and nothing leaves your machine except what the MCP
  client you use sends to its model.
- **Reacts, doesn't sleep:** each action waits for the screen to change and settle
  instead of a fixed pause, and reports whether anything changed.

## Tools

`screenshot`, `click`, `move`, `drag`, `scroll`, `key`, `type_text`, `wait_for_change`,
`voice_start`, `voice_stop`, `voice_inbox`.
Every action waits for the screen to react and settle (no fixed sleeps), then returns a
fresh screenshot plus a note saying whether the screen changed ("cambió" / "SIN cambios").
Coordinates are those of the image returned.

Change detection runs on a 96x60 grayscale thumbnail of the live PipeWire stream,
kept in RAM only.

## Requirements

- Ubuntu/GNOME on Wayland, Python 3.10+, GStreamer with the PipeWire plugin,
  `python3-gi`, `wl-clipboard` (for non-ASCII text).
- Your user must be in the `uinput` group (read/write on `/dev/uinput`).

## Install

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
claude mcp add computer-use-linux -- "$PWD/.venv/bin/python" "$PWD/cu_mcp.py"
```

## Local voice (optional, free, offline)

`voice_start` turns on the microphone with a local [whisper.cpp](https://github.com/ggml-org/whisper.cpp)
`whisper-server` bound to `127.0.0.1`. Audio exists only in memory and is dropped after
transcription; only the text is kept. Nothing leaves the machine.

- Sentences must start with a wake word (default `claude`); anything else is ignored and
  not stored. `voice_start(wake_word="")` disables it, but then any audio near the
  microphone could press keys, so keep it on.
- Simple commands run locally with no model (Spanish and English): `baja`, `sube`,
  `copia`, `pega`, `cierra esto`, `nueva pestaña`, `abre firefox`, `escribe hola`...
  See `cu_commands.py`.
- Anything else goes to `voice_inbox`, for the agent to read as text.
- Needs `whisper-server` on PATH and a model in `~/.local/share/whisper/models`
  (or `CU_WHISPER_MODEL`). Small quantized models are much faster on a CPU. On one
  laptop (not a benchmark): `ggml-base-q5_1.bin` about 0.5 s for a short phrase,
  `ggml-small-q5_1.bin` about 3.6 s, `large-v3-turbo` about 16 s. Language: `CU_LANG`
  (default `es`).
- Whisper can invent words (for example "Gracias.") on near-silence; the wake word
  filter keeps that from doing anything.

## Kit: always-ready laptop

`kit/setup.sh` leaves a Linux laptop ready for Claude Code: no suspend, Remote Control
in tmux, and the Obscura browser as an MCP server. See [kit/README.md](kit/README.md).

## Notes

- `type_text` uses real key presses for plain ASCII letters and digits. Anything else
  (accents, punctuation, symbols) goes through the clipboard (`wl-copy` + `ctrl+v`),
  which **overwrites your clipboard**.
- Test: `python3 tests/target_window.py &` opens a fullscreen test window, then
  `.venv/bin/python tests/e2e_target.py` clicks and types into it through the MCP server.
  `tests/e2e_change.py` checks change detection (it taps the Super key).

## Safety

This tool gives an agent full control of your session. Run it only with clients and
models you trust, keep an eye on the screen, and do not use it on windows that show
secrets. Screen content is untrusted input: it can contain text that tries to steer
the agent.

## Status

Early work. Roadmap: a local
fast path for simple commands, accessibility-tree (AT-SPI) targeting, latency metrics.

## License

MIT
