# Plan: agent-baton — message queue for Claude Code CLI

## Goal
- Queue 5+ messages (or one message N times) and feed them to Claude one by one as each task completes, inside a normal interactive `claude` session.

## Approach (chosen: Stop hook + queue file)
- A Stop hook runs whenever Claude is about to stop.
- If the queue has a message, the hook returns `{"decision":"block","reason":"<msg>"}` so Claude continues with it.
- If the queue is empty or paused, the hook exits 0 and Claude stops normally.
- Stop does not fire on user interrupt (Esc/Ctrl+C), so Esc is a natural brake.
- Alternatives considered: headless loop (`claude -p --continue`), Agent SDK driver. Kept as possible later modes.

## Tech stack
- Python 3.9+, standard library only (argparse, json, hashlib, pathlib, os).
- Atomic writes (temp file + os.replace); cross-platform lock file (O_CREAT|O_EXCL, stale-lock cleanup).
- Packaging: pyproject.toml; console scripts `baton`, `bt`, `baton-hook`; install via pipx or `pip install -e .`.
- Tests: pytest (dev only).

## Layout
- `agent_baton/store.py`: queue store, locking, pop next, log.
- `agent_baton/cli.py`: `baton` command used from a second terminal.
- `agent_baton/hook.py`: Stop hook entry point.
- `agent_baton/install.py`: `baton install/uninstall` edits settings.json (user default, or project/local).

## CLI (`baton`, short alias `bt`)
- `baton add "msg"`, `baton add -n 5 "continue"`, `baton add -f tasks.txt`, `--front`.
- `baton list`, `remove`, `clear`, `pause`, `resume`, `status`, `limit N`, `log`.

## Queue storage
- One queue per project at `~/.agent-baton/queues/<hash-of-cwd>.json`; log at `~/.agent-baton/log.jsonl`.
- Later: optional binding to a specific `session_id`.

## Safety
- Max consecutive auto-fed messages (default 100), then auto-pause.
- Pause flag, checked on every stop.
- Don't feed while Claude reports background tasks still running.
- Any hook error results in a normal stop.
- Claude Code caps 8 consecutive stop-hook continuations without a tool call; raise via `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP` if needed.
- Later: `--if-success` using `last_assistant_message`.

## Defaults chosen
- Both modes supported (repeat and list); per-project queue; Python stdlib.

## Next steps (as of 2026-12-20)
- Live test: `pip install -e .`, then `baton install` (adds the Stop hook to Claude Code settings; choose the scope first), then queue 3 small tasks and watch them run.
- In that test, confirm Claude treats hook-fed messages like typed ones, and that the `background_tasks` check doesn't hold off when it shouldn't.
- README: add a one-line description for Harvest Home (the site gives none).
- README: check that every listed game was really made with agent-baton.
- Roadmap: bind a queue to one `session_id`, `--if-success`, headless mode.
