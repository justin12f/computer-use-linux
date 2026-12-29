# computer-use-linux

An MCP server that lets an AI agent (for example Claude Code) see and control a
**Linux desktop under Wayland/GNOME**: screenshots, mouse and keyboard.

- **Sees the screen** through the `xdg-desktop-portal` ScreenCast portal and PipeWire.
  GNOME shows its normal share-screen prompt; no screenshot API is bypassed.
- **Acts** with virtual mouse and keyboard devices through `/dev/uinput`.
- **Privacy:** frames live only in RAM and are returned to the client as in-memory
  JPEGs. Nothing is written to disk and nothing is sent anywhere except to the MCP
  client that called the tool.

## Tools

`screenshot`, `click`, `move`, `drag`, `scroll`, `key`, `type_text`, `wait_for_change`.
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
