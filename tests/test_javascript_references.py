"""Tests of the references on JavaScript sample repos: one Python reference per rule."""

import os

import pytest

from tests.helpers import (
    FAKE_TOOL,
    PACKAGE_JSON,
    make_js_repo,
    ref_fails,
    ref_passes,
    ref_skips,
    write,
)

R10 = "test_r10_lint.py"
R15 = "test_r15_release_tag.py"
CHECKS = [R10]
SKIPPED_TAG = "RELEASE_TAG is not set"


def make_repo(tmp_path, mode, extra=None, tools=True):
    """A sample JavaScript repo, with a fake eslint and a fake prettier unless tools is False."""
    return make_js_repo(tmp_path, mode, extra, tools=tools)


# --- every check, clean repo ---------------------------------------------------------------------


@pytest.mark.parametrize("name", CHECKS)
def test_clean_repo_passes_every_check(tmp_path, name):
    repo = make_repo(tmp_path, "git")
    ref_passes(repo, name)


@pytest.mark.parametrize("name", CHECKS)
def test_every_check_runs_from_another_folder(tmp_path, name):
    repo = make_repo(tmp_path, "git")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_passes(repo, name, cwd=elsewhere)


def test_r10_finds_its_fault_from_another_folder(tmp_path):
    repo = make_repo(tmp_path, "git")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_fails(repo, R10, "eslint", cwd=elsewhere, env_extra={"FAKE_FAIL": "eslint"})


# --- R10 -----------------------------------------------------------------------------------------


def log_of(tmp_path):
    path = tmp_path / "log.txt"
    return path.read_text().splitlines() if path.exists() else []


def test_r10_clean_repo_passes_and_runs_both_tools_at_the_repo_top(tmp_path):
    repo = make_repo(tmp_path, "git")
    ref_passes(repo, R10, env_extra={"LOG": str(tmp_path / "log.txt")})
    top = repo.resolve()
    assert sorted(log_of(tmp_path)) == [f"eslint . in {top}", f"prettier --check . in {top}"]


def test_r10_runs_from_the_repo_top_whatever_the_current_folder(tmp_path):
    repo = make_repo(tmp_path, "git")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    env = {"LOG": str(tmp_path / "log.txt")}
    ref_passes(repo, R10, cwd=elsewhere, env_extra=env)
    assert all(line.endswith(f" in {repo.resolve()}") for line in log_of(tmp_path))
    assert len(log_of(tmp_path)) == 2


@pytest.mark.parametrize("tool", ["eslint", "prettier"])
def test_r10_a_finding_fails_and_is_shown(tmp_path, tool):
    repo = make_repo(tmp_path, "git")
    ref_fails(repo, R10, tool, f"FINDING-{tool}", env_extra={"FAKE_FAIL": tool})


def test_r10_a_finding_of_each_tool_is_shown_when_both_fail(tmp_path):
    repo = make_repo(tmp_path, "git")
    ref_fails(repo, R10, "FINDING-eslint", "FINDING-prettier", env_extra={"FAKE_FAIL": "all"})


@pytest.mark.parametrize("tool", ["eslint", "prettier"])
def test_r10_a_missing_tool_fails_and_is_named(tmp_path, tool):
    repo = make_repo(tmp_path, "git")
    (repo / "node_modules" / ".bin" / tool).unlink()
    out = ref_fails(repo, R10, f"R10: {tool} is required and was not found")
    assert "skipped" not in out, out


def test_r10_without_node_modules_fails_for_both_tools(tmp_path):
    repo = make_repo(tmp_path, "git", tools=False)
    ref_fails(
        repo,
        R10,
        "R10: eslint is required and was not found",
        "R10: prettier is required and was not found",
    )


def test_r10_a_tool_on_the_path_is_not_used(tmp_path):
    repo = make_repo(tmp_path, "git", tools=False)
    bindir = tmp_path / "pathbin"
    for name in ("eslint", "prettier"):
        tool = write(bindir, name, FAKE_TOOL)
        tool.chmod(0o755)
    env = {"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "LOG": str(tmp_path / "log.txt")}
    ref_fails(repo, R10, "R10: eslint is required and was not found", env_extra=env)
    assert log_of(tmp_path) == []


# --- R15 -----------------------------------------------------------------------------------------


def test_r15_is_skipped_without_the_tag(tmp_path):
    ref_skips(make_repo(tmp_path, "git"), R15, SKIPPED_TAG)


def test_r15_is_skipped_with_an_empty_tag(tmp_path):
    ref_skips(make_repo(tmp_path, "git"), R15, SKIPPED_TAG, env_extra={"RELEASE_TAG": ""})


def test_r15_is_skipped_without_the_tag_even_when_package_json_is_missing(tmp_path):
    ref_skips(make_repo(tmp_path, "git", {"package.json": None}), R15, SKIPPED_TAG)


@pytest.mark.parametrize(
    "text",
    [
        PACKAGE_JSON,
        '{"version":"1.2.3"}',
        '{\n  "name": "app",\n  "scripts": {"version": "9.9.9"},\n  "version": "1.2.3"\n}\n',
    ],
    ids=["sample", "compact", "nested-key-before"],
)
def test_r15_passes_when_the_tag_matches(tmp_path, text):
    repo = make_repo(tmp_path, "git", {"package.json": text})
    ref_passes(repo, R15, tag="v1.2.3")


@pytest.mark.parametrize("tag", ["v1.2.4", "1.2.3", "v1.2.3 ", "v1.2", "V1.2.3", "vv1.2.3"])
def test_r15_fails_on_a_mismatch(tmp_path, tag):
    repo = make_repo(tmp_path, "git")
    ref_fails(repo, R15, "release tag", "does not match version v1.2.3", tag=tag)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "R15: package.json is not valid JSON"),
        ("not json", "R15: package.json is not valid JSON"),
        ("{}", "R15: package.json has no version"),
        ('{"version": 123}', "R15: package.json has no version"),
        ('{"version": ""}', "R15: package.json has no version"),
        ('{"name": "app"}', "R15: package.json has no version"),
        ("[]", "R15: package.json has no version"),
    ],
    ids=["empty", "not-json", "no-key", "number", "empty-version", "other-key", "array"],
)
def test_r15_a_package_json_without_a_version_fails(tmp_path, text, message):
    repo = make_repo(tmp_path, "git", {"package.json": text})
    ref_fails(repo, R15, message, tag="v1.2.3")


def test_r15_a_missing_package_json_with_a_tag_fails(tmp_path):
    repo = make_repo(tmp_path, "git", {"package.json": None})
    ref_fails(repo, R15, "R15: package.json is missing", tag="v1.2.3")


def test_r15_reads_the_package_json_at_the_repo_top_only(tmp_path):
    repo = make_repo(tmp_path, "git", {"sub/package.json": '{"version": "9.9.9"}\n'})
    ref_fails(repo, R15, "does not match version v1.2.3", tag="v9.9.9")
