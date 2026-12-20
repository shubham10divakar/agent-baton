"""`baton` command: manage the message queue from a second terminal."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import List

from . import __version__, install as inst
from .store import Queue, home


def _read_lines(src: str) -> List[str]:
    text = sys.stdin.read() if src == "-" else Path(src).read_text(encoding="utf-8")
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def _short(text: str, width: int = 70) -> str:
    one = " ".join(text.split())
    return one if len(one) <= width else one[: width - 1] + "…"


def cmd_add(q: Queue, a) -> int:
    texts: List[str] = []
    if a.file:
        texts += _read_lines(a.file)
    if a.message:
        texts += [" ".join(a.message)] * a.n
    if not texts:
        print("nothing to add: give a message or -f FILE", file=sys.stderr)
        return 2
    added = q.add(texts, front=a.front)
    total = len(q.read()["items"])
    print(f"added {len(added)} message(s); {total} queued")
    return 0


def cmd_list(q: Queue, a) -> int:
    d = q.read()
    state = f"PAUSED ({d['paused_reason'] or 'manual'})" if d["paused"] else "active"
    print(f"{len(d['items'])} queued · {state} · {d['cwd']}")
    for i, it in enumerate(d["items"], 1):
        print(f"{i:>3}. [{it['id']}] {_short(it['text'])}")
    return 0


def cmd_status(q: Queue, a) -> int:
    d = q.read()
    print(json.dumps({k: d[k] for k in ("cwd", "paused", "paused_reason", "chain", "max_chain")}
                     | {"queued": len(d["items"]), "file": str(q.path)}, indent=2))
    return 0


def cmd_remove(q: Queue, a) -> int:
    ok = q.remove(a.id)
    print("removed" if ok else f"no item with id {a.id}")
    return 0 if ok else 1


def cmd_clear(q: Queue, a) -> int:
    print(f"cleared {q.clear()} message(s)")
    return 0


def cmd_pause(q: Queue, a) -> int:
    q.set_paused(True, "manual")
    print("paused: Claude will stop normally after its current task")
    return 0


def cmd_resume(q: Queue, a) -> int:
    q.set_paused(False)
    print("resumed: queued messages will be fed when Claude next stops")
    return 0


def cmd_limit(q: Queue, a) -> int:
    q.set_max_chain(a.n)
    print(f"max consecutive auto-fed messages: {a.n}")
    return 0


def cmd_log(q: Queue, a) -> int:
    path = home() / "log.jsonl"
    if not path.exists():
        print("no log yet")
        return 0
    lines = path.read_text(encoding="utf-8").splitlines()
    for ln in lines[-a.n:]:
        e = json.loads(ln)
        print(f"{e['ts']}  {e['event']:<12} {_short(e.get('text') or e.get('reason') or e.get('error') or '', 60)}")
    return 0


def cmd_install(q: Queue, a) -> int:
    path = inst.settings_path(a.scope, Path(q.cwd))
    inst.install(path)
    print(f"Stop hook installed in {path}\n  command: {inst.hook_command()}")
    print("Restart Claude Code (or open /hooks) for it to take effect.")
    return 0


def cmd_uninstall(q: Queue, a) -> int:
    path = inst.settings_path(a.scope, Path(q.cwd))
    print(f"removed from {path}" if inst.uninstall(path) else f"not installed in {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="baton", description="Queue messages for Claude Code.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-C", "--cwd", default=os.getcwd(), help="project folder (default: current)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("add", help="queue message(s)")
    s.add_argument("message", nargs="*")
    s.add_argument("-n", type=int, default=1, help="repeat the message N times")
    s.add_argument("-f", "--file", help="one message per line ('-' for stdin; '#' lines skipped)")
    s.add_argument("--front", action="store_true", help="put at the head of the queue")
    s.set_defaults(fn=cmd_add)

    for name, fn, hlp in [("list", cmd_list, "show queued messages"),
                          ("ls", cmd_list, "alias of list"),
                          ("status", cmd_status, "show queue state"),
                          ("clear", cmd_clear, "drop all queued messages"),
                          ("pause", cmd_pause, "stop feeding messages"),
                          ("resume", cmd_resume, "resume feeding messages")]:
        sub.add_parser(name, help=hlp).set_defaults(fn=fn)

    s = sub.add_parser("remove", aliases=["rm"], help="remove one message by id (prefix ok)")
    s.add_argument("id")
    s.set_defaults(fn=cmd_remove)

    s = sub.add_parser("limit", help="max consecutive auto-fed messages before auto-pause")
    s.add_argument("n", type=int)
    s.set_defaults(fn=cmd_limit)

    s = sub.add_parser("log", help="show recent activity")
    s.add_argument("-n", type=int, default=20)
    s.set_defaults(fn=cmd_log)

    for name, fn in [("install", cmd_install), ("uninstall", cmd_uninstall)]:
        s = sub.add_parser(name, help=f"{name} the Claude Code Stop hook")
        s.add_argument("--scope", choices=inst.SCOPES, default="user")
        s.set_defaults(fn=fn)
    return p


def main(argv: List[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    if getattr(a, "n", 1) is not None and a.cmd in ("add", "limit") and a.n < 1:
        print("n must be >= 1", file=sys.stderr)
        return 2
    return a.fn(Queue(a.cwd), a)


if __name__ == "__main__":
    sys.exit(main())
