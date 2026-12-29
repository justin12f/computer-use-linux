# Kit: leave a Linux laptop always ready for Claude Code

One script, three independent steps. Read it before running it; each step prints what
it does, and `--dry-run` changes nothing.

```sh
./kit/setup.sh --all --dry-run   # see the plan
./kit/setup.sh --all             # do it (asks for sudo only for --no-sleep)
```

| Step | What it does | Needs sudo |
|---|---|---|
| `--no-sleep` | Masks the sleep, suspend, hibernate and hybrid-sleep targets. Closing the lid only locks the screen (`LID_ACTION=ignore` to do nothing). Prints how to undo it. | yes |
| `--remote-control` | Installs a user systemd service that keeps `claude --remote-control` running in a detached tmux session (`tmux attach -t claude-ready`), so you can reach it from claude.ai/code or the Claude app. | no |
| `--obscura` | Installs the [Obscura](https://github.com/h4ckf0r0day/obscura) headless browser in `~/.local/opt`, verifying the release against its `SHA256SUMS`, and registers it with `claude mcp add`. | no |

Notes

- Requires systemd, `tmux`, `curl` and the `claude` CLI on your PATH.
- With the lid closed and no suspend, the machine stays on and warm: keep it ventilated
  and consider a battery-charge limit if your firmware offers one.
- To keep the Remote Control session alive while nobody is logged in:
  `sudo loginctl enable-linger "$USER"`.
- The first time, attach to the tmux session and sign in to Claude Code if it asks.
- Remote Control lets whoever has your Claude account drive that session. Use a
  trusted account and a strong password with two-factor authentication.
