"""R06 (restricted calls stay with their owner) for bash, JavaScript and R.

Each name of [restricted] is used only by the modules its row lists; an empty row forbids it. For
bash a name is a command and a module is a file under `code`, named by its path; for JavaScript a
name is a called name (`eval`, `child_process.exec`) and a module is named by its path under `code`
without the extension; for R a name is a called function and a module is the file name without .R.
A fault names file, line and module.
"""

import json
import shutil

import pytest

from tests.helpers import make_bash_repo, make_js_repo, make_r_repo, ref_fails, ref_passes

pytestmark = pytest.mark.unit

R06 = "test_r06_restricted.py"
needs_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript is not installed")


def toml(language, code, restricted, extra=""):
    lines = [f'language = "{language}"', "private = []", 'rules = ["R06"]', f"code = {code}"]
    if extra:
        lines.append(extra)
    lines += ["", "[restricted]", *[f'"{k}" = {json.dumps(v)}' for k, v in restricted.items()]]
    return "\n".join(lines) + "\n"


def faults_are(repo_path, *expected):
    out = ref_fails(repo_path, R06)
    got = sorted(ln.rstrip() for ln in out.splitlines() if ln.startswith("R06:"))
    assert got == sorted(expected), out


# --- bash ----------------------------------------------------------------------------------------

SH = "#!/usr/bin/env bash\n"


def bash_repo(tmp_path, restricted, files):
    extra = {
        ".prumo.toml": toml("bash", '["lib"]', restricted, 'prefix = "app"'),
        "lib/time.sh": None,
        "lib/main.sh": None,
        "lib/net.sh": SH + 'app_net_get() { curl -s "$1"; }\n',
        **files,
    }
    return make_bash_repo(tmp_path, "git", extra)


def test_bash_a_command_in_its_module_passes(tmp_path):
    ref_passes(bash_repo(tmp_path, {"curl": ["lib/net.sh"]}, {}), R06)


def test_bash_a_command_outside_its_modules_fails(tmp_path):
    other = SH + 'app_other_pull() {\n  curl -o x "$1"\n}\n'
    faults_are(
        bash_repo(tmp_path, {"curl": ["lib/net.sh"]}, {"lib/other.sh": other}),
        "R06: lib/other.sh:3: lib/other.sh uses curl; allowed in: lib/net.sh",
    )


def test_bash_an_empty_row_forbids_the_command(tmp_path):
    faults_are(
        bash_repo(tmp_path, {"curl": []}, {}),
        "R06: lib/net.sh:2: lib/net.sh uses curl; allowed in: none",
    )


def test_bash_a_row_that_names_no_module_fails(tmp_path):
    faults_are(
        bash_repo(tmp_path, {"curl": ["lib/net.sh", "lib/none.sh"]}, {}),
        "R06: row curl names lib/none.sh, which is not a module",
    )


def test_bash_a_word_in_a_comment_or_a_longer_word_is_no_use(tmp_path):
    other = SH + "# curl is not used here\napp_other_curly() { echo curly; }\n"
    ref_passes(bash_repo(tmp_path, {"curl": ["lib/net.sh"]}, {"lib/other.sh": other}), R06)


# --- JavaScript ----------------------------------------------------------------------------------


def js_repo(tmp_path, restricted, files):
    extra = {
        ".prumo.toml": toml("javascript", '["src"]', restricted),
        "src/index.mjs": None,
        "src/run.mjs": 'import child_process from "node:child_process";\n'
        'export const go = () => child_process.exec("ls");\n',
        **files,
    }
    return make_js_repo(tmp_path, "git", extra)


def test_js_a_call_in_its_module_passes(tmp_path):
    ref_passes(js_repo(tmp_path, {"child_process.exec": ["run"], "eval": []}, {}), R06)


def test_js_a_call_outside_its_modules_fails(tmp_path):
    app = 'const x = "1";\neval(x);\nchild_process.exec("rm");\n'
    faults_are(
        js_repo(tmp_path, {"child_process.exec": ["run"], "eval": []}, {"src/app.mjs": app}),
        "R06: src/app.mjs:2: app uses eval; allowed in: none",
        "R06: src/app.mjs:3: app uses child_process.exec; allowed in: run",
    )


def test_js_a_call_in_a_string_or_a_comment_is_no_use(tmp_path):
    app = '// eval(x)\nconst s = "eval(x)";\n'
    ref_passes(js_repo(tmp_path, {"eval": []}, {"src/app.mjs": app}), R06)


# --- R -------------------------------------------------------------------------------------------


def r_repo(tmp_path, restricted, files):
    extra = {
        ".prumo.toml": toml("r", '["R"]', restricted),
        "R/run.R": "run_go <- function() system('ls')\n",
        **files,
    }
    return make_r_repo(tmp_path, "git", extra)


@needs_r
def test_r_a_call_in_its_module_passes(tmp_path):
    ref_passes(r_repo(tmp_path, {"system": ["run"]}, {}), R06)


@needs_r
def test_r_a_call_outside_its_modules_fails(tmp_path):
    plan = "plan_go <- function() {\n  system('rm')\n}\n"
    faults_are(
        r_repo(tmp_path, {"system": ["run"]}, {"R/plan.R": plan}),
        "R06: R/plan.R:2: plan uses system; allowed in: run",
    )


def test_bash_a_command_in_a_quoted_text_is_no_use(tmp_path):
    other = SH + "app_other_say() { echo \"then curl it\"; echo 'curl too'; }\n"
    ref_passes(bash_repo(tmp_path, {"curl": ["lib/net.sh"]}, {"lib/other.sh": other}), R06)


def test_bash_a_command_in_a_substitution_is_a_use(tmp_path):
    other = SH + 'app_other_now() { echo "$(date)"; }\n'
    faults_are(
        bash_repo(tmp_path, {"date": []}, {"lib/other.sh": other}),
        "R06: lib/other.sh:2: lib/other.sh uses date; allowed in: none",
    )


@needs_r
def test_r_a_call_with_the_package_prefix_is_a_use(tmp_path):
    plan = "plan_go <- function() {\n  base::system('rm')\n}\n"
    faults_are(
        r_repo(tmp_path, {"system": ["run"]}, {"R/plan.R": plan}),
        "R06: R/plan.R:2: plan uses system; allowed in: run",
    )
