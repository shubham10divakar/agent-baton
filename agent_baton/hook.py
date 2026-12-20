"""Claude Code Stop hook: feed the next queued message, or let Claude stop.

Reads the hook event JSON on stdin. Prints {"decision": "block", "reason": msg}
to keep Claude going. Never fails loudly: any error means a normal stop.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Optional

from .store import Queue, append_log

DEFAULT_PREFIX = "[agent-baton] Next queued message from the user:\n\n"


def decide(event: dict) -> Optional[dict]:
    if os.environ.get("AGENT_BATON_DISABLE"):
        return None
    # Claude is only pausing while background work runs; it will stop again later.
    if event.get("background_tasks"):
        return None
    cwd = event.get("cwd") or os.getcwd()
    item = Queue(cwd).pop_next(session_id=event.get("session_id"))
    if item is None:
        return None
    prefix = os.environ.get("AGENT_BATON_PREFIX", DEFAULT_PREFIX)
    return {"decision": "block", "reason": prefix + item["text"]}


def main() -> int:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        event = json.loads(raw) if raw.strip() else {}
        out = decide(event)
        if out:
            sys.stdout.write(json.dumps(out))
            sys.stdout.flush()
    except Exception as e:  # never break the user's session
        try:
            append_log({"event": "hook-error", "error": repr(e)})
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
