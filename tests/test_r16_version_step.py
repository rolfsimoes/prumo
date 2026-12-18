"""The R16 version step reference (references/), run against temporary git repos."""

import re
import subprocess

import pytest

from tests.helpers import ROOT, git, reference_env, run_pytest, write

REL = "test_r16_version_step.py"
REFERENCE = ROOT / "references" / REL
ZEROS = "0" * 40
UNKNOWN = "deadbeef" * 5


def pyproject(version):
    """The text of a pyproject.toml that holds a version."""
    return f'[project]\nname = "pkg"\nversion = "{version}"\n'


def sha_of(repo):
    """The full sha of HEAD."""
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def commit(repo, text=None, tags=()):
    """Write the pyproject text (no file when text is None), commit and tag; return the sha."""
    path = repo / "pyproject.toml"
    if text is None:
        path.unlink(missing_ok=True)
        write(repo, "note.txt", "no pyproject\n")
    else:
        write(repo, "pyproject.toml", text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "step")
    for tag in tags:
        git(repo, "tag", tag)
    return sha_of(repo)


def build(tmp_path, base, head, tags=(), history=()):
    """A git repo whose base commit holds version base and whose head commit holds version head.

    history lists (version, tags) commits made before the base. A base of None means no
    pyproject.toml; a base of "novers" means a pyproject.toml with no version. The tags go on the
    base commit. Return (repo, base sha).
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    for version, old_tags in history:
        commit(repo, pyproject(version), old_tags)
    if base == "novers":
        text = '[project]\nname = "pkg"\n'
    else:
        text = None if base is None else pyproject(base)
    base_sha = commit(repo, text, tags)
    commit(repo, pyproject(head))
    return repo, base_sha


def run_step(repo, base_sha):
    """Run the reference from the prumo tree against the repo (PRUMO_ROOT).

    Return (code, output). A base_sha of None leaves PRUMO_BASE_SHA unset.
    """
    env = {k: v for k, v in reference_env(repo).items() if not k.startswith("GIT_")}
    if base_sha is not None:
        env["PRUMO_BASE_SHA"] = base_sha
    args = ["-q", "-rs", "-p", "no:cacheprovider", str(REFERENCE)]
    return run_pytest(args, env, ROOT)


def assert_verdict(code, out, ok):
    """A pass is exit 0 with one passed test and no skip; a fault is a non-zero exit."""
    if ok:
        assert code == 0, out
        assert "1 passed" in out, out
        assert "skipped" not in out, out
    else:
        assert code != 0, out
        assert "1 failed" in out, out


# Rows: (base, head, passes). No tag in the repo.
NO_TAG = [
    ("0.1.0", "0.1.0", True),
    ("0.1.0", "0.1.1", True),
    ("0.1.0", "0.2.0", True),
    ("0.1.0", "1.0.0", True),
    ("0.1.0", "0.1.2", False),
    ("0.1.0", "0.3.0", False),
    ("0.1.0", "2.0.0", False),
    ("0.1.0", "0.0.9", False),
    ("0.1.0", "0.2.1", False),
    ("0.1.0", "1.1.0", False),
    ("0.9.9", "0.9.10", True),
    ("0.9.9", "0.10.0", True),
    ("0.9.9", "0.10.1", False),
]


@pytest.mark.parametrize(("base", "head", "ok"), NO_TAG)
def test_no_tag_allows_the_same_version_or_one_step(tmp_path, base, head, ok):
    repo, sha = build(tmp_path, base, head)
    assert_verdict(*run_step(repo, sha), ok)


# Rows: (tag on the base commit, base, head, passes). The base equals the tag.
WITH_TAG = [
    ("v0.1.0", "0.1.0", "0.1.1", True),
    ("v0.1.0", "0.1.0", "0.2.0", True),
    ("v0.1.0", "0.1.0", "1.0.0", True),
    ("v0.1.0", "0.1.0", "0.1.0", False),
    ("v0.1.0", "0.1.0", "0.1.2", False),
    ("v0.1.0", "0.1.0", "0.0.9", False),
    ("v0.1.0", "0.1.0", "0.3.0", False),
    ("v0.1.0", "0.1.0", "0.2.1", False),
    ("v0.1.0", "0.1.0", "2.0.0", False),
    ("v1.2.3", "1.2.3", "1.2.4", True),
    ("v1.2.3", "1.2.3", "1.3.0", True),
    ("v1.2.3", "1.2.3", "2.0.0", True),
    ("v1.2.3", "1.2.3", "1.2.3", False),
    ("v1.2.3", "1.2.3", "1.4.0", False),
]


@pytest.mark.parametrize(("tag", "base", "head", "ok"), WITH_TAG)
def test_tag_needs_exactly_one_step_above_it(tmp_path, tag, base, head, ok):
    repo, sha = build(tmp_path, base, head, tags=[tag])
    assert_verdict(*run_step(repo, sha), ok)


# Rows: (base, head, passes). The last tag is v0.1.1, made on an earlier commit.
LEVEL = [
    # base 0.1.2 is a patch step above the tag: a patch, minor or major step is allowed.
    ("0.1.2", "0.1.2", True),
    ("0.1.2", "0.2.0", True),
    ("0.1.2", "1.0.0", True),
    ("0.1.2", "0.1.1", False),
    # base 0.2.0 is a minor step: a patch step would lower the level.
    ("0.2.0", "0.2.0", True),
    ("0.2.0", "1.0.0", True),
    ("0.2.0", "0.1.2", False),
    # base 1.0.0 is a major step: only a major step is allowed.
    ("1.0.0", "1.0.0", True),
    ("1.0.0", "0.2.0", False),
    ("1.0.0", "0.1.2", False),
]


@pytest.mark.parametrize(("base", "head", "ok"), LEVEL)
def test_the_level_of_the_step_may_rise_and_never_fall(tmp_path, base, head, ok):
    repo, sha = build(tmp_path, base, head, history=[("0.1.1", ["v0.1.1"])])
    assert_verdict(*run_step(repo, sha), ok)


def test_the_last_tag_is_the_highest_by_numbers(tmp_path):
    repo, sha = build(tmp_path, "0.10.0", "0.10.1", tags=["v0.9.0", "v0.10.0", "v0.2.0"])
    assert_verdict(*run_step(repo, sha), True)


def test_a_step_above_a_lower_tag_fails_when_the_highest_by_numbers_is_higher(tmp_path):
    repo, sha = build(tmp_path, "0.10.0", "0.9.1", tags=["v0.9.0", "v0.10.0"])
    assert_verdict(*run_step(repo, sha), False)


NOT_FORMS = [
    "0.5.0",
    "v0.5",
    "v0.5.0-rc1",
    "release-2.0.0",
    "v0.05.0",
    "v00.5.0",
    "vx.y.z",
    "V0.5.0",
]


@pytest.mark.parametrize("tag", NOT_FORMS)
def test_a_tag_that_is_not_the_form_is_ignored(tmp_path, tag):
    repo, sha = build(tmp_path, "0.1.0", "0.1.1", tags=["v0.1.0", tag])
    assert_verdict(*run_step(repo, sha), True)


@pytest.mark.parametrize("tag", NOT_FORMS)
def test_a_tag_that_is_not_the_form_does_not_make_the_repo_tagged(tmp_path, tag):
    repo, sha = build(tmp_path, "0.1.0", "0.1.0", tags=[tag])
    assert_verdict(*run_step(repo, sha), True)


def test_a_tag_that_is_not_the_form_does_not_move_the_last_tag(tmp_path):
    repo, sha = build(tmp_path, "0.1.0", "0.1.0", tags=["v0.1.0", "v0.5.0-rc1"])
    assert_verdict(*run_step(repo, sha), False)


def test_unset_variable_skips_and_names_it(tmp_path):
    repo, _ = build(tmp_path, "0.1.0", "0.1.0")
    code, out = run_step(repo, None)
    assert code == 0, out
    assert "1 skipped" in out
    assert "PRUMO_BASE_SHA" in out


def test_empty_variable_skips_and_names_it(tmp_path):
    repo, _ = build(tmp_path, "0.1.0", "0.1.0")
    code, out = run_step(repo, "")
    assert code == 0, out
    assert "1 skipped" in out
    assert "PRUMO_BASE_SHA" in out


@pytest.mark.parametrize("value", [ZEROS, UNKNOWN])
def test_a_base_that_is_zeros_or_unknown_skips_with_a_reason(tmp_path, value):
    repo, _ = build(tmp_path, "0.1.0", "0.9.9", tags=["v0.1.0"])
    code, out = run_step(repo, value)
    assert code == 0, out
    assert "1 skipped" in out
    assert "base" in out.lower().split("skipped", 1)[1]


def test_a_folder_that_is_not_a_git_work_tree_skips_with_a_reason(tmp_path):
    repo = tmp_path / "repo"
    write(repo, "pyproject.toml", pyproject("0.1.0"))
    code, out = run_step(repo, UNKNOWN)
    assert code == 0, out
    assert "1 skipped" in out
    assert "git" in out.lower().split("skipped", 1)[1]


@pytest.mark.parametrize("base", [None, "novers"])
def test_a_base_without_a_version_passes(tmp_path, base):
    repo, sha = build(tmp_path, base, "9.9.9", tags=["v0.1.0"])
    assert_verdict(*run_step(repo, sha), True)


def test_the_failure_names_the_base_the_tag_and_the_allowed_versions(tmp_path):
    repo, sha = build(tmp_path, "0.1.2", "0.1.5", history=[("0.1.1", ["v0.1.1"])])
    code, out = run_step(repo, sha)
    assert_verdict(code, out, False)
    for text in ["0.1.2", "0.1.1", "0.1.5", "0.2.0", "1.0.0"]:
        assert text in out, text


def test_the_failure_without_a_tag_says_no_tag_and_names_the_allowed_versions(tmp_path):
    repo, sha = build(tmp_path, "0.4.0", "0.6.0")
    code, out = run_step(repo, sha)
    assert_verdict(code, out, False)
    assert "no tag" in out
    for text in ["0.4.0", "0.4.1", "0.5.0", "1.0.0"]:
        assert text in out, text


def test_the_reference_has_the_reference_header_and_no_marker():
    # The reference runs from prumo's own tree: it is not a copy, so the header says no "Copied".
    lines = REFERENCE.read_text().splitlines()
    assert re.fullmatch(r"# prumo R16: \S.*\.", lines[0]), lines[0]
    assert "Copied from prumo" not in lines[0]
    assert lines[1].startswith('"""')
    assert "pytestmark" not in "\n".join(lines)


def test_a_tag_on_the_head_commit_is_not_reachable_from_the_base_and_is_ignored(tmp_path):
    repo, sha = build(tmp_path, "0.2.0", "0.3.0")
    git(repo, "tag", "v0.3.0")
    assert_verdict(*run_step(repo, sha), True)


def current_branch(repo):
    """The name of the checked out branch."""
    done = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def main_with_a_tag_elsewhere(tmp_path, orphan):
    """A repo with 0.1.0 on main; a tag v0.5.0 on a side branch or an unrelated history."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    base_sha = commit(repo, pyproject("0.1.0"))
    main = current_branch(repo)
    if orphan:
        git(repo, "checkout", "-q", "--orphan", "other")
        git(repo, "rm", "-q", "-rf", ".")
        commit(repo, pyproject("0.5.0"), ["v0.5.0"])
    else:
        git(repo, "checkout", "-q", "-b", "side")
        commit(repo, pyproject("0.5.0"), ["v0.5.0"])
    git(repo, "checkout", "-q", main)
    commit(repo, pyproject("0.1.1"))
    return repo, base_sha


@pytest.mark.parametrize("orphan", [False, True], ids=["side-branch", "unrelated-history"])
def test_a_tag_not_reachable_from_the_base_is_ignored(tmp_path, orphan):
    repo, sha = main_with_a_tag_elsewhere(tmp_path, orphan)
    assert_verdict(*run_step(repo, sha), True)


def package_in_a_subfolder(tmp_path, head):
    """A git repo with the package in pkg/; the git top has its own pyproject.toml at 0.9.0."""
    top = tmp_path / "top"
    top.mkdir()
    write(top, "pyproject.toml", pyproject("0.9.0"))
    write(top, "pkg/pyproject.toml", pyproject("0.2.0"))
    git(top, "init", "-q")
    git(top, "add", "-A")
    git(top, "commit", "-q", "-m", "base")
    base_sha = sha_of(top)
    write(top, "pkg/pyproject.toml", pyproject(head))
    git(top, "add", "-A")
    git(top, "commit", "-q", "--allow-empty", "-m", "head")
    return top / "pkg", base_sha


@pytest.mark.parametrize(("head", "ok"), [("0.9.0", False), ("0.2.1", True), ("0.2.0", True)])
def test_the_base_version_is_read_at_the_package_root_not_the_git_top(tmp_path, head, ok):
    pkg, sha = package_in_a_subfolder(tmp_path, head)
    assert_verdict(*run_step(pkg, sha), ok)


def test_a_head_without_a_version_fails_and_says_no_version(tmp_path):
    repo, sha = build(tmp_path, "0.1.0", "0.1.0")
    write(repo, "pyproject.toml", '[project]\nname = "pkg"\n')
    code, out = run_step(repo, sha)
    assert_verdict(code, out, False)
    assert "no version" in out
    assert "found None" not in out
