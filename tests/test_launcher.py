"""Tests of the commands as a builder runs them: the folder is optional, `prumo rule RNN` prints a
rule, and the installed package is a launcher that fetches the prumo of the repo's tag.

The launcher tests use a local git repo as the mirror (PRUMO_MIRROR) and a folder of the test as
the cache (XDG_CACHE_HOME), so no test reaches the network.
"""

import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

from tests.helpers import ROOT, git, prumo_copy, run_check_in_err, run_group, version, write
from tests.runner_helpers import light_catalog_text, make_sample, run_prumo, tagged, workflow

pytestmark = pytest.mark.unit

FIELDS = ("Rule: ", "Why: ", "Fix: ")


def rules_md_section(rid, root=ROOT):
    """The lines of a rule's section in RULES.md, the heading first."""
    text = (root / "RULES.md").read_text()
    body = next(s for s in re.split(r"^## ", text, flags=re.M)[1:] if s.startswith(rid + " "))
    return ("## " + body).splitlines()


FIELD = re.compile(r"[A-Z][a-z]+( [a-z]+)?: ")


def expected_rule_lines(rid, root=ROOT):
    """What `prumo rule RID` prints: the heading without its marks, then Rule, Why and Fix, each
    with the indented lines that go on under it."""
    lines = rules_md_section(rid, root)
    found, keep = [lines[0][3:]], False
    for line in lines[1:]:
        if FIELD.match(line):
            keep = line.startswith(FIELDS)
        elif not line.strip():
            keep = False
        if keep:
            found.append(line)
    return found


def run_from(folder, *args, env_extra=None):
    """Run `python3 -m prumo ARGS` in FOLDER, with prumo's tree on the path."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PRUMO_", "RELEASE_TAG"))}
    env["PYTHONPATH"] = str(ROOT)
    env.update(env_extra or {})
    code, out, err = run_group([sys.executable, "-m", "prumo", *args], cwd=folder, env=env)
    return code, out.splitlines(), err


# --- the folder is optional ----------------------------------------------------------------------


def test_check_without_a_folder_checks_the_current_folder(tmp_path):
    repo = make_sample(tmp_path)
    code, out, err = run_from(repo, "check")
    assert code == 0, (out, err)
    assert out == run_prumo(repo)[1], (out, err)


# --- prumo rule -----------------------------------------------------------------------------------


@pytest.mark.parametrize("rid", ["R07", "R08", "R18"])
def test_rule_prints_the_title_rule_why_and_fix_of_rules_md(rid):
    code, out, err = run_check_in_err(ROOT, "rule", rid)
    assert code == 0, err
    assert out == expected_rule_lines(rid)
    assert [ln[:5] for ln in out[1:]] == ["Rule:", "Why: ", "Fix: "]


def test_rule_keeps_the_indented_lines_that_go_on_under_a_field():
    code, out, err = run_check_in_err(ROOT, "rule", "R16")
    assert code == 0, err
    assert out == expected_rule_lines("R16")
    assert len([ln for ln in out if ln.startswith("  - ")]) == 3, out


def test_rule_takes_a_folder_too(tmp_path):
    repo = make_sample(tmp_path)
    code, out, err = run_check_in_err(ROOT, "rule", "R08", repo)
    assert code == 0, err
    assert out == expected_rule_lines("R08")


@pytest.mark.parametrize("rid", ["R99", "R00"])
def test_rule_of_an_unknown_id_is_an_error(rid):
    code, out, err = run_check_in_err(ROOT, "rule", rid)
    assert code == 2
    assert out == []
    assert err.splitlines() == [f"prumo: {rid}: no such rule"]


@pytest.mark.parametrize(
    "args", [["rule"], ["rule", "r08"], ["rule", "R8"], ["rule", "R08", "x", "y"]]
)
def test_a_wrong_rule_call_prints_the_usage(args):
    code, out, err = run_check_in_err(ROOT, *args)
    assert code == 2
    assert "prumo rule RNN [DIR]" in err


# --- the launcher ---------------------------------------------------------------------------------


@pytest.fixture
def installed(tmp_path):
    """A folder that holds only the prumo package, as pip installs it: no catalog, no references."""
    folder = tmp_path / "installed"
    shutil.copytree(ROOT / "prumo", folder / "prumo", ignore=shutil.ignore_patterns("__pycache__"))
    return folder


@pytest.fixture
def mirror(tmp_path):
    """A git repo that serves a prumo tree at the tag of prumo's version, as the public mirror."""
    tree = prumo_copy(tmp_path / "mirror-src", rules_toml=light_catalog_text())
    shutil.copyfile(ROOT / "RULES.md", tree / "RULES.md")
    shutil.copytree(ROOT / "templates", tree / "templates")
    git(tree, "init", "-q")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "release")
    git(tree, "tag", f"v{version()}")
    return tree


def launcher_env(tmp_path, mirror):
    return {"PRUMO_MIRROR": mirror.as_uri(), "XDG_CACHE_HOME": str(tmp_path / "cache")}


def pinned_sample(tmp_path, tag=None):
    """A sample repo whose prumo.yml pins the prumo action at a tag."""
    repo = make_sample(tmp_path)
    workflow(repo, "prumo.yml", tagged(tag or f"v{version()}"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "caller")
    return repo


def test_outside_a_clone_check_runs_the_prumo_of_the_repo_tag(tmp_path, installed, mirror):
    repo = pinned_sample(tmp_path)
    env = launcher_env(tmp_path, mirror)
    code, out, err = run_check_in_err(installed, "check", repo, env_extra=env)
    assert code == 0, (out, err)
    assert out == run_prumo(repo, prumo=mirror)[1], (out, err)
    assert (tmp_path / "cache" / "prumo" / f"v{version()}" / "rules.toml").is_file()


def test_a_second_run_uses_the_cache_and_does_not_fetch_again(tmp_path, installed, mirror):
    repo = pinned_sample(tmp_path)
    env = launcher_env(tmp_path, mirror)
    assert run_check_in_err(installed, "check", repo, env_extra=env)[0] == 0
    shutil.rmtree(mirror)
    code, out, err = run_check_in_err(installed, "check", repo, env_extra=env)
    assert code == 0, (out, err)


def test_outside_a_clone_rule_prints_the_rule_of_the_repo_tag(tmp_path, installed, mirror):
    repo = pinned_sample(tmp_path)
    env = launcher_env(tmp_path, mirror)
    code, out, err = run_check_in_err(installed, "rule", "R08", repo, env_extra=env)
    assert code == 0, (out, err)
    assert out == expected_rule_lines("R08", mirror)


def test_outside_a_clone_rule_reads_the_rules_of_the_tag_with_no_child(tmp_path, installed, mirror):
    # An old tag has no `rule` command: the launcher reads RULES.md of the fetched tree itself.
    (mirror / "prumo" / "__main__.py").write_text("raise SystemExit(3)\n")
    git(mirror, "commit", "-q", "-am", "a tree whose runner cannot run")
    git(mirror, "tag", "-f", f"v{version()}")
    repo = pinned_sample(tmp_path)
    env = launcher_env(tmp_path, mirror)
    code, out, err = run_check_in_err(installed, "rule", "R08", repo, env_extra=env)
    assert code == 0, (out, err)
    assert out == expected_rule_lines("R08", mirror)


def test_a_repo_without_a_pinned_tag_is_an_error_that_says_where_the_tag_goes(tmp_path, installed):
    repo = make_sample(tmp_path)
    env = {"PRUMO_MIRROR": (tmp_path / "none").as_uri(), "XDG_CACHE_HOME": str(tmp_path / "c")}
    code, out, err = run_check_in_err(installed, "check", repo, env_extra=env)
    assert code == 2, (out, err)
    assert out == []
    assert err.startswith("prumo: "), err
    assert ".github/workflows/prumo.yml" in err, err
    assert "Traceback" not in err


def test_a_tag_that_cannot_be_fetched_is_an_error_and_leaves_no_cache(tmp_path, installed, mirror):
    repo = pinned_sample(tmp_path, tag="v9.9.9")
    env = launcher_env(tmp_path, mirror)
    code, out, err = run_check_in_err(installed, "check", repo, env_extra=env)
    assert code == 2, (out, err)
    assert out == []
    assert "cannot fetch v9.9.9" in err, err
    assert "not found" in err.lower(), err
    assert "fatal" in err, err
    assert "Traceback" not in err
    cache = tmp_path / "cache" / "prumo"
    assert not cache.exists() or list(cache.iterdir()) == [], list(cache.iterdir())


def test_a_missing_mirror_names_the_fatal_line_of_git(tmp_path, installed):
    repo = pinned_sample(tmp_path)
    env = {"PRUMO_MIRROR": (tmp_path / "no-mirror").as_uri(), "XDG_CACHE_HOME": str(tmp_path / "c")}
    code, out, err = run_check_in_err(installed, "check", repo, env_extra=env)
    assert code == 2, (out, err)
    line = err.strip().splitlines()[-1]
    assert line.startswith("prumo: cannot fetch"), err
    assert ": fatal: " in line, err


def test_the_launcher_passes_the_flags_and_the_exit_code(tmp_path, installed, mirror):
    repo = pinned_sample(tmp_path)
    write(repo, ".prumo.toml", (repo / ".prumo.toml").read_text() + "bogus = 1\n")
    env = launcher_env(tmp_path, mirror)
    code, out, err = run_check_in_err(installed, "check", repo, "--release", env_extra=env)
    assert code == 1, (out, err)
    assert out == run_prumo(repo, "--release", prumo=mirror)[1]


def test_a_commented_tag_is_not_the_pinned_tag(tmp_path, installed, mirror):
    repo = make_sample(tmp_path)
    body = (
        "name: x\non: push\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
        f"      # - uses: {tagged('v0.0.1')}\n      - uses: {tagged(f'v{version()}')}\n"
    )
    write(repo, ".github/workflows/prumo.yml", body)
    code, out, err = run_check_in_err(
        installed, "check", repo, env_extra=launcher_env(tmp_path, mirror)
    )
    assert code == 0, (out, err)


def test_with_safe_path_the_child_still_runs_the_fetched_tree(tmp_path, installed, mirror):
    # With PYTHONSAFEPATH the current folder is not on the path; the launcher must still run the
    # tree of the tag and not launch itself again.
    repo = pinned_sample(tmp_path)
    env = {**launcher_env(tmp_path, mirror), "PYTHONSAFEPATH": "1", "PYTHONPATH": str(installed)}
    code, out, err = run_check_in_err(tmp_path, "check", repo, env_extra=env)
    assert code == 0, (out, err)
    assert out == run_prumo(repo, prumo=mirror)[1], (out, err)


def test_a_fetch_that_loses_a_race_uses_the_tree_the_other_run_put_in_place(tmp_path, monkeypatch):
    import prumo.__main__ as main

    target = tmp_path / "cache" / "prumo" / "v1.2.3"
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))

    def clone(cmd, **kwargs):
        part = pathlib.Path(cmd[-1])
        for where in (part, target):
            for name in [*main.NEXT_TO, main.RULES_MD]:
                write(where, name, "x")
            (where / main.TEMPLATES).mkdir(exist_ok=True)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(main.subprocess, "run", clone)
    assert main.fetch("v1.2.3") == target
    assert not [p for p in target.parent.iterdir() if p.name.startswith(".")]


@pytest.mark.parametrize("caller", ["", "/the/caller/path"])
def test_the_references_get_the_python_path_of_the_caller_not_the_tree(monkeypatch, caller):
    # The launcher puts its tree first on PYTHONPATH for the child; the references, and the
    # private tests of R18, see the path the builder had.
    import prumo.__main__ as main

    monkeypatch.setenv("PYTHONPATH", "/the/tree")
    monkeypatch.setenv(main.LAUNCHED, "1")
    monkeypatch.setenv(main.CALLER_PATH, caller)
    env = main.child_env(pathlib.Path("/repo"), None)
    assert env.get("PYTHONPATH") == (caller or None)
    assert main.LAUNCHED not in env and main.CALLER_PATH not in env


# --- the package ----------------------------------------------------------------------------------


def test_the_distribution_is_prumo_bot_with_the_command_prumo():
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["name"] == "prumo-bot"
    assert project["scripts"] == {"prumo": "prumo.__main__:run"}
    # The references are pytest files: the launcher's Python needs pytest to run them.
    assert [dep for dep in project["dependencies"] if dep.split(">")[0].strip() == "pytest"]
