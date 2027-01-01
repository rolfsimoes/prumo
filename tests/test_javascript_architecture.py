"""The readers of references/architecture.py for a JavaScript repo: its modules, imports, exported
names, imported names and calls. The rules R01, R02, R03 and R06 build on them.

A module is a file *.js, *.mjs or *.cjs under the `code` folders of .prumo.toml, named by its path
in the folder without the extension. Each test writes a small repo and asks the reader in a new
Python process, with PRUMO_ROOT set to the repo.
"""

import json
import sys

import pytest

from tests.helpers import REFERENCES, run_group, write

pytestmark = pytest.mark.unit

DECL = 'language = "javascript"\nprivate = []\ncode = ["src"]\n'


def ask(repo, expr):
    """The value of an expression over the module `architecture`, read as JSON."""
    code = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(REFERENCES)!r})\n"
        "import architecture as a\n"
        f"print(json.dumps({expr}, sort_keys=True))\n"
    )
    status, out, err = run_group(
        [sys.executable, "-c", code], timeout=60, env={"PRUMO_ROOT": str(repo)}
    )
    assert status == 0, err
    return json.loads(out)


def repo_of(tmp_path, files):
    repo = tmp_path / "repo"
    write(repo, ".prumo.toml", DECL)
    for rel, text in files.items():
        write(repo, rel, text)
    return repo


def test_the_modules_are_the_code_files_named_by_their_path_without_the_extension(tmp_path):
    repo = repo_of(
        tmp_path,
        {
            "src/app.js": "",
            "src/lib/util.mjs": "",
            "src/old.cjs": "",
            "src/notes.txt": "",
            "test/app.test.js": "",
        },
    )
    assert ask(repo, "a.js_modules(a.js_table('R03'))") == {
        "app": "src/app.js",
        "lib/util": "src/lib/util.mjs",
        "old": "src/old.cjs",
    }


def test_the_imports_of_a_module_are_each_form_with_its_line(tmp_path):
    text = (
        'import fs from "node:fs";\n'
        "import { a, b as c } from './lib/util.mjs';\n"
        'const x = require("lodash");\n'
        'export { y } from "./old.cjs";\n'
        'const later = await import("./lazy.js");\n'
        '// import z from "not-me";\n'
        '/* require("not-me-either") */\n'
        "const s = \"import q from 'a-string'\";\n"
    )
    repo = repo_of(tmp_path, {"src/app.js": text})
    assert ask(repo, "a.js_imports('src/app.js')") == [
        [1, "node:fs"],
        [2, "./lib/util.mjs"],
        [3, "lodash"],
        [4, "./old.cjs"],
        [5, "./lazy.js"],
    ]


@pytest.mark.parametrize(
    ("spec", "module"),
    [
        ("./lib/util.mjs", "lib/util"),
        ("./lib/util", "lib/util"),
        ("./lib", "lib/index"),
        ("../src/old.cjs", "old"),
        ("lodash", None),
        ("node:fs", None),
        ("./missing.js", None),
    ],
)
def test_a_relative_import_resolves_to_a_module(tmp_path, spec, module):
    repo = repo_of(
        tmp_path,
        {"src/app.js": "", "src/lib/util.mjs": "", "src/lib/index.js": "", "src/old.cjs": ""},
    )
    expr = f"a.js_resolve('src/app.js', {spec!r}, a.js_modules(a.js_table('R03')))"
    assert ask(repo, expr) == module


@pytest.mark.parametrize(
    ("spec", "package"),
    [
        ("lodash", "lodash"),
        ("lodash/fp", "lodash"),
        ("@scope/pkg/sub", "@scope/pkg"),
        ("node:fs", "node:fs"),
    ],
)
def test_the_package_of_a_bare_import(tmp_path, spec, package):
    repo = repo_of(tmp_path, {"src/app.js": ""})
    assert ask(repo, f"a.js_package({spec!r})") == package


def test_the_exported_names_of_a_module(tmp_path):
    text = (
        "export function run() {}\n"
        "export const _cache = 1, size = 2;\n"
        "export class Box {}\n"
        "export { helper, _inner as inner };\n"
        "export default function main() {}\n"
        "module.exports.legacy = 1;\n"
        "exports._old = 2;\n"
    )
    repo = repo_of(tmp_path, {"src/app.js": text})
    assert ask(repo, "sorted(a.js_exports('src/app.js'))") == [
        "Box",
        "_cache",
        "_old",
        "default",
        "helper",
        "inner",
        "legacy",
        "run",
        "size",
    ]


def test_the_names_a_module_imports_from_another(tmp_path):
    text = (
        "import { a, _b as b } from './lib/util.mjs';\n"
        "import def from './old.cjs';\n"
        "const { _c, d } = require('./lib/util');\n"
    )
    repo = repo_of(tmp_path, {"src/app.js": text})
    assert ask(repo, "a.js_imported_names('src/app.js')") == [
        [1, "./lib/util.mjs", "a"],
        [1, "./lib/util.mjs", "_b"],
        [2, "./old.cjs", "default"],
        [3, "./lib/util", "_c"],
        [3, "./lib/util", "d"],
    ]


def test_the_calls_of_a_module_are_dotted_names_before_a_parenthesis(tmp_path):
    text = (
        "const cp = require('node:child_process');\n"
        "eval(code);\n"
        "child_process.exec('ls');\n"
        "function eval2() {}\n"
        "// eval(no)\n"
        "const s = 'exec(no)';\n"
    )
    repo = repo_of(tmp_path, {"src/app.js": text})
    calls = ask(repo, "a.js_calls('src/app.js')")
    assert [2, "eval"] in calls
    assert [3, "child_process.exec"] in calls
    assert not [c for c in calls if c[0] in (4, 5, 6)], calls


def test_a_table_without_code_is_a_fault(tmp_path):
    repo = tmp_path / "repo"
    write(repo, ".prumo.toml", 'language = "javascript"\nprivate = []\n')
    code = (
        f"import sys\nsys.path.insert(0, {str(REFERENCES)!r})\nimport architecture as a\n"
        "a.js_table('R03')\n"
    )
    status, _, err = run_group(
        [sys.executable, "-c", code], timeout=60, env={"PRUMO_ROOT": str(repo)}
    )
    assert status == 1
    assert "R03: .prumo.toml: missing key code" in err


def test_a_regex_literal_is_neither_a_string_nor_a_comment(tmp_path):
    text = (
        'const a = s.replace(/"/g, "");\n'
        "const b = /[/*]/.test(s);\n"
        'import x from "lodash";\n'
        "const c = a / b / 2;\n"
        'const d = require("axios");\n'
    )
    repo = repo_of(tmp_path, {"src/app.js": text})
    assert ask(repo, "a.js_imports('src/app.js')") == [[3, "lodash"], [5, "axios"]]


def test_the_code_in_a_template_literal_is_read(tmp_path):
    text = "const t = `a ${require('fs').x} b`;\nconst u = `no require('x') here`;\n"
    repo = repo_of(tmp_path, {"src/app.js": text})
    assert ask(repo, "a.js_imports('src/app.js')") == [[1, "fs"]]


def test_a_method_named_import_or_require_is_no_import(tmp_path):
    text = 'loader.import("a");\nctx.require("b");\n'
    repo = repo_of(tmp_path, {"src/app.js": text})
    assert ask(repo, "a.js_imports('src/app.js')") == []


def test_a_method_definition_is_no_call(tmp_path):
    text = "class Job {\n  exec(cmd) {\n    return run(cmd);\n  }\n}\n"
    repo = repo_of(tmp_path, {"src/app.js": text})
    calls = ask(repo, "a.js_calls('src/app.js')")
    assert [3, "run"] in calls
    assert not [c for c in calls if c[1] == "exec"], calls


def test_a_big_minified_file_is_scanned_in_linear_time(tmp_path):
    # 60 000 slashes, as in a minified bundle: each `/` must not read the whole file again.
    repo = repo_of(tmp_path, {"src/app.js": "var a = b / c; var r = /x/g;" * 20000})
    code = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(REFERENCES)!r})\n"
        "import architecture as a\n"
        "print(len(a.js_imports('src/app.js')))\n"
    )
    status, out, err = run_group(
        [sys.executable, "-c", code], timeout=60, env={"PRUMO_ROOT": str(repo)}
    )
    assert status == 0, (out, err)


def test_an_export_without_a_semicolon_does_not_swallow_the_next_re_export(tmp_path):
    text = 'export function f() { return 1 }\nexport { _y } from "./m.mjs"\n'
    repo = repo_of(tmp_path, {"src/app.js": text})
    assert ask(repo, "a.js_imported_names('src/app.js')") == [[2, "./m.mjs", "_y"]]
