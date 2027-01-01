"""R16 (semantic versioning) for bash, JavaScript and R: the version file of the language, as R15
reads it (VERSION, package.json, DESCRIPTION), holds MAJOR.MINOR.PATCH, and on a pull request the
version is the base version or one allowed step above the last tag, as for Python.
"""

import json

import pytest

from tests.helpers import (
    commit_all,
    git,
    make_bash_repo,
    make_js_repo,
    make_r_repo,
    ref_fails,
    ref_passes,
    ref_skips,
    run_ok,
    write,
)

pytestmark = pytest.mark.unit

FORM = "test_r16_semver.py"
STEP = "test_r16_version_step.py"
DESCRIPTION = "Package: hello\nTitle: Hello\nVersion: {v}\nDescription: A test.\nLicense: MIT\n"


def version_file(language, version):
    """The file and text that hold a version for a language."""
    if language == "bash":
        return "VERSION", f"{version}\n"
    if language == "javascript":
        return "package.json", json.dumps({"name": "app", "version": version}) + "\n"
    return "DESCRIPTION", DESCRIPTION.format(v=version)


def repo(tmp_path, language, version):
    rel, text = version_file(language, version)
    decl = f'language = "{language}"\nprivate = []\nrules = ["R16"]\n'
    extra = {".prumo.toml": decl, rel: text}
    make = {"bash": make_bash_repo, "javascript": make_js_repo, "r": make_r_repo}[language]
    return make(tmp_path, "git", extra)


LANGUAGES = ["bash", "javascript", "r"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_semantic_version_passes(tmp_path, language):
    ref_passes(repo(tmp_path, language, "1.2.3"), FORM)


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("version", ["1.2", "1.2.3.9000", "v1.2.3", "01.2.3"])
def test_a_version_that_is_not_major_minor_patch_fails(tmp_path, language, version):
    ref_fails(
        repo(tmp_path, language, version), FORM, f"version {version!r} is not MAJOR.MINOR.PATCH"
    )


def set_version(repo_path, language, version):
    rel, text = version_file(language, version)
    write(repo_path, rel, text)
    commit_all(repo_path)
    return run_ok(["git", "rev-parse", "HEAD"], cwd=repo_path).strip()


@pytest.mark.parametrize("language", LANGUAGES)
def test_one_step_above_the_last_tag_passes(tmp_path, language):
    path = repo(tmp_path, language, "1.0.0")
    git(path, "tag", "v1.0.0")
    base = run_ok(["git", "rev-parse", "HEAD"], cwd=path).strip()
    set_version(path, language, "1.1.0")
    ref_passes(path, STEP, env_extra={"PRUMO_BASE_SHA": base})


@pytest.mark.parametrize("language", LANGUAGES)
def test_two_steps_above_the_last_tag_fails(tmp_path, language):
    path = repo(tmp_path, language, "1.0.0")
    git(path, "tag", "v1.0.0")
    base = run_ok(["git", "rev-parse", "HEAD"], cwd=path).strip()
    set_version(path, language, "1.2.0")
    ref_fails(path, STEP, "found 1.2.0", env_extra={"PRUMO_BASE_SHA": base})


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_step_skips_without_a_base(tmp_path, language):
    ref_skips(repo(tmp_path, language, "1.0.0"), STEP, "PRUMO_BASE_SHA is not set")
