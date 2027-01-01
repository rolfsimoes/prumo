# prumo R18: the private tests of the repo run and pass.
"""The repo's own tests of its private files, in .prumo/tests/, run from the repo top and pass.

prumo runs them by the language of the repo: python with pytest on the folder; bash, javascript
and r one file at a time, each file named test_* with the extension of the language. A repo with
no such file passes.
"""

import os
import subprocess
import sys

import pytest
from files import ROOT, language

pytestmark = pytest.mark.unit

FOLDER = ".prumo/tests"
# For each language: the patterns of a private test file, and the command that runs one file.
BY_FILE = {
    "bash": (("test_*.sh",), ["bash"]),
    "javascript": (("test_*.js", "test_*.mjs", "test_*.cjs"), ["node", "--test"]),
    "r": (("test_*.R",), ["Rscript"]),
}
# The variables of prumo's run are left out, so a private test sees the repo as a plain run does.
LEFT_OUT = ("RELEASE_TAG", "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "PYTHONDONTWRITEBYTECODE")
LEFT_OUT_PREFIX = "PRUMO_"


def run(cmd):
    """Run a command at the repo top; return (exit code, output)."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in LEFT_OUT and not k.startswith(LEFT_OUT_PREFIX)
    }
    try:
        done = subprocess.run(
            cmd, cwd=ROOT, env=env, capture_output=True, text=True, errors="replace", check=False
        )
    except OSError as error:
        return 127, f"cannot run {cmd[0]}: {error.strerror or error}"
    return done.returncode, done.stdout + done.stderr


def runs():
    """(name, command) for each run of the private tests of the repo."""
    folder = ROOT / FOLDER
    if not folder.is_dir():
        return []
    lang = language()
    if lang == "python":
        found = [p for p in folder.rglob("test_*.py") if p.is_file()]
        return [
            (FOLDER, [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", FOLDER])
        ] * bool(found)
    patterns, command = BY_FILE.get(lang, ((), []))
    files = sorted({p for pattern in patterns for p in folder.glob(pattern) if p.is_file()})
    return [(f"{FOLDER}/{p.name}", [*command, f"{FOLDER}/{p.name}"]) for p in files]


def test_the_private_tests_pass():
    failed = []
    for name, cmd in runs():
        code, output = run(cmd)
        if code != 0:
            failed.append(f"R18: {name} failed (exit {code})\n{output.rstrip()}")
    if failed:
        pytest.fail("\n".join(failed), pytrace=False)
