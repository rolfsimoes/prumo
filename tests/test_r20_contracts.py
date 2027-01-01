"""Tests of R20, complete S3 contracts, on R sample repos.

A contract lists S3 generics and the classes that each of them must have a method for. The code is
read with R's parser, so these tests are skipped where Rscript is not installed; the workflow
r-checks.yml runs them with R. The test of a missing Rscript runs everywhere.
"""

import shutil

import pytest

from tests.helpers import DECLARATION, make_r_repo, path_without, ref_fails, ref_passes, run_ref

SKIP_REASON = "R reference tests run in r-checks.yml"
needs_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason=SKIP_REASON)
R20 = "test_r20_contracts.py"
HEAD = 'language = "r"\nrules = ["R20"]\ncode = ["R"]\n'
OP = '\n[contracts.op]\ngenerics = [".op_*"]\nclasses = ["build", "eval"]\n'
GEO = '\n[contracts.geo]\ngenerics = ["geo_area"]\nclasses = ["grid.cell", "plain"]\n'

# A complete contract. .op_img: build is registered, eval is registered with a third argument.
# .op_val: build is registered, eval is known only by its definition, default is free.
# .op_check matches the pattern but is not a generic.
OP_CLEAN = """\
.op_img <- function(x, ...) UseMethod(".op_img")
.op_val <- function(x, ...) UseMethod(".op_val")
.op_check <- function(x) stopifnot(is.list(x))
.op_img.build <- function(x, ...) 1
.op_img_eval_fn <- function(x, ...) 2
.op_val.build <- function(x, ...) 3
.op_val.eval <- function(x, ...) 4
.op_val.default <- function(x, ...) 5
"""
# A class name with a dot: grid.cell is known by its definition, plain is registered.
GEO_CLEAN = """\
geo_area <- function(x, ...) UseMethod("geo_area")
geo_area.grid.cell <- function(x, ...) 1
geo_area.plain <- function(x, ...) 2
"""
NAMESPACE_CLEAN = """\
S3method(.op_img, build)
S3method(.op_img, eval, .op_img_eval_fn)
S3method(.op_val, build)
S3method(.op_val, default)
S3method(geo_area, plain)
"""

# One sample with many faults: a missing class, a class found by its definition, one found by a
# registration with a third argument, a generic that has only a default method, a name that is not
# a generic, and a pattern that matches nothing.
FAULTY = """\
.op_img <- function(x, ...) UseMethod(".op_img")
.op_img.build <- function(x, ...) 1
.op_img.other <- function(x, ...) 2
.op_val <- function(x, ...) UseMethod(".op_val")
.op_val.build <- function(x, ...) 3
.op_val.eval <- function(x, ...) 4
.op_val.default <- function(x, ...) 5
.op_val_spare_fn <- function(x, ...) 6
.op_raw <- function(x, ...) UseMethod(".op_raw")
.op_raw.default <- function(x, ...) 7
.op_check <- function(x) stopifnot(is.list(x))
"""
FAULTY_NAMESPACE = "S3method(.op_val, spare, .op_val_spare_fn)\nS3method(.op_raw, default)\n"
FAULTY_TOML = (
    HEAD + '\n[contracts.op]\ngenerics = [".op_*", "nothing_*", ".op_check"]\n'
    'classes = ["build", "eval"]\n'
)
FAULTY_LINES = [
    "R20: contracts.op: .op_img has no method for eval",
    "R20: contracts.op: .op_img has a method for other, which classes does not list",
    "R20: contracts.op: .op_val has a method for spare, which classes does not list",
    "R20: contracts.op: .op_raw has no method for build",
    "R20: contracts.op: .op_raw has no method for eval",
    "R20: contracts.op: nothing_* matches no generic of the package",
    "R20: contracts.op: .op_check matches no generic of the package",
]


def make_repo(tmp_path, code=OP_CLEAN + GEO_CLEAN, namespace=NAMESPACE_CLEAN, text=None, **files):
    """A sample R repo with R/code.R; `text` is the whole .prumo.toml; a None leaves a file out."""
    extra = {"R/hello.R": None, "R/code.R": code, "NAMESPACE": namespace}
    extra[DECLARATION] = HEAD + OP + GEO if text is None else text
    extra.update(files)
    return make_r_repo(tmp_path, "git", extra)


def r20_lines(out):
    """The fault lines of R20 in the output of a run, without the pytest decoration."""
    found = []
    for line in out.splitlines():
        line = line.strip().removeprefix("E").strip().removeprefix("AssertionError: ")
        if line.startswith("R20:") and line not in found:
            found.append(line)
    return found


def faults(repo):
    """The R20 lines of a failing run, sorted."""
    code, out = run_ref(repo, R20)
    assert code == 1, out
    assert "Traceback" not in out, out
    return sorted(r20_lines(out))


# --- complete contracts --------------------------------------------------------------------------


@needs_r
def test_a_complete_contract_passes(tmp_path):
    ref_passes(make_repo(tmp_path), R20)


@needs_r
def test_every_fault_of_a_contract_is_one_line(tmp_path):
    repo = make_repo(tmp_path, FAULTY, FAULTY_NAMESPACE, FAULTY_TOML)
    assert faults(repo) == sorted(FAULTY_LINES)


@needs_r
def test_a_generic_in_two_contracts_is_reported_once_at_the_second(tmp_path):
    first = '\n[contracts.raster]\ngenerics = [".op_img"]\nclasses = ["build", "eval"]\n'
    text = HEAD + first + OP + GEO
    expected = ["R20: contracts.op: .op_img is also in contracts.raster"]
    assert faults(make_repo(tmp_path, text=text)) == expected


@needs_r
def test_the_longest_generic_wins(tmp_path):
    # .op.img is a generic, so it is no method of .op; .op.img.build is a method of .op.img.
    code = """\
.op <- function(x, ...) UseMethod(".op")
.op.img <- function(x, ...) UseMethod(".op.img")
.op.build <- function(x, ...) 1
.op.img.build <- function(x, ...) 2
"""
    text = HEAD + '\n[contracts.op]\ngenerics = [".op", ".op.img"]\nclasses = ["build"]\n'
    ref_passes(make_repo(tmp_path, code, "", text), R20)


# --- the table -----------------------------------------------------------------------------------

TABLE = [
    ("", "missing key contracts"),
    ('contracts = "x"\n', "contracts must be a table"),
    ("\n[contracts]\n", "contracts has no contract"),
    ('\n[contracts]\nop = "x"\n', "contracts.op must be a table"),
    ('\n[contracts.op]\nclasses = ["a"]\n', "contracts.op: missing key generics"),
    ('\n[contracts.op]\ngenerics = ["a"]\n', "contracts.op: missing key classes"),
    (
        '\n[contracts.op]\ngenerics = "a"\nclasses = ["a"]\n',
        "contracts.op: generics must be a list of texts",
    ),
    (
        '\n[contracts.op]\ngenerics = ["a"]\nclasses = [1]\n',
        "contracts.op: classes must be a list of texts",
    ),
    (
        '\n[contracts.op]\ngenerics = []\nclasses = ["a"]\n',
        "contracts.op: generics is empty",
    ),
    (
        '\n[contracts.op]\ngenerics = ["a"]\nclasses = []\n',
        "contracts.op: classes is empty",
    ),
    (
        '\n[contracts.op]\ngenerics = ["a"]\nclasses = ["a"]\nextra = 1\n',
        "contracts.op: unknown key extra",
    ),
]


@needs_r
@pytest.mark.parametrize(("body", "message"), TABLE, ids=[m for _, m in TABLE])
def test_a_wrong_table_stops_the_check_with_one_line(tmp_path, body, message):
    repo = make_repo(tmp_path, text=HEAD + body)
    assert faults(repo) == [f"R20: .prumo.toml: {message}"]


# --- files that R cannot use ---------------------------------------------------------------------


@needs_r
def test_a_file_that_does_not_parse_gives_only_its_parse_fault(tmp_path):
    repo = make_repo(tmp_path, FAULTY, FAULTY_NAMESPACE, FAULTY_TOML, **{"R/bad.R": "f <- ( {\n"})
    lines = faults(repo)
    assert len(lines) == 1, lines
    assert lines[0].startswith("R20: R/bad.R: does not parse: "), lines


@needs_r
def test_a_generic_made_by_assign_is_a_generic(tmp_path):
    code = (OP_CLEAN + GEO_CLEAN).replace(".op_val.eval <- function(x, ...) 4\n", "")
    made = code.replace(
        '.op_val <- function(x, ...) UseMethod(".op_val")',
        'assign(".op_val", function(x, ...) UseMethod(".op_val"))',
    )
    plain = faults(make_repo(tmp_path / "a", code))
    assert plain and faults(make_repo(tmp_path / "b", made)) == plain


@needs_r
def test_methods_made_in_a_loop_are_a_fault(tmp_path):
    loop = 'for (k in c("build", "eval")) assign(paste0(".op_new.", k), function(x, ...) 1)\n'
    repo = make_repo(tmp_path, **{"R/more.R": loop})
    tail = "makes names that the rules cannot read; write each one as NAME <- function(...)"
    assert faults(repo) == [f"R20: R/more.R:1: assign {tail}"]


@needs_r
def test_a_missing_namespace_is_one_fault(tmp_path):
    repo = make_repo(tmp_path, FAULTY, None, FAULTY_TOML)
    assert faults(repo) == ["R20: NAMESPACE is missing"]


@needs_r
def test_a_namespace_that_r_cannot_read_is_one_fault(tmp_path):
    repo = make_repo(tmp_path, FAULTY, "export(\n", FAULTY_TOML)
    lines = faults(repo)
    assert len(lines) == 1, lines
    assert lines[0].startswith("R20: NAMESPACE cannot be read: "), lines


def test_without_rscript_the_check_fails_and_never_skips(tmp_path):
    repo = make_repo(tmp_path)
    env = {"PATH": path_without(tmp_path / "bin", "Rscript")}
    assert shutil.which("Rscript", path=env["PATH"]) is None
    out = ref_fails(repo, R20, "R20: Rscript", env_extra=env)
    assert "skipped" not in out, out
    assert len([ln for ln in out.splitlines() if ln.startswith("R20:")]) == 1, out
