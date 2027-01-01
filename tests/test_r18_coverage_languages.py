"""R18, llms.txt links every code file, for bash, JavaScript and R: the files under `code` (bash),
the module files under `code` (JavaScript), and R/*.R (R).
"""

import pytest

from tests.helpers import (
    make_bash_repo,
    make_js_repo,
    make_r_repo,
    ref_fails,
    ref_passes,
    ref_skips,
)

pytestmark = pytest.mark.unit

REF = "test_r18_llms_covers_code.py"
LLMS = "# app\n\n> A sample.\n\n## Code\n\n{items}"


def llms(*paths):
    return LLMS.format(items="".join(f"- [{p}]({p}): a file\n" for p in paths))


def test_bash_every_code_file_is_linked(tmp_path):
    decl = 'language = "bash"\nprivate = []\nprefix = "app"\ncode = ["lib"]\nrules = ["R18"]\n'
    files = {".prumo.toml": decl, "llms.txt": llms("lib/time.sh", "lib/main.sh")}
    ref_passes(make_bash_repo(tmp_path, "git", files), REF)


def test_bash_a_code_file_not_linked_fails(tmp_path):
    decl = 'language = "bash"\nprivate = []\nprefix = "app"\ncode = ["lib"]\nrules = ["R18"]\n'
    files = {".prumo.toml": decl, "llms.txt": llms("lib/time.sh")}
    ref_fails(
        make_bash_repo(tmp_path, "git", files), REF, "not linked in llms.txt: ['lib/main.sh']"
    )


def test_javascript_every_module_file_is_linked(tmp_path):
    decl = 'language = "javascript"\nprivate = []\ncode = ["src"]\nrules = ["R18"]\n'
    files = {".prumo.toml": decl, "src/a.cjs": "", "llms.txt": llms("src/index.mjs", "src/a.cjs")}
    ref_passes(make_js_repo(tmp_path, "git", files), REF)


def test_javascript_a_module_file_not_linked_fails(tmp_path):
    decl = 'language = "javascript"\nprivate = []\ncode = ["src"]\nrules = ["R18"]\n'
    files = {".prumo.toml": decl, "src/a.cjs": "", "llms.txt": llms("src/index.mjs")}
    ref_fails(make_js_repo(tmp_path, "git", files), REF, "not linked in llms.txt: ['src/a.cjs']")


def test_r_every_r_file_is_linked(tmp_path):
    decl = 'language = "r"\nprivate = []\nrules = ["R18"]\n'
    files = {".prumo.toml": decl, "llms.txt": llms("R/hello.R")}
    ref_passes(make_r_repo(tmp_path, "git", files), REF)


def test_r_an_r_file_not_linked_fails(tmp_path):
    decl = 'language = "r"\nprivate = []\nrules = ["R18"]\n'
    files = {
        ".prumo.toml": decl,
        "R/more.R": "more <- function() 1\n",
        "llms.txt": llms("R/hello.R"),
    }
    ref_fails(make_r_repo(tmp_path, "git", files), REF, "not linked in llms.txt: ['R/more.R']")


NO_CODE = "llms.txt coverage needs the key code in .prumo.toml"


def test_bash_without_code_skips_the_coverage_with_the_reason(tmp_path):
    decl = 'language = "bash"\nprivate = []\nrules = ["R18"]\n'
    files = {".prumo.toml": decl, "llms.txt": llms("lib/time.sh")}
    ref_skips(make_bash_repo(tmp_path, "git", files), REF, NO_CODE)


def test_javascript_without_code_skips_the_coverage_with_the_reason(tmp_path):
    decl = 'language = "javascript"\nprivate = []\nrules = ["R18"]\n'
    files = {".prumo.toml": decl, "llms.txt": llms("src/index.mjs")}
    ref_skips(make_js_repo(tmp_path, "git", files), REF, NO_CODE)


def test_a_code_key_of_the_wrong_type_is_one_fault_line_and_no_traceback(tmp_path):
    decl = 'language = "bash"\nprivate = []\ncode = "lib"\nrules = ["R18"]\n'
    files = {".prumo.toml": decl, "llms.txt": llms("lib/time.sh")}
    out = ref_fails(
        make_bash_repo(tmp_path, "git", files), REF, "R18: .prumo.toml: code must be a list"
    )
    assert "Traceback" not in out and "TableError" not in out, out
