# prumo R15: the release tag matches the version.
"""When RELEASE_TAG is set, it must be "v" plus the version of the repo.

The version comes from the file of the language that .prumo.toml declares: `pyproject.toml`
[project] version (python), the first line of `VERSION` (bash), the version of `package.json`
(javascript) or the Version field of `DESCRIPTION` (r). Each file sits at the repo top.
"""

import json
import os

import pytest
from files import PYPROJECT, ROOT, language, python_version

pytestmark = pytest.mark.unit

RULE = "R15"
# The value of a text that is not valid JSON.
NOT_JSON = object()


def fail(text):
    """End the check with one line that names the rule."""
    pytest.fail(f"{RULE}: {text}", pytrace=False)


def read(name):
    """The text of a file at the repo top; fails when it is missing or cannot be read."""
    path = ROOT / name
    if not path.is_file():
        fail(f"{name} is missing")
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        problem = str(error)
    fail(f"{name} cannot be read: {problem}")


def pyproject_version():
    version = python_version(read(PYPROJECT))
    if version is None:
        fail(f"{PYPROJECT} has no [project] version")
    return version


def bash_version():
    return read("VERSION").split("\n", 1)[0]


def javascript_version():
    text = read("package.json")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = NOT_JSON
    if data is NOT_JSON:
        fail("package.json is not valid JSON")
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, str) or not version:
        fail("package.json has no version")
    return version


def r_version():
    rows = [line for line in read("DESCRIPTION").splitlines() if line.startswith("Version:")]
    version = rows[0][len("Version:") :].strip() if rows else ""
    if not version:
        fail("DESCRIPTION has no Version")
    return version


VERSIONS = {
    "python": pyproject_version,
    "bash": bash_version,
    "javascript": javascript_version,
    "r": r_version,
}


def test_release_tag_matches_the_package_version():
    tag = os.environ.get("RELEASE_TAG", "")
    if not tag:
        pytest.skip("RELEASE_TAG is not set")
    reader = VERSIONS.get(language())
    if reader is None:
        fail(f"no version file for language {language()!r}")
    version = reader()
    if tag != f"v{version}":
        fail(f"release tag {tag} does not match version v{version}")
