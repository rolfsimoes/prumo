"""R03 (acyclic dependencies) for a bash and a JavaScript repo.

bash: a module is a file under `code`, named by its path from the repo top; a module that sources
(`source` or `.`) another module file uses it. JavaScript: a module is a file *.js, *.mjs or *.cjs
under `code`, named by its path there without the extension; a relative import uses the module it
names. For both, the modules each module uses equal its row in [imports], with no cycle, and the
optional `layers` and `common` apply as for Python and R. The fault lines are the ones of R.
"""

import json

import pytest

from tests.helpers import make_bash_repo, make_js_repo, ref_fails, ref_passes

pytestmark = pytest.mark.unit

R03 = "test_r03_imports.py"
NOT_LISTED = "which its row in imports does not list"
TOO_FAR = "which is not in its own layer or in the next layer down"
IN_A_LAYER = "which is in a layer, and a common module may use only common modules"


def toml(language, code, imports, top=""):
    lines = [f'language = "{language}"', "private = []", 'rules = ["R03"]', f"code = {code}"]
    if language == "bash":
        lines.append('prefix = "app"')
    if top:
        lines.append(top)
    lines += ["", "[imports]"]
    lines += [f'"{k}" = {json.dumps(v)}' for k, v in imports.items()]
    return "\n".join(lines) + "\n"


def one_cycle(repo_path, *names):
    """Assert that R03 fails with one cycle line over these names, starting at any of them."""
    out = ref_fails(repo_path, R03)
    got = [ln.rstrip() for ln in out.splitlines() if ln.startswith("R03:")]
    loops = [list(names[k:]) + list(names[:k]) for k in range(len(names))]
    wanted = [f"R03: import cycle {' -> '.join([*loop, loop[0]])}" for loop in loops]
    assert len(got) == 1 and got[0] in wanted, out


def faults_are(repo_path, *expected):
    out = ref_fails(repo_path, R03)
    got = sorted(ln.rstrip() for ln in out.splitlines() if ln.startswith("R03:"))
    assert got == sorted(expected), out


# --- JavaScript ----------------------------------------------------------------------------------

JS_IMPORTS = {"app": ["util"], "util": ["base"], "base": []}
JS_FILES = {
    "src/index.mjs": None,
    "src/app.mjs": 'import { u } from "./util.mjs";\nu();\n',
    "src/util.mjs": 'import { b } from "./base";\nexport const u = () => b();\n',
    "src/base.mjs": "export const b = () => 1;\n",
}


def js_repo(tmp_path, files=None, imports=JS_IMPORTS, top=""):
    extra = {
        ".prumo.toml": toml("javascript", '["src"]', imports, top),
        **JS_FILES,
        **(files or {}),
    }
    return make_js_repo(tmp_path, "git", extra)


def test_js_a_clean_repo_passes(tmp_path):
    ref_passes(js_repo(tmp_path), R03)


def test_js_a_use_that_the_row_does_not_list_fails(tmp_path):
    app = 'import { u } from "./util.mjs";\nimport { b } from "./base.mjs";\nu(); b();\n'
    faults_are(
        js_repo(tmp_path, {"src/app.mjs": app}),
        f"R03: src/app.mjs:2: app uses base, {NOT_LISTED}",
    )


def test_js_a_row_that_lists_an_unused_module_fails(tmp_path):
    imports = {**JS_IMPORTS, "app": ["util", "base"]}
    faults_are(
        js_repo(tmp_path, imports=imports), "R03: app lists base in imports but does not import it"
    )


def test_js_a_module_with_no_row_and_a_row_of_no_module_fail(tmp_path):
    imports = {"app": ["util"], "util": ["base"], "ghost": []}
    faults_are(
        js_repo(tmp_path, imports=imports),
        "R03: base is a module with no row in imports",
        "R03: imports has a row for ghost, which is not a module",
    )


def test_js_a_cycle_fails(tmp_path):
    base = 'import { u } from "./util.mjs";\nexport const b = () => u;\n'
    imports = {"app": ["util"], "util": ["base"], "base": ["util"]}
    one_cycle(js_repo(tmp_path, {"src/base.mjs": base}, imports=imports), "base", "util")


def test_js_layers_bar_a_use_two_layers_down(tmp_path):
    app = 'import { u } from "./util.mjs";\nimport { b } from "./base.mjs";\nu(); b();\n'
    imports = {**JS_IMPORTS, "app": ["util", "base"]}
    top = 'layers = [["app"], ["util"], ["base"]]'
    faults_are(
        js_repo(tmp_path, {"src/app.mjs": app}, imports=imports, top=top),
        f"R03: src/app.mjs:2: app uses base, {TOO_FAR}",
    )


def test_js_a_common_module_may_use_only_common_modules(tmp_path):
    text = 'import { u } from "./util.mjs";\nexport const t = () => u();\n'
    imports = {**JS_IMPORTS, "text": ["util"]}
    top = 'layers = [["app"], ["util"], ["base"]]\ncommon = ["text"]'
    faults_are(
        js_repo(tmp_path, {"src/text.mjs": text}, imports=imports, top=top),
        f"R03: src/text.mjs:1: text uses util, {IN_A_LAYER}",
    )


def test_js_an_external_package_is_no_module_use(tmp_path):
    app = 'import { u } from "./util.mjs";\nimport _ from "lodash";\nu(_);\n'
    ref_passes(js_repo(tmp_path, {"src/app.mjs": app}), R03)


# --- bash ----------------------------------------------------------------------------------------

SH = "#!/usr/bin/env bash\n"
BASH_IMPORTS = {"bin/app": ["lib/net.sh"], "lib/net.sh": ["lib/log.sh"], "lib/log.sh": []}
BASH_FILES = {
    "lib/time.sh": None,
    "lib/main.sh": None,
    "bin/app": SH + 'source "$(dirname "$0")/../lib/net.sh"\napp_net_get\n',
    "lib/net.sh": SH + ". lib/log.sh\napp_net_get() { app_log_say get; }\n",
    "lib/log.sh": SH + 'app_log_say() { echo "$1"; }\n',
}


def bash_repo(tmp_path, files=None, imports=BASH_IMPORTS, top=""):
    extra = {
        ".prumo.toml": toml("bash", '["lib", "bin"]', imports, top),
        **BASH_FILES,
        **(files or {}),
    }
    return make_bash_repo(tmp_path, "git", extra)


def test_bash_a_clean_repo_passes(tmp_path):
    ref_passes(bash_repo(tmp_path), R03)


def test_bash_a_source_that_the_row_does_not_list_fails(tmp_path):
    app = SH + 'source "$(dirname "$0")/../lib/net.sh"\nsource lib/log.sh\napp_net_get\n'
    faults_are(
        bash_repo(tmp_path, {"bin/app": app}),
        f"R03: bin/app:3: bin/app uses lib/log.sh, {NOT_LISTED}",
    )


def test_bash_a_cycle_fails(tmp_path):
    log = SH + 'source lib/net.sh\napp_log_say() { echo "$1"; }\n'
    imports = {**BASH_IMPORTS, "lib/log.sh": ["lib/net.sh"]}
    one_cycle(bash_repo(tmp_path, {"lib/log.sh": log}, imports=imports), "lib/log.sh", "lib/net.sh")


def test_bash_a_module_with_no_row_fails(tmp_path):
    imports = {"bin/app": ["lib/net.sh"], "lib/net.sh": ["lib/log.sh"]}
    faults_are(
        bash_repo(tmp_path, imports=imports), "R03: lib/log.sh is a module with no row in imports"
    )
