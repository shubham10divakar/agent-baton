import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from agent_baton import install as inst
from agent_baton.cli import main as cli
from agent_baton.hook import decide
from agent_baton.store import Queue

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def baton_home(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_BATON_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("AGENT_BATON_DISABLE", raising=False)
    monkeypatch.delenv("AGENT_BATON_PREFIX", raising=False)
    return tmp_path / "home"


@pytest.fixture
def proj(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    return p


def test_fifo_and_front(proj):
    q = Queue(proj)
    q.add(["a", "b"])
    q.add(["z"], front=True)
    assert [q.pop_next()["text"] for _ in range(3)] == ["z", "a", "b"]
    assert q.pop_next() is None


def test_projects_are_isolated(tmp_path):
    (tmp_path / "p1").mkdir(); (tmp_path / "p2").mkdir()
    Queue(tmp_path / "p1").add(["x"])
    assert Queue(tmp_path / "p2").pop_next() is None
    assert Queue(tmp_path / "p1").pop_next()["text"] == "x"


def test_pause_resume(proj):
    q = Queue(proj)
    q.add(["a"])
    q.set_paused(True, "manual")
    assert q.pop_next() is None
    q.set_paused(False)
    assert q.pop_next()["text"] == "a"


def test_max_chain_autopauses_and_resets_on_stop(proj):
    q = Queue(proj)
    q.set_max_chain(2)
    q.add(["1", "2", "3"])
    assert q.pop_next()["text"] == "1"
    assert q.pop_next()["text"] == "2"
    assert q.pop_next() is None
    d = q.read()
    assert d["paused"] and "max_chain" in d["paused_reason"]
    q.set_paused(False)
    assert q.pop_next()["text"] == "3"
    assert q.pop_next() is None  # empty -> normal stop resets chain
    assert q.read()["chain"] == 0


def test_concurrent_pops_never_duplicate(proj):
    q = Queue(proj)
    q.add([str(i) for i in range(50)])
    got, lock = [], threading.Lock()

    def worker():
        while (it := Queue(proj).pop_next()) is not None:
            with lock:
                got.append(it["text"])

    ts = [threading.Thread(target=worker) for _ in range(4)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert sorted(got, key=int) == [str(i) for i in range(50)]


def test_decide(proj, monkeypatch):
    assert decide({"cwd": str(proj)}) is None
    Queue(proj).add(["do X"])
    assert decide({"cwd": str(proj), "background_tasks": [{"id": 1}]}) is None
    out = decide({"cwd": str(proj), "session_id": "s1"})
    assert out["decision"] == "block" and out["reason"].endswith("do X")
    Queue(proj).add(["y"])
    monkeypatch.setenv("AGENT_BATON_DISABLE", "1")
    assert decide({"cwd": str(proj)}) is None


def _run_hook(stdin: str, env_home: Path):
    import os
    env = {**os.environ, "AGENT_BATON_HOME": str(env_home), "PYTHONPATH": str(ROOT)}
    return subprocess.run([sys.executable, "-m", "agent_baton.hook"], input=stdin.encode(),
                          capture_output=True, env=env, timeout=30)


def test_hook_process(proj, baton_home):
    r = _run_hook(json.dumps({"cwd": str(proj)}), baton_home)
    assert r.returncode == 0 and r.stdout == b""
    Queue(proj).add(["continue ✓"])
    r = _run_hook(json.dumps({"cwd": str(proj), "hook_event_name": "Stop"}), baton_home)
    out = json.loads(r.stdout)
    assert out["decision"] == "block" and out["reason"].endswith("continue ✓")
    r = _run_hook("not json", baton_home)
    assert r.returncode == 0 and r.stdout == b""


def test_cli_add_repeat_and_file(proj, tmp_path, capsys):
    f = tmp_path / "tasks.txt"
    f.write_text("# comment\nfirst\n\nsecond\n", encoding="utf-8")
    assert cli(["-C", str(proj), "add", "-n", "3", "continue"]) == 0
    assert cli(["-C", str(proj), "add", "-f", str(f)]) == 0
    texts = [i["text"] for i in Queue(proj).read()["items"]]
    assert texts == ["continue"] * 3 + ["first", "second"]
    assert cli(["-C", str(proj), "add"]) == 2


def test_install_roundtrip(tmp_path):
    path = tmp_path / ".claude" / "settings.json"
    path.parent.mkdir()
    other = {"type": "command", "command": "echo hi"}
    path.write_text(json.dumps({"model": "x", "hooks": {"Stop": [{"hooks": [other]}]}}))
    inst.install(path, "py -m agent_baton.hook")
    inst.install(path, "py -m agent_baton.hook")  # idempotent
    d = json.loads(path.read_text())
    cmds = [h["command"] for g in d["hooks"]["Stop"] for h in g["hooks"]]
    assert cmds == ["echo hi", "py -m agent_baton.hook"]
    assert inst.uninstall(path)
    d = json.loads(path.read_text())
    assert d == {"model": "x", "hooks": {"Stop": [{"hooks": [other]}]}}
    assert not inst.uninstall(path)
