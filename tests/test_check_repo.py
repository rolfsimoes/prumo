"""Tests for prumo/__main__.py, the checker: `python3 -m prumo check DIR [--release] [--tag TAG]`.

The runner itself (scopes, PRUMO_ROOT, one tag) is tested in test_runner.py. This file holds the
declaration, the exceptions, the R17 check of llms.txt, the usage and the run from a prumo tree.
"""

import re
import tomllib

import pytest

from tests.helpers import DECLARATION, ROOT, prumo_copy, run_check_in_err, write
from tests.runner_helpers import (
    decl,
    light_prumo,
    make_sample,
    mirror_like,
    prumo_tag,
    run_prumo,
    status,
    tagged,
    workflow,
)

pytestmark = pytest.mark.unit

USAGE = [
    "usage: prumo check [DIR] [--release] [--tag TAG]",
    "       prumo init [DIR] [--language LANGUAGE]",
    "       prumo rule RNN [DIR]",
]


@pytest.fixture
def light():
    """A prumo copy whose rules have no references: for tests that need no real reference."""
    return light_prumo()


def run_release(repo, *flags, prumo=None):
    return run_prumo(repo, "--release", *flags, prumo=prumo)


def run_release_err(repo, prumo=None):
    """Like run_release, with the whole output as the third item (stdout and stderr merged)."""
    code, out = run_release(repo, prumo=prumo)
    return code, out, "\n".join(out)


# --- usage -----------------------------------------------------------------------------------


def test_no_argument_prints_the_usage():
    code, out, err = run_check_in_err(ROOT)
    assert code == 2
    assert out == []
    assert err.splitlines() == USAGE


def test_missing_folder_prints_the_usage(tmp_path):
    code, _, err = run_check_in_err(ROOT, "check", tmp_path / "nothing")
    assert code == 2
    assert err.splitlines() == USAGE


def test_file_prints_the_usage(tmp_path):
    path = write(tmp_path, "plain.txt", "x")
    code, _, err = run_check_in_err(ROOT, "check", path)
    assert code == 2
    assert err.splitlines() == USAGE


def test_the_old_form_without_check_is_a_usage_error(tmp_path):
    repo = make_sample(tmp_path)
    code, out, err = run_check_in_err(ROOT, repo)
    assert code == 2
    assert out == []
    assert err.splitlines() == USAGE


def test_checker_is_the_prumo_package_and_tools_is_gone():
    assert (ROOT / "prumo" / "__init__.py").is_file()
    assert (ROOT / "prumo" / "__main__.py").is_file()
    assert not (ROOT / "tools").exists()


# --- prumo itself ----------------------------------------------------------------------------


def test_prumo_declaration():
    declared = tomllib.loads((ROOT / ".prumo.toml").read_text())
    assert {"exceptions", "language", "rules"} <= set(declared)
    assert declared["language"] == "python"
    assert sorted(declared["rules"]) == ["R01", "R02", "R03", "R06", "R16", "R18", "R19"]
    assert sorted(declared["exceptions"]) == ["R08"]
    assert all(reason.strip() for reason in declared["exceptions"].values())
    assert "version" not in declared


def test_prumo_declaration_is_public_at_the_top_and_nowhere_else():
    assert (ROOT / DECLARATION).is_file()
    assert not (ROOT / "prumo.toml").exists()


# A run on prumo itself goes on a mirror-like copy: in tests/, a run may depend only on the files
# the mirror keeps. The run on the whole org tree (R17 on llms.txt) is in .prumo/tests/.


def test_prumo_passes_its_release_scope_run(tmp_path):
    code, out = run_release(mirror_like(tmp_path))
    assert code == 0, out
    for rid in ("R07", "R10", "R16"):
        assert status(out, rid) == "pass", (rid, out)
    assert status(out, "R15") == "skip", out
    assert status(out, "R08") == "skip", out
    assert any(ln.startswith("R08 skip: excepted: ") for ln in out), out
    for rid in ("R01", "R17", "R18"):
        assert status(out, rid) is None, (rid, out)


def test_prumo_release_run_with_its_own_tag_passes_r15(tmp_path):
    code, out = run_release(mirror_like(tmp_path), "--tag", prumo_tag())
    assert code == 0, out
    assert status(out, "R15") == "pass", out


def test_prumo_version_is_read_from_pyproject(tmp_path):
    prumo = prumo_copy(tmp_path, "0.7.3")
    repo = make_sample(tmp_path)
    workflow(repo, "prumo.yml", tagged("v0.7.3"))
    code, out, _ = run_check_in_err(prumo, "check", repo, "--release")
    assert code == 0, out
    other = tmp_path / "other"
    other.mkdir()
    bad = make_sample(other)
    workflow(bad, "prumo.yml", tagged(prumo_tag()))
    code, out, _ = run_check_in_err(prumo, "check", bad, "--release")
    assert code == 1
    assert any("prumo.yml" in line for line in out)


# --- declaration -----------------------------------------------------------------------------


def about_declaration(line):
    """True for a fault line that names `.prumo.toml`, the one place of the declaration."""
    return ".prumo.toml" in line.replace(".prumo/prumo.toml", "")


def test_missing_toml(tmp_path, light):
    repo = make_sample(tmp_path, files={DECLARATION: None})
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any(about_declaration(line) for line in out), out


def test_old_place_at_the_top_is_a_fault_naming_the_new_one(tmp_path, light):
    repo = make_sample(tmp_path, files={"prumo.toml": decl()})
    code, out = run_release(repo, prumo=light)
    assert code == 1
    bare = re.compile(r"(?<![\w./])prumo\.toml")
    assert any(bare.search(line) and about_declaration(line) for line in out), out


def test_old_place_in_the_private_folder_is_a_fault_naming_the_new_one(tmp_path, light):
    repo = make_sample(tmp_path, files={".prumo/prumo.toml": decl()})
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any(".prumo/prumo.toml" in line and about_declaration(line) for line in out), out


def test_broken_symlink_at_the_old_place_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path)
    (repo / "prumo.toml").symlink_to(tmp_path / "nowhere.toml")
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any(about_declaration(line) for line in out), out


def test_broken_symlink_at_the_new_place_is_a_fault_not_a_traceback(tmp_path, light):
    repo = make_sample(tmp_path, files={DECLARATION: None})
    (repo / DECLARATION).symlink_to(tmp_path / "nowhere.toml")
    code, out, err = run_release_err(repo, prumo=light)
    assert code == 1
    assert any(about_declaration(line) for line in out), out
    assert "Traceback" not in err


def test_invalid_toml(tmp_path, light):
    repo = make_sample(tmp_path, toml="this is = = not toml\n")
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any(about_declaration(line) and "TOML" in line for line in out), out


def test_toml_not_utf8(tmp_path, light):
    repo = make_sample(tmp_path)
    (repo / DECLARATION).write_bytes(decl().encode().replace(b"bash", b"ba\xffsh"))
    code, out, err = run_release_err(repo, prumo=light)
    assert code == 1
    assert any(about_declaration(line) for line in out), out
    assert "Traceback" not in err


@pytest.mark.parametrize("language", ["python", "bash"])
def test_known_language_passes(tmp_path, language):
    repo = make_sample(tmp_path, language=language)
    code, out = run_release(repo)
    assert code == 0, out


@pytest.mark.parametrize("language", ["js", "ruby", "cobol"])
def test_language_without_references_is_a_fault(tmp_path, language, light):
    repo = make_sample(tmp_path, toml=decl(language=language))
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any(about_declaration(line) and "language" in line for line in out), out


@pytest.mark.parametrize("value", ["1", '"R07"', "{ R07 = 1 }", '["R07", 1]'])
def test_rules_must_be_a_list_of_rule_ids(tmp_path, value, light):
    repo = make_sample(tmp_path, toml=decl(extra=f"rules = {value}"))
    code, out, err = run_release_err(repo, prumo=light)
    assert code == 1
    assert any("rules" in line for line in out), out
    assert "Traceback" not in err


@pytest.mark.parametrize("value", ['"."', '"python"', '"../other"', "1", '"a\\u0000b"'])
def test_root_key_is_a_fault(tmp_path, value, light):
    repo = make_sample(tmp_path, toml=decl(extra=f"root = {value}"))
    code, out, err = run_release_err(repo, prumo=light)
    assert code == 1
    assert any("remove 'root'" in line and about_declaration(line) for line in out), out
    assert "Traceback" not in err


def test_version_key_with_a_bad_value_is_still_one_fault(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(extra='version = "x"'))
    code, out, err = run_release_err(repo, prumo=light)
    assert code == 1
    assert any("version" in line and "tag" in line.lower() for line in out), out
    assert "Traceback" not in err


# --- exceptions ------------------------------------------------------------------------------


def test_exception_covers_a_mandatory_rule(tmp_path):
    repo = make_sample(tmp_path, toml=decl(exceptions={"R08": "no agent names here"}))
    code, out = run_release(repo)
    assert code == 0, out


def test_unknown_rule_in_exceptions(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(exceptions={"R99": "x"}))
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert "R99: unknown rule" in out


def test_badly_formed_exception_id(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(exceptions={"X1": "x"}))
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any("badly formed rule id" in line for line in out), out


def test_exceptions_must_be_a_table(tmp_path, light):
    repo = make_sample(tmp_path, toml='language = "bash"\nexceptions = 1\n')
    code, out, err = run_release_err(repo, prumo=light)
    assert code == 1
    assert any("exceptions" in line for line in out), out
    assert "Traceback" not in err


def test_exception_for_a_rule_listed_in_rules_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(rules=["R18"], exceptions={"R18": "x"}))
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any("R18" in line for line in out), out


# --- the architecture keys of 0.12.0 ---------------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        'prefixes = { backend = "bck" }',
        'contracts = { op = { generics = [".op_*"], classes = ["build"] } }',
        'layers = [["app"], ["core"]]',
        'layers = [["app"], ["core"]]\ncommon = ["util"]',
    ],
)
def test_the_keys_prefixes_contracts_layers_and_common_are_accepted(tmp_path, extra, light):
    repo = make_sample(tmp_path, toml=decl(extra=extra))
    code, out, err = run_release_err(repo, prumo=light)
    assert not [line for line in out if "unknown key" in line], out
    assert "Traceback" not in err


def test_the_key_private_with_a_list_of_paths_is_accepted(tmp_path, light):
    extra = 'private = [".github/workflows/a.yml", "notes/b.txt"]'
    repo = make_sample(tmp_path, toml=decl(extra=extra))
    code, out = run_release(repo, prumo=light)
    assert code == 0, out
    assert not [line for line in out if "private" in line], out


@pytest.mark.parametrize("value", ['"a.yml"', "[1, 2]", "true", '["a.yml", 3]'])
def test_the_key_private_that_is_not_a_list_of_texts_is_a_fault(tmp_path, value, light):
    repo = make_sample(tmp_path, toml=decl(extra=f"private = {value}"))
    code, out = run_release(repo, prumo=light)
    assert code == 1, out
    assert f"{DECLARATION}: 'private' must be a list of paths" in out, out


@pytest.mark.parametrize("entry", ["", "notes/", ".github/"])
def test_an_entry_of_private_that_is_empty_or_a_folder_is_a_fault(tmp_path, entry, light):
    repo = make_sample(tmp_path, toml=decl(extra=f'private = ["a.yml", "{entry}"]'))
    code, out = run_release(repo, prumo=light)
    assert code == 1, out
    assert f"{DECLARATION}: 'private' entry '{entry}' is not a file path" in out, out


@pytest.mark.parametrize("entry", ["./a.yml", "/a.yml", "../a.yml", "a/../b.yml", "notes"])
def test_an_entry_of_private_that_is_not_a_plain_path_of_a_file_is_a_fault(tmp_path, entry, light):
    repo = make_sample(tmp_path, toml=decl(extra=f'private = ["{entry}"]'))
    (repo / "notes").mkdir()
    (repo / "notes" / "x.txt").write_text("x\n")
    code, out = run_release(repo, prumo=light)
    assert code == 1, out
    assert f"{DECLARATION}: 'private' entry '{entry}' is not a file path" in out, out


def test_an_entry_of_private_with_a_part_too_long_is_a_fault_and_no_traceback(tmp_path, light):
    entry = "x" * 5000 + "/y"
    repo = make_sample(tmp_path, toml=decl(extra=f'private = ["{entry}"]'))
    code, out = run_release(repo, prumo=light)
    assert code == 1, out
    assert f"{DECLARATION}: 'private' entry '{entry}' is not a file path" in out, out
    assert not [line for line in out if "Traceback" in line], out


def test_an_entry_of_private_for_a_file_not_there_yet_is_accepted(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(extra='private = ["docs/later.md"]'))
    code, out = run_release(repo, prumo=light)
    assert not [line for line in out if "private" in line], out


def test_another_key_beside_them_is_still_an_unknown_key_fault(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(extra="bogus = 1"))
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert f"{DECLARATION}: unknown key 'bogus'" in out, out


# --- leftover copies, as faults of the checker -----------------------------------------------


def test_leftover_copy_in_tests_prumo_is_one_fault_per_file(tmp_path, light):
    files = {"tests/prumo/files.sh": "#!/usr/bin/env bash\n:\n", "tests/prumo/x.txt": "x\n"}
    repo = make_sample(tmp_path, files=files)
    code, out = run_release(repo, prumo=light)
    assert code == 1
    for rel in files:
        assert len([line for line in out if rel in line]) == 1, (rel, out)


def test_private_test_with_a_rule_name_is_a_fault_and_other_names_are_fine(tmp_path, light):
    ok = {".prumo/tests/test_agents_table.sh": "#!/usr/bin/env bash\n:\n"}
    ok[".prumo/tests/helper.sh"] = "#!/usr/bin/env bash\n:\n"
    repo = make_sample(tmp_path, files=ok)
    code, out = run_release(repo, prumo=light)
    assert code == 0, out
    bad = {".prumo/tests/test_r03_x.sh": "#!/usr/bin/env bash\n:\n"}
    other = tmp_path / "b"
    other.mkdir()
    repo = make_sample(other, files=bad)
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any("test_r03_x.sh" in line for line in out), out


# R17: llms.txt is a map.
GOOD_LLMS = (
    "\ufeff# Name\n\n> Short summary.\n> More.\n\nSome text.\n\n### Note\n\nText.\n\n"
    "## Docs\n\n- [README](README.md): what it is\n- [Code](src/#part)\n"
    "- [Site](https://example.invalid/x)\n- [Here](#top)\n\nFree text.\n"
)


def r17_repo(tmp_path, llms=GOOD_LLMS):
    files = {"README.md": "", "src/code.py": ""}
    if llms is not None:
        files["llms.txt"] = llms
    return make_sample(tmp_path, files=files)


def r17_lines(out):
    return [line for line in out if "R17: llms.txt" in line]


def test_r17_valid_llms_passes(tmp_path):
    code, out = run_release(r17_repo(tmp_path))
    assert code == 0, out


def test_r17_valid_llms_without_bom_or_blockquote_passes(tmp_path, light):
    llms = "\n# Name\n\n## Docs\n\n- [README](README.md)\n"
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 0, out


SAMPLE_LLMS = (
    "# sample\n\n> A small client and the `sample` command, standard library only.\n\n"
    "The package is imported as `sample`. Module ownership is in AGENTS.md.\n\n"
    "## Docs\n\n"
    "- [README](README.md): what the package is and how to run the tests\n"
    "- [AGENTS.md](AGENTS.md): working rules and the module ownership table\n\n"
    "## Code\n\n"
    "- [sample/__init__.py](sample/__init__.py): package docstring only; owns nothing\n"
    "- [sample/cli.py](sample/cli.py): the `sample` command; owns `argparse`\n\n"
    "## Tests\n\n"
    "- [tests/unit](tests/unit): isolated tests\n"
    "- [.github/workflows/check.yml](.github/workflows/check.yml): runs ruff and the tests\n"
)


def test_r17_sample_llms_passes(tmp_path, light):
    repo = r17_repo(tmp_path, SAMPLE_LLMS)
    for target in ["AGENTS.md", "sample/__init__.py", "sample/cli.py"]:
        write(repo, target)
    (repo / "tests/unit").mkdir(parents=True, exist_ok=True)
    write(repo, ".github/workflows/check.yml")
    code, out = run_release(repo, prumo=light)
    assert code == 0, out


R17_FAULTS = [
    ("first line", "no title\n\n## Docs\n", "llms.txt:1"),
    ("empty", "\n\n", "llms.txt"),
    ("h2 first", "## Docs\n\n# Name\n", "llms.txt:1"),
    ("second h1", "# Name\n\n## Docs\n\n- [A](README.md)\n\n# Again\n", "llms.txt:7"),
    ("h1 before h2", "# Name\n\n# Again\n\n## Docs\n", "llms.txt:3"),
    ("h1 no space", "#Name\n", "llms.txt:1"),
    ("bare item", "# Name\n\n## Docs\n\n- just text\n", "llms.txt:5"),
    ("item no url", "# Name\n\n## Docs\n\n- [A]: notes\n", "llms.txt:5"),
    ("item text first", "# Name\n\n## Docs\n\n- see [A](README.md)\n", "llms.txt:5"),
    ("item bad notes", "# Name\n\n## Docs\n\n- [A](README.md) notes\n", "llms.txt:5"),
    ("missing target", "# Name\n\n## Docs\n\n- [A](nothing.md)\n", "llms.txt:5"),
    ("missing target fragment", "# Name\n\n## Docs\n\n- [A](nothing.md#x)\n", "llms.txt:5"),
    ("missing target query", "# Name\n\n## Docs\n\n- [A](nothing.md?x=1)\n", "llms.txt:5"),
    ("h1 indented 1", "# Name\n\n # Again\n", "llms.txt:3"),
    ("h1 indented 3", "# Name\n\n## Docs\n\n   # Again\n", "llms.txt:5"),
    ("h1 tab", "# Name\n\n#\tAgain\n", "llms.txt:3"),
    ("item star", "# Name\n\n## Docs\n\n* [A](README.md)\n", "llms.txt:5"),
    ("item plus", "# Name\n\n## Docs\n\n+ [A](README.md)\n", "llms.txt:5"),
    ("item number dot", "# Name\n\n## Docs\n\n1. [A](README.md)\n", "llms.txt:5"),
    ("item number paren", "# Name\n\n## Docs\n\n1) [A](README.md)\n", "llms.txt:5"),
    ("item dash tab", "# Name\n\n## Docs\n\n-\t[A](README.md)\n", "llms.txt:5"),
    ("nested item", "# Name\n\n## Docs\n\n- [A](README.md)\n  - [B](README.md)\n", "llms.txt:6"),
    ("nested text", "# Name\n\n## Docs\n\n- [A](README.md)\n  - text\n", "llms.txt:6"),
    ("absolute path", "# Name\n\n## Docs\n\n- [A](/etc/hosts)\n", "llms.txt:5"),
]


@pytest.mark.parametrize(("name", "llms", "where"), R17_FAULTS, ids=[f[0] for f in R17_FAULTS])
def test_r17_fault(tmp_path, name, llms, where, light):
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 1
    assert any(where in line for line in r17_lines(out)), out


def test_r17_link_leaving_the_repo_is_a_fault(tmp_path, light):
    repo = r17_repo(tmp_path, "# Name\n\n## Docs\n\n- [A](../outside.txt)\n")
    write(tmp_path, "outside.txt")
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any("llms.txt:5" in line for line in r17_lines(out)), out


def test_r17_query_is_ignored_for_existence(tmp_path, light):
    llms = "# Name\n\n## Docs\n\n- [A](README.md?x=1)\n"
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 0, out


def test_r17_lists_and_code_before_h2_pass(tmp_path, light):
    llms = (
        "# Name\n\n- x\n* y\n1. z\n\n```\ncode\n```\n\n"
        "    indented code\n\n## Docs\n\n- [A](README.md)\n"
    )
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 0, out


def test_r17_fence_after_title_holds_no_h1(tmp_path, light):
    llms = "# Name\n\n```sh\n# comment\n```\n\n## Docs\n\n- [A](README.md)\n"
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 0, out


def test_r17_fence_before_sections_starts_no_section(tmp_path, light):
    llms = "# Name\n\n```\n## x\n```\n\n- just text\n\n## Docs\n\n- [A](README.md)\n"
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 0, out


def test_r17_fence_in_section_holds_no_items(tmp_path, light):
    llms = "# Name\n\n## Docs\n\n- [A](README.md)\n\n~~~\n- x\n# y\n~~~\n"
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 0, out


def test_r17_fault_lines_name_llms_txt(tmp_path):
    _, out = run_release(r17_repo(tmp_path, "# A\n\n## D\n\n- text\n"))
    assert r17_lines(out)
    assert all("llms.txt" in line for line in r17_lines(out))


def test_r17_folder_link_exists(tmp_path, light):
    llms = "# Name\n\n## Docs\n\n- [Src](src/)\n- [Src2](src)\n"
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 0, out


def test_r17_gives_no_language_gap(tmp_path):
    # R17 is the checker: it needs no reference of the language, so it has no "prumo has no
    # <language> check for it" skip line, in either scope.
    for name, flags in (("full", ()), ("release", ("--release",))):
        (tmp_path / name).mkdir()
        code, out = run_prumo(r17_repo(tmp_path / name), *flags)
        assert code == 0, out
        assert status(out, "R17") == "pass", out
        assert not [ln for ln in out if ln.startswith("R17") and "prumo has no" in ln], out


R17_UNCLOSED = [
    ("in a section", "# N\n\n## D\n\n- [R](README.md)\n\n```\n- x\n", 7),
    ("tilde before sections", "# N\n\n~~~\n## D\n\n- [R](README.md)\n", 3),
    ("backtick closed by tilde", "# N\n\n```\nx\n~~~\n\n## D\n", 3),
    ("short closer", "# N\n\n`````\nx\n```\n\n## D\n", 3),
    ("closer indented 4", "# N\n\n```\nx\n    ```\n\n## D\n", 3),
]


@pytest.mark.parametrize(("name", "llms", "line"), R17_UNCLOSED, ids=[f[0] for f in R17_UNCLOSED])
def test_r17_unclosed_fence(tmp_path, name, llms, line, light):
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 1
    want = f"R17: llms.txt:{line} code fence is not closed"
    assert any(want in item for item in r17_lines(out)), out


R17_SETEXT = [
    ("h1 underline", "# N\n\nTitle\n===\n\n## D\n\n- [R](README.md)\n", 4),
    ("h2 underline", "# N\n\nSec\n---\n\n- bad\n", 4),
]


@pytest.mark.parametrize(("name", "llms", "line"), R17_SETEXT, ids=[f[0] for f in R17_SETEXT])
def test_r17_setext_heading_is_a_fault(tmp_path, name, llms, line, light):
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 1
    found = [item for item in r17_lines(out) if f"llms.txt:{line} " in item]
    assert any("heading" in item for item in found), out


def test_r17_thematic_break_before_sections_passes(tmp_path, light):
    llms = "# N\n\nText.\n\n---\n\n## D\n\n- [R](README.md)\n"
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 0, out


def test_r17_percent_encoded_link_passes(tmp_path, light):
    repo = r17_repo(tmp_path, "# N\n\n## D\n\n- [F](my%20file.md)\n")
    write(repo, "my file.md")
    code, out = run_release(repo, prumo=light)
    assert code == 0, out


@pytest.mark.parametrize("heading", ["##", "##   "])
def test_r17_empty_h2_is_a_fault(tmp_path, heading, light):
    llms = f"# N\n\n{heading}\n\n- [R](README.md)\n"
    code, out = run_release(r17_repo(tmp_path, llms), prumo=light)
    assert code == 1
    assert any("llms.txt:3" in line for line in r17_lines(out)), out


def test_r17_symlink_out_of_the_repo_is_a_fault(tmp_path, light):
    repo = r17_repo(tmp_path, "# N\n\n## D\n\n- [A](out.txt)\n")
    (repo / "out.txt").symlink_to(write(tmp_path, "outside.txt"))
    code, out = run_release(repo, prumo=light)
    assert code == 1
    assert any("llms.txt:5" in line for line in r17_lines(out)), out


@pytest.mark.parametrize("url", ["a\x00b.md", "loop"])
def test_r17_unusable_link_is_a_fault(tmp_path, url, light):
    repo = r17_repo(tmp_path, f"# N\n\n## D\n\n- [A]({url})\n")
    (repo / "loop").symlink_to("loop")
    code, out, err = run_release_err(repo, prumo=light)
    assert code == 1
    assert "Traceback" not in err
    assert any("llms.txt:5" in line for line in r17_lines(out)), out
