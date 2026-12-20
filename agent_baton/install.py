"""Register / unregister the Stop hook in a Claude Code settings.json."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

MARKER = "agent_baton.hook"
SCOPES = ("user", "project", "local")


def settings_path(scope: str, cwd: Path) -> Path:
    if scope == "user":
        return Path.home() / ".claude" / "settings.json"
    if scope == "project":
        return cwd / ".claude" / "settings.json"
    if scope == "local":
        return cwd / ".claude" / "settings.local.json"
    raise ValueError(f"unknown scope {scope!r}")


def hook_command(python: str | None = None) -> str:
    exe = Path(python or sys.executable).as_posix()
    if " " in exe:
        exe = f'"{exe}"'
    return f"{exe} -m {MARKER}"


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8").strip()
    return json.loads(text) if text else {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _strip_ours(groups: list) -> list:
    kept = []
    for g in groups:
        handlers = [h for h in g.get("hooks", []) if MARKER not in str(h.get("command", ""))]
        if handlers:
            kept.append({**g, "hooks": handlers})
    return kept


def install(path: Path, command: str | None = None) -> None:
    data = _load(path)
    hooks = data.setdefault("hooks", {})
    stop = _strip_ours(hooks.get("Stop", []))
    stop.append({"hooks": [{"type": "command", "command": command or hook_command(), "timeout": 30}]})
    hooks["Stop"] = stop
    _write(path, data)


def uninstall(path: Path) -> bool:
    data = _load(path)
    hooks = data.get("hooks", {})
    before = hooks.get("Stop", [])
    after = _strip_ours(before)
    if after == before:
        return False
    if after:
        hooks["Stop"] = after
    else:
        hooks.pop("Stop", None)
    if not hooks:
        data.pop("hooks", None)
    _write(path, data)
    return True
