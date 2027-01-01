"""R10 for python when the Python that runs prumo has no ruff module: the ruff on PATH runs.

A launcher installed with pipx runs in its own environment, where ruff is not a module; the
builder's ruff is then a command on PATH, as shellcheck, eslint and lintr are for the other
languages. Each test hides the ruff module with a stand-in package and puts a stand-in command
on PATH.
"""

import os

import pytest

from tests.helpers import ref_fails, ref_passes, write
from tests.runner_helpers import decl, make_sample

pytestmark = pytest.mark.unit

REF = "test_r10_lint.py"


def no_ruff_module(tmp_path):
    """A folder for PYTHONPATH whose package `ruff` cannot be imported."""
    folder = tmp_path / "shadow"
    write(folder, "ruff/__init__.py", "raise ImportError('no ruff module here')\n")
    return folder


def ruff_command(tmp_path, code):
    """A folder for PATH with a `ruff` command that logs its arguments and exits with `code`."""
    folder = tmp_path / "bin"
    log = tmp_path / "ruff.log"
    body = f'#!/bin/sh\necho "$*" >> "{log}"\necho ruff-said-{code}\nexit {code}\n'
    write(folder, "ruff", body).chmod(0o755)
    return folder, log


def env(tmp_path, code):
    folder, log = ruff_command(tmp_path, code)
    extra = {
        "PYTHONPATH": str(no_ruff_module(tmp_path)),
        "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}",
    }
    return extra, log


def test_without_the_module_r10_runs_the_ruff_on_path(tmp_path):
    repo = make_sample(tmp_path, language="python", toml=decl("python"))
    extra, log = env(tmp_path, 0)
    ref_passes(repo, REF, env_extra=extra)
    assert log.read_text().splitlines() == ["check .", "format --check ."]


def test_without_the_module_a_failing_ruff_on_path_fails_r10(tmp_path):
    repo = make_sample(tmp_path, language="python", toml=decl("python"))
    extra, _ = env(tmp_path, 1)
    ref_fails(repo, REF, "R10: ruff check .: failed", "ruff-said-1", env_extra=extra)


def test_without_the_module_and_without_a_command_r10_says_ruff_is_missing(tmp_path):
    repo = make_sample(tmp_path, language="python", toml=decl("python"))
    empty = tmp_path / "empty"
    empty.mkdir()
    extra = {"PYTHONPATH": str(no_ruff_module(tmp_path)), "PATH": str(empty)}
    ref_fails(repo, REF, "R10: ruff is required", env_extra=extra)
