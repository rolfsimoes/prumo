# prumo R16: the version moves one step per release.
"""The version is the base version or one allowed step above the last tag.

The version file is the one of the declared language: `pyproject.toml`, `VERSION`,
`package.json` or `DESCRIPTION`.
"""

import json
import os
import re
import subprocess

import pytest
from files import PYPROJECT, ROOT, language, python_version

TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def git(*args):
    """Run git in the repo; return the completed process."""
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], check=False, capture_output=True, text=True
    )


def parse(text):
    """A version text as a tuple of numbers, or None."""
    match = TAG.fullmatch(f"v{text}")
    return tuple(int(n) for n in match.groups()) if match else None


def steps(version):
    """The three versions one step above: patch, minor and major."""
    major, minor, patch = version
    return [(major, minor, patch + 1), (major, minor + 1, 0), (major + 1, 0, 0)]


def level(version, last):
    """0 patch, 1 minor, 2 major when version is one step above last; else None."""
    return steps(last).index(version) if version in steps(last) else None


def pyproject_value(text):
    return python_version(text)


def bash_value(text):
    return text.split("\n", 1)[0].strip() or None


def javascript_value(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    value = data.get("version") if isinstance(data, dict) else None
    return value if isinstance(value, str) and value else None


def r_value(text):
    rows = [line for line in text.splitlines() if line.startswith("Version:")]
    return (rows[0][len("Version:") :].strip() or None) if rows else None


# The version file of each language and the reader of its text.
READERS = {
    "python": (PYPROJECT, pyproject_value),
    "bash": ("VERSION", bash_value),
    "javascript": ("package.json", javascript_value),
    "r": ("DESCRIPTION", r_value),
}


def version_file():
    """The name of the version file of the declared language."""
    if language() not in READERS:
        pytest.fail(f"no version file for language {language()!r}", pytrace=False)
    return READERS[language()][0]


def version_of(text):
    """The version in the text of the version file, as a tuple, or None."""
    value = READERS[language()][1](text)
    return None if value is None else parse(value)


def last_tag(sha):
    """The highest vMAJOR.MINOR.PATCH tag by numbers reachable from the base, or None."""
    tags = git("tag", "--merged", sha).stdout.split()
    found = [parse(t[1:]) for t in tags if TAG.fullmatch(t)]
    return max(found) if found else None


def allowed(base, last):
    """The head versions allowed for this base and last tag."""
    if last is None:
        return [base, *steps(base)]
    floor = level(base, last) or 0
    return steps(last)[floor:]


def text_of(version):
    """A version tuple as text."""
    return ".".join(str(n) for n in version)


def base_version(sha):
    """The base version, or skip when the run has no base."""
    if not sha:
        pytest.skip("PRUMO_BASE_SHA is not set")
    if git("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        pytest.skip("not a git work tree: no base to compare")
    if set(sha) == {"0"} or git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
        pytest.skip("no base: PRUMO_BASE_SHA is not a commit of this repo")
    shown = git("show", f"{sha}:./{version_file()}")
    return version_of(shown.stdout) if shown.returncode == 0 else None


def test_version_is_the_base_or_one_allowed_step_above_the_last_tag():
    sha = os.environ.get("PRUMO_BASE_SHA", "")
    base = base_version(sha)
    if base is None:
        return
    name = version_file()
    head = version_of((ROOT / name).read_text(encoding="utf-8"))
    assert head is not None, f"no version in {name}"
    last = last_tag(sha)
    ok = allowed(base, last)
    tag = "no tag" if last is None else f"tag v{text_of(last)}"
    shown = ", ".join(text_of(v) for v in ok)
    message = f"base {text_of(base)}, {tag}: allowed versions are {shown}"
    assert head in ok, f"{message}; found {text_of(head)}"
