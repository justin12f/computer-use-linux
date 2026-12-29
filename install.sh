#!/usr/bin/env bash
# computer-use-linux installer: checks the system, builds a venv, registers the MCP server.
# It changes nothing outside this folder, except `claude mcp add` (if `claude` exists).
set -euo pipefail
cd "$(dirname "$0")"

fail() { echo "✗ $*" >&2; exit 1; }
ok()   { echo "✓ $*"; }
warn() { echo "! $*" >&2; }

[ "${XDG_SESSION_TYPE:-}" = "wayland" ] || warn "this is built for Wayland/GNOME; session type is '${XDG_SESSION_TYPE:-unknown}'"
command -v python3 >/dev/null || fail "python3 not found"
python3 -c "import gi" 2>/dev/null || fail "missing python3-gi (sudo apt install python3-gi)"
gst-inspect-1.0 pipewiresrc >/dev/null 2>&1 || fail "missing GStreamer PipeWire plugin (sudo apt install gstreamer1.0-pipewire)"
ok "python, PyGObject and GStreamer PipeWire plugin"

if [ -w /dev/uinput ]; then ok "/dev/uinput is writable"
else fail "/dev/uinput is not writable. Add yourself to the group that owns it, then log out and in:
    ls -l /dev/uinput   # note the group, then: sudo usermod -aG <group> \"\$USER\""
fi
command -v wl-copy >/dev/null || warn "wl-clipboard missing: text with accents/symbols will not work (sudo apt install wl-clipboard)"

python3 -m venv --system-site-packages .venv
.venv/bin/pip install -q -r requirements.txt
ok "virtual environment ready (.venv)"

if command -v claude >/dev/null; then
  claude mcp remove computer-use-linux --scope user >/dev/null 2>&1 || true
  claude mcp add --scope user computer-use-linux -- "$PWD/.venv/bin/python" "$PWD/cu_mcp.py"
  ok "registered with Claude Code as 'computer-use-linux' (open a new session to see the tools)"
else
  warn "claude CLI not found. Register it in any MCP client with:
    command: $PWD/.venv/bin/python   args: $PWD/cu_mcp.py"
fi
echo
echo "First use: GNOME will ask once to share your screen. Accept it."
