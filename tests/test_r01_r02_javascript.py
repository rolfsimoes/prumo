"""R01 (one owner for each dependency) and R02 (private names stay inside) for a JavaScript repo.

A module is a file *.js, *.mjs or *.cjs under `code`, named by its path there without the
extension. An import with a bare specifier (or `node:x`) uses an external package.
"""

import pytest

from tests.helpers import make_js_repo, ref_fails, ref_passes

pytestmark = pytest.mark.unit

R01 = "test_r01_owners.py"
R02 = "test_r02_private_names.py"


def toml(owners=None, pure=("node:path",), rules=("R01", "R02")):
    lines = [
        'language = "javascript"',
        "private = []",
        "rules = [" + ", ".join(f'"{r}"' for r in rules) + "]",
        'code = ["src"]',
        "pure = [" + ", ".join(f'"{p}"' for p in pure) + "]",
    ]
    if owners is not None:
        lines += ["", "[owners]", *[f'"{k}" = "{v}"' for k, v in owners.items()]]
    return "\n".join(lines) + "\n"


FMT = 'import _ from "lodash";\nexport const show = (x) => _.toString(x);\n'
APP = 'import { show } from "./lib/fmt.mjs";\nimport path from "node:path";\nshow(path.sep);\n'


def repo(tmp_path, files=None, owners=None):
    extra = {
        ".prumo.toml": toml(owners={"lodash": "lib/fmt"} if owners is None else owners),
        "src/index.mjs": None,
        "src/lib/fmt.mjs": FMT,
        "src/app.mjs": APP,
        **(files or {}),
    }
    return make_js_repo(tmp_path, "git", extra)


def faults_are(repo_path, name, *expected):
    out = ref_fails(repo_path, name)
    rule = name[5:8].upper()
    got = sorted(ln.rstrip() for ln in out.splitlines() if ln.startswith(f"{rule}:"))
    assert got == sorted(expected), out


# --- R01 -----------------------------------------------------------------------------------------


def test_r01_a_clean_repo_passes(tmp_path):
    ref_passes(repo(tmp_path), R01)


def test_r01_an_owned_package_used_outside_its_owner_fails(tmp_path):
    app = 'import _ from "lodash";\n' + APP
    faults_are(
        repo(tmp_path, {"src/app.mjs": app}),
        R01,
        "R01: app imports lodash, owned by lib/fmt; call lib/fmt",
    )


def test_r01_a_package_with_no_owner_that_is_not_pure_fails(tmp_path):
    app = 'const axios = require("axios");\n' + APP
    faults_are(
        repo(tmp_path, {"src/app.mjs": app}),
        R01,
        "R01: app imports axios, which has no owner and is not pure",
    )


def test_r01_a_sub_path_belongs_to_its_package(tmp_path):
    fmt = 'import fp from "lodash/fp";\nexport const show = (x) => fp.toString(x);\n'
    ref_passes(repo(tmp_path, {"src/lib/fmt.mjs": fmt}), R01)


def test_r01_an_owner_that_does_not_import_its_package_fails(tmp_path):
    faults_are(
        repo(tmp_path, owners={"lodash": "lib/fmt", "chalk": "app"}),
        R01,
        "R01: app does not import chalk",
    )


def test_r01_an_owner_that_is_not_a_module_fails(tmp_path):
    faults_are(
        repo(tmp_path, owners={"lodash": "lib/fmt", "chalk": "nowhere"}),
        R01,
        "R01: nowhere does not import chalk; nowhere is not a module",
    )


# --- R02 -----------------------------------------------------------------------------------------

UTIL = "export const _cache = new Map();\nexport const get = (k) => _cache.get(k);\n"


def test_r02_a_clean_repo_passes(tmp_path):
    files = {"src/util.mjs": UTIL, "src/use.mjs": 'import { get } from "./util.mjs";\nget(1);\n'}
    ref_passes(repo(tmp_path, files), R02)


@pytest.mark.parametrize(
    "text",
    [
        'import { _cache } from "./util.mjs";\n_cache.clear();\n',
        'import { _cache as c } from "./util";\nc.clear();\n',
        'const { _cache } = require("./util.mjs");\n_cache.clear();\n',
    ],
)
def test_r02_a_private_name_imported_by_another_module_fails(tmp_path, text):
    files = {"src/util.mjs": UTIL, "src/use.mjs": text}
    faults_are(repo(tmp_path, files), R02, "R02: use imports private util._cache")


def test_r02_a_private_name_of_a_package_is_not_checked(tmp_path):
    files = {"src/use.mjs": 'import { _private } from "some-package";\n_private();\n'}
    ref_passes(repo(tmp_path, files), R02)


def test_r02_a_re_export_of_a_private_name_fails(tmp_path):
    files = {"src/util.mjs": UTIL, "src/use.mjs": 'export { _cache } from "./util.mjs";\n'}
    faults_are(repo(tmp_path, files), R02, "R02: use imports private util._cache")


def test_r02_a_private_name_through_a_namespace_fails(tmp_path):
    text = 'import * as u from "./util.mjs";\nu._cache.clear();\n'
    files = {"src/util.mjs": UTIL, "src/use.mjs": text}
    faults_are(repo(tmp_path, files), R02, "R02: use uses private util._cache")
