"""Tests of R01, R02 and R03 on R sample repos: owners, private names and imports for R.

The code is read with R's parser, so these tests are skipped where Rscript is not installed; the
workflow r-checks.yml runs them with R. The test of a missing Rscript runs everywhere.
"""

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


def toml(owners=OWNERS, modules=None, imports=IMPORTS, code='["R"]', top=""):
    """The text of .prumo.toml for an R sample; a None value leaves the key or table out."""
    lines = ['language = "r"', 'rules = ["R01", "R02", "R03"]']
    if code is not None:
        lines.append(f"code = {code}")
    lines.append(top)
    for name, rows in (("owners", owners), ("modules", modules), ("imports", imports)):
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


def make_repo(tmp_path, files=None, text=None, namespace=""):
    """A sample R repo with the files of R/ given; `text` is the whole .prumo.toml."""
    extra = {**FILES, **(files or {}), "NAMESPACE": namespace}
    extra[DECLARATION] = toml() if text is None else text
    return make_r_repo(tmp_path, "git", extra)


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


@needs_r
def test_r01_import_from_makes_an_unqualified_call_a_use(tmp_path):
    rst = "rst_read <- function(path) rast(path)\n"
    plan = "plan_run <- function(p) rast(p)\n"
    files = {"R/rst.R": rst, "R/plan.R": plan}
    repo = make_repo(tmp_path, files, namespace="importFrom(terra, rast)\n")
    ref_fails(repo, R01, "R01: R/plan.R:1: terra is used outside R/rst.R")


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


@needs_r
@pytest.mark.parametrize(
    "line",
    ["plan_run <- function(p) .rst_open(p)", "plan_run <- function(p) lapply(p, .rst_open)"],
    ids=["call", "argument"],
)
def test_r02_a_private_function_of_another_module_fails(tmp_path, line):
    msg = "R02: R/plan.R:1: plan uses private .rst_open of rst"
    ref_fails(make_repo(tmp_path, {"R/plan.R": line + "\n"}), R02, msg)


@needs_r
def test_r02_a_public_function_across_modules_passes(tmp_path):
    ref_passes(make_repo(tmp_path), R02)


@needs_r
def test_r02_a_private_function_in_its_own_module_passes(tmp_path):
    ref_passes(make_repo(tmp_path, {"R/plan.R": ".p <- function() 1\nq <- function() .p()\n"}), R02)


@needs_r
def test_r02_a_private_name_in_a_comment_or_string_passes(tmp_path):
    plan = "# .rst_open(p)\nplan_run <- function(p) '.rst_open'\n"
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}), R02)


@needs_r
def test_r02_a_private_name_the_package_does_not_define_passes(tmp_path):
    plan = "plan_run <- function(p) c(.Machine$integer.max, .libPaths())\n"
    ref_passes(make_repo(tmp_path, {"R/plan.R": plan}), R02)


NO_ROW = toml(imports={"rst": [], "plan": []})
CALL_METHOD = "plan_run <- function(p) .gen.cls(p)\n"


@needs_r
@pytest.mark.parametrize("name", [R02, R03])
def test_s3method_in_namespace_makes_a_private_method_known(tmp_path, name):
    files = {
        "R/rst.R": RST + ".gen <- function(x) x\n",
        "R/gen.R": ".gen.cls <- function(x) x\n",
        "R/plan.R": CALL_METHOD,
    }
    text = toml(imports={"rst": [], "gen": [], "plan": []})
    ref_passes(make_repo(tmp_path, files, text, namespace="S3method(.gen, cls)\n"), name)


@needs_r
@pytest.mark.parametrize("name", [R02, R03])
def test_use_method_generic_makes_a_private_method_known(tmp_path, name):
    files = {
        "R/rst.R": RST + ".gen <- function(x) UseMethod('.gen')\n",
        "R/gen.R": ".gen.cls <- function(x) x\n",
        "R/plan.R": CALL_METHOD,
    }
    text = toml(imports={"rst": [], "gen": [], "plan": []})
    ref_passes(make_repo(tmp_path, files, text), name)


@needs_r
def test_r02_a_private_method_known_by_no_path_is_a_fault(tmp_path):
    files = {
        "R/rst.R": RST + ".gen <- function(x) x\n",
        "R/gen.R": ".gen.cls <- function(x) x\n",
        "R/plan.R": CALL_METHOD,
    }
    msg = "R02: R/plan.R:1: plan uses private .gen.cls of gen"
    ref_fails(make_repo(tmp_path, files), R02, msg)


@needs_r
def test_r02_private_use_inside_a_module_of_two_files_passes(tmp_path):
    files = {
        "R/cube_a.R": ".cube_x <- function() 1\n",
        "R/cube_b.R": "cube_y <- function() .cube_x()\n",
    }
    text = toml(modules={"R/cube_*.R": "cube"}, imports={"rst": [], "plan": ["rst"], "cube": []})
    ref_passes(make_repo(tmp_path, files, text), R02)


@needs_r
def test_r02_private_use_between_two_modules_of_a_glob_fails(tmp_path):
    files = {
        "R/cube_a.R": ".cube_x <- function() 1\n",
        "R/col_b.R": "col_y <- function() .cube_x()\n",
    }
    text = toml(modules={"R/cube_*.R": "cube", "R/col_*.R": "col"})
    msg = "R02: R/col_b.R:1: col uses private .cube_x of cube"
    ref_fails(make_repo(tmp_path, files, text), R02, msg)


@needs_r
def test_r02_a_file_that_does_not_parse_fails(tmp_path):
    ref_fails(make_repo(tmp_path, {"R/bad.R": "x <- (\n"}), R02, "R02: R/bad.R: does not parse")


# --- R03 -----------------------------------------------------------------------------------------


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
    msg = "R03: plan uses rst, which its row in imports does not list"
    ref_fails(make_repo(tmp_path, text=text), R03, msg)


@needs_r
def test_r03_a_use_of_a_private_function_counts(tmp_path):
    text = toml(imports={"rst": [], "plan": []})
    plan = "plan_run <- function(p) .rst_open(p)\n"
    msg = "R03: plan uses rst, which its row in imports does not list"
    ref_fails(make_repo(tmp_path, {"R/plan.R": plan}, text), R03, msg)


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
    msg = "R03: cube uses plan, which its row in imports does not list"
    ref_fails(make_repo(tmp_path / "bad", files, bad), R03, msg)


@needs_r
def test_r03_a_file_with_no_modules_row_is_a_module_named_by_the_file(tmp_path):
    out = ref_fails(make_repo(tmp_path, text=toml(modules=None, imports={})), R03)
    assert "rst is a module with no row" in out and "plan is a module with no row" in out, out


# --- [modules] -----------------------------------------------------------------------------------


@needs_r
def test_modules_an_exact_path_beats_a_glob(tmp_path):
    files = {"R/cube_a.R": ".cube_a_x <- function() 1\n", "R/cube_b.R": "cube_b <- .cube_a_x()\n"}
    text = toml(modules={"R/cube_*.R": "cube", "R/cube_b.R": "beta"})
    ref_fails(make_repo(tmp_path, files, text), R02, "R02: R/cube_b.R:1: beta uses private")


@needs_r
def test_modules_the_glob_with_fewer_wildcards_wins(tmp_path):
    files = {"R/cube_a.R": "cube_a <- function() .rst_open()\n"}
    modules = {"R/c*.R": "wide", "R/cu*b*_a.R": "narrow"}
    text = toml(modules=modules)
    ref_fails(make_repo(tmp_path, files, text), R02, "R02: R/cube_a.R:1: wide uses private")


@needs_r
def test_modules_the_longer_glob_wins_between_equal_wildcards(tmp_path):
    files = {"R/cube_a.R": "cube_a <- function() .rst_open()\n"}
    text = toml(modules={"R/c*_a.R": "short", "R/cube_*.R": "cube"})
    ref_fails(make_repo(tmp_path, files, text), R02, "R02: R/cube_a.R:1: cube uses private")


@needs_r
@pytest.mark.parametrize("rule", RULES)
def test_modules_a_key_that_matches_no_file_fails(tmp_path, rule):
    text = toml(modules={"R/ghost_*.R": "ghost"})
    ref_fails(make_repo(tmp_path, text=text), CHECKS[rule], f"{rule}: R/ghost_*.R")


# --- round 2: S3 methods, import(), local names, operators, parse faults, globs, names ----------

GENERIC = RST + ".fmt <- function(x) UseMethod('.fmt')\n.fmt.default <- function(x) x\n"
METHOD_NAMESPACE = "S3method(.fmt,plan_obj)\n"


def method_repo(tmp_path, rst_extra, text=None):
    """rst defines the private generic .fmt; plan defines the method .fmt.plan_obj for it."""
    files = {
        "R/rst.R": GENERIC + rst_extra,
        "R/plan.R": PLAN + ".fmt.plan_obj <- function(x) x\n",
    }
    return make_repo(tmp_path, files, text, namespace=METHOD_NAMESPACE)


@needs_r
@pytest.mark.parametrize("name", [R02, R03])
def test_a_method_is_not_a_private_name_of_the_module_that_defines_it(tmp_path, name):
    repo = method_repo(tmp_path, "rst_fmt <- function(x) .fmt.plan_obj(x)\n")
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


USES_RST = "R03: plan uses rst, which its row in imports does not list"


@needs_r
@pytest.mark.parametrize(
    "other",
    ["plan_two <- function(p) lapply(p, crs)\n", "plan_two <- function(p) crs(1)\n"],
    ids=["symbol", "call"],
)
def test_r03_a_name_in_a_function_that_does_not_bind_it_is_a_use(tmp_path, other):
    files = {"R/rst.R": "crs <- function(x) x\n", "R/plan.R": LOCAL_PLAN["formal"] + other}
    ref_fails(make_repo(tmp_path, files, NO_ROW), R03, USES_RST)
    ref_passes(make_repo(tmp_path / "ok", files, toml(imports={"rst": [], "plan": ["rst"]})), R03)


@needs_r
def test_r03_a_bound_name_hides_a_symbol_never_a_call(tmp_path):
    files = {"R/rst.R": "crs <- function(x) x\n", "R/plan.R": "plan_run <- function(crs) crs(1)\n"}
    ref_fails(make_repo(tmp_path, files, NO_ROW), R03, USES_RST)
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
    ref_fails(make_repo(tmp_path / "outer", outer, NO_ROW), R03, USES_RST)


@needs_r
def test_r03_an_assignment_in_a_nested_function_does_not_bind_the_name_outside(tmp_path):
    plan = "plan_run <- function(p) { g <- function() { crs <- 1; crs }; lapply(p, crs) }\n"
    files = {"R/rst.R": "crs <- function(x) x\n", "R/plan.R": plan}
    ref_fails(make_repo(tmp_path, files, NO_ROW), R03, USES_RST)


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
    msg = "R03: plan uses ops, which its row in imports does not list"
    ref_fails(make_repo(tmp_path / "bad", OPS, bad), R03, msg)


@needs_r
def test_r03_a_file_that_does_not_parse_gives_only_its_parse_fault(tmp_path):
    text = toml(imports={"rst": [], "plan": ["rst"], "bad": ["rst"]})
    out = ref_fails(make_repo(tmp_path, {"R/bad.R": "x <- (\n"}, text), R03, "R/bad.R: does not")
    assert "bad lists" not in out, out


@needs_r
def test_modules_a_star_does_not_match_a_slash(tmp_path):
    files = {"R/sub/x.R": "x_fn <- function() .rst_open()\n"}
    text = toml(modules={"R/*.R": "engine"}, imports={"engine": [], "x": ["engine"]})
    msg = "R02: R/sub/x.R:1: x uses private .rst_open of engine"
    ref_fails(make_repo(tmp_path, files, text), R02, msg)
    text = toml(modules={"R/*.R": "engine"}, imports={"engine": []})
    msg = "R03: x is a module with no row in imports"
    ref_fails(make_repo(tmp_path / "r03", files, text), R03, msg)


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
    assert sorted(rules["R03"]["languages"]) == ["python", "r"]


def test_the_runner_has_an_r_check_for_r01_r02_and_r03(tmp_path):
    toml_text = runner_decl("r", rules=RULES)
    repo = make_sample(tmp_path, language="r", toml=toml_text)
    _, lines = run_prumo(repo)
    for rid in RULES:
        assert f"{rid} skip: prumo has no r check for it" not in lines, (rid, lines)
        assert status(lines, rid) in ("pass", "fail"), (rid, lines)
