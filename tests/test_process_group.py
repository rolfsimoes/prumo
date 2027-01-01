"""Every process a test starts runs in its own group, and the whole group dies at its timeout.

A test that starts a process uses tests/helpers.py `run_group`. A timeout that kills only the
first process leaves its children running; a red test of a program that starts itself again then
grows without end. Each test here starts a fixed, small number of processes, never a loop.
"""

import ast
import os
import pathlib
import subprocess
import time

import pytest

from tests import helpers
from tests.helpers import ROOT, run_group, write

pytestmark = pytest.mark.unit

# Two background sleeps; their pids go to the file named by the first argument.
TWO_SLEEPS = 'sleep 30 & echo $! >> "$1"; sleep 30 & echo $! >> "$1"; wait'


def gone(pid):
    """True when no process has this pid, or it is a zombie that nobody waits for."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    try:
        state = pathlib.Path(f"/proc/{pid}/stat").read_text().split(")")[-1].split()[0]
    except OSError:
        return True
    return state == "Z"


def wait_gone(pids, seconds=3.0):
    """Wait up to `seconds` for every pid to be gone; return the pids still alive."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        alive = [pid for pid in pids if not gone(pid)]
        if not alive:
            return []
        time.sleep(0.05)
    return [pid for pid in pids if not gone(pid)]


def pids_in(path, count, seconds=3.0):
    """The pids written to a file, once it holds `count` of them."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if path.exists():
            pids = [int(x) for x in path.read_text().split()]
            if len(pids) == count:
                return pids
        time.sleep(0.05)
    raise AssertionError(f"{path} did not get {count} pids")


def test_run_group_returns_the_code_and_both_streams():
    code, out, err = run_group(["bash", "-c", "echo out; echo err >&2; exit 3"], timeout=30)
    assert (code, out, err) == (3, "out\n", "err\n")


def test_run_group_passes_the_input():
    code, out, _ = run_group(["cat"], timeout=30, input="a\nb\n")
    assert (code, out) == (0, "a\nb\n")


def test_at_its_timeout_run_group_kills_the_whole_group(tmp_path):
    pidfile = tmp_path / "pids"
    start = time.monotonic()
    code, _, _ = run_group(["bash", "-c", TWO_SLEEPS, "x", str(pidfile)], timeout=1)
    assert code is None
    assert time.monotonic() - start < 15
    pids = pids_in(pidfile, 2)
    assert wait_gone(pids) == [], pids


# One sleep in a session of its own (as prumo's runner starts each reference) and one plain sleep.
OWN_SESSION = 'setsid sleep 30 & echo $! >> "$1"; sleep 30 & echo $! >> "$1"; wait'


def test_at_its_timeout_run_group_also_kills_a_child_with_a_session_of_its_own(tmp_path):
    pidfile = tmp_path / "pids"
    start = time.monotonic()
    code, _, _ = run_group(["bash", "-c", OWN_SESSION, "x", str(pidfile)], timeout=1)
    assert code is None
    assert time.monotonic() - start < 10, "run_group waited for the escaped child"
    pids = pids_in(pidfile, 2)
    assert wait_gone(pids) == [], pids


def test_an_exception_while_waiting_kills_the_whole_group(tmp_path, monkeypatch):
    pidfile = tmp_path / "pids"
    original = subprocess.Popen.communicate
    calls = []

    def interrupted(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            pids_in(pidfile, 2)
            raise KeyboardInterrupt
        return original(self, *args, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "communicate", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run_group(["bash", "-c", TWO_SLEEPS, "x", str(pidfile)], timeout=30)
    monkeypatch.undo()
    pids = pids_in(pidfile, 2)
    assert wait_gone(pids) == [], pids


def test_the_timeout_comes_from_prumo_test_timeout(monkeypatch):
    monkeypatch.setenv("PRUMO_TEST_TIMEOUT", "7.5")
    assert helpers.process_timeout() == 7.5
    monkeypatch.delenv("PRUMO_TEST_TIMEOUT")
    assert helpers.process_timeout() == helpers.PROCESS_TIMEOUT


def test_a_warm_job_past_its_limit_kills_the_server_and_its_job(tmp_path, monkeypatch):
    pidfile = tmp_path / "job.pid"
    test = write(
        tmp_path,
        "slow/test_slow.py",
        f"import os\nimport time\n\n\ndef test_slow():\n"
        f"    open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n    time.sleep(30)\n",
    )
    helpers._stop_server(kill=True)
    env = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
    # A first small job starts and warms the server, so the limit below counts only the job.
    quick = write(tmp_path, "quick/test_quick.py", "def test_quick():\n    pass\n")
    assert helpers._warm_pytest(["-q", "-p", "no:cacheprovider", str(quick)], env, tmp_path)[0] == 0
    monkeypatch.setenv("PRUMO_TEST_TIMEOUT", "3")
    result = helpers._warm_pytest(["-q", "-p", "no:cacheprovider", str(test)], env, tmp_path)
    assert result is not None and result[0] is None, result
    assert "timed out" in result[1]
    assert helpers._servers == []
    assert wait_gone(pids_in(pidfile, 1)) == []


def test_a_launched_prumo_outside_a_tree_stops_with_2(tmp_path):
    installed = tmp_path / "installed"
    for name in ("__init__.py", "__main__.py", "init.py"):
        write(installed, f"prumo/{name}", (ROOT / "prumo" / name).read_text())
    folder = tmp_path / "repo"
    folder.mkdir()
    env = {**os.environ, "PRUMO_LAUNCHED": "1", "PYTHONPATH": str(installed)}
    code, out, err = run_group(
        [helpers.sys.executable, "-m", "prumo", "check", str(folder)],
        timeout=30,
        cwd=installed,
        env=env,
    )
    assert code == 2, (out, err)
    assert "is not a whole prumo tree" in err


# --- no other way to start a process in the tests ---------------------------------------------

STARTS = {
    ("subprocess", "run"),
    ("subprocess", "Popen"),
    ("subprocess", "call"),
    ("subprocess", "check_call"),
    ("subprocess", "check_output"),
    ("subprocess", "getoutput"),
    ("subprocess", "getstatusoutput"),
    ("os", "system"),
    ("os", "popen"),
    ("os", "fork"),
    ("os", "posix_spawn"),
    ("os", "posix_spawnp"),
    ("pty", "spawn"),
    ("asyncio", "create_subprocess_exec"),
    ("asyncio", "create_subprocess_shell"),
}
# os.exec* and os.spawn* in every form.
PREFIXES = {"os": ("exec", "spawn")}
ALLOWED = {
    ("tests/helpers.py", "run_group"),
    ("tests/helpers.py", "_server"),
    # The warm server forks one child per job; it runs in the server's group (see _server).
    ("tests/pytest_server.py", "serve"),
    # It patches Popen.communicate to raise; the process itself goes through run_group.
    ("tests/test_process_group.py", "test_an_exception_while_waiting_kills_the_whole_group"),
    (
        "tests/test_process_group.py",
        "test_an_exception_after_the_command_ended_still_kills_what_it_left",
    ),
}


def is_start(module, name):
    """True when module.name starts a process."""
    return (module, name) in STARTS or name.startswith(PREFIXES.get(module, ("\0",)))


def starts_in(path):
    """(line, function, name) for each use of a way to start a process in a test file.

    A use is a call or a plain reference (`f = subprocess.run`), through any name the module is
    imported as, also as an attribute of another module (`helpers.subprocess.run`), and each
    `from <module> import <name>`. A method of a class, such as `subprocess.Popen.communicate`,
    is not a start. The function is the innermost one that holds the use, or None.
    """
    tree = ast.parse(path.read_text())
    modules = {name: name for name in {m for m, _ in STARTS} | set(PREFIXES)}
    owner_of, parent_of = {}, {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parent_of[child] = node
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in modules.values():
                    modules[alias.asname or alias.name] = alias.name
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for inner in ast.walk(node):
                if inner is not node:
                    owner_of[inner] = node.name  # inner functions come later and win
    found = []
    for node in ast.walk(tree):
        owner = owner_of.get(node)
        if isinstance(node, ast.Attribute) and not isinstance(parent_of.get(node), ast.Attribute):
            base = node.value
            name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", None)
            module = modules.get(name)
            if module and is_start(module, node.attr):
                found.append((node.lineno, owner, f"{module}.{node.attr}"))
        if isinstance(node, ast.ImportFrom) and node.module in modules.values():
            for alias in node.names:
                if is_start(node.module, alias.name):
                    found.append((node.lineno, owner, f"from {node.module} {alias.name}"))
        if isinstance(node, ast.Call):
            found += dynamic_starts(node, owner, modules)
    return found


def dynamic_starts(call, owner, modules):
    """A start written as getattr(module, "name"), __import__("module") or
    importlib.import_module("module"), with the names as text."""
    func, args = call.func, call.args
    texts = [a.value for a in args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
    name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
    if name == "getattr" and len(args) >= 2 and isinstance(args[0], ast.Name) and texts:
        module = modules.get(args[0].id)
        if module and is_start(module, texts[0]):
            return [(call.lineno, owner, f"getattr {module}.{texts[0]}")]
    if name in ("__import__", "import_module") and texts and texts[0] in modules.values():
        label = "__import__" if name == "__import__" else "importlib.import_module"
        return [(call.lineno, owner, f"{label} {texts[0]}")]
    return []


def test_the_guard_sees_aliases_references_and_other_ways(tmp_path):
    text = (
        "import subprocess as sp\nimport os\nfrom tests import helpers\n\n\ndef f():\n"
        "    sp.run(['x'])\n    g = os.execvp\n    helpers.subprocess.Popen(['x'])\n"
        "    os.spawnl(0, 'x')\n    subprocess.Popen.communicate\n"
    )
    names = sorted(name for _, _, name in starts_in(write(tmp_path, "t.py", text)))
    assert names == ["os.execvp", "os.spawnl", "subprocess.Popen", "subprocess.run"], names


def test_no_test_starts_a_process_but_through_run_group():
    bad = []
    for path in sorted([*ROOT.glob("tests/*.py"), *ROOT.glob(".prumo/tests/*.py")]):
        rel = path.relative_to(ROOT).as_posix()
        for line, owner, name in starts_in(path):
            if (rel, owner) not in ALLOWED:
                bad.append(f"{rel}:{line}: {name} in {owner}")
    assert sorted(set(bad)) == [], "\n".join(sorted(set(bad)))


def test_an_exception_after_the_command_ended_still_kills_what_it_left(tmp_path, monkeypatch):
    pidfile = tmp_path / "pids"
    original = subprocess.Popen.communicate

    def ended_then_interrupted(self, *args, **kwargs):
        original(self, *args, **kwargs)
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess.Popen, "communicate", ended_then_interrupted)
    with pytest.raises(KeyboardInterrupt):
        cmd = 'sleep 30 >/dev/null 2>&1 & echo $! >> "$1"'
        run_group(["bash", "-c", cmd, "x", str(pidfile)], timeout=30)
    monkeypatch.undo()
    pids = pids_in(pidfile, 1)
    assert wait_gone(pids) == [], pids


def test_run_group_can_return_bytes():
    code, out, _ = run_group(["printf", "a\\377b"], timeout=30, text=False)
    assert (code, out) == (0, b"a\xffb")


def test_the_guard_sees_a_start_by_getattr_or_by_a_dynamic_import(tmp_path):
    text = (
        "import importlib\nimport subprocess\n\n\ndef f():\n"
        "    getattr(subprocess, 'run')(['x'])\n    __import__('subprocess')\n"
        "    importlib.import_module('subprocess')\n"
    )
    names = sorted(name for _, _, name in starts_in(write(tmp_path, "t.py", text)))
    assert names == [
        "__import__ subprocess",
        "getattr subprocess.run",
        "importlib.import_module subprocess",
    ], names
