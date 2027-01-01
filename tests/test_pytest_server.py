"""The warm pytest server of tests/helpers.py gives the same result as a cold pytest run."""

import os
import pathlib
import signal
import sys
import time

import pytest

from tests import helpers
from tests.helpers import run_group, run_pytest, serves, write

FLAGS = ["-q", "-rs", "-p", "no:cacheprovider"]


def env_of(**extra):
    """A copy of this environment with more variables, without the pytest settings of the caller."""
    left_out = ("PYTEST_ADDOPTS", "PYTEST_PLUGINS")
    return {**{k: v for k, v in os.environ.items() if k not in left_out}, **extra}


def cold(args, env, cwd):
    """The plain run: a new python process."""
    code, out, err = run_group([sys.executable, "-m", "pytest", *args], cwd=cwd, env=env)
    return code, out + err


def sample(tmp_path, name, text):
    """A test file under tmp_path; return its path."""
    return str(write(tmp_path, name, text))


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ("def test_a():\n    assert True\n", 0),
        ("def test_a():\n    assert [1] == [2]\n", 1),
        ("import pytest\n\n\ndef test_a():\n    pytest.skip('because of reasons')\n", 0),
    ],
)
def test_warm_equals_cold(tmp_path, body, code):
    path = sample(tmp_path, "test_one.py", body)
    env = env_of()
    assert serves(env)
    warm_code, warm_out = run_pytest([*FLAGS, path], env, tmp_path)
    cold_code, cold_out = cold([*FLAGS, path], env, tmp_path)
    assert warm_code == cold_code == code
    assert ("because of reasons" in warm_out) == ("because of reasons" in cold_out)


def test_the_server_runs_the_job_and_not_the_plain_fallback(tmp_path):
    # run_pytest falls back to a plain run when the server fails: the suite would only get slow.
    body = "import os\n\n\ndef test_a():\n    open('parent', 'w').write(str(os.getppid()))\n"
    code, out = run_pytest([*FLAGS, sample(tmp_path, "test_one.py", body)], env_of(), tmp_path)
    assert code == 0, out
    assert (tmp_path / "parent").read_text() not in ("", str(os.getpid()))


def test_missing_file_exits_4(tmp_path):
    args = [*FLAGS, str(tmp_path / "test_none.py")]
    assert serves(env_of())
    assert run_pytest(args, env_of(), tmp_path)[0] == 4
    assert cold(args, env_of(), tmp_path)[0] == 4


def test_runs_do_not_see_each_other(tmp_path):
    body = (
        "import os, sys\n\n\ndef test_a():\n"
        "    assert os.environ.get('FIRST') == os.environ.get('EXPECT_FIRST')\n"
        "    assert os.getcwd() == os.environ['WHERE']\n"
        "    assert sys.path[0] == os.environ['WHERE']\n"
    )
    clean = (
        "    assert not [m for m in sys.modules if m.startswith('probe_')]\n"
        "    assert not [p for p in sys.path if p.endswith('one')]\n"
    )
    one = tmp_path / "one"
    two = tmp_path / "two"
    write(one, "probe_one.py", "X = 1\n")
    write(one, "test_probe.py", "import probe_one\n" + body)
    write(two, "test_probe.py", body + clean)
    assert serves(env_of())
    env1 = env_of(FIRST="yes", EXPECT_FIRST="yes", WHERE=str(one))
    env2 = env_of(WHERE=str(two))
    env2.pop("FIRST", None)
    assert run_pytest(["-q", "-p", "no:cacheprovider", "test_probe.py"], env1, one)[0] == 0
    code, out = run_pytest(["-q", "-p", "no:cacheprovider", "test_probe.py"], env2, two)
    assert code == 0, out


def test_a_signal_gives_a_failure_and_the_next_run_works(tmp_path):
    kill = "import os, signal\n\n\ndef test_a():\n    os.kill(os.getpid(), signal.SIGKILL)\n"
    ok = "def test_a():\n    assert True\n"
    assert serves(env_of())
    code, _ = run_pytest([*FLAGS, sample(tmp_path, "test_kill.py", kill)], env_of(), tmp_path)
    assert code != 0
    code, out = run_pytest([*FLAGS, sample(tmp_path, "test_ok.py", ok)], env_of(), tmp_path)
    assert code == 0, out


def test_a_dead_server_falls_back_and_the_next_run_is_warm_again(tmp_path):
    path = sample(tmp_path, "test_ok.py", "def test_a():\n    assert True\n")
    assert run_pytest([*FLAGS, path], env_of(), tmp_path)[0] == 0
    dead = helpers._servers[0]
    dead.kill()
    dead.wait()
    code, out = run_pytest([*FLAGS, path], env_of(), tmp_path)
    assert code == 0, out
    assert run_pytest([*FLAGS, path], env_of(), tmp_path)[0] == 0
    assert helpers._servers and helpers._servers[0] is not dead


def test_an_interrupted_job_leaves_no_answer_for_the_next_one(tmp_path):
    # The job says when it runs, and goes on only when the file go appears; no fixed time.
    body = (
        "import os\nimport time\n\n\ndef test_a():\n"
        "    open('started', 'w').write(str(os.getpid()))\n"
        "    for _ in range(600):\n        if os.path.exists('go'):\n            break\n"
        "        time.sleep(0.05)\n    open('late', 'w').close()\n"
    )
    slow = sample(tmp_path, "test_slow.py", body)
    bad = sample(tmp_path, "test_bad.py", "def test_a():\n    assert False\n")

    def stop(*_):
        if (tmp_path / "started").exists():
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise KeyboardInterrupt

    before = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, 0.1, 0.1)
    try:
        with pytest.raises(KeyboardInterrupt):
            run_pytest([*FLAGS, slow], env_of(), tmp_path)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
    assert run_pytest([*FLAGS, bad], env_of(), tmp_path)[0] == 1
    # The job is gone, so it cannot go on: no fixed wait decides it.
    job = int((tmp_path / "started").read_text())
    assert gone_within(job, 30), f"the interrupted job {job} still runs"
    (tmp_path / "go").touch()
    assert not (tmp_path / "late").exists(), "the interrupted job went on"


def gone_within(pid, seconds):
    """True when the process ends (or is a zombie) within `seconds`."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            state = pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            return True
        if state == "Z":
            return True
        time.sleep(0.05)
    return False


def test_pythonpath_falls_back_to_a_plain_run(tmp_path):
    body = "import os\n\n\ndef test_a():\n    assert os.environ['PYTHONPATH'].endswith('hide')\n"
    path = sample(tmp_path, "test_path.py", body)
    env = env_of(PYTHONPATH=str(tmp_path / "hide"))
    assert not serves(env)
    assert run_pytest([*FLAGS, path], env, tmp_path)[0] == 0
