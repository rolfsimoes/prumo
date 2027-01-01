"""The tests in tests/ are the tests of the package and of the provider files, no more.

The public mirror leaves out the private files: `.prumo/`, the agent files and the flow
workflows. So `pytest tests` must pass on a mirror tree, and no test in `tests/` opens a private
file. A test that reads one lives in `.prumo/tests/` (names `test_*.py`, but not `test_rNN_*`).
README.md, RULES.md, rules.toml, check/action.yml, check.yml and r-checks.yml are mirrored,
so tests/ may read them.
"""

import ast
import pathlib

import pytest

from tests.helpers import PRIVATE_NAMES, ROOT

THIS = pathlib.Path(__file__).name
# The tests of this folder, except this one (it names the private files to look for them).
TEST_FILES = sorted(p for p in (ROOT / "tests").glob("*.py") if p.name != THIS)
READERS = {"section", "llms_line", "must_section"}


# The helpers that run the runner, with the index of the argument that is the repo to check. A
# run on the prumo tree itself reads private files (llms.txt for R17, `.prumo/`), so a test in
# tests/ runs it on a mirror-like copy instead.
RUNS = {
    "run_prumo": 0,
    "run_release": 0,
    "run_release_err": 0,
    "run_check": 1,
    "run_check_err": 1,
    "run_check_in": 2,
    "run_check_in_err": 2,
    "run_init": 0,
}
ON_ROOT = "a run of the runner on the prumo tree"


def roots_of(tree):
    """The names bound to the repo top, each with the path parts below it.

    ROOT, its import aliases (`ROOT as BASE`) and names assigned from them
    (`BASE = ROOT`, `DOCS = ROOT / "docs"`).
    """
    roots = {"ROOT": []}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "ROOT" and alias.asname:
                    roots[alias.asname] = []
    assigns = [n for n in ast.walk(tree) if isinstance(n, ast.Assign) and len(n.targets) == 1]
    for _ in range(len(assigns)):
        changed = False
        for node in assigns:
            target = node.targets[0]
            parts = flatten(node.value, roots)
            if isinstance(target, ast.Name) and parts and parts[0] == "ROOT":
                if roots.get(target.id) != parts[1:]:
                    roots[target.id] = parts[1:]
                    changed = True
        if not changed:
            break
    return roots


def flatten(node, roots):
    """The parts of a path built with `/` or `.joinpath(...)`, left to right.

    A name bound to the repo top becomes "ROOT" and the parts below it; a string stays; any other
    name gives its name; anything else gives None.
    """
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return flatten(node.left, roots) + flatten(node.right, roots)
    if is_joinpath(node):
        found = flatten(node.func.value, roots)
        for arg in node.args:
            found += flatten(arg, roots)
        return found
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.Name):
        return ["ROOT", *roots[node.id]] if node.id in roots else [node.id]
    return [None]


def is_joinpath(node):
    """True for a call `<path>.joinpath(...)`."""
    func = node.func if isinstance(node, ast.Call) else None
    return isinstance(func, ast.Attribute) and func.attr == "joinpath"


def private_hit(path):
    """The private name that a joined path ends with, or None."""
    joined = "/".join(part for part in path if part)
    for name in PRIVATE_NAMES:
        if joined == name or joined.endswith("/" + name) or joined.startswith(name + "/"):
            return name
    return None


def reads_of(path):
    """(line, private name) for each place a test file opens a private file of the repo.

    It also gives (line, ON_ROOT) for each run of the runner on the prumo tree.
    """
    tree = ast.parse(path.read_text())
    roots = roots_of(tree)
    found = set()
    for node in ast.walk(tree):
        is_path = isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
        if is_path or is_joinpath(node):
            parts = flatten(node, roots)
            if parts[0] == "ROOT" and private_hit(parts[1:]):
                found.add((node.lineno, private_hit(parts[1:])))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            func = node.func.id
            if func in READERS and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and private_hit([arg.value]):
                    found.add((node.lineno, private_hit([arg.value])))
            at = RUNS.get(func)
            if at is not None and len(node.args) > at:
                if flatten(node.args[at], roots)[0] == "ROOT":
                    found.add((node.lineno, ON_ROOT))
    return sorted(found)


def test_the_scan_finds_a_planted_read(tmp_path):
    planted = tmp_path / "t.py"
    planted.write_text(
        "from tests.helpers import ROOT\n"
        'x = (ROOT / ".github" / "workflows" / "prumo.yml").read_text()\n'
        'y = (ROOT / "AGENTS.md").read_text()\n'
        'z = section("llms.txt", "Docs")\n'
        'ok = (ROOT / "README.md").read_text()\n'
    )
    assert [name for _, name in reads_of(planted)] == [
        ".github/workflows/prumo.yml",
        "AGENTS.md",
        "llms.txt",
    ]


def test_the_scan_finds_reads_through_aliases_and_joinpath(tmp_path):
    planted = tmp_path / "t.py"
    planted.write_text(
        "from tests.helpers import ROOT as TOP\n"
        "from tests.helpers import ROOT as ALSO\n"
        "BASE = TOP\n"
        'FLOWS = BASE / ".github" / "workflows"\n'
        'a = (FLOWS / "mirror.yml").read_text()\n'
        'b = TOP.joinpath("CLAUDE.md").read_text()\n'
        'c = ALSO.joinpath(".github", "dependabot.yml").read_text()\n'
        'd = (BASE / "docs").joinpath("x", "llms.txt").read_text()\n'
        'ok = BASE.joinpath("README.md").read_text()\n'
        'other = (tmp_path / "AGENTS.md").read_text()\n'
    )
    assert reads_of(planted) == [
        (5, ".github/workflows/mirror.yml"),
        (6, "CLAUDE.md"),
        (7, ".github/dependabot.yml"),
        (8, "llms.txt"),
    ]


def test_the_scan_finds_a_run_of_the_runner_on_the_prumo_tree(tmp_path):
    planted = tmp_path / "t.py"
    planted.write_text(
        "from tests.helpers import ROOT\n"
        "HERE = ROOT\n"
        'a = run_prumo(ROOT, "--release")\n'
        "b = run_release(HERE)\n"
        'c = run_check_in_err(ROOT, "check", ROOT)\n'
        'd = run_check("check", ROOT)\n'
        'ok = run_check_in_err(ROOT, "check", repo)\n'
        "ok2 = run_prumo(repo, prumo=ROOT)\n"
    )
    assert reads_of(planted) == [(n, ON_ROOT) for n in (3, 4, 5, 6)]


def test_the_scan_finds_an_init_run_on_the_prumo_tree(tmp_path):
    planted = tmp_path / "t.py"
    planted.write_text(
        "from tests.helpers import ROOT\n"
        'a = run_init(ROOT, "--language", "python")\n'
        "ok = run_init(repo)\n"
        "ok2 = run_init(repo, prumo=ROOT)\n"
    )
    assert reads_of(planted) == [(2, ON_ROOT)]


@pytest.mark.parametrize("path", TEST_FILES, ids=lambda p: p.name)
def test_no_test_in_tests_opens_a_private_file(path):
    assert reads_of(path) == [], f"{path.name} reads a private file; move it to .prumo/tests/"


def test_tests_hold_no_copy_of_the_references():
    assert not (ROOT / "tests" / "prumo").exists()


# prumo knows the files of a fork flow only from the declaration of a repo: no file of the
# package, the provider, the rules or the shared test helpers names such a tool.
FLOW_WORDS = ["bot" + "-flow", "sync" + "-fork", "upstream" + "-pr", "mirror" + ".yml"]
KNOWS_NO_FLOW = [
    *sorted((ROOT / "prumo").glob("*.py")),
    *sorted((ROOT / "references").glob("*.py")),
    *sorted((ROOT / "templates").iterdir()),
    ROOT / "rules.toml",
    ROOT / "RULES.md",
    ROOT / "tests" / "helpers.py",
    ROOT / "tests" / "runner_helpers.py",
]


@pytest.mark.parametrize("path", KNOWS_NO_FLOW, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_package_or_rule_file_names_a_fork_flow_tool(path):
    text = path.read_text(encoding="utf-8")
    assert [word for word in FLOW_WORDS if word in text] == [], path.name


def test_the_private_names_of_the_tests_come_from_the_declaration_of_prumo():
    import tomllib

    listed = tomllib.loads((ROOT / ".prumo.toml").read_text())["private"]
    assert set(PRIVATE_NAMES) == {"AGENTS.md", "CLAUDE.md", "llms.txt", ".prumo", *listed}
