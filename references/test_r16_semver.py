# prumo R16: the package version is MAJOR.MINOR.PATCH.
"""The version of the repo is MAJOR.MINOR.PATCH, with no prefix or pre-release part.

The version comes from the file of the language that .prumo.toml declares: `pyproject.toml`
[project] version (python), the first line of `VERSION` (bash), the version of `package.json`
(javascript) or the Version field of `DESCRIPTION` (r). Each file sits at the repo top.
"""

import json
import re

import pytest
from files import PYPROJECT, ROOT, language, python_version

pytestmark = pytest.mark.unit

SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def read(name):
    """The text of a file at the repo top; fails when it is missing or cannot be read."""
    path = ROOT / name
    if not path.is_file():
        pytest.fail(f"{name} is missing", pytrace=False)
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        pytest.fail(f"{name} cannot be read: {error}", pytrace=False)


def pyproject_version():
    version = python_version(read(PYPROJECT))
    if not version:
        pytest.fail(f"{PYPROJECT} has no [project] version", pytrace=False)
    return version


def bash_version():
    version = read("VERSION").split("\n", 1)[0].strip()
    if not version:
        pytest.fail("VERSION has no version", pytrace=False)
    return version


def javascript_version():
    try:
        data = json.loads(read("package.json"))
    except json.JSONDecodeError:
        pytest.fail("package.json is not valid JSON", pytrace=False)
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, str) or not version:
        pytest.fail("package.json has no version", pytrace=False)
    return version


def r_version():
    rows = [line for line in read("DESCRIPTION").splitlines() if line.startswith("Version:")]
    version = rows[0][len("Version:") :].strip() if rows else ""
    if not version:
        pytest.fail("DESCRIPTION has no Version", pytrace=False)
    return version


VERSIONS = {
    "python": pyproject_version,
    "bash": bash_version,
    "javascript": javascript_version,
    "r": r_version,
}


def test_version_is_semantic():
    reader = VERSIONS.get(language())
    if reader is None:
        pytest.fail(f"no version file for language {language()!r}", pytrace=False)
    version = reader()
    assert SEMVER.fullmatch(version), f"version {version!r} is not MAJOR.MINOR.PATCH"
