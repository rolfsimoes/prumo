"""Tests of the R18 reference that runs a repo's private tests in .prumo/tests/, by its language.

Each test makes a small sample repo and runs references/test_r18_private_tests.py on it.
"""

import shutil

import pytest

from tests.helpers import ref_fails, ref_passes
from tests.runner_helpers import SHEBANG, decl, make_sample

pytestmark = pytest.mark.unit

REF = "test_r18_private_tests.py"
NEEDS_NODE = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
NEEDS_R = pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript is not installed")


def sample(tmp_path, language, files):
    return make_sample(tmp_path, language=language, toml=decl(language), files=files)


def test_no_private_tests_pass(tmp_path):
    ref_passes(sample(tmp_path, "bash", {}), REF)


def test_bash_private_tests_run_from_the_repo_top_and_pass(tmp_path):
    files = {
        ".prumo/tests/test_a.sh": SHEBANG + "test -f VERSION\n",
        ".prumo/tests/test_b.sh": SHEBANG + "test -f .prumo.toml\n",
    }
    ref_passes(sample(tmp_path, "bash", files), REF)


def test_a_failing_bash_private_test_fails_r18_and_shows_its_output(tmp_path):
    files = {".prumo/tests/test_bad.sh": SHEBANG + "echo boom-out\nexit 3\n"}
    ref_fails(
        sample(tmp_path, "bash", files),
        REF,
        "R18: .prumo/tests/test_bad.sh failed (exit 3)",
        "boom-out",
    )


def test_only_files_named_test_star_run(tmp_path):
    files = {
        ".prumo/tests/lib.sh": SHEBANG + "exit 1\n",
        ".prumo/tests/test_ok.sh": SHEBANG + "exit 0\n",
    }
    ref_passes(sample(tmp_path, "bash", files), REF)


def test_python_private_tests_run_with_pytest_from_the_repo_top(tmp_path):
    test = "import pathlib\n\n\ndef test_top():\n    assert pathlib.Path('.prumo.toml').is_file()\n"
    ref_passes(sample(tmp_path, "python", {".prumo/tests/test_a.py": test}), REF)


def test_python_private_tests_in_a_subfolder_run_too(tmp_path):
    test = "def test_no():\n    assert 1 == 2, 'boom-sub'\n"
    ref_fails(
        sample(tmp_path, "python", {".prumo/tests/sub/test_a.py": test}),
        REF,
        "R18: .prumo/tests failed",
        "boom-sub",
    )


def test_a_failing_python_private_test_fails_r18(tmp_path):
    test = "def test_no():\n    assert 1 == 2, 'boom-py'\n"
    ref_fails(
        sample(tmp_path, "python", {".prumo/tests/test_a.py": test}),
        REF,
        "R18: .prumo/tests failed",
        "boom-py",
    )


@NEEDS_NODE
@pytest.mark.parametrize("ext", ["js", "mjs", "cjs"])
def test_javascript_private_tests_run_with_node_test(tmp_path, ext):
    body = "require('node:test')('ok', () => {});\n"
    if ext == "mjs":
        body = "import test from 'node:test';\ntest('ok', () => {});\n"
    ref_passes(sample(tmp_path, "javascript", {f".prumo/tests/test_a.{ext}": body}), REF)


@NEEDS_NODE
def test_a_failing_javascript_private_test_fails_r18(tmp_path):
    body = "import test from 'node:test';\ntest('no', () => { throw new Error('boom-js'); });\n"
    ref_fails(
        sample(tmp_path, "javascript", {".prumo/tests/test_a.mjs": body}),
        REF,
        "R18: .prumo/tests/test_a.mjs failed",
    )


@NEEDS_R
def test_r_private_tests_run_with_rscript(tmp_path):
    ref_passes(
        sample(tmp_path, "r", {".prumo/tests/test_a.R": "stopifnot(file.exists('.prumo.toml'))\n"}),
        REF,
    )


@NEEDS_R
def test_a_failing_r_private_test_fails_r18(tmp_path):
    files = {".prumo/tests/test_a.R": "stop('boom-r')\n"}
    ref_fails(sample(tmp_path, "r", files), REF, "R18: .prumo/tests/test_a.R failed", "boom-r")
