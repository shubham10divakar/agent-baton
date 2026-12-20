# Plan: agent-baton — message queue for Claude Code CLI

## Goal
- Queue 5+ messages (or one message N times) and feed them to Claude one by one as each task completes, inside a normal interactive `claude` session.

## Approach (chosen: Stop hook + queue file)
- A Stop hook runs whenever Claude is about to stop.
- If the queue has a message, the hook returns `{"decision":"block","reason":"<msg>"}` so Claude continues with it.
- If the queue is empty or paused, the hook exits 0 and Claude stops normally.
- Alternatives considered: headless loop (`claude -p --continue`), Agent SDK driver. Kept as possible later modes.

## Layout
- `agent_baton/queue.py`: store, file locking, pop next.
- `agent_baton/cli.py`: `baton` command used from a second terminal.
- `agent_baton/hook.py`: Stop hook entry point.
- `install.py`: registers the hook in `.claude/settings.json` (project or user scope).

## CLI (`baton`, short alias `bt`)
- `baton add "msg"`, `baton add -n 5 "continue"`, `baton add -f tasks.txt`.
- `baton list`, `baton clear`, `baton pause`, `baton resume`.

## Queue storage
- One queue per project at `~/.agent-baton/<hash-of-cwd>.json`.
- Optional binding to a specific `session_id`.

## Safety
- Max chained messages per run (no infinite loops).
- Pause flag, checked on every stop.
- File lock so `baton add` and the hook never corrupt the queue.
- Any hook error results in a normal stop.
- Append-only log of what was sent and when.
- Later: `--if-success` to skip the next message when the last turn looks failed.

## Open decisions
- Default mode: repeat one message vs. list of different messages.
- Scope: per-project (default) vs. global queue.
- Language: Python stdlib only (default) vs. Node.
