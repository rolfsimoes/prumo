"""Tests that the catalog files agree with each other."""

import ast
import re
import tomllib

import pytest

from tests.helpers import DECLARATION, MANDATORY, ROOT, version

REFERENCES = ROOT / "references"
LANGUAGES = ["python", "bash", "javascript", "r"]
ALL = LANGUAGES
# The catalog: per rule, the reference tests (the helpers `files.py` and
# `architecture.py` are checked apart), the languages where the rule has a check, and the files
# that run on a release.
TESTS = {
    "R01": ["test_r01_owners.py"],
    "R02": ["test_r02_private_names.py"],
    "R03": ["test_r03_imports.py"],
    "R06": ["test_r06_restricted.py"],
    "R07": ["test_r07_no_site_data.py"],
    "R08": ["test_r08_self_contained.py"],
    "R09": ["test_r09_agent_files_root.py"],
    "R10": ["test_r10_lint.py"],
    "R15": ["test_r15_release_tag.py"],
    "R16": ["test_r16_semver.py", "test_r16_version_step.py"],
    "R18": ["test_r18_claude_md.py", "test_r18_llms_covers_code.py", "test_r18_private_tests.py"],
    "R19": ["test_r19_decisions.py"],
    "R20": ["test_r20_contracts.py"],
}
RULE_LANGUAGES = {
    "R01": ALL,
    "R02": ALL,
    "R03": ALL,
    "R06": ALL,
    "R07": ALL,
    "R08": ALL,
    "R09": ALL,
    "R10": ALL,
    "R15": ALL,
    "R16": ALL,
    "R18": ALL,
    "R19": ALL,
    "R20": ["r"],
}
RELEASE = {
    "R07": ["test_r07_no_site_data.py"],
    "R08": ["test_r08_self_contained.py"],
    "R10": ["test_r10_lint.py"],
    "R15": ["test_r15_release_tag.py"],
    "R16": ["test_r16_semver.py"],
    "R19": ["test_r19_decisions.py"],
}
HELPERS = {"files.py", "architecture.py"}
IDS = [f"R{n:02d}" for n in range(1, 21)]
TITLES = {
    "R01": "One owner per dependency (ports and adapters)",
    "R02": "Information hiding",
    "R03": "Acyclic dependencies",
    "R04": "Single source of truth",
    "R05": "Entry point only dispatches",
    "R06": "Restricted calls stay with their owner",
    "R07": "No site data",
    "R08": "Self-contained",
    "R09": "Agent files only at the root",
    "R10": "Lint and format in the suite",
    "R11": "The package ships only the product",
    "R12": "Each check failure names its id",
    "R13": "Docs links resolve",
    "R14": "Mutation tests",
    "R15": "Release tag matches the version",
    "R16": "Semantic versioning",
    "R17": "llms.txt follows the llms.txt format",
    "R18": "Private tests",
    "R19": "Decisions as rule and reason",
    "R20": "Complete S3 contracts",
}
FIELDS = ["Concept:", "Rule:", "Why:", "Fix:", "Checked by:", "Source:"]
# A reference is not a copy: it runs from prumo's own tree, so the first line says what it checks
# and no more. The line starts "# prumo R07: " with the ids of the rules that list the file, and
# ends with a dot.
HEADER = re.compile(r"^# prumo (R\d\d(?: R\d\d)*): \S.*\.$")
RUNNABLE = re.compile(r"test_r\d\d_.*")
COPIED = "Copied from prumo"
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def rules():
    return tomllib.loads((ROOT / "rules.toml").read_text())["rule"]


def listed_files():
    """Map each listed file name (in references/) to the ids that list it."""
    found = {}
    for rule in rules():
        for path in rule.get("files", []):
            found.setdefault(path, []).append(rule["id"])
    return found


def pyproject():
    return tomllib.loads((ROOT / "pyproject.toml").read_text())


def test_version_is_semver():
    assert SEMVER.match(pyproject()["project"]["version"])


def test_version_file_is_gone_and_the_references_folder_holds_the_references():
    assert not (ROOT / "VERSION").exists()
    assert REFERENCES.is_dir()
    assert (REFERENCES / "test_r07_no_site_data.py").is_file()


def test_the_version_is_0_13_1_with_check_scripts_that_drop_cdpath():
    assert pyproject()["project"]["version"] == "0.13.1"
    declared = tomllib.loads((ROOT / DECLARATION).read_text())
    assert "version" not in declared


def test_pyproject_is_a_package():
    data = pyproject()
    assert data["build-system"]["build-backend"] == "setuptools.build_meta"
    assert any(req.startswith("setuptools") for req in data["build-system"]["requires"])
    project = data["project"]
    assert project["name"] == "prumo-bot"
    assert project["version"] == version()
    assert project["requires-python"] == ">=3.11"
    assert "MIT" in str(project["license"])
    assert project["optional-dependencies"]["test"] == ["pytest", "pytest-xdist", "ruff", "pyyaml"]
    assert data["tool"]["setuptools"]["packages"] == ["prumo"]


def test_only_r08_skips_when_excepted():
    flagged = [r["id"] for r in rules() if r.get("skips_when_excepted")]
    assert flagged == ["R08"]
    assert all(
        isinstance(r["skips_when_excepted"], bool) for r in rules() if "skips_when_excepted" in r
    )


def test_rules_are_r01_to_r20_in_order():
    assert [r["id"] for r in rules()] == IDS


def test_rule_titles_and_fields():
    for rule in rules():
        assert rule["title"] == TITLES[rule["id"]]
        assert rule["concept"].strip()
        assert isinstance(rule["mandatory"], bool)


def test_r16_is_optional_semantic_versioning():
    rule = next(r for r in rules() if r["id"] == "R16")
    assert rule["concept"] == "Semantic versioning"
    assert rule["mandatory"] is False


def test_r17_is_an_optional_map_checked_by_the_checker():
    rule = next(r for r in rules() if r["id"] == "R17")
    assert rule["concept"] == "Agent-readable map"
    assert rule["mandatory"] is False
    assert rule["checker"] is True
    assert "files" not in rule


def test_r18_is_optional_private_tests():
    rule = next(r for r in rules() if r["id"] == "R18")
    assert rule["concept"] == "Testing the private files"
    assert rule["mandatory"] is False
    assert rule["files"] == [
        "files.py",
        "test_r18_claude_md.py",
        "test_r18_llms_covers_code.py",
        "test_r18_private_tests.py",
    ]
    assert rule["languages"] == ALL
    assert "release" not in rule


def test_r19_is_optional_decisions_as_rule_and_reason():
    rule = next(r for r in rules() if r["id"] == "R19")
    assert rule["concept"] == "Documented rationale"
    assert rule["mandatory"] is False
    assert rule["files"] == ["files.py", "test_r19_decisions.py"]
    assert rule["languages"] == ALL
    assert rule["release"] == ["test_r19_decisions.py"]


def test_r20_is_optional_complete_s3_contracts_for_r_only():
    rule = next(r for r in rules() if r["id"] == "R20")
    assert rule["concept"] == "Interface contract"
    assert rule["mandatory"] is False
    assert rule["files"] == ["files.py", "architecture.py", "test_r20_contracts.py"]
    assert rule["languages"] == ["r"]
    assert "release" not in rule
    assert "checker" not in rule


def test_the_catalog_has_no_adoption_table():
    data = tomllib.loads((ROOT / "rules.toml").read_text())
    assert "adoption" not in data


def test_checker_flag_only_on_r17():
    assert [r["id"] for r in rules() if r.get("checker")] == ["R17"]
    assert all(isinstance(r["checker"], bool) for r in rules() if "checker" in r)


def test_r17_text():
    body = rules_md_section("R17")
    assert body.startswith("R17 llms.txt follows the llms.txt format")
    checked = body.split("Checked by:")[1].split("Source:")[0]
    assert "prumo/__main__.py" in checked
    assert "agent" in checked and "question" in checked
    assert "llms.txt" in checked


def test_mandatory_set():
    found = {r["id"] for r in rules() if r["mandatory"]}
    assert found == set(MANDATORY)


def test_rules_md_headings_match():
    text = (ROOT / "RULES.md").read_text()
    heads = re.findall(r"^## (R\d\d) (.+?)\s*$", text, re.MULTILINE)
    assert [h[0] for h in heads] == IDS
    assert {h[0]: h[1] for h in heads} == {r["id"]: r["title"] for r in rules()}


@pytest.mark.parametrize("rule_id", IDS)
def test_rules_md_section_fields(rule_id):
    text = (ROOT / "RULES.md").read_text()
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    body = next(s for s in sections if s.startswith(rule_id + " "))
    lines = body.splitlines()
    for field in FIELDS:
        assert any(line.startswith(field) for line in lines), field


@pytest.mark.parametrize("rule_id", IDS)
def test_rules_md_fix_comes_right_after_why(rule_id):
    # `prumo rule RNN` prints Rule, Why and Fix: the builder reads what to do after the reason.
    text = (ROOT / "RULES.md").read_text()
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    lines = next(s for s in sections if s.startswith(rule_id + " ")).splitlines()
    why = next(i for i, line in enumerate(lines) if line.startswith("Why:"))
    assert lines[why + 1].startswith("Fix: ") and len(lines[why + 1]) > len("Fix: "), lines


def test_listed_files_exist():
    assert listed_files()
    for path in listed_files():
        assert (REFERENCES / path).is_file(), path


def test_the_reference_tests_of_each_rule():
    found = {
        r["id"]: [n for n in r["files"] if RUNNABLE.fullmatch(n)] for r in rules() if r.get("files")
    }
    assert found == TESTS


def test_the_helpers_are_listed_by_the_rules_that_use_them():
    listed = listed_files()
    assert set(listed) & HELPERS == HELPERS
    every = [
        "R01",
        "R02",
        "R03",
        "R06",
        "R07",
        "R08",
        "R09",
        "R10",
        "R15",
        "R16",
        "R18",
        "R19",
        "R20",
    ]
    assert listed["files.py"] == every
    assert listed["architecture.py"] == ["R01", "R02", "R03", "R06", "R20"]


def test_r10_takes_its_file_list_from_files_and_has_no_second_copy():
    text = (REFERENCES / "test_r10_lint.py").read_text()
    assert re.search(r"^(from files import |import files( as \w+)?$)", text, re.MULTILINE)
    assert "ls-files" not in text
    assert "--exclude-standard" not in text


def test_references_import_their_helpers_without_a_tests_package():
    assert not (REFERENCES / "__init__.py").exists()
    assert not (REFERENCES / "tests").exists()
    for path in sorted(REFERENCES.glob("*.py")):
        text = path.read_text()
        assert not re.search(r"^\s*(from|import)\s+tests\b", text, re.MULTILINE), path.name
        assert "tests.prumo" not in text, path.name
        assert "tests/prumo" not in text, path.name


@pytest.mark.parametrize(
    ("name", "helper"),
    [
        ("test_r07_no_site_data.py", "files"),
        ("test_r08_self_contained.py", "files"),
        ("test_r10_lint.py", "files"),
        ("test_r19_decisions.py", "files"),
        ("test_r20_contracts.py", "architecture"),
        ("test_r01_owners.py", "architecture"),
        ("test_r02_private_names.py", "architecture"),
        ("test_r03_imports.py", "architecture"),
        ("test_r06_restricted.py", "architecture"),
    ],
)
def test_a_reference_imports_its_helper_by_the_bare_module_name(name, helper):
    text = (REFERENCES / name).read_text()
    pattern = rf"^(from {helper} import |import {helper}( as \w+)?$)"
    assert re.search(pattern, text, re.MULTILINE), name


def test_rule_file_names_carry_the_rule_id():
    for rule in rules():
        for name in rule.get("files", []):
            if name in HELPERS:
                continue
            assert name.startswith(f"test_{rule['id'].lower()}_"), name
            assert name.endswith(".py"), name


def test_reference_first_lines():
    for path, ids in listed_files().items():
        first = (REFERENCES / path).read_text().splitlines()[0]
        match = HEADER.match(first)
        assert match, f"{path}: bad first line"
        assert COPIED not in first, f"{path}: the reference is not a copy"
        assert not re.search(r"\bv\d", first), f"{path}: version in first line"
        assert match.group(1).split() == sorted(ids)


def test_no_unlisted_reference_file():
    found = {
        p.relative_to(REFERENCES).as_posix()
        for p in REFERENCES.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    assert found == set(listed_files())


def test_reference_lines_are_at_most_100_characters():
    long = []
    for path in sorted(REFERENCES.glob("*.py")):
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if len(line) > 100:
                long.append(f"{path.name}:{number}")
    assert not long, long


def time_limits_in(text):
    """The lines of the time limits a Python text sets: a `timeout` keyword, signal.alarm or
    signal.setitimer, by any import name."""
    tree = ast.parse(text)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if any(k.arg == "timeout" for k in node.keywords):
                found.append(node.lineno)
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in ("alarm", "setitimer"):
                found.append(node.lineno)
    return found


def test_the_time_limit_guard_sees_each_form():
    text = (
        "import signal\nimport subprocess as sp\nfrom signal import alarm\n\n"
        "sp.run(['x'], timeout=5)\nsignal.alarm(3)\nalarm(2)\nsignal.setitimer(0, 1)\n"
    )
    assert time_limits_in(text) == [5, 6, 7, 8]


def test_no_reference_has_a_time_limit_of_its_own():
    """PRUMO_TIMEOUT is the one limit. A second one gave a slow git the fault of another problem."""
    limited = [p.name for p in sorted(REFERENCES.glob("*.py")) if time_limits_in(p.read_text())]
    assert not limited, limited


def rules_md_section(rule_id):
    text = (ROOT / "RULES.md").read_text()
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    return next(s for s in sections if s.startswith(rule_id + " "))


def test_r07_text_matches_the_check():
    body = rules_md_section("R07")
    for word in ["IPv4", "token", "home"]:
        assert word in body, word
    if "e-mail" in body or "host" in body:
        assert "not yet" in body


def test_r08_text_covers_every_file():
    assert "shipped package and its tests" not in rules_md_section("R08")


def test_rules_toml_lines_are_at_most_100_characters():
    lines = (ROOT / "rules.toml").read_text().splitlines()
    long = [n for n, line in enumerate(lines, 1) if len(line) > 100]
    assert not long, long


def test_build_system_needs_setuptools_77_for_the_license_string():
    requires = pyproject()["build-system"]["requires"]
    found = [r for r in requires if r.startswith("setuptools")]
    assert len(found) == 1
    match = re.fullmatch(r"setuptools\s*>=\s*(\d+)(\.\d+)*", found[0])
    assert match, found[0]
    assert int(match.group(1)) >= 77


ARCH_TESTS = {
    "R01": "references/test_r01_owners.py",
    "R02": "references/test_r02_private_names.py",
    "R03": "references/test_r03_imports.py",
    "R06": "references/test_r06_restricted.py",
}


def checked_by(rule_id):
    """The 'Checked by' text of a rule, with white space made single."""
    body = " ".join(rules_md_section(rule_id).split())
    return body.split("Checked by:")[1].split("Source:")[0]


@pytest.mark.parametrize("rule_id", sorted(ARCH_TESTS))
def test_architecture_rules_name_their_test_file_and_the_table(rule_id):
    checked = checked_by(rule_id)
    assert ARCH_TESTS[rule_id] in checked
    assert ".prumo.toml" in checked
    assert "python/" not in checked.replace("references/", "")
    # R03 and R06 are for Python repos only: that phrase is the one allowed gap. R01 and R02 have
    # a check for bash too, so they have no gap at all.
    gaps = checked.replace("Other languages: not yet", "")
    assert "not yet" not in gaps


def test_r02_says_a_private_name_does_not_cross_a_module_and_names_bash():
    body = " ".join(rules_md_section("R02").split())
    assert "private name" in body
    assert "bash" in body


def test_r03_says_a_sister_package_is_declared():
    body = " ".join(rules_md_section("R03").split())
    assert "sister package" in body
    assert "declared" in body


@pytest.mark.parametrize("rule_id", ["R04", "R05"])
def test_r04_and_r05_have_no_python_check_yet(rule_id):
    assert "not yet" in checked_by(rule_id)


# --- the three roles: where the references and the declaration sit ------------------------------


def test_no_reference_sits_in_tests_or_in_the_private_folder():
    # The references live in references/; `tests/` holds the tests of the package and of the
    # provider files only, and `.prumo/` is the private circuit.
    assert not (ROOT / "tests" / "prumo").exists()
    assert not (REFERENCES / "tests").exists()


def test_no_declaration_sits_under_the_old_name_at_the_top():
    assert not (ROOT / "prumo.toml").exists()


@pytest.mark.parametrize("name", LANGUAGES)
def test_there_is_no_folder_for_a_language(name):
    assert not (ROOT / name).exists(), name


def test_the_references_folder_holds_its_references_flat():
    files = [p for p in REFERENCES.iterdir() if p.is_file() and not p.name.startswith(".")]
    assert files
    assert any(RUNNABLE.fullmatch(p.name) for p in files)
    assert not [p for p in REFERENCES.iterdir() if p.is_dir() and p.name != "__pycache__"]


def test_the_catalog_files_are_names_in_the_references_folder():
    for rule in rules():
        for path in rule.get("files", []):
            assert "/" not in path, (rule["id"], path)
            assert (REFERENCES / path).is_file(), (rule["id"], path)


def test_the_declaration_of_prumo_is_public_and_sits_at_the_top():
    declared = tomllib.loads((ROOT / DECLARATION).read_text())
    assert declared["language"] == "python"
    keys = {"language", "rules", "exceptions", "private", "package", "pure", "prefix", "code"}
    assert set(declared) <= keys | {"owners", "imports", "modules", "restricted", "packages"}
    assert all(re.fullmatch(r"R\d\d", rid) for rid in declared["rules"])


# --- the shape of rules.toml ---------------------------------------------------------------------


def test_the_catalog_has_no_folder_table():
    data = tomllib.loads((ROOT / "rules.toml").read_text())
    assert "folder" not in data
    assert set(data) == {"rule"}


def test_a_rule_has_no_per_language_table():
    for rule in rules():
        for key in ("files", "languages", "release"):
            if key in rule:
                assert isinstance(rule[key], list), (rule["id"], key)
                assert rule[key] and all(isinstance(n, str) for n in rule[key]), (rule["id"], key)


def test_a_rule_with_a_check_has_files_and_languages_and_the_others_have_neither():
    for rule in rules():
        has = rule["id"] in TESTS
        assert ("files" in rule) == has, rule["id"]
        assert ("languages" in rule) == has, rule["id"]


def test_the_languages_of_each_rule():
    found = {r["id"]: r["languages"] for r in rules() if "languages" in r}
    assert {rid: sorted(names) for rid, names in found.items()} == {
        rid: sorted(names) for rid, names in RULE_LANGUAGES.items()
    }
    for names in found.values():
        assert set(names) <= set(LANGUAGES)


def test_every_mandatory_rule_has_a_check_for_the_four_languages():
    for rule in rules():
        if rule["mandatory"]:
            assert sorted(rule["languages"]) == sorted(ALL), rule["id"]


# --- the release key -----------------------------------------------------------------------------


def runnable(names):
    """The names that are reference tests (test_rNN_*), not helpers."""
    return [name for name in names if RUNNABLE.fullmatch(name)]


def test_only_the_release_rules_have_a_release_key():
    assert [r["id"] for r in rules() if "release" in r] == list(RELEASE)


def test_the_release_set_is_r07_r08_r10_r15_r16_and_r19():
    found = {r["id"]: r["release"] for r in rules() if "release" in r}
    assert found == RELEASE


def test_release_files_are_a_subset_of_the_listed_files_and_exist():
    for rule in rules():
        names = rule.get("release", [])
        assert set(names) <= set(rule.get("files", [])), rule["id"]
        for name in names:
            assert (REFERENCES / name).is_file(), (rule["id"], name)


def test_the_release_set_leaves_out_the_version_step_and_r18_and_r17():
    release = {rule["id"]: rule.get("release", []) for rule in rules()}
    for rid in ("R01", "R02", "R03", "R06", "R17", "R18"):
        assert release[rid] == [], rid
    assert "test_r16_version_step.py" not in release["R16"]
    assert release["R16"] == ["test_r16_semver.py"]


def test_every_mandatory_rule_with_files_has_a_release_key():
    for rule in rules():
        if rule["mandatory"] and runnable(rule.get("files", [])):
            assert rule.get("release"), rule["id"]


def test_the_runner_has_no_fixed_release_list():
    text = (ROOT / "prumo" / "__main__.py").read_text()
    assert "RELEASE_RULES" not in text
    assert "is_prumo_tree" not in text


# --- one place for each fact in the references ---------------------------------------------------

ANY_DECLARATION_WORD = (".prumo.toml", "TABLE_FILE", "DECLARATION", "declaration", "load_table")


def reference_modules():
    """The parsed reference files other than files.py: (name, text, tree)."""
    found = []
    for path in sorted(REFERENCES.glob("*.py")):
        if path.name != "files.py":
            text = path.read_text()
            found.append((path.name, text, ast.parse(text)))
    return found


def enclosing_source(tree, text, call):
    """The source of the function that holds a call, or of the whole module."""
    best = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            inside = node.lineno <= call.lineno <= node.end_lineno
            if inside and (best is None or node.lineno >= best.lineno):
                best = node
    return ast.get_source_segment(text, best) if best else text


def test_files_py_defines_the_one_root():
    text = (REFERENCES / "files.py").read_text()
    assert re.search(r"^ROOT\s*=.*PRUMO_ROOT", text, re.MULTILINE)


def test_no_other_reference_defines_root():
    found = [
        name for name, text, _ in reference_modules() if re.search(r"^ROOT\s*=", text, re.MULTILINE)
    ]
    assert not found, found


def test_no_other_reference_defines_language():
    found = [
        name
        for name, _, tree in reference_modules()
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "language"
    ]
    assert not found, found
    text = (REFERENCES / "files.py").read_text()
    assert re.search(r"^def language\(", text, re.MULTILINE)


def test_no_other_reference_parses_the_declaration():
    found = []
    for name, text, tree in reference_modules():
        for node in ast.walk(tree):
            is_call = isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            if is_call and node.func.attr in ("load", "loads"):
                if getattr(node.func.value, "id", "") != "tomllib":
                    continue
                source = enclosing_source(tree, text, node)
                if any(word in source for word in ANY_DECLARATION_WORD):
                    found.append(f"{name}:{node.lineno}")
    assert not found, found


def imports_files(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "files":
            return True
        if isinstance(node, ast.Import) and any(a.name == "files" for a in node.names):
            return True
    return False


def test_files_py_is_listed_by_every_rule_whose_reference_imports_it():
    importing = {name for name, _, tree in reference_modules() if imports_files(tree)}
    assert importing, "no reference imports files.py"
    for rule in rules():
        names = rule.get("files", [])
        if importing & set(names):
            assert "files.py" in names, rule["id"]


def test_the_header_of_files_py_names_the_rules_that_list_it():
    first = (REFERENCES / "files.py").read_text().splitlines()[0]
    match = HEADER.match(first)
    assert match, first
    assert match.group(1).split() == sorted(listed_files()["files.py"])


# --- the strong one-place guards -----------------------------------------------------------------

ONLY_IN_FILES = ("PRUMO_ROOT", ".prumo.toml")


def docstring_ids(tree):
    """The ids of the string nodes that are docstrings."""
    found = set()
    for node in ast.walk(tree):
        is_scope = isinstance(
            node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
        )
        if is_scope and node.body and isinstance(node.body[0], ast.Expr):
            value = node.body[0].value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                found.add(id(value))
    return found


def one_place_faults(text):
    """What a reference other than files.py must not do, as short descriptions."""
    tree = ast.parse(text)
    docs = docstring_ids(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) not in docs and node.value in ONLY_IN_FILES:
                found.append(f"{node.lineno}: the string {node.value!r}")
        if isinstance(node, ast.ImportFrom) and node.module == "tomllib":
            found.append(f"{node.lineno}: from tomllib import")
        is_call = isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        if is_call and node.func.attr in ("load", "loads"):
            if getattr(node.func.value, "id", "") == "tomllib":
                source = enclosing_source(tree, text, node)
                if any(word in source for word in ANY_DECLARATION_WORD):
                    found.append(f"{node.lineno}: reads the declaration")
    return found


PLANTED = {
    "a renamed root": (
        'import os\nimport pathlib\n\nBASE = pathlib.Path(os.environ.get("PRUMO_ROOT", "."))\n'
    ),
    "a name for the declaration": (
        'import tomllib\nNAME = ".prumo.toml"\n\n\ndef read():\n'
        "    return tomllib.loads((ROOT / NAME).read_text())\n"
    ),
    "from tomllib import": "from tomllib import loads\n",
}


@pytest.mark.parametrize("name", sorted(PLANTED))
def test_the_one_place_scan_finds_a_planted_variant(name):
    assert one_place_faults(PLANTED[name]), name


def test_the_one_place_scan_ignores_docstrings_and_other_files():
    text = (
        '"""Reads PRUMO_ROOT and .prumo.toml."""\nimport tomllib\n\n\ndef f():\n'
        '    """The version file."""\n    return tomllib.loads(open("pyproject.toml").read())\n'
    )
    assert one_place_faults(text) == []


def test_only_files_py_holds_the_root_variable_the_declaration_name_and_its_reader():
    found = {
        name: one_place_faults(text)
        for name, text, _ in reference_modules()
        if one_place_faults(text)
    }
    assert not found, found


def test_files_py_holds_the_root_variable_and_the_declaration_name():
    values = {
        node.value
        for node in ast.walk(ast.parse((REFERENCES / "files.py").read_text()))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert set(ONLY_IN_FILES) <= values


# --- the version of pyproject.toml is read in one place ------------------------------------------


def test_files_py_has_the_one_python_version():
    text = (REFERENCES / "files.py").read_text()
    assert re.search(r"^def python_version\(", text, re.MULTILINE)


def test_no_other_reference_reads_pyproject_or_imports_tomllib():
    found = []
    for name, _, tree in reference_modules():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(a.name == "tomllib" for a in node.names):
                found.append(f"{name}:{node.lineno}: import tomllib")
            if isinstance(node, ast.Constant) and node.value == "pyproject.toml":
                found.append(f"{name}:{node.lineno}: the name pyproject.toml")
    assert not found, found


def test_no_other_reference_defines_a_version_reader_of_pyproject():
    found = []
    for name, _, tree in reference_modules():
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in (
                "python_version",
                "read_version",
            ):
                found.append(f"{name}:{node.lineno}: def {node.name}")
    assert not found, found
