#!/usr/bin/env bash
# Leave a Linux laptop always ready for Claude Code.
#
#   --no-sleep         never suspend/hibernate; closing the lid only locks (needs sudo)
#   --remote-control   Claude Code Remote Control in a tmux session, started at login
#   --obscura          install the Obscura headless browser and register it as an MCP server
#   --all              all of the above
#   --dry-run          print what would be done, change nothing
#
# Environment: LID_ACTION=lock|ignore (default lock), TMUX_SESSION (default claude-ready)
set -euo pipefail

OBSCURA_REPO="h4ckf0r0day/obscura"   # official project; always verified with SHA256SUMS
LID_ACTION="${LID_ACTION:-lock}"
TMUX_SESSION="${TMUX_SESSION:-claude-ready}"
DRY=0; DO_SLEEP=0; DO_RC=0; DO_OBS=0

for a in "$@"; do
  case "$a" in
    --no-sleep) DO_SLEEP=1 ;;
    --remote-control) DO_RC=1 ;;
    --obscura) DO_OBS=1 ;;
    --all) DO_SLEEP=1; DO_RC=1; DO_OBS=1 ;;
    --dry-run) DRY=1 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done
[ $((DO_SLEEP + DO_RC + DO_OBS)) -gt 0 ] || { sed -n '2,12p' "$0"; exit 2; }

run() { echo "+ $*"; [ "$DRY" = 1 ] || "$@"; }
need() { command -v "$1" >/dev/null || { echo "missing dependency: $1" >&2; exit 1; }; }

step_no_sleep() {
  echo "== No suspend. The lid action will be: $LID_ACTION"
  need systemctl
  case "$LID_ACTION" in lock|ignore) ;; *) echo "LID_ACTION must be lock or ignore" >&2; exit 2 ;; esac
  local conf=/etc/systemd/logind.conf.d/99-always-on.conf
  echo "+ write $conf (needs sudo)"
  if [ "$DRY" = 0 ]; then
    sudo mkdir -p /etc/systemd/logind.conf.d
    printf '[Login]\nHandleLidSwitch=%s\nHandleLidSwitchExternalPower=%s\nHandleLidSwitchDocked=ignore\n' \
      "$LID_ACTION" "$LID_ACTION" | sudo tee "$conf" >/dev/null
  fi
  run sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
  echo "   Undo: sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target && sudo rm $conf"
  echo "   Log out and in (or reboot) for the lid setting to apply."
}

step_remote_control() {
  echo "== Claude Code Remote Control in tmux ($TMUX_SESSION)"
  need tmux; need systemctl; need claude
  local dir="$HOME/.config/systemd/user" unit
  unit="$dir/claude-ready.service"
  echo "+ write $unit"
  if [ "$DRY" = 0 ]; then
    mkdir -p "$dir"
    cat > "$unit" <<UNIT
[Unit]
Description=Claude Code with Remote Control in tmux

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=%h
ExecStart=/usr/bin/env bash -lc 'tmux has-session -t $TMUX_SESSION 2>/dev/null || tmux new-session -d -s $TMUX_SESSION "claude --remote-control"'
ExecStop=/usr/bin/env bash -lc 'tmux kill-session -t $TMUX_SESSION 2>/dev/null || true'

[Install]
WantedBy=default.target
UNIT
  fi
  run systemctl --user daemon-reload
  run systemctl --user enable --now claude-ready.service
  echo "   Look at it:  tmux attach -t $TMUX_SESSION   (detach with Ctrl-b d)"
  echo "   First run: attach once and sign in to Claude Code if it asks."
  echo "   To keep it running with nobody logged in:  sudo loginctl enable-linger \"\$USER\""
}

step_obscura() {
  echo "== Obscura (headless browser for agents), user-space install"
  need curl; need tar; need sha256sum; need claude
  local arch tag base tmp dest="$HOME/.local/opt/obscura"
  case "$(uname -m)" in
    x86_64) arch=x86_64 ;; aarch64|arm64) arch=aarch64 ;;
    *) echo "unsupported architecture: $(uname -m)" >&2; exit 1 ;;
  esac
  tag="$(curl -fsSL "https://api.github.com/repos/$OBSCURA_REPO/releases/latest" \
        | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' | head -1)"
  [ -n "$tag" ] || { echo "could not read the latest release tag" >&2; exit 1; }
  base="https://github.com/$OBSCURA_REPO/releases/download/$tag"
  echo "   release $tag, linux-$arch"
  [ "$DRY" = 1 ] && { echo "+ download, verify SHA256, extract to $dest, link in ~/.local/bin, claude mcp add"; return; }
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' RETURN
  ( cd "$tmp"
    curl -fsSLO "$base/obscura-$arch-linux.tar.gz"
    curl -fsSLO "$base/SHA256SUMS"
    sha256sum --check --ignore-missing SHA256SUMS )
  mkdir -p "$dest" "$HOME/.local/bin"
  tar -xzf "$tmp/obscura-$arch-linux.tar.gz" -C "$dest"
  chmod +x "$dest/obscura" "$dest/obscura-worker"
  ln -sf "$dest/obscura" "$HOME/.local/bin/obscura"
  claude mcp remove obscura --scope user >/dev/null 2>&1 || true
  claude mcp add --scope user obscura -- "$HOME/.local/bin/obscura" mcp
  echo "   Done. Open a new Claude Code session to see the obscura tools."
}

[ "$DO_SLEEP" = 1 ] && step_no_sleep
[ "$DO_RC" = 1 ] && step_remote_control
[ "$DO_OBS" = 1 ] && step_obscura
echo "Finished."
