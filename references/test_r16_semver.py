# prumo R16: the package version is MAJOR.MINOR.PATCH.
"""The version in pyproject.toml is MAJOR.MINOR.PATCH, with no prefix or pre-release part."""

import re

import pytest
from files import PYPROJECT, ROOT, python_version

pytestmark = pytest.mark.unit

SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def test_version_is_semantic():
    if not (ROOT / PYPROJECT).is_file():
        pytest.fail(f"{PYPROJECT} is missing", pytrace=False)
    version = python_version()
    assert version, f"{PYPROJECT} has no [project] version"
    assert SEMVER.fullmatch(version), f"version {version!r} is not MAJOR.MINOR.PATCH"
