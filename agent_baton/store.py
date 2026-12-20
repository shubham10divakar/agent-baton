"""Per-project message queue stored as JSON, guarded by a lock file."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, List, Optional

DEFAULT_MAX_CHAIN = 100
LOCK_TIMEOUT = 5.0
STALE_LOCK_SECONDS = 30.0


class LockTimeout(RuntimeError):
    pass


def home() -> Path:
    env = os.environ.get("AGENT_BATON_HOME")
    return Path(env) if env else Path.home() / ".agent-baton"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_cwd(cwd: str | os.PathLike) -> str:
    return os.path.normcase(os.path.realpath(os.fspath(cwd)))


def project_key(cwd: str | os.PathLike) -> str:
    return hashlib.sha256(normalize_cwd(cwd).encode("utf-8")).hexdigest()[:16]


@contextlib.contextmanager
def file_lock(target: Path, timeout: float = LOCK_TIMEOUT) -> Iterator[None]:
    """Exclusive lock via atomic creation of `<target>.lock`. Works on all OSes."""
    lock = target.with_name(target.name + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > STALE_LOCK_SECONDS:
                    lock.unlink()
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > deadline:
                raise LockTimeout(f"could not lock {lock}")
            time.sleep(0.02)
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            lock.unlink()


def append_log(entry: dict) -> None:
    path = home() / "log.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": now(), **entry}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


class Queue:
    def __init__(self, cwd: str | os.PathLike):
        self.cwd = os.path.realpath(os.fspath(cwd))
        self.path = home() / "queues" / f"{project_key(self.cwd)}.json"

    # ---- low level -------------------------------------------------------
    def _empty(self) -> dict:
        return {
            "version": 1,
            "cwd": self.cwd,
            "paused": False,
            "paused_reason": None,
            "max_chain": DEFAULT_MAX_CHAIN,
            "chain": 0,
            "items": [],
        }

    def _load(self) -> dict:
        data = self._empty()
        try:
            data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        return data

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    @contextlib.contextmanager
    def edit(self) -> Iterator[dict]:
        with file_lock(self.path):
            data = self._load()
            yield data
            self._save(data)

    def read(self) -> dict:
        with file_lock(self.path):
            return self._load()

    # ---- operations ------------------------------------------------------
    def add(self, texts: List[str], front: bool = False) -> List[dict]:
        new = [{"id": uuid.uuid4().hex[:8], "text": t, "added_at": now()} for t in texts]
        with self.edit() as d:
            d["items"] = new + d["items"] if front else d["items"] + new
        return new

    def remove(self, item_id: str) -> bool:
        with self.edit() as d:
            before = len(d["items"])
            d["items"] = [i for i in d["items"] if not i["id"].startswith(item_id)]
            return len(d["items"]) != before

    def clear(self) -> int:
        with self.edit() as d:
            n = len(d["items"])
            d["items"] = []
            d["chain"] = 0
            return n

    def set_paused(self, paused: bool, reason: Optional[str] = None) -> None:
        with self.edit() as d:
            d["paused"] = paused
            d["paused_reason"] = reason if paused else None
            if not paused:
                d["chain"] = 0

    def set_max_chain(self, n: int) -> None:
        with self.edit() as d:
            d["max_chain"] = n

    def pop_next(self, session_id: Optional[str] = None) -> Optional[dict]:
        """Take the next message for the hook, or None if Claude should stop.

        `chain` counts consecutive auto-fed messages; it resets whenever
        Claude is allowed to stop normally.
        """
        with self.edit() as d:
            if d["paused"] or not d["items"]:
                d["chain"] = 0
                return None
            if d["chain"] >= d["max_chain"]:
                d["paused"] = True
                d["paused_reason"] = f"max_chain ({d['max_chain']}) reached"
                d["chain"] = 0
                append_log({"event": "auto-paused", "cwd": self.cwd,
                            "session_id": session_id, "reason": d["paused_reason"]})
                return None
            item = d["items"].pop(0)
            d["chain"] += 1
        append_log({"event": "sent", "cwd": self.cwd, "session_id": session_id,
                    "id": item["id"], "text": item["text"]})
        return item
