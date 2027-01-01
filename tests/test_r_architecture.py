"""Tests of R01, R02 and R03 on R sample repos: owners, names and prefixes, imports and layers.

The code is read with R's parser, so these tests are skipped where Rscript is not installed; the
workflow r-checks.yml runs them with R. The test of a missing Rscript runs everywhere.
"""

import json
import shutil
import tomllib

import pytest

from tests.helpers import (
    DECLARATION,
    ROOT,
    make_r_repo,
    path_without,
    ref_fails,
    ref_passes,
)
from tests.runner_helpers import decl as runner_decl
from tests.runner_helpers import make_sample, run_prumo, status

SKIP_REASON = "R reference tests run in r-checks.yml"
needs_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason=SKIP_REASON)
R01 = "test_r01_owners.py"
R02 = "test_r02_private_names.py"
R03 = "test_r03_imports.py"
RULES = ["R01", "R02", "R03"]
CHECKS = {"R01": R01, "R02": R02, "R03": R03}

RST = ".rst_open <- function(path) terra::rast(path)\nrst_read <- function(path) .rst_open(path)\n"
PLAN = "plan_run <- function(p) rst_read(p)\n"
FILES = {"R/hello.R": None, "R/rst.R": RST, "R/plan.R": PLAN}
OWNERS = {"terra": "R/rst.R"}
IMPORTS = {"rst": [], "plan": ["rst"]}


PREFIXES = {"rst": "rst", "plan": "plan"}
DEFAULT_NS = "export(rst_read)\nexport(plan_run)\n"


def toml(
    owners=OWNERS,
    modules=None,
    imports=IMPORTS,
    code='["R"]',
    top="",
    prefixes=PREFIXES,
    layers=None,
    common=None,
):
    """The text of .prumo.toml for an R sample; a None value leaves the key or table out.

    `layers` is a list of lists and `common` a list; both are top keys, so they come first.
    """
    lines = ['language = "r"', 'rules = ["R01", "R02", "R03"]']
    if code is not None:
        lines.append(f"code = {code}")
    if layers is not None:
        lines.append(f"layers = {json.dumps(layers)}")
    if common is not None:
        lines.append(f"common = {json.dumps(common)}")
    lines.append(top)
    tables = (
        ("owners", owners),
        ("modules", modules),
        ("prefixes", prefixes),
        ("imports", imports),
    )
    for name, rows in tables:
        if rows is None:
            continue
        lines += ["", f"[{name}]"]
        for key, value in rows.items():
            shown = (
                "[" + ", ".join(f'"{v}"' for v in value) + "]"
                if isinstance(value, list)
                else (f'"{value}"')
            )
            lines.append(f'"{key}" = {shown}')
    return "\n".join(lines) + "\n"


def make_repo(tmp_path, files=None, text=None, namespace=DEFAULT_NS):
    """A sample R repo with the files of R/ given; `text` is the whole .prumo.toml.

    A namespace of None leaves NAMESPACE out.
    """
    extra = {**FILES, **(files or {}), "NAMESPACE": namespace}
    extra[DECLARATION] = toml() if text is None else text
    return make_r_repo(tmp_path, "git", extra)


def faults_are(repo, name, *expected, ordered=False):
    """Assert that a reference fails with exactly these fault lines (of its rule), in any order."""
    out = ref_fails(repo, name)
    rule = name[5:8].upper()
    got = [ln.rstrip() for ln in out.splitlines() if ln.startswith(f"{rule}:")]
    want = [ln.rstrip() for ln in expected]
    assert got == want if ordered else sorted(got) == sorted(want), out
    return out


def unlisted(rel, line, module, name, owner):
    """The R03 fault of a use that the row in imports does not list."""
    tail = "which its row in imports does not list"
    return f"R03: {rel}:{line}: {module} uses {name} of {owner}, {tail}"


def too_far(rel, line, module, name, owner):
    """The R03 fault of a use that is not in its own layer or in the next layer down."""
    tail = "which is not in its own layer or in the next layer down"
    return f"R03: {rel}:{line}: {module} uses {name} of {owner}, {tail}"


def in_a_layer(rel, line, module, name, owner):
    """The R03 fault of a common module that uses a module of a layer."""
    tail = "which is in a layer, and a common module may use only common modules"
    return f"R03: {rel}:{line}: {module} uses {name} of {owner}, {tail}"


# --- a clean repo --------------------------------------------------------------------------------


@needs_r
@pytest.mark.parametrize("name", CHECKS.values())
def test_a_clean_repo_passes(tmp_path, name):
    ref_passes(make_repo(tmp_path), name)


# --- R01 -----------------------------------------------------------------------------------------


@needs_r
@pytest.mark.parametrize(
    "line",
    ['x <- terra::rast("a")', 'x <- terra:::rast("a")', "library(terra)", "require(terra)"],
    ids=["ns", "ns-internal", "library", "require"],
)
def test_r01_a_use_outside_the_owner_fails(tmp_path, line):
    files = {"R/plan.R": f"plan_run <- function(p) rst_read(p)\n{line}\n"}
    ref_fails(make_repo(tmp_path, files), R01, "R01: R/plan.R:2: terra is used outside R/rst.R")


@needs_r
def test_r01_require_namespace_outside_the_owner_fails(tmp_path):
    files = {"R/plan.R": 'plan_run <- function(p) requireNamespace("terra")\n'}
    ref_fails(make_repo(tmp_path, files), R01, "R01: R/plan.R:1: terra is used outside R/rst.R")


@needs_r
def test_r01_a_comment_and_a_roxygen_example_are_not_uses(tmp_path):
    plan = (
        "#' Run the plan.\n#' @examples\n#' terra::rast(1)\n# terra::rast(2) and library(terra)\n"
        'plan_run <- function(p) rst_read(p) # terra::rast("x")\n'
    )
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}), R01)


@needs_r
def test_r01_a_string_is_not_a_use(tmp_path):
    plan = 'plan_run <- function(p) "terra::rast(p)"\n'
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}), R01)


IMPORT_FROM = {
    "plain": "importFrom(terra, rast)\n",
    "if": "if (TRUE) importFrom(terra, rast)\n",
    "comment": "# import(terra)\nimportFrom(terra, rast) # rast\n",
}


@needs_r
@pytest.mark.parametrize("namespace", IMPORT_FROM.values(), ids=IMPORT_FROM.keys())
def test_r01_import_from_makes_an_unqualified_call_a_use(tmp_path, namespace):
    rst = "rst_read <- function(path) rast(path)\n"
    plan = "plan_run <- function(p) rast(p)\n"
    files = {"R/rst.R": rst, "R/plan.R": plan}
    repo = make_repo(tmp_path, files, namespace=namespace)
    faults_are(repo, R01, "R01: R/plan.R:1: terra is used outside R/rst.R")


@needs_r
def test_r01_import_from_lets_the_owner_pass_the_uses_check(tmp_path):
    files = {"R/rst.R": "rst_read <- function(path) rast(path)\n"}
    ref_passes(make_repo(tmp_path, files, namespace="importFrom(terra, rast)\n"), R01)


@needs_r
def test_r01_an_unqualified_call_without_import_from_is_not_a_use(tmp_path):
    plan = "plan_run <- function(p) rast(p)\n"
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}), R01)


@needs_r
def test_r01_an_owner_that_does_not_use_its_package_fails(tmp_path):
    files = {"R/rst.R": "rst_read <- function(path) path\n"}
    ref_fails(make_repo(tmp_path, files), R01, "R01: R/rst.R: does not use terra")


@needs_r
def test_r01_a_missing_owner_file_fails(tmp_path):
    text = toml(owners={"terra": "R/nothing.R"})
    ref_fails(make_repo(tmp_path, text=text), R01, "R01: R/nothing.R")


@needs_r
def test_r01_a_package_without_an_owner_is_free(tmp_path):
    plan = "plan_run <- function(p) stats::sd(p)\nlibrary(utils)\n"
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}), R01)


@needs_r
def test_r01_reports_each_line_and_each_file(tmp_path):
    files = {
        "R/plan.R": "a <- terra::rast(1)\nb <- 2\nc <- terra::vect(3)\n",
        "R/other.R": "d <- terra::rast(4)\n",
    }
    out = ref_fails(make_repo(tmp_path, files), R01, "R/plan.R:1:", "R/plan.R:3:", "R/other.R:1:")
    assert "R/plan.R:2" not in out, out


@needs_r
def test_r01_a_file_outside_the_code_folders_is_not_read(tmp_path):
    files = {"tools/x.R": "a <- terra::rast(1)\n"}
    ref_passes(make_repo(tmp_path, files), R01)


@needs_r
def test_r01_a_file_that_does_not_parse_fails(tmp_path):
    files = {"R/bad.R": "x <- (\n"}
    ref_fails(make_repo(tmp_path, files), R01, "R01: R/bad.R: does not parse")


# --- R02 -----------------------------------------------------------------------------------------

# Module rst holds one fault of each kind. Module plan holds every exemption. The lines count.
RST_NAMES = (
    "rst_read <- function(p) 1\n"
    ".rst_open <- function(p) 2\n"
    "rst_join <- function(p) 3\n"
    ".run <- function() 4\n"
    ".join_grid <- function() 5\n"
    "`.rst_size<-` <- function(x, value) x\n"
    "`.join<-` <- function(x, value) x\n"
    "`size<-` <- function(x, value) x\n"
    ".rstjoin <- function() 6\n"
    "rst_wide <- function(a,\n"
    "                     b) a\n"
)
PLAN_EXEMPT = (
    "plan_run <- function(p) 1\n"
    "print.plan_obj <- function(x, ...) x\n"
    'plan_show <- function(x) UseMethod("plan_show")\n'
    "plan_show.cls <- function(x) x\n"
    "`%+%` <- function(a, b) a\n"
    ".onLoad <- function(libname, pkgname) NULL\n"
    ".onAttach <- function(libname, pkgname) NULL\n"
    ".onUnload <- function(libpath) NULL\n"
    ".onDetach <- function(libpath) NULL\n"
    ".Last.lib <- function(libpath) NULL\n"
)
NAMES_NS = (
    'export(rst_read)\nexport(.run)\nexport("size<-")\nexport(plan_run)\nexport(plan_show)\n'
    "S3method(print, plan_obj)\n"
)


@needs_r
def test_r02_each_fault_of_a_name_and_each_exemption(tmp_path):
    files = {"R/rst.R": RST_NAMES, "R/plan.R": PLAN_EXEMPT}
    faults_are(
        make_repo(tmp_path, files, namespace=NAMES_NS),
        R02,
        "R02: R/rst.R:3: rst_join is not exported and does not start with a dot",
        "R02: R/rst.R:4: .run is exported and starts with a dot",
        "R02: R/rst.R:5: .join_grid is outside the prefix .rst_ of module rst",
        "R02: R/rst.R:7: .join<- is outside the prefix .rst_ of module rst",
        "R02: R/rst.R:9: .rstjoin is outside the prefix .rst_ of module rst",
        "R02: R/rst.R:10: rst_wide is not exported and does not start with a dot",
    )


EXPORT_FILES = {
    "R/rst.R": "rst_x <- function() 1\n.rst_y <- function() 2\n.zz <- function() 3\n",
    "R/plan.R": "plan_run <- function(p) 1\n",
}
ZZ = "R02: R/rst.R:3: .zz is outside the prefix .rst_ of module rst"
PATTERNS = {
    "not-dot": ('exportPattern("^[^.]")', [ZZ]),
    "posix-class": ('exportPattern("^[[:alpha:]]+")', [ZZ]),
    "prefix": (
        'exportPattern("^rst_")',
        [ZZ, "R02: R/plan.R:1: plan_run is not exported and does not start with a dot"],
    ),
    "dot": (
        'exportPattern("^[.]")',
        [
            "R02: R/rst.R:1: rst_x is not exported and does not start with a dot",
            "R02: R/rst.R:2: .rst_y is exported and starts with a dot",
            "R02: R/rst.R:3: .zz is exported and starts with a dot",
            "R02: R/plan.R:1: plan_run is not exported and does not start with a dot",
        ],
    ),
}


@needs_r
@pytest.mark.parametrize(("pattern", "expected"), PATTERNS.values(), ids=PATTERNS.keys())
def test_r02_export_pattern_exports_the_functions_it_matches(tmp_path, pattern, expected):
    repo = make_repo(tmp_path, EXPORT_FILES, namespace=pattern + "\n")
    faults_are(repo, R02, *expected)


@needs_r
def test_r02_a_function_used_by_another_module_passes(tmp_path):
    plan = "plan_run <- function(p) .rst_open(p)\nplan_two <- function(p) lapply(p, .rst_open)\n"
    ns = "export(rst_read)\nexport(plan_run)\nexport(plan_two)\n"
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}, namespace=ns), R02)


@needs_r
def test_r02_a_private_function_in_its_own_module_passes(tmp_path):
    plan = ".plan_p <- function() 1\nplan_q <- function() .plan_p()\n"
    ns = "export(rst_read)\nexport(plan_q)\n"
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}, namespace=ns), R02)


GEN_PREFIXES = {"rst": "rst", "gen": "gen", "plan": "plan"}
GEN_IMPORTS = {"rst": [], "gen": [], "plan": []}
GEN_NS = "S3method(.rst_gen, cls)\nexport(rst_read)\nexport(plan_run)\n"
CALL_METHOD = "plan_run <- function(p) .rst_gen.cls(p)\n"
GEN_TEXT = toml(imports=GEN_IMPORTS, prefixes=GEN_PREFIXES)


@needs_r
@pytest.mark.parametrize("name", [R02, R03])
def test_s3method_in_namespace_makes_a_private_method_known(tmp_path, name):
    files = {
        "R/rst.R": RST + ".rst_gen <- function(x) x\n",
        "R/gen.R": ".rst_gen.cls <- function(x) x\n",
        "R/plan.R": CALL_METHOD,
    }
    ref_passes(make_repo(tmp_path, files, GEN_TEXT, namespace=GEN_NS), name)


@needs_r
@pytest.mark.parametrize("name", [R02, R03])
def test_use_method_generic_makes_a_private_method_known(tmp_path, name):
    files = {
        "R/rst.R": RST + ".rst_gen <- function(x) UseMethod('.rst_gen')\n",
        "R/gen.R": ".rst_gen.cls <- function(x) x\n",
        "R/plan.R": CALL_METHOD,
    }
    ref_passes(make_repo(tmp_path, files, GEN_TEXT), name)


@needs_r
@pytest.mark.parametrize(
    ("name", "message"),
    [
        (R02, "R02: R/gen.R:1: .rst_gen.cls is outside the prefix .gen_ of module gen"),
        (R03, unlisted("R/plan.R", 1, "plan", ".rst_gen.cls", "gen")),
    ],
)
def test_a_method_known_by_no_path_is_an_ordinary_function(tmp_path, name, message):
    files = {
        "R/rst.R": RST + ".rst_gen <- function(x) x\n",
        "R/gen.R": ".rst_gen.cls <- function(x) x\n",
        "R/plan.R": CALL_METHOD,
    }
    faults_are(make_repo(tmp_path, files, GEN_TEXT), name, message)


@needs_r
def test_r02_the_third_argument_of_s3method_names_the_method(tmp_path):
    files = {
        "R/gen.R": "fn_a <- function(x) x\ngen_bad <- function() 1\n",
        "R/plan.R": "plan_run <- function(p) rst_read(p) + fn_a(p)\n",
    }
    ns = "S3method(print, cls, fn_a)\nexport(rst_read)\nexport(plan_run)\n"
    imports = {"rst": [], "gen": [], "plan": ["rst"]}
    text = toml(imports=imports, prefixes=GEN_PREFIXES)
    faults_are(
        make_repo(tmp_path, files, text, namespace=ns),
        R02,
        "R02: R/gen.R:2: gen_bad is not exported and does not start with a dot",
    )
    ref_passes(make_repo(tmp_path / "r03", files, text, namespace=ns), R03)


@needs_r
def test_r02_an_if_line_of_namespace_is_evaluated(tmp_path):
    ns = "if (TRUE) export(rst_read)\nif (FALSE) export(plan_run)\n"
    msg = "R02: R/plan.R:1: plan_run is not exported and does not start with a dot"
    faults_are(make_repo(tmp_path, namespace=ns), R02, msg)


@needs_r
def test_r02_private_use_inside_a_module_of_two_files_passes(tmp_path):
    files = {
        "R/cube_a.R": ".cube_x <- function() 1\n",
        "R/cube_b.R": "cube_y <- function() .cube_x()\n",
    }
    ns = "export(rst_read)\nexport(plan_run)\nexport(cube_y)\n"
    prefixes = {**PREFIXES, "cube": "cube"}
    text = toml(modules={"R/cube_*.R": "cube"}, prefixes=prefixes)
    ref_passes(make_repo(tmp_path, files, text, namespace=ns), R02)


@needs_r
def test_r02_the_prefix_is_of_the_module_for_all_its_files_and_for_each_glob(tmp_path):
    files = {
        "R/cube_a.R": ".cube_x <- function() 1\n",
        "R/cube_b.R": "cube_pub <- function() .cube_x()\n.col_z <- function() 1\n",
        "R/col_a.R": ".col_w <- function() 1\n",
        "R/col_b.R": "col_pub <- function() 1\n.cube_v <- function() 1\n",
    }
    ns = "export(rst_read)\nexport(plan_run)\nexport(cube_pub)\nexport(col_pub)\n"
    prefixes = {**PREFIXES, "cube": "cube", "col": "col"}
    text = toml(modules={"R/cube_*.R": "cube", "R/col_*.R": "col"}, prefixes=prefixes)
    faults_are(
        make_repo(tmp_path, files, text, namespace=ns),
        R02,
        "R02: R/cube_b.R:2: .col_z is outside the prefix .cube_ of module cube",
        "R02: R/col_b.R:2: .cube_v is outside the prefix .col_ of module col",
    )


@needs_r
def test_r02_a_file_that_does_not_parse_gives_its_parse_fault(tmp_path):
    text = toml(prefixes={**PREFIXES, "bad": "bad"})
    out = ref_fails(make_repo(tmp_path, {"R/bad.R": "x <- (\n"}, text), R02)
    found = [ln for ln in out.splitlines() if ln.startswith("R02:")]
    assert len(found) == 1 and found[0].startswith("R02: R/bad.R: does not parse"), out


# --- functions made by assign and the like (#37) ----------------------------------------------


def made(rel, line, call):
    """The fault of a call at the top of a file that makes names the rules cannot read."""
    tail = "makes names that the rules cannot read; write each one as NAME <- function(...)"
    return f"{rel}:{line}: {call} {tail}"


@needs_r
def test_r03_a_function_made_by_assign_with_a_fixed_name_is_a_definition(tmp_path):
    files = {
        "R/rst.R": RST
        + 'assign("rst_more", function(p) p)\n'
        + 'assign("rst_top", function(p) p, envir = topenv())\n'
        + 'delayedAssign("rst_lazy", function(p) p)\n',
        "R/plan.R": PLAN
        + "plan_more <- function(p) rst_more(p)\n"
        + "plan_top <- function(p) rst_top(p)\n"
        + "plan_lazy <- function(p) rst_lazy(p)\n",
    }
    text = toml(imports={"rst": [], "plan": []})
    faults_are(
        make_repo(tmp_path, files, text),
        R03,
        unlisted("R/plan.R", 1, "plan", "rst_read", "rst"),
        unlisted("R/plan.R", 2, "plan", "rst_more", "rst"),
        unlisted("R/plan.R", 3, "plan", "rst_top", "rst"),
        unlisted("R/plan.R", 4, "plan", "rst_lazy", "rst"),
    )


@needs_r
def test_r02_names_made_in_a_loop_are_a_fault(tmp_path):
    rst = RST + 'for (n in c("rst_a", "rst_b")) assign(n, function(p) p)\n'
    faults_are(make_repo(tmp_path, {"R/rst.R": rst}), R02, "R02: " + made("R/rst.R", 3, "assign"))


MAKERS = {
    "delayedAssign": 'delayedAssign(paste0("rst_", "x"), 1)\n',
    "makeActiveBinding": 'makeActiveBinding(paste0("rst_", "y"), function() 1, environment())\n',
    "list2env": "list2env(list(rst_z = function() 1), environment())\n",
    "assign": 'base::assign(paste0("rst_", "w"), function() 1)\n',
    "assign ": "assign(...)\n",
    "makeActiveBinding ": (
        'for (nm in c("rst_p", "rst_q")) makeActiveBinding(nm, function() 1, environment())\n'
    ),
    "assign  ": 'assign(c("rst_a", "rst_b"), function() 1)\n',
}


@needs_r
@pytest.mark.parametrize(("call", "line"), MAKERS.items(), ids=MAKERS.keys())
def test_r02_each_call_that_makes_names_at_the_top_is_a_fault(tmp_path, call, line):
    repo = make_repo(tmp_path, {"R/rst.R": RST + line})
    faults_are(repo, R02, "R02: " + made("R/rst.R", 3, call.strip()))


NO_NAMES = {
    "data": 'assign("rst_version", "1.0")\n',
    "own-env": '.rst_env <- new.env()\nassign(paste0("rst_", "k"), 1, envir = .rst_env)\n',
    "local": 'local({\n  assign(paste0("a", "b"), 1)\n})\n',
    "fixed-delayed": 'delayedAssign("rst_lazy", 1)\n',
    "new-env": "e <- list2env(list(a = 1))\n",
    "fixed-binding": "makeActiveBinding(quote(rst_qb), function() 1, environment())\n",
    "pos": 'assign(paste0("rst_", "p"), 1, pos = 1)\n',
    "delayed-other": (
        '.rst_e <- new.env()\ndelayedAssign(paste0("a", "b"), 1, assign.env = .rst_e)\n'
    ),
    "binding-other": (
        '.rst_e <- new.env()\nmakeActiveBinding(paste0("a", "b"), function() 1, .rst_e)\n'
    ),
}


@needs_r
@pytest.mark.parametrize("line", NO_NAMES.values(), ids=NO_NAMES.keys())
def test_r02_calls_that_make_no_unread_name_of_the_package_are_no_fault(tmp_path, line):
    ref_passes(make_repo(tmp_path, {"R/rst.R": RST + line}), R02)


@needs_r
def test_r02_the_fault_names_the_line_of_the_call_in_a_block(tmp_path):
    rst = RST + 'if (TRUE) {\n  x <- 1\n  delayedAssign(paste0("rst_", "x"), 1)\n}\n'
    faults_are(
        make_repo(tmp_path, {"R/rst.R": rst}), R02, "R02: " + made("R/rst.R", 5, "delayedAssign")
    )


@needs_r
def test_r03_assign_into_another_environment_is_no_definition(tmp_path):
    files = {
        "R/rst.R": RST
        + '.rst_env <- new.env()\nassign("rst_more", function(p) p, envir = .rst_env)\n',
        "R/plan.R": PLAN
        + 'assign("plan_more", function(p) p, envir = environment())\n'
        + 'delayedAssign("plan_lazy", function(p) p, assign.env = topenv())\n'
        + "plan_all <- function(p) plan_more(p) + plan_lazy(p)\n",
    }
    text = toml(imports={"rst": [], "plan": []})
    faults_are(
        make_repo(tmp_path, files, text), R03, unlisted("R/plan.R", 1, "plan", "rst_read", "rst")
    )


@needs_r
def test_r02_export_pattern_matches_a_function_made_by_assign(tmp_path):
    files = {
        "R/rst.R": RST + 'assign("rst_more", function(p) p)\n',
        "R/plan.R": PLAN + "plan_more <- function(p) rst_more(p)\n",
    }
    ns = 'exportPattern("^rst_[a-z]+$")\nexport(plan_run)\nexport(plan_more)\n'
    ref_passes(make_repo(tmp_path, files, namespace=ns), R02)


@needs_r
def test_r02_assign_inside_a_function_is_no_fault(tmp_path):
    rst = RST + 'rst_set <- function(e) assign("x", 1, envir = e)\n'
    ns = DEFAULT_NS + "export(rst_set)\n"
    ref_passes(make_repo(tmp_path, {"R/rst.R": rst}, namespace=ns), R02)


@needs_r
def test_r01_and_r03_give_the_same_fault(tmp_path):
    rst = RST + 'for (n in c("rst_a", "rst_b")) assign(n, function(p) p)\n'
    repo = make_repo(tmp_path, {"R/rst.R": rst})
    for name in (R01, R03):
        rule = name[5:8].upper()
        assert f"{rule}: " + made("R/rst.R", 3, "assign") in ref_fails(repo, name), name


# --- the table [prefixes] ------------------------------------------------------------------------

TWO_NAMES = {"R/plan.R": "plan_run <- function(p) 1\nplan_bad <- function() 2\n"}
STOPS = [
    (toml(prefixes=None), "R02: .prumo.toml: missing key prefixes"),
    (toml(top='prefixes = "x"', prefixes=None), "R02: .prumo.toml: prefixes must be a table"),
    (
        toml(prefixes={"rst": ["r"], "plan": "plan"}),
        "R02: .prumo.toml: prefixes.rst must be a text",
    ),
]


@needs_r
@pytest.mark.parametrize(("text", "message"), STOPS)
def test_r02_a_wrong_prefixes_table_stops_the_check_with_one_line(tmp_path, text, message):
    faults_are(make_repo(tmp_path, TWO_NAMES, text), R02, message)


@needs_r
def test_r02_the_faults_of_the_rows_come_with_the_faults_of_names(tmp_path):
    files = {
        "R/rst.R": "rst_read <- function(p) 1\n",
        "R/plan.R": "plan_run <- function(p) 1\n",
        "R/cube.R": ".other <- function() 1\ncube_f <- function() 1\n",
        "R/kit.R": ".kit_x <- function() 1\nkit_f <- function() 1\n",
    }
    prefixes = {"rst": "a", "plan": "a", "kit": "bad_x", "ghost": "gh"}
    faults_are(
        make_repo(tmp_path, files, toml(prefixes=prefixes)),
        R02,
        "R02: R/cube.R:2: cube_f is not exported and does not start with a dot",
        "R02: R/kit.R:2: kit_f is not exported and does not start with a dot",
        "R02: cube is a module with no row in prefixes",
        "R02: prefixes has a row for ghost, which is not a module",
        "R02: prefixes.kit: invalid prefix bad_x",
        "R02: prefixes: a is the prefix of more than one module: plan, rst",
    )


BAD_PREFIXES = ["", "1a", "a_b", "a.b", "a-b", "a b"]


@needs_r
def test_r02_a_prefix_is_letters_and_digits_and_starts_with_a_letter(tmp_path):
    files = {f"R/m{i}.R": f"m{i}_f <- function() 1\n" for i in range(len(BAD_PREFIXES))}
    files["R/ok1.R"] = "ok1_f <- function() 1\n.A9_x <- function() 1\n"
    files["R/ok2.R"] = "ok2_f <- function() 1\n.z_y <- function() 1\n"
    prefixes = {f"m{i}": value for i, value in enumerate(BAD_PREFIXES)}
    prefixes |= {"rst": "rst", "plan": "plan", "ok1": "A9", "ok2": "z"}
    expected = [f"R02: prefixes.m{i}: invalid prefix {v}" for i, v in enumerate(BAD_PREFIXES)]
    repo = make_repo(tmp_path, files, toml(prefixes=prefixes), namespace='exportPattern("^[^.]")\n')
    faults_are(repo, R02, *expected)


# --- NAMESPACE, read by R ------------------------------------------------------------------------


@needs_r
def test_r02_a_missing_namespace_is_one_fault(tmp_path):
    faults_are(make_repo(tmp_path, namespace=None), R02, "R02: NAMESPACE is missing")


@needs_r
@pytest.mark.parametrize("name", [R01, R03])
def test_r01_and_r03_a_missing_namespace_is_no_fault(tmp_path, name):
    ref_passes(make_repo(tmp_path, namespace=None), name)


@needs_r
@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("text", ["export(\n", "bogus(x)\n"], ids=["syntax", "directive"])
def test_a_namespace_that_r_cannot_read_is_one_fault(tmp_path, rule, text):
    out = ref_fails(make_repo(tmp_path, namespace=text), CHECKS[rule])
    found = [ln for ln in out.splitlines() if ln.startswith(f"{rule}:")]
    assert len(found) == 1, out
    assert found[0].startswith(f"{rule}: NAMESPACE cannot be read: "), out


@needs_r
def test_r03_with_a_broken_namespace_a_method_call_is_no_fault(tmp_path):
    files = {
        "R/rst.R": RST + ".rst_gen <- function(x) x\n",
        "R/gen.R": ".rst_gen.cls <- function(x) x\n",
        "R/plan.R": CALL_METHOD,
    }
    out = ref_fails(make_repo(tmp_path, files, GEN_TEXT, namespace=GEN_NS + "bogus(x)\n"), R03)
    found = [ln for ln in out.splitlines() if ln.startswith("R03:")]
    assert len(found) == 1 and found[0].startswith("R03: NAMESPACE cannot be read: "), out


@needs_r
def test_r01_a_renamed_import_is_known_by_its_new_name(tmp_path):
    files = {
        "R/rst.R": "rst_read <- function(path) mine(path)\n",
        "R/plan.R": "plan_run <- function(p) mine(p)\n",
    }
    repo = make_repo(tmp_path, files, namespace="importFrom(terra, mine = rast)\n")
    faults_are(repo, R01, "R01: R/plan.R:1: terra is used outside R/rst.R")


# --- R03 -----------------------------------------------------------------------------------------

NO_ROW = toml(imports={"rst": [], "plan": []})


@needs_r
def test_r03_a_module_with_no_row_fails(tmp_path):
    text = toml(imports={"rst": []})
    ref_fails(make_repo(tmp_path, text=text), R03, "R03: plan is a module with no row in imports")


@needs_r
def test_r03_a_row_for_no_module_fails(tmp_path):
    text = toml(imports={**IMPORTS, "ghost": []})
    ref_fails(make_repo(tmp_path, text=text), R03, "R03: imports has a row for ghost")


@needs_r
def test_r03_a_use_of_a_module_not_in_the_row_fails(tmp_path):
    text = toml(imports={"rst": [], "plan": []})
    msg = unlisted("R/plan.R", 1, "plan", "rst_read", "rst")
    faults_are(make_repo(tmp_path, text=text), R03, msg)


@needs_r
def test_r03_a_use_of_a_private_function_counts(tmp_path):
    text = toml(imports={"rst": [], "plan": []})
    plan = "plan_run <- function(p) .rst_open(p)\n"
    msg = unlisted("R/plan.R", 1, "plan", ".rst_open", "rst")
    faults_are(make_repo(tmp_path, {"R/plan.R": plan}, text), R03, msg)


@needs_r
def test_r03_a_row_entry_that_is_not_used_fails(tmp_path):
    plan = "plan_run <- function(p) p\n"
    msg = "R03: plan lists rst in imports but does not import it"
    ref_fails(make_repo(tmp_path, {"R/plan.R": plan}), R03, msg)


@needs_r
def test_r03_a_name_in_a_comment_is_not_a_use(tmp_path):
    plan = "# rst_read(p)\nplan_run <- function(p) p\n"
    text = toml(imports={"rst": [], "plan": []})
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}, text), R03)


@needs_r
def test_r03_a_cycle_fails(tmp_path):
    files = {
        "R/rst.R": "rst_read <- function(p) plan_run(p)\n",
        "R/plan.R": "plan_run <- function(p) rst_read(p)\n",
    }
    text = toml(imports={"rst": ["plan"], "plan": ["rst"]})
    ref_fails(make_repo(tmp_path, files, text), R03, "R03: import cycle plan -> rst -> plan")


@needs_r
def test_r03_one_module_for_all_files_needs_one_empty_row(tmp_path):
    text = toml(modules={"R/*.R": "engine"}, imports={"engine": []})
    ref_passes(make_repo(tmp_path, text=text), R03)


@needs_r
def test_r03_a_glob_module_has_one_row_for_its_files(tmp_path):
    files = {
        "R/cube_a.R": "cube_x <- function() rst_read(1)\n",
        "R/cube_b.R": "cube_y <- function() plan_run(cube_x())\n",
    }
    modules = {"R/cube_*.R": "cube"}
    ok = toml(modules=modules, imports={"rst": [], "plan": ["rst"], "cube": ["rst", "plan"]})
    ref_passes(make_repo(tmp_path, files, ok), R03)
    bad = toml(modules=modules, imports={"rst": [], "plan": ["rst"], "cube": ["rst"]})
    msg = unlisted("R/cube_b.R", 1, "cube", "plan_run", "plan")
    faults_are(make_repo(tmp_path / "bad", files, bad), R03, msg)


@needs_r
def test_r03_a_file_with_no_modules_row_is_a_module_named_by_the_file(tmp_path):
    out = ref_fails(make_repo(tmp_path, text=toml(modules=None, imports={})), R03)
    assert "rst is a module with no row" in out and "plan is a module with no row" in out, out


@needs_r
def test_r03_a_fault_names_each_place_file_line_and_function(tmp_path):
    rst = RST + "rst_write <- function(path) 1\n"
    plan = (
        "plan_run <- function(p) rst_read(p) + rst_write(p)\n"
        "plan_two <- function(p) 1\n"
        "plan_three <- function(p) rst_read(p)\n"
    )
    text = toml(imports={"rst": [], "plan": []})
    faults_are(
        make_repo(tmp_path, {"R/rst.R": rst, "R/plan.R": plan}, text),
        R03,
        unlisted("R/plan.R", 1, "plan", "rst_read", "rst"),
        unlisted("R/plan.R", 1, "plan", "rst_write", "rst"),
        unlisted("R/plan.R", 3, "plan", "rst_read", "rst"),
        ordered=True,
    )


@needs_r
def test_r03_a_function_defined_in_two_modules_is_a_use_of_each(tmp_path):
    files = {
        "R/a.R": "shared <- function() 1\n",
        "R/b.R": "shared <- function() 2\n",
        "R/c.R": "c_run <- function() shared()\n",
    }
    text = toml(imports={"rst": [], "plan": ["rst"], "a": [], "b": [], "c": []})
    faults_are(
        make_repo(tmp_path, files, text),
        R03,
        unlisted("R/c.R", 1, "c", "shared", "a"),
        unlisted("R/c.R", 1, "c", "shared", "b"),
    )


# --- R03: the layer order ------------------------------------------------------------------------

NO_DEFAULTS = {"R/rst.R": None, "R/plan.R": None}
LAYERED = {
    **NO_DEFAULTS,
    "R/top.R": (
        "top_run <- function(p) mid_run(p) + peer_run(p)\n"
        "top_listed <- function(p) low_run(p)\n"
        "top_unlisted <- function(p) deep_run(p)\n"
    ),
    "R/mid.R": "mid_run <- function(p) low_run(p)\nmid_same <- function(p) peer_run(p)\n",
    "R/peer.R": "peer_run <- function(p) deep_run(p)\n",
    "R/low.R": "low_run <- function(p) p\n",
    "R/deep.R": "deep_run <- function(p) p\n",
}
LAYERED_IMPORTS = {
    "top": ["mid", "peer", "low"],
    "mid": ["low", "peer"],
    "peer": ["deep"],
    "low": [],
    "deep": [],
}
LAYERS = [["top"], ["mid", "peer"], ["low", "deep"]]


@needs_r
def test_r03_layers_a_use_is_right_in_its_own_layer_or_one_layer_down(tmp_path):
    text = toml(imports=LAYERED_IMPORTS, layers=LAYERS)
    faults_are(
        make_repo(tmp_path, LAYERED, text),
        R03,
        too_far("R/top.R", 2, "top", "low_run", "low"),
        too_far("R/top.R", 3, "top", "deep_run", "deep"),
    )


@needs_r
def test_r03_layers_a_layer_of_two_modules_takes_uses_from_the_layer_above(tmp_path):
    files = {
        **NO_DEFAULTS,
        "R/top.R": "top_run <- function(p) mid_run(p) + peer_run(p)\n",
        "R/mid.R": "mid_run <- function(p) p\n",
        "R/peer.R": "peer_run <- function(p) p\n",
    }
    imports = {"top": ["mid", "peer"], "mid": [], "peer": []}
    text = toml(imports=imports, layers=[["top"], ["mid", "peer"]])
    ref_passes(make_repo(tmp_path, files, text), R03)


LAYER_CASES = {
    "one-down": ([["plan"], ["rst"]], []),
    "upwards": ([["rst"], ["plan"]], [too_far("R/plan.R", 1, "plan", "rst_read", "rst")]),
    "same-layer": ([["plan", "rst"]], []),
}


@needs_r
@pytest.mark.parametrize(("layers", "expected"), LAYER_CASES.values(), ids=LAYER_CASES.keys())
def test_r03_layers_upwards_fails_and_the_same_layer_passes_also_when_the_row_lists_it(
    tmp_path, layers, expected
):
    repo = make_repo(tmp_path, text=toml(layers=layers))
    if expected:
        faults_are(repo, R03, *expected)
    else:
        ref_passes(repo, R03)


@needs_r
def test_r03_layers_a_cycle_inside_one_layer_still_fails(tmp_path):
    text = toml(imports={"rst": ["plan"], "plan": ["rst"]}, layers=[["plan", "rst"]])
    repo = make_repo(tmp_path, CYCLE_FILES, text)
    faults_are(repo, R03, "R03: import cycle plan -> rst -> plan")


COMMON_FILES = {
    **NO_DEFAULTS,
    "R/top.R": "top_run <- function(p) shared_run(p)\n",
    "R/low.R": "low_run <- function(p) shared_run(p)\n",
    "R/shared.R": "shared_run <- function(p) p\n",
}
COMMON_IMPORTS = {"top": ["shared"], "low": ["shared"], "shared": []}


@needs_r
def test_r03_common_a_module_of_any_layer_may_use_a_common_module(tmp_path):
    files = {**COMMON_FILES, "R/mid.R": "mid_run <- function(p) p\n"}
    imports = {**COMMON_IMPORTS, "mid": []}
    text = toml(imports=imports, layers=[["top"], ["mid"], ["low"]], common=["shared"])
    ref_passes(make_repo(tmp_path, files, text), R03)


@needs_r
def test_r03_common_a_common_module_may_use_common_modules(tmp_path):
    files = {
        **NO_DEFAULTS,
        "R/top.R": "top_run <- function(p) p\n",
        "R/shared.R": "shared_run <- function(p) base_run(p)\n",
        "R/base.R": "base_run <- function(p) p\n",
    }
    imports = {"top": [], "shared": ["base"], "base": []}
    text = toml(imports=imports, layers=[["top"]], common=["shared", "base"])
    ref_passes(make_repo(tmp_path, files, text), R03)


@needs_r
def test_r03_common_a_common_module_that_uses_a_layer_module_fails(tmp_path):
    text = toml(layers=[["rst"]], common=["plan"])
    fault = in_a_layer("R/plan.R", 1, "plan", "rst_read", "rst")
    faults_are(make_repo(tmp_path, text=text), R03, fault)


COMMON_FAULTS = {
    "needs-layers": (None, ["plan"], ["R03: common: it needs layers"]),
    "empty-needs-layers": (None, [], ["R03: common: it needs layers"]),
    "ghost": ([["plan"], ["rst"]], ["ghost"], ["R03: common: ghost is not a module"]),
    "no-layer-declared": ([], ["plan"], ["R03: layers: no layer is declared"]),
}


@needs_r
@pytest.mark.parametrize(
    ("layers", "common", "expected"), COMMON_FAULTS.values(), ids=COMMON_FAULTS.keys()
)
def test_r03_common_faults(tmp_path, layers, common, expected):
    text = toml(layers=layers, common=common)
    faults_are(make_repo(tmp_path, text=text), R03, *expected)


@needs_r
def test_r03_common_a_module_in_a_layer_and_in_common_is_checked_by_its_row_only(tmp_path):
    text = toml(imports={"rst": [], "plan": []}, layers=[["plan"], ["rst"]], common=["rst"])
    faults_are(
        make_repo(tmp_path, text=text),
        R03,
        "R03: layers: rst is in a layer and in common",
        unlisted("R/plan.R", 1, "plan", "rst_read", "rst"),
    )


@needs_r
@pytest.mark.parametrize("common", [[], ["rst", "rst"]], ids=["empty", "twice"])
def test_r03_common_an_empty_list_and_a_name_twice_are_no_fault(tmp_path, common):
    layers = [["plan"], ["rst"]] if not common else [["plan"]]
    ref_passes(make_repo(tmp_path, text=toml(layers=layers, common=common)), R03)


@needs_r
@pytest.mark.parametrize("top", ['common = "x"', 'common = ["plan", 1]'])
def test_r03_common_of_the_wrong_type_stops_the_check(tmp_path, top):
    msg = "R03: .prumo.toml: common must be a list of texts"
    text = toml(layers=[["plan"], ["rst"]], top=top)
    faults_are(make_repo(tmp_path, text=text), R03, msg)


CYCLE_FILES = {
    "R/rst.R": "rst_read <- function(p) plan_run(p)\n",
    "R/plan.R": "plan_run <- function(p) rst_read(p)\n",
}
IMPORTS_CASES = {
    "unlisted": (
        {},
        {"rst": [], "plan": []},
        [unlisted("R/plan.R", 1, "plan", "rst_read", "rst")],
    ),
    "not-used": (
        {"R/plan.R": "plan_run <- function(p) p\n"},
        IMPORTS,
        ["R03: plan lists rst in imports but does not import it"],
    ),
    "no-row": ({}, {"rst": []}, ["R03: plan is a module with no row in imports"]),
    "cycle": (
        CYCLE_FILES,
        {"rst": ["plan"], "plan": ["rst"]},
        [too_far("R/rst.R", 1, "rst", "plan_run", "plan"), "R03: import cycle plan -> rst -> plan"],
    ),
}


@needs_r
@pytest.mark.parametrize(
    ("files", "imports", "expected"), IMPORTS_CASES.values(), ids=IMPORTS_CASES.keys()
)
def test_r03_layers_the_checks_of_imports_still_run(tmp_path, files, imports, expected):
    text = toml(imports=imports, layers=[["plan"], ["rst"]])
    faults_are(make_repo(tmp_path, files, text), R03, *expected)


WRONG_TYPES = ['layers = "x"', 'layers = [["plan"], "rst"]', 'layers = [["plan"], [1]]']


@needs_r
@pytest.mark.parametrize("top", WRONG_TYPES)
def test_r03_layers_of_the_wrong_type_stop_the_check(tmp_path, top):
    msg = "R03: .prumo.toml: layers must be a list of lists of texts"
    faults_are(make_repo(tmp_path, text=toml(top=top)), R03, msg)


@needs_r
def test_r03_layers_an_empty_layer_and_a_name_that_is_no_module_fail(tmp_path):
    text = toml(layers=[["plan"], ["rst", "ghost"], []])
    faults_are(
        make_repo(tmp_path, text=text),
        R03,
        "R03: layers: layer 3 is empty",
        "R03: layers: ghost is not a module",
    )


@needs_r
def test_r03_layers_with_no_layer_declared_fails(tmp_path):
    out = ref_fails(make_repo(tmp_path, text=toml(layers=[])), R03)
    assert "R03: layers: no layer is declared" in out.splitlines(), out


BAD_PLACE = {
    "no-layer": ([["rst"]], "R03: layers: plan is in no layer"),
    "two-layers": ([["plan"], ["rst"], ["plan"]], "R03: layers: plan is in more than one layer"),
}


@needs_r
@pytest.mark.parametrize(("layers", "message"), BAD_PLACE.values(), ids=BAD_PLACE.keys())
def test_r03_layers_a_module_with_no_single_layer_is_checked_by_its_row_only(
    tmp_path, layers, message
):
    text = toml(imports={"rst": [], "plan": []}, layers=layers)
    faults_are(
        make_repo(tmp_path, text=text),
        R03,
        message,
        unlisted("R/plan.R", 1, "plan", "rst_read", "rst"),
    )


# --- [modules] -----------------------------------------------------------------------------------


@needs_r
def test_modules_an_exact_path_beats_a_glob(tmp_path):
    files = {
        "R/cube_a.R": ".cube_a_x <- function() 1\n",
        "R/cube_b.R": ".cube_b_y <- function() 1\n",
    }
    prefixes = {**PREFIXES, "cube": "cube", "beta": "beta"}
    text = toml(modules={"R/cube_*.R": "cube", "R/cube_b.R": "beta"}, prefixes=prefixes)
    msg = "R02: R/cube_b.R:1: .cube_b_y is outside the prefix .beta_ of module beta"
    faults_are(make_repo(tmp_path, files, text), R02, msg)


@needs_r
def test_modules_the_glob_with_fewer_wildcards_wins(tmp_path):
    files = {"R/cube_a.R": ".narrow_x <- function() 1\n"}
    modules = {"R/c*.R": "wide", "R/cu*b*_a.R": "narrow"}
    text = toml(modules=modules, prefixes={**PREFIXES, "wide": "wide"})
    msg = "R02: R/cube_a.R:1: .narrow_x is outside the prefix .wide_ of module wide"
    faults_are(make_repo(tmp_path, files, text), R02, msg)


@needs_r
def test_modules_the_longer_glob_wins_between_equal_wildcards(tmp_path):
    files = {"R/cube_a.R": ".short_x <- function() 1\n"}
    modules = {"R/c*_a.R": "short", "R/cube_*.R": "cube"}
    text = toml(modules=modules, prefixes={**PREFIXES, "cube": "cube"})
    msg = "R02: R/cube_a.R:1: .short_x is outside the prefix .cube_ of module cube"
    faults_are(make_repo(tmp_path, files, text), R02, msg)


@needs_r
@pytest.mark.parametrize("rule", RULES)
def test_modules_a_key_that_matches_no_file_fails(tmp_path, rule):
    text = toml(modules={"R/ghost_*.R": "ghost"})
    ref_fails(make_repo(tmp_path, text=text), CHECKS[rule], f"{rule}: R/ghost_*.R")


# --- round 2: S3 methods, import(), local names, operators, parse faults, globs, names ----------

GENERIC = RST + ".rst_fmt <- function(x) UseMethod('.rst_fmt')\n.rst_fmt.default <- function(x) x\n"
METHOD_NAMESPACE = (
    "S3method(.rst_fmt,plan_obj)\nexport(rst_read)\nexport(plan_run)\nexport(rst_show)\n"
)


def method_repo(tmp_path, rst_extra, text=None):
    """rst defines the private generic .rst_fmt; plan defines the method .rst_fmt.plan_obj."""
    files = {
        "R/rst.R": GENERIC + rst_extra,
        "R/plan.R": PLAN + ".rst_fmt.plan_obj <- function(x) x\n",
    }
    return make_repo(tmp_path, files, text, namespace=METHOD_NAMESPACE)


@needs_r
@pytest.mark.parametrize("name", [R02, R03])
def test_a_method_is_not_a_private_name_of_the_module_that_defines_it(tmp_path, name):
    repo = method_repo(tmp_path, "rst_show <- function(x) .rst_fmt.plan_obj(x)\n")
    ref_passes(repo, name)


@needs_r
def test_r01_import_of_an_owned_package_fails(tmp_path):
    msg = "R01: NAMESPACE: import(terra) hides which names come from terra; use importFrom"
    ref_fails(make_repo(tmp_path, namespace="import(terra)\n"), R01, msg)


@needs_r
def test_r01_a_library_call_at_the_top_of_the_owner_is_a_use(tmp_path):
    files = {"R/rst.R": "library(terra)\nrst_read <- function(path) path\n"}
    ref_passes(make_repo(tmp_path, files), R01)


LOCAL_PLAN = {
    "formal": "plan_run <- function(crs) { rast <- crs + 1; rast }\n",
    "arrow": "plan_run <- function(p) { crs <- 1; crs + p }\n",
    "equals": "plan_run <- function(p) { crs = 1; crs + p }\n",
}


@needs_r
@pytest.mark.parametrize("plan", LOCAL_PLAN.values(), ids=LOCAL_PLAN.keys())
def test_r03_a_name_the_function_binds_is_not_a_use(tmp_path, plan):
    files = {"R/rst.R": "crs <- function(x) x\n", "R/plan.R": plan}
    text = toml(imports={"rst": [], "plan": []})
    ref_passes(make_repo(tmp_path, files, text), R03)


@needs_r
@pytest.mark.parametrize(
    "other",
    ["plan_two <- function(p) lapply(p, crs)\n", "plan_two <- function(p) crs(1)\n"],
    ids=["symbol", "call"],
)
def test_r03_a_name_in_a_function_that_does_not_bind_it_is_a_use(tmp_path, other):
    files = {"R/rst.R": "crs <- function(x) x\n", "R/plan.R": LOCAL_PLAN["formal"] + other}
    msg = unlisted("R/plan.R", 2, "plan", "crs", "rst")
    faults_are(make_repo(tmp_path, files, NO_ROW), R03, msg)
    ref_passes(make_repo(tmp_path / "ok", files, toml(imports={"rst": [], "plan": ["rst"]})), R03)


@needs_r
def test_r03_a_bound_name_hides_a_symbol_never_a_call(tmp_path):
    files = {"R/rst.R": "crs <- function(x) x\n", "R/plan.R": "plan_run <- function(crs) crs(1)\n"}
    msg = unlisted("R/plan.R", 1, "plan", "crs", "rst")
    faults_are(make_repo(tmp_path, files, NO_ROW), R03, msg)
    ref_passes(make_repo(tmp_path / "ok", files, toml(imports={"rst": [], "plan": ["rst"]})), R03)


BOUND_DEEP = {
    "loop": "plan_run <- function(p) { for (crs in p) print(crs) }\n",
    "nested_arrow": "plan_run <- function(p) { if (p) { crs <- 1 }; crs }\n",
    "nested_equals": "plan_run <- function(p) { if (p) { crs = 1 }; crs }\n",
    "loop_body": "plan_run <- function(p) { for (i in p) { crs <- i }; crs }\n",
}


@needs_r
@pytest.mark.parametrize("plan", BOUND_DEEP.values(), ids=BOUND_DEEP.keys())
def test_r03_a_loop_variable_or_a_nested_assignment_binds_the_name(tmp_path, plan):
    files = {"R/rst.R": "crs <- function(x) x\n", "R/plan.R": plan}
    ref_passes(make_repo(tmp_path, files, NO_ROW), R03)


@needs_r
def test_r03_a_right_assignment_binds_the_name_but_a_super_assignment_does_not(tmp_path):
    rst = {"R/rst.R": "crs <- function(x) x\n"}
    bound = {**rst, "R/plan.R": "plan_run <- function(p) { 1 -> crs; crs + p }\n"}
    ref_passes(make_repo(tmp_path, bound, NO_ROW), R03)
    outer = {**rst, "R/plan.R": "plan_run <- function(p) { 1 ->> crs; crs + p }\n"}
    msg = unlisted("R/plan.R", 1, "plan", "crs", "rst")
    faults_are(make_repo(tmp_path / "outer", outer, NO_ROW), R03, msg)


@needs_r
def test_r03_an_assignment_in_a_nested_function_does_not_bind_the_name_outside(tmp_path):
    plan = "plan_run <- function(p) { g <- function() { crs <- 1; crs }; lapply(p, crs) }\n"
    files = {"R/rst.R": "crs <- function(x) x\n", "R/plan.R": plan}
    msg = unlisted("R/plan.R", 1, "plan", "crs", "rst")
    faults_are(make_repo(tmp_path, files, NO_ROW), R03, msg)


@needs_r
@pytest.mark.parametrize("rule", RULES)
def test_modules_two_files_with_one_basename_and_no_row_fail(tmp_path, rule):
    files = {"R/a/x.R": "x_a <- function() 1\n", "R/b/x.R": "x_b <- function() 2\n"}
    text = toml(imports={"rst": [], "plan": ["rst"], "x": []})
    msg = f"{rule}: R/b/x.R: module x is also R/a/x.R; name one in [modules]"
    ref_fails(make_repo(tmp_path, files, text), CHECKS[rule], msg)


OPS = {"R/ops.R": "`%+%` <- function(a, b) paste(a, b)\n", "R/plan.R": "f <- function(p) p %+% 1\n"}


@needs_r
def test_r03_an_infix_operator_is_a_use(tmp_path):
    text = toml(imports={"rst": [], "ops": [], "plan": ["ops"]})
    ref_passes(make_repo(tmp_path, OPS, text), R03)
    bad = toml(imports={"rst": [], "ops": [], "plan": []})
    msg = unlisted("R/plan.R", 1, "plan", "%+%", "ops")
    faults_are(make_repo(tmp_path / "bad", OPS, bad), R03, msg)


@needs_r
def test_r03_a_file_that_does_not_parse_gives_only_its_parse_fault(tmp_path):
    text = toml(imports={"rst": [], "plan": ["rst"], "bad": ["rst"]})
    out = ref_fails(make_repo(tmp_path, {"R/bad.R": "x <- (\n"}, text), R03, "R/bad.R: does not")
    assert "bad lists" not in out, out


@needs_r
def test_modules_a_star_does_not_match_a_slash(tmp_path):
    files = {
        "R/rst.R": "engine_a <- function() 1\n",
        "R/plan.R": "engine_b <- function() 1\n",
        "R/sub/x.R": ".engine_f <- function() 1\n",
    }
    text = toml(modules={"R/*.R": "engine"}, prefixes={"engine": "engine", "x": "x"})
    ns = "export(engine_a)\nexport(engine_b)\n"
    msg = "R02: R/sub/x.R:1: .engine_f is outside the prefix .x_ of module x"
    faults_are(make_repo(tmp_path, files, text, namespace=ns), R02, msg)
    files = {"R/sub/x.R": "x_fn <- function() .rst_open()\n"}
    text = toml(modules={"R/*.R": "engine"}, imports={"engine": []})
    msg = "R03: x is a module with no row in imports"
    ref_fails(make_repo(tmp_path / "r03", files, text), R03, msg)


@needs_r
def test_modules_a_glob_with_a_reversed_range_matches_no_file(tmp_path):
    text = toml(modules={"R/[z-a].R": "m"})
    msg = "R03: R/[z-a].R: matches no R file under code"
    faults_are(make_repo(tmp_path, text=text), R03, msg)


@needs_r
def test_modules_a_question_mark_does_not_match_a_slash(tmp_path):
    files = {"R/sub/x.R": "x_fn <- function() 1\n"}
    ref_fails(
        make_repo(tmp_path, files, toml(modules={"R/sub?x.R": "m"})),
        R03,
        "R03: R/sub?x.R: matches no R file under code",
    )


@needs_r
@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("name", ["bad name", "a/b", ""], ids=["space", "slash", "empty"])
def test_modules_an_invalid_module_name_fails(tmp_path, rule, name):
    text = toml(modules={"R/plan.R": name})
    msg = f"{rule}: .prumo.toml: modules.R/plan.R: invalid module name {name}"
    ref_fails(make_repo(tmp_path, text=text), CHECKS[rule], msg)


@needs_r
def test_modules_a_name_with_dot_dash_and_digits_is_valid(tmp_path):
    text = toml(modules={"R/plan.R": "my-mod.v_2"}, imports={"rst": [], "my-mod.v_2": ["rst"]})
    ref_passes(make_repo(tmp_path, text=text), R03)


# --- the tables ----------------------------------------------------------------------------------

FAULTS = [
    ("R01", toml(code=None), "R01: .prumo.toml: missing key code"),
    ("R02", toml(code=None), "R02: .prumo.toml: missing key code"),
    ("R03", toml(code=None), "R03: .prumo.toml: missing key code"),
    ("R01", toml(code='"R"'), "R01: .prumo.toml: code must be a list"),
    ("R02", toml(code='"R"'), "R02: .prumo.toml: code must be a list"),
    ("R03", toml(code='"R"'), "R03: .prumo.toml: code must be a list"),
    ("R02", toml(top='modules = "R/a.R"'), "R02: .prumo.toml: modules must be a table"),
    ("R03", toml(top='modules = "R/a.R"'), "R03: .prumo.toml: modules must be a table"),
    ("R02", toml(modules={"R/a.R": ["m"]}), "R02: .prumo.toml: modules.R/a.R must be a text"),
    ("R03", toml(modules={"R/a.R": ["m"]}), "R03: .prumo.toml: modules.R/a.R must be a text"),
    ("R01", toml(owners={"terra": ["R/rst.R"]}), "R01: .prumo.toml: owners.terra must be a text"),
    ("R03", toml(imports=None), "R03: .prumo.toml: missing key imports"),
    ("R03", toml(top='imports = "x"', imports=None), "R03: .prumo.toml: imports must be a table"),
]


@needs_r
@pytest.mark.parametrize(("rule", "text", "message"), FAULTS)
def test_a_wrong_table_fails_with_one_clean_line(tmp_path, rule, text, message):
    out = ref_fails(make_repo(tmp_path, text=text), CHECKS[rule], message)
    assert "Traceback" not in out, out
    assert "skipped" not in out, out


# --- no Rscript ----------------------------------------------------------------------------------


@pytest.mark.parametrize("rule", RULES)
def test_without_rscript_the_check_fails_and_never_skips(tmp_path, rule):
    repo = make_repo(tmp_path)
    env = {"PATH": path_without(tmp_path / "bin", "Rscript")}
    assert shutil.which("Rscript", path=env["PATH"]) is None
    out = ref_fails(repo, CHECKS[rule], f"{rule}: Rscript", env_extra=env)
    assert "skipped" not in out, out
    assert len([ln for ln in out.splitlines() if ln.startswith(f"{rule}:")]) == 1, out


# --- the catalog and the runner ------------------------------------------------------------------


def test_the_catalog_lists_r_for_r01_r02_and_r03():
    rules = {r["id"]: r for r in tomllib.loads((ROOT / "rules.toml").read_text())["rule"]}
    assert "r" in rules["R01"]["languages"]
    assert "r" in rules["R02"]["languages"]
    assert "r" in rules["R03"]["languages"]


def test_the_runner_has_an_r_check_for_r01_r02_and_r03(tmp_path):
    toml_text = runner_decl("r", rules=RULES)
    repo = make_sample(tmp_path, language="r", toml=toml_text)
    _, lines = run_prumo(repo)
    for rid in RULES:
        assert f"{rid} skip: prumo has no r check for it" not in lines, (rid, lines)
        assert status(lines, rid) in ("pass", "fail"), (rid, lines)
