# agent-baton

Queue messages for the Claude Code CLI and have them fed in one by one, each time Claude finishes a task. Works inside your normal interactive `claude` session.

## Built with agent-baton

The games on [subhamdivakar.com](https://subhamdivakar.com/games) were made using agent-baton:

- **[Universe 3D](https://subhamdivakar.com/universe3d/)**: fly from the Sun to the galaxies, replay real space missions, and play eight space games, in your browser. ([About](https://subhamdivakar.com/universe3d/info))
- **[Citation Rush](https://subhamdivakar.com/games)**: catch falling papers, dodge the bugs, and collect citations.
- **[Dino Runner](https://subhamdivakar.com/games)**: an endless runner; press Space to jump.
- **[Lost Bird](https://play.google.com/store/apps/details?id=com.lostbird.app)**: an Android arcade game with a global leaderboard.
- **[Harvest Home](https://play.google.com/store/apps/details?id=com.subham.harvesthome)**: an Android game.

## How it works

`baton` stores a queue per project folder in `~/.agent-baton/queues/`. A Claude Code **Stop hook** runs each time Claude is about to stop. If the queue has a message, the hook returns `{"decision": "block", "reason": "<message>"}`, so Claude keeps working on that message. If the queue is empty or paused, Claude stops normally.

## Install

```
pipx install .            # or: pip install -e .
baton install             # adds the Stop hook to ~/.claude/settings.json
                          # (--scope project | local for this folder only)
```

Restart Claude Code after installing.

## Use

From a second terminal, in the same project folder:

```
baton add "write tests for the parser"
baton add -n 5 "continue"         # the same message 5 times
baton add -f tasks.txt            # one message per line; '#' lines skipped
baton add --front "fix this first"
baton list                        # alias: bt ls
baton remove <id>  |  baton clear
baton pause  |  baton resume
baton limit 20                    # max consecutive auto-fed messages
baton log                         # what was sent, and when
```

## Safety

- Pressing **Esc** interrupts Claude, and the Stop hook does not run after an interrupt, so nothing is fed.
- `baton pause` makes Claude stop after its current task.
- After `limit` consecutive auto-fed messages (default 100), the queue pauses itself.
- No message is fed while Claude reports background tasks still running.
- Any error in the hook lets Claude stop normally.
- `AGENT_BATON_DISABLE=1` turns the hook off for one session.
- Claude Code itself ends a turn after 8 stop-hook continuations in a row with no tool call in between. If your messages don't make Claude use tools, raise that cap with `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`.

## Notes

- Claude sees each message as Stop-hook feedback, prefixed with `[agent-baton] Next queued message from the user:`. To change the prefix, set `AGENT_BATON_PREFIX`. Whether Claude treats it exactly like a typed message still needs confirming in a live session.
- Windows: the hook command uses the absolute path to Python. If that path contains spaces and Claude Code runs hooks with PowerShell (when Git Bash isn't installed), edit the command in settings.json to start with `& "…python.exe"`.
- The hook holds off while the Stop event lists `background_tasks`. The Claude Code docs don't fully define that list, so a live test should confirm it doesn't hold off when it shouldn't.
- The consecutive-message count (`chain`) resets whenever Claude is allowed to stop normally (queue empty or paused), and on `baton resume` or `baton clear`.
- Two Claude sessions in the same folder share one queue. Binding a queue to a `session_id` is planned.

## Status

- Unit tests pass (`python -m pytest`): queue order, `--front`, per-project isolation, pause/resume, auto-pause at the limit, concurrent readers never getting the same message, the hook run as a real process (including bad input), `add -n` / `add -f`, and install/uninstall.
- Not yet tested in a live Claude Code session.

## Design

**Why a Stop hook?** Three approaches were considered:

1. **Stop hook + queue file** (chosen): keeps your normal interactive `claude` session; no terminal automation; small, standard-library only.
2. **Headless loop** (`claude -p "<msg>" --continue` per message): simple and fully hands-off, but no interactive screen. A possible later mode.
3. **Agent SDK driver**: most control, but the most code, and a separate program rather than your normal CLI session.

**Tech stack:** Python 3.9+, standard library only (argparse, json, hashlib, pathlib, os). `pytest` for development.

| Part | Implementation |
|---|---|
| `agent_baton/store.py` | JSON queue per project; atomic writes (temp file + `os.replace`); cross-platform lock file (`O_CREAT \| O_EXCL`, stale locks over 30 s are removed); activity log |
| `agent_baton/hook.py` | Stop hook entry point (`python -m agent_baton.hook`); reads the event JSON on stdin |
| `agent_baton/cli.py` | the `baton` / `bt` command |
| `agent_baton/install.py` | adds/removes the hook in `settings.json`, keeps other hooks, writes a `.bak` backup |

**Files:**

- Queues: `~/.agent-baton/queues/<hash-of-project-path>.json` (override the base folder with `AGENT_BATON_HOME`)
- Log: `~/.agent-baton/log.jsonl`
- Hook settings: `~/.claude/settings.json` (`--scope user`), `.claude/settings.json` (`project`), `.claude/settings.local.json` (`local`)

**Environment variables:** `AGENT_BATON_HOME`, `AGENT_BATON_DISABLE`, `AGENT_BATON_PREFIX`, and Claude Code's own `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`.

## Roadmap

- Bind a queue to one `session_id`.
- `--if-success`: skip the next message when the last turn looks failed, using `last_assistant_message`.
- Headless mode (approach 2 above).
