"""Tests of the references on R sample repos: one Python reference per rule, run with pytest.

Only R10 needs R, with lintr and pkgload. Its tests are skipped where Rscript is not installed;
the workflow r-checks.yml runs them with R. The other rules run with Python alone.
"""

import shutil
import subprocess

import pytest

from tests.helpers import (
    R_DESCRIPTION,
    make_r_repo,
    ref_fails,
    ref_passes,
    ref_skips,
    reference_env,
)
from tests.test_shared_references import IP

SKIP_REASON = "R reference tests run in r-checks.yml"
needs_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason=SKIP_REASON)
R07 = "test_r07_no_site_data.py"
R08 = "test_r08_self_contained.py"
R10 = "test_r10_lint.py"
R15 = "test_r15_release_tag.py"
R18 = "test_r18_claude_md.py"
SKIPPED_TAG = "RELEASE_TAG is not set"


def make_repo(tmp_path, mode, extra=None):
    """A sample R repo."""
    return make_r_repo(tmp_path, mode, extra)


def no_packages_env(tmp_path):
    """The env that hides every user and site library, so only the R library is found."""
    empty = tmp_path / "emptylib"
    empty.mkdir(exist_ok=True)
    return {"R_LIBS": "", "R_LIBS_USER": str(empty), "R_LIBS_SITE": str(empty)}


# --- every check, clean repo ---------------------------------------------------------------------


@pytest.mark.parametrize("name", [R07, R08, R18])
def test_the_rules_without_r_need_no_r_library(tmp_path, name):
    # R07, R08 and R18 read the files; they do not start R, so a hidden library changes nothing.
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "text\n"})
    ref_passes(repo, name, env_extra=no_packages_env(tmp_path))


def test_r15_is_skipped_without_a_tag_and_needs_no_r_library(tmp_path):
    repo = make_repo(tmp_path, "git")
    ref_skips(repo, R15, SKIPPED_TAG, env_extra=no_packages_env(tmp_path))


@needs_r
def test_r10_clean_repo_passes_from_another_folder(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "host 127.0.0.1 is fine\n"})
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_passes(repo, R10, cwd=elsewhere)


SPACED = ("a b", "c d", "re po")


@pytest.mark.parametrize("name", [R07, R08, R18])
def test_every_check_runs_from_a_folder_path_with_many_spaces(tmp_path, name):
    repo = make_repo(tmp_path.joinpath(*SPACED), "git", {"docs/a.txt": "host 127.0.0.1 ok\n"})
    assert str(repo).count(" ") >= 2
    ref_passes(repo, name, cwd=tmp_path)


def test_r15_passes_with_a_matching_tag_in_a_folder_path_with_many_spaces(tmp_path):
    repo = make_repo(tmp_path.joinpath(*SPACED), "git")
    ref_passes(repo, R15, tag="v1.2.3", cwd=tmp_path)


@needs_r
def test_r10_runs_from_a_folder_path_with_many_spaces(tmp_path):
    repo = make_repo(tmp_path.joinpath(*SPACED), "git")
    ref_passes(repo, R10, cwd=tmp_path)


def test_r07_an_r_source_file_is_read(tmp_path):
    repo = make_repo(tmp_path, "git", {"R/b.R": f"# {IP}\nx <- 1\n"})
    ref_fails(repo, R07, "R/b.R:1")


# --- R10 -----------------------------------------------------------------------------------------

LONG_LINE = 'x <- "' + "a" * 90 + '"\n'


@needs_r
def test_r10_clean_package_passes(tmp_path):
    ref_passes(make_repo(tmp_path, "git"), R10)


@needs_r
def test_r10_a_lint_fails_and_names_the_file(tmp_path):
    repo = make_repo(tmp_path, "git", {"R/bad.R": "bad = 1\n"})
    out = ref_fails(repo, R10, "R/bad.R")
    assert "skipped" not in out, out


@needs_r
def test_r10_a_lint_in_the_tests_folder_fails(tmp_path):
    repo = make_repo(tmp_path, "git", {"tests/testthat/test-bad.R": "bad = 1\n"})
    ref_fails(repo, R10, "tests/testthat/test-bad.R")


@needs_r
def test_r10_reads_the_lintr_file_of_the_repo(tmp_path):
    # The same file passes with a line length of 100 and fails with 80.
    ok = make_repo(tmp_path / "ok", "git", {"R/long.R": LONG_LINE})
    ref_passes(ok, R10)
    text = "linters: linters_with_defaults(line_length_linter(80))\n"
    bad = make_repo(tmp_path / "bad", "git", {"R/long.R": LONG_LINE, ".lintr": text})
    ref_fails(bad, R10, "R/long.R")


@needs_r
def test_r10_a_linter_the_lintr_file_leaves_out_does_not_fail(tmp_path):
    text = "linters: linters_with_defaults(line_length_linter(100), assignment_linter = NULL)\n"
    repo = make_repo(tmp_path, "git", {"R/bad.R": "bad = 1\n", ".lintr": text})
    ref_passes(repo, R10)


@needs_r
def test_r10_runs_from_the_repo_top_whatever_the_current_folder(tmp_path):
    repo = make_repo(tmp_path, "git", {"R/bad.R": "bad = 1\n"})
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_fails(repo, R10, "R/bad.R", cwd=elsewhere)


def r_has_package(env, name):
    """True when Rscript, with this environment, finds the package."""
    done = subprocess.run(
        ["Rscript", "-e", f'cat(requireNamespace("{name}", quietly = TRUE))'],
        check=False,
        env=reference_env(".", env_extra=env),
        capture_output=True,
        text=True,
    )
    return done.stdout.strip() == "TRUE"


@needs_r
def test_r10_without_lintr_fails_and_does_not_skip(tmp_path):
    env = no_packages_env(tmp_path)
    if r_has_package(env, "lintr"):
        pytest.skip("lintr is in the R library itself and cannot be hidden")
    repo = make_repo(tmp_path, "git")
    out = ref_fails(repo, R10, "R10: lintr is required and was not found", env_extra=env)
    assert "skipped" not in out, out


HELPER_R = "# An internal function.\n.helper <- function(x) x + 1\n"
PUBLIC_R = "#' Add one\n#'\n#' @param x A number.\n#' @export\npublic <- function(x) .helper(x)\n"
TWO_FILES = {"R/a.R": HELPER_R, "R/b.R": PUBLIC_R, "NAMESPACE": "export(public)\n"}


@needs_r
def test_r10_a_function_defined_in_another_file_of_the_package_is_not_a_lint(tmp_path):
    ref_passes(make_repo(tmp_path, "git", TWO_FILES), R10)


@needs_r
def test_r10_a_real_object_usage_lint_is_still_reported(tmp_path):
    bad = "bad <- function() {\n  unused <- 1\n  2\n}\n"
    repo = make_repo(tmp_path, "git", {**TWO_FILES, "R/c.R": bad})
    ref_fails(repo, R10, "R10: R/c.R:", "object_usage_linter")


@needs_r
def test_r10_a_package_that_does_not_load_fails_with_one_line(tmp_path):
    broken = 'stop("broken at load")\n'
    repo = make_repo(tmp_path, "git", {**TWO_FILES, "R/c.R": broken})
    ref_fails(repo, R10, "R10: the package does not load: ", "broken at load")


LINTR_ONLY = """\
dest <- commandArgs(TRUE)[1]
deps <- tools::package_dependencies("lintr", db = installed.packages(), recursive = TRUE)
for (name in c("lintr", deps[["lintr"]])) {
  path <- find.package(name, quiet = TRUE)
  if (length(path) == 1L && !startsWith(path, R.home())) file.symlink(path, file.path(dest, name))
}
"""


def lintr_without_pkgload_env(tmp_path):
    """An env with lintr and its dependencies, linked into one library, and no pkgload."""
    lib = tmp_path / "lintrlib"
    lib.mkdir()
    script = tmp_path / "link.R"
    script.write_text(LINTR_ONLY)
    subprocess.run(["Rscript", str(script), str(lib)], check=True, capture_output=True)
    empty = tmp_path / "emptylib"
    empty.mkdir()
    return {"R_LIBS": "", "R_LIBS_USER": str(lib), "R_LIBS_SITE": str(empty)}


@needs_r
def test_r10_without_pkgload_fails_and_does_not_skip(tmp_path):
    env = lintr_without_pkgload_env(tmp_path)
    if r_has_package(env, "pkgload") or not r_has_package(env, "lintr"):
        pytest.skip("pkgload cannot be hidden while lintr stays visible")
    repo = make_repo(tmp_path, "git")
    out = ref_fails(repo, R10, "R10: pkgload is required and was not found", env_extra=env)
    assert "skipped" not in out, out


# --- R15 -----------------------------------------------------------------------------------------


def test_r15_is_skipped_without_the_tag(tmp_path):
    ref_skips(make_repo(tmp_path, "git"), R15, SKIPPED_TAG)


def test_r15_is_skipped_with_an_empty_tag(tmp_path):
    ref_skips(make_repo(tmp_path, "git"), R15, SKIPPED_TAG, env_extra={"RELEASE_TAG": ""})


def test_r15_is_skipped_without_the_tag_even_when_description_is_missing(tmp_path):
    ref_skips(make_repo(tmp_path, "git", {"DESCRIPTION": None}), R15, SKIPPED_TAG)


@pytest.mark.parametrize(
    "text",
    [
        R_DESCRIPTION,
        "Version: 1.2.3\nPackage: app\n",
        "Package: app\nVersion: 1.2.3   \nTitle: A\n",
        "Package: app\nDepends: R (>= 4.0)\nVersion: 1.2.3\n",
    ],
    ids=["sample", "version-first", "trailing-spaces", "other-fields"],
)
def test_r15_passes_when_the_tag_matches(tmp_path, text):
    repo = make_repo(tmp_path, "git", {"DESCRIPTION": text})
    ref_passes(repo, R15, tag="v1.2.3")


@pytest.mark.parametrize("tag", ["v1.2.4", "1.2.3", "v1.2.3 ", "v1.2", "V1.2.3", "vv1.2.3"])
def test_r15_fails_on_a_mismatch(tmp_path, tag):
    repo = make_repo(tmp_path, "git")
    ref_fails(repo, R15, "release tag", "does not match version v1.2.3", tag=tag)


@pytest.mark.parametrize(
    "text",
    ["", "Package: app\n", "Package: app\nVersion:\n", "Package: app\nVersion:   \n"],
    ids=["empty", "no-field", "empty-version", "blank-version"],
)
def test_r15_a_description_without_a_version_fails(tmp_path, text):
    repo = make_repo(tmp_path, "git", {"DESCRIPTION": text})
    ref_fails(repo, R15, "R15: DESCRIPTION has no Version", tag="v1.2.3")


def test_r15_a_missing_description_with_a_tag_fails(tmp_path):
    repo = make_repo(tmp_path, "git", {"DESCRIPTION": None})
    ref_fails(repo, R15, "R15: DESCRIPTION is missing", tag="v1.2.3")


def test_r15_reads_the_description_at_the_repo_top_only(tmp_path):
    other = "Package: other\nVersion: 9.9.9\n"
    repo = make_repo(tmp_path, "git", {"sub/DESCRIPTION": other})
    ref_fails(repo, R15, "does not match version v1.2.3", tag="v9.9.9")
