"""Tests for `python3 -m prumo check DIR [--release] [--tag TAG]` on small sample repos."""

import os
import pathlib
import re
import sys
import time

import pytest

from tests.helpers import DECLARATION, ROOT, add_reference, git, prumo_copy, run_group, write
from tests.runner_helpers import (
    AGENT_FILE,
    SHEBANG,
    SITE,
    catalog_text,
    decl,
    light_prumo,
    make_sample,
    mirror_like,
    prumo_tag,
    rule_lines,
    run_prumo,
    status,
    statuses,
    tagged,
    workflow,
)

pytestmark = pytest.mark.unit

MANDATORY = ["R07", "R08", "R10", "R15"]
RELEASE_RULES = ["R07", "R08", "R10", "R15"]
OLD_DECLARATION = ".prumo/prumo.toml"


@pytest.fixture
def light():
    """A prumo copy whose rules have no references: for tests that need no real reference."""
    return light_prumo()


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "more")


def text(lines):
    return "\n".join(lines)


# --- usage -----------------------------------------------------------------------------------


def test_missing_dir_is_a_usage_error(tmp_path, light):
    code, lines = run_prumo(tmp_path / "nothing", prumo=light)
    assert code == 2, lines
    assert any("usage" in line.lower() and "check" in line for line in lines), lines


def test_unknown_flag_is_a_usage_error(tmp_path, light):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--nope", prumo=light)
    assert code == 2, lines
    assert any("usage" in line.lower() and "check" in line for line in lines), lines


def test_tag_needs_a_value(tmp_path, light):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", "--tag", prumo=light)
    assert code == 2, lines
    assert any("usage" in line.lower() and "check" in line for line in lines), lines


# --- declaration -----------------------------------------------------------------------------


def test_version_key_is_a_fault_that_names_the_caller_tag(tmp_path, light):
    repo = make_sample(tmp_path, toml='version = "0.10.0"\n' + decl())
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    found = [ln for ln in lines if "version" in ln and "tag" in ln.lower()]
    assert found, lines


def test_unknown_key_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(extra="colour = 3"))
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("colour" in line for line in lines), lines


def test_unknown_rule_in_rules_is_a_fault_and_no_rule_runs(tmp_path):
    repo = make_sample(tmp_path, toml=decl(rules=["R99"]))
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert any("R99" in line for line in lines), lines
    assert statuses(lines) == {}, lines


def test_bad_language_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(language="cobol"))
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("language" in line for line in lines), lines


def test_missing_declaration_is_a_fault_naming_the_place(tmp_path):
    repo = make_sample(tmp_path, files={DECLARATION: None})
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert any(".prumo.toml" in line for line in lines), lines
    assert statuses(lines) == {}, lines


def named(line, old):
    """True when the line names `.prumo.toml` (the new place) apart from the old place `old`."""
    return ".prumo.toml" in line.replace(old, "")


# `prumo.toml` on its own: not the end of `.prumo.toml` or of `.prumo/prumo.toml`.
BARE_OLD = re.compile(r"(?<![\w./])prumo\.toml")


def test_old_declaration_in_the_private_folder_is_a_fault_naming_the_new_place(tmp_path):
    repo = make_sample(tmp_path, files={OLD_DECLARATION: decl()})
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert any(OLD_DECLARATION in ln and named(ln, OLD_DECLARATION) for ln in lines), lines
    assert statuses(lines) == {}, lines


def test_old_declaration_alone_is_not_read(tmp_path):
    repo = make_sample(tmp_path, files={DECLARATION: None, OLD_DECLARATION: decl()})
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert statuses(lines) == {}, lines


def test_declaration_at_the_top_without_the_dot_is_a_fault_naming_the_new_place(tmp_path):
    repo = make_sample(tmp_path, files={"prumo.toml": decl()})
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert any(BARE_OLD.search(ln) and ".prumo.toml" in ln for ln in lines), lines
    assert statuses(lines) == {}, lines


def test_both_old_and_new_declarations_are_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, files={OLD_DECLARATION: decl()})
    assert (repo / DECLARATION).is_file()
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any(OLD_DECLARATION in line for line in lines), lines


@pytest.mark.parametrize(
    "extra",
    ['rules = ["R99"]', 'rules = "R07"', "exceptions = 3", "colour = 3", 'version = "0.1.0"'],
)
def test_after_a_declaration_fault_no_rule_runs_in_either_scope(tmp_path, extra, light):
    repo = make_sample(tmp_path, toml=decl(extra=extra))
    for flags in ([], ["--release"]):
        code, lines = run_prumo(repo, *flags, prumo=light)
        assert code == 1, lines
        assert [k for k in statuses(lines) if k.startswith("R")] == [], lines


def test_a_non_string_exception_reason_is_a_fault_line_and_no_traceback(tmp_path):
    toml = 'language = "bash"\n[exceptions]\nR07 = 5\n'
    repo = make_sample(tmp_path, toml=toml)
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert any(ln.startswith("R07:") and "reason" in ln for ln in lines), lines
    assert "Traceback" not in "\n".join(lines)
    assert statuses(lines) == {}, lines


@pytest.mark.parametrize("value", ["true", "[1]", "{ a = 1 }", "1.5"])
def test_other_non_string_exception_reasons_are_fault_lines(tmp_path, value, light):
    toml = f'language = "bash"\n[exceptions]\nR07 = {value}\n'
    repo = make_sample(tmp_path, toml=toml)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any(ln.startswith("R07:") and "reason" in ln for ln in lines), lines
    assert "Traceback" not in "\n".join(lines)


# --- mandatory rules and exceptions ----------------------------------------------------------


def test_mandatory_rules_run_without_being_listed(tmp_path):
    repo = make_sample(tmp_path, toml=decl(rules=[]))
    code, lines = run_prumo(repo, "--release")
    assert code == 0, lines
    for rid in MANDATORY:
        assert rule_lines(lines, rid), (rid, lines)


@pytest.mark.parametrize("flags", [[], ["--release"]], ids=["full", "release"])
def test_rule_not_listed_does_not_run(tmp_path, flags):
    repo = make_sample(tmp_path, toml=decl(extra='prefix = "x"'))
    code, lines = run_prumo(repo, *flags)
    assert code == 0, lines
    for rid in ("R01", "R02", "R18"):
        assert not rule_lines(lines, rid), (rid, lines)


def test_each_rule_run_prints_one_line_with_its_outcome(tmp_path):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release")
    assert code == 0, lines
    for rid in RELEASE_RULES:
        assert len([ln for ln in lines if rid in ln]) == 1, (rid, lines)
    assert [status(lines, rid) for rid in RELEASE_RULES] == ["pass", "pass", "pass", "skip"]


def test_failing_rule_prints_a_fail_line(tmp_path):
    repo = make_sample(tmp_path, files={"notes.txt": f"host {SITE}\n"})
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert status(lines, "R07") == "fail", lines
    assert "notes.txt" in text(lines)


def test_excepted_mandatory_rule_is_skipped(tmp_path):
    toml = decl(exceptions={"R07": "a sample with a made-up host"})
    repo = make_sample(tmp_path, toml=toml, files={"notes.txt": f"host {SITE}\n"})
    code, lines = run_prumo(repo, "--release")
    assert code == 0, lines
    assert status(lines, "R07") == "skip", lines
    assert "a sample with a made-up host" in text(lines)


def test_r08_excepted_prints_its_reason_and_is_skipped(tmp_path):
    why = "the sample describes the agent files"
    toml = decl(exceptions={"R08": why})
    repo = make_sample(tmp_path, toml=toml, files={"notes.txt": f"see {AGENT_FILE}\n"})
    code, lines = run_prumo(repo, "--release")
    assert code == 0, lines
    assert status(lines, "R08") == "skip", lines
    assert why in text(lines)


def test_r08_not_excepted_fails_and_names_the_file(tmp_path):
    repo = make_sample(tmp_path, files={"notes.txt": f"see {AGENT_FILE}\n"})
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert status(lines, "R08") == "fail", lines
    assert "notes.txt" in text(lines)


def test_exception_without_a_reason_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(exceptions={"R07": " "}))
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("R07" in line and "reason" in line for line in lines), lines


def test_exception_for_a_rule_that_is_not_mandatory_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(exceptions={"R18": "no"}))
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("R18" in line for line in lines), lines


# --- leftover copies -------------------------------------------------------------------------


def test_file_in_tests_prumo_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, files={"tests/prumo/files.sh": SHEBANG + ":\n"})
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("tests/prumo/files.sh" in line for line in lines), lines


def test_any_file_name_in_tests_prumo_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, files={"tests/prumo/notes.txt": "x\n"})
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("tests/prumo/notes.txt" in line for line in lines), lines


def test_private_rule_test_copy_is_a_fault(tmp_path, light):
    rel = ".prumo/tests/test_r18_claude_md.sh"
    repo = make_sample(tmp_path, files={rel: SHEBANG + ":\n"})
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any(rel in line for line in lines), lines


def prumo_like(tmp_path, files):
    """A sample that looks like prumo itself: project name prumo, a rules.toml next to it."""
    base = {
        "pyproject.toml": '[project]\nname = "prumo"\nversion = "0.1.0"\n',
        "rules.toml": "",
        "prumo/__init__.py": '"""A sample."""\n',
    }
    return make_sample(tmp_path, language="python", files={**base, **files})


def test_a_sample_named_prumo_gets_no_exemption_for_tests_prumo(tmp_path, light):
    repo = prumo_like(tmp_path, {"tests/prumo/x.py": "x = 1\n"})
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    found = [ln for ln in lines if "tests/prumo/x.py" in ln]
    assert len(found) == 1, lines
    assert "leftover" in found[0], found


def test_a_sample_named_prumo_gets_no_exemption_for_private_rule_tests(tmp_path, light):
    rel = ".prumo/tests/test_r16_version_step.py"
    repo = prumo_like(tmp_path, {rel: "x = 1\n"})
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any(rel in line and "leftover" in line for line in lines), lines


def test_a_leftover_does_not_hide_the_other_faults(tmp_path):
    files = {"tests/prumo/files.sh": SHEBANG + ":\n", "notes.txt": f"host {SITE}\n"}
    repo = make_sample(tmp_path, files=files)
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert any("tests/prumo/files.sh" in line for line in lines), lines
    assert status(lines, "R07") == "fail", lines


ARCH_KEYS = 'package = "pkg"\npure = ["os"]\nprefix = "app"\ncode = ["lib"]\n'
BASH_ARCH = (
    'prefix = "app"\ncode = ["lib"]\n[owners]\ndate = "lib/time.sh"\n[modules]\n"lib/x" = "x"\n'
)
PY_ARCH = (
    'package = "pkg"\npure = ["os"]\n[owners]\nshutil = "a"\n[imports]\n"__init__" = []\n'
    '[restricted]\n"os.system" = []\n[packages.p]\nmodules = ["a"]\n[packages.p.users]\n'
    '"b" = ["a"]\n'
)


def test_bash_architecture_keys_in_the_declaration_are_not_faults(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(extra=BASH_ARCH))
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 0, lines
    assert not [ln for ln in lines if "unknown key" in ln], lines


def test_python_architecture_keys_in_the_declaration_are_not_faults(tmp_path, light):
    repo = make_sample(tmp_path, language="python", toml=decl("python", extra=PY_ARCH))
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 0, lines
    assert not [ln for ln in lines if "unknown key" in ln], lines


def test_an_unknown_key_beside_the_architecture_keys_is_still_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, toml=decl(extra=ARCH_KEYS + 'colour = "red"'))
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("unknown key" in ln and "colour" in ln for ln in lines), lines
    assert not [ln for ln in lines if "unknown key" in ln and "prefix" in ln], lines


def test_a_leftover_architecture_table_file_is_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, files={"tests/architecture.toml": ARCH_KEYS})
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    text = "tests/architecture.toml: move its tables into .prumo.toml"
    assert any(text in ln for ln in lines), lines


def test_other_file_in_private_tests_folder_is_not_a_fault(tmp_path, light):
    repo = make_sample(tmp_path, files={".prumo/tests/test_local_thing.sh": SHEBANG + ":\n"})
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 0, lines


# --- full scope ------------------------------------------------------------------------------


def test_full_scope_passes_on_a_bash_sample(tmp_path):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo)
    assert code == 0, lines
    assert [status(lines, rid) for rid in MANDATORY] == ["pass", "pass", "pass", "skip"]


def test_full_scope_passes_on_a_python_sample(tmp_path):
    repo = make_sample(tmp_path, language="python")
    code, lines = run_prumo(repo)
    assert code == 0, lines
    assert [status(lines, rid) for rid in MANDATORY] == ["pass", "pass", "pass", "skip"]


# In 0.13.0 a leftover check script only warns, so a repo can move to it before it removes the
# script; from 0.14.0 it is a fault.
LEFTOVER_CHECK = (
    "prumo: warning: .prumo/check is left over; R18 runs the private tests, and the repo's suite"
    " belongs in its own CI; from 0.14.0 this is a fault"
)


def test_full_scope_runs_no_repo_check_script(tmp_path, light):
    # R18 runs the private tests itself; prumo runs no script of the repo.
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, prumo=light)
    assert code == 0, lines
    assert not [line for line in lines if ".prumo/check" in line], lines


@pytest.mark.parametrize("rules", [[], ["R18"]])
@pytest.mark.parametrize("flags", [(), ("--release",)])
def test_a_leftover_repo_check_script_warns_and_does_not_run(tmp_path, rules, flags, light):
    script = SHEBANG + 'cd "$(dirname "$0")/.." && touch ran.marker\n'
    repo = make_sample(tmp_path, toml=decl(rules=rules), check=script)
    code, lines = run_prumo(repo, *flags, prumo=light)
    assert code == 0, lines
    assert LEFTOVER_CHECK in lines, lines
    assert not (repo / "ran.marker").exists()


@pytest.mark.parametrize("kind", ["folder", "link"])
def test_a_leftover_check_that_is_a_folder_or_a_link_gives_the_same_warning(tmp_path, kind, light):
    repo = make_sample(tmp_path)
    target = repo / ".prumo" / "check"
    if kind == "folder":
        target.mkdir(parents=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to("missing-target")
    code, lines = run_prumo(repo, prumo=light)
    assert code == 0, lines
    assert LEFTOVER_CHECK in lines, lines


def test_a_failed_rule_is_followed_by_a_hint_to_read_the_rule(tmp_path):
    repo = make_sample(tmp_path, files={"notes.txt": f"host {SITE}\n"})
    code, lines = run_prumo(repo)
    assert code == 1, lines
    assert status(lines, "R07") == "fail", lines
    assert "R07: see prumo rule R07" in lines, lines
    assert lines.count("R07: see prumo rule R07") == 1, lines


def test_a_passing_rule_has_no_hint(tmp_path, light):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, prumo=light)
    assert code == 0, lines
    assert not [line for line in lines if "see prumo rule" in line], lines


def test_full_scope_runs_the_listed_rule_of_the_language(tmp_path):
    repo = make_sample(tmp_path, language="python", toml=decl("python", rules=["R16"]))
    code, lines = run_prumo(repo)
    assert code == 0, lines
    assert status(lines, "R16") == "pass", lines


def test_full_scope_r16_step_is_skipped_without_a_base_sha(tmp_path):
    # run_prumo takes PRUMO_BASE_SHA out of the environment, as a run outside a pull request.
    # The semver file passes and the version step skips: the rule passes and its line names the
    # skipped step with the reason.
    repo = make_sample(tmp_path, language="python", toml=decl("python", rules=["R16"]))
    code, lines = run_prumo(repo)
    assert code == 0, lines
    assert "R16 pass; test_r16_version_step skip: PRUMO_BASE_SHA is not set" in lines, lines


def test_full_scope_runs_r17_when_llms_txt_exists(tmp_path, light):
    repo = make_sample(tmp_path, files={"llms.txt": "# Sample\n\n## Docs\n\n- [a](a.md)\n"})
    code, lines = run_prumo(repo, prumo=light)
    assert code == 1, lines
    assert status(lines, "R17") == "fail", lines
    assert "a.md" in text(lines)


def test_full_scope_r17_passes_on_a_good_llms_txt(tmp_path, light):
    files = {"llms.txt": "# Sample\n\n## Docs\n\n- [a](a.md)\n", "a.md": "a\n"}
    repo = make_sample(tmp_path, files=files)
    code, lines = run_prumo(repo, prumo=light)
    assert code == 0, lines
    assert status(lines, "R17") == "pass", lines


def test_no_r17_line_without_llms_txt(tmp_path, light):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, prumo=light)
    assert code == 0, lines
    assert not rule_lines(lines, "R17"), lines


# --- release scope ---------------------------------------------------------------------------


def test_release_scope_needs_no_repo_check_script(tmp_path, light):
    repo = make_sample(tmp_path, check=None)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 0, lines


def test_release_scope_runs_only_the_release_rules(tmp_path):
    toml = decl(rules=["R01", "R02", "R18"], extra='prefix = "x"')
    files = {
        "llms.txt": "# S\n\n## D\n\n- [a](a.md)\n",
    }
    files["a.md"] = "a\n"
    repo = make_sample(tmp_path, toml=toml, files=files)
    code, lines = run_prumo(repo, "--release")
    assert code == 0, lines
    for rid in ("R01", "R02", "R18"):
        assert not rule_lines(lines, rid), (rid, lines)
    for rid in [*RELEASE_RULES, "R17"]:
        assert status(lines, rid) is not None, (rid, lines)


# A stand-in for the R16 version step in a prumo copy with the real catalog: it leaves a mark in
# the repo and fails, so a run of it is seen.
MARKED_STEP = (
    "import os\nimport pathlib\n\n\ndef test_step():\n"
    '    pathlib.Path(os.environ["PRUMO_ROOT"], "step.ran").touch()\n'
    "    assert False, 'the version step ran'\n"
)


def test_release_scope_runs_r16_semver_form_only(tmp_path):
    prumo = prumo_copy(tmp_path)
    add_reference(prumo, "test_r16_version_step.py", MARKED_STEP)
    repo = make_sample(tmp_path, language="python", toml=decl("python", rules=["R16"]))
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert "R16 pass" in lines, lines
    assert not (repo / "step.ran").exists(), lines
    # The stand-in is seen in full scope, so its absence above means it did not run.
    code, lines = run_prumo(repo, prumo=prumo)
    assert code == 1, lines
    assert status(lines, "R16") == "fail", lines
    assert (repo / "step.ran").is_file(), lines


def test_release_scope_r16_semver_fails_on_a_bad_version(tmp_path):
    bad = {
        "pyproject.toml": '[project]\nname = "p"\nversion = "1.2"\n[tool.ruff]\nline-length=100\n'
    }
    repo = make_sample(tmp_path, language="python", toml=decl("python", rules=["R16"]), files=bad)
    code, lines = run_prumo(repo, "--release")
    assert code == 1, lines
    assert status(lines, "R16") == "fail", lines


def test_release_tag_equal_to_the_version_passes_r15(tmp_path):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", "--tag", "v1.2.3")
    assert code == 0, lines
    assert status(lines, "R15") == "pass", lines
    assert "R15 pass" in lines


def test_release_tag_different_from_the_version_fails_r15_naming_both(tmp_path):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", "--tag", "v9.9.9")
    assert code == 1, lines
    assert status(lines, "R15") == "fail", lines
    out = text(lines)
    assert "v9.9.9" in out
    assert "1.2.3" in out


@pytest.mark.parametrize("language", ["bash", "python"])
@pytest.mark.parametrize("flags", [[], ["--release"]], ids=["full", "release"])
def test_without_a_tag_r15_skips_and_says_why_in_both_scopes(tmp_path, language, flags):
    repo = make_sample(tmp_path, language=language)
    code, lines = run_prumo(repo, *flags)
    assert code == 0, lines
    assert status(lines, "R15") == "skip", lines
    found = [ln for ln in lines if ln.startswith("R15 skip")]
    assert len(found) == 1 and "tag" in found[0].lower(), found
    assert "R15 pass" not in lines


@pytest.mark.parametrize("flags", [[], ["--release"]], ids=["full", "release"])
def test_release_tag_in_the_environment_is_ignored_without_tag(tmp_path, flags):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, *flags, env_extra={"RELEASE_TAG": "v9.9.9"})
    assert code == 0, lines
    assert status(lines, "R15") == "skip", lines


def test_the_tag_flag_wins_over_release_tag_in_the_environment(tmp_path):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", "--tag", "v1.2.3", env_extra={"RELEASE_TAG": "v9"})
    assert code == 0, lines
    assert status(lines, "R15") == "pass", lines


def test_tag_works_in_full_scope_too(tmp_path):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--tag", "v9.9.9")
    assert code == 1, lines
    assert status(lines, "R15") == "fail", lines


def test_release_scope_on_a_python_sample_with_a_tag(tmp_path):
    repo = make_sample(tmp_path, language="python")
    code, lines = run_prumo(repo, "--release", "--tag", "v0.1.0")
    assert code == 0, lines
    assert status(lines, "R15") == "pass", lines
    code, lines = run_prumo(repo, "--release", "--tag", "v0.2.0")
    assert code == 1, lines
    out = text(lines)
    assert "v0.2.0" in out
    assert "0.1.0" in out


# --- one tag ---------------------------------------------------------------------------------


def test_prumo_refs_with_prumo_s_own_tag_pass(tmp_path):
    repo = make_sample(tmp_path)
    workflow(repo, "prumo.yml", tagged(prumo_tag()))
    workflow(repo, "check.yml", tagged(prumo_tag(), "check"), tagged(prumo_tag(), "other"))
    commit(repo)
    code, lines = run_prumo(repo, "--release")
    assert code == 0, lines


def test_prumo_ref_with_another_tag_is_a_fault_naming_the_file(tmp_path, light):
    repo = make_sample(tmp_path)
    workflow(repo, "prumo.yml", tagged("v0.0.1"))
    commit(repo)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("prumo.yml" in line for line in lines), lines


def test_mixed_tags_are_a_fault_naming_the_file(tmp_path, light):
    repo = make_sample(tmp_path)
    workflow(repo, "prumo.yml", tagged(prumo_tag()))
    workflow(repo, "check.yml", tagged("v0.0.1"))
    commit(repo)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("check.yml" in line for line in lines), lines
    assert not any("prumo.yml" in line for line in lines), lines


def test_mixed_tags_in_one_file_are_a_fault(tmp_path, light):
    repo = make_sample(tmp_path)
    workflow(repo, "prumo.yml", tagged(prumo_tag()), tagged("v0.0.1", "other"))
    commit(repo)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 1, lines
    assert any("prumo.yml" in line for line in lines), lines


def test_one_tag_is_checked_in_full_scope_too(tmp_path, light):
    repo = make_sample(tmp_path)
    workflow(repo, "prumo.yml", tagged("v0.0.1"))
    commit(repo)
    code, lines = run_prumo(repo, prumo=light)
    assert code == 1, lines
    assert any("prumo.yml" in line for line in lines), lines


def test_refs_of_other_owners_are_not_checked(tmp_path, light):
    repo = make_sample(tmp_path)
    workflow(repo, "other.yml", "rolfsimoes/bot-flow/prumo@v0.0.1", "actions/checkout@v4")
    commit(repo)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 0, lines


def test_no_prumo_ref_is_no_fault(tmp_path, light):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 0, lines
    write(repo, ".github/workflows/plain.yml", "name: x\non: push\njobs: {}\n")
    commit(repo)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 0, lines


# --- the mirror tree -------------------------------------------------------------------------


def test_the_mirror_like_tree_holds_the_public_files_and_no_private_one(tmp_path):
    tree = mirror_like(tmp_path)
    assert (tree / DECLARATION).is_file()
    assert (tree / "check" / "action.yml").is_file()
    assert (tree / "rules.toml").is_file()
    assert not (tree / ".prumo").exists()
    for rel in ("AGENTS.md", "CLAUDE.md", "llms.txt", ".github/dependabot.yml"):
        assert not (tree / rel).exists(), rel


def test_release_on_the_mirror_like_tree_passes_with_the_tag_of_its_version(tmp_path):
    tree = mirror_like(tmp_path)
    code, lines = run_prumo(tree, "--release", "--tag", prumo_tag())
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines
    assert status(lines, "R10") == "pass", lines
    assert status(lines, "R15") == "pass", lines
    assert status(lines, "R16") == "pass", lines
    assert status(lines, "R08") == "skip", lines
    assert status(lines, "R17") is None, lines
    assert not [ln for ln in lines if "leftover" in ln], lines


def test_release_on_the_mirror_like_tree_fails_r15_with_another_tag(tmp_path):
    tree = mirror_like(tmp_path)
    code, lines = run_prumo(tree, "--release", "--tag", "v0.0.1")
    assert code == 1, lines
    assert status(lines, "R15") == "fail", lines
    assert status(lines, "R07") == "pass", lines


def test_release_on_the_mirror_like_tree_without_a_tag_skips_r15(tmp_path):
    tree = mirror_like(tmp_path)
    code, lines = run_prumo(tree, "--release")
    assert code == 0, lines
    assert status(lines, "R15") == "skip", lines


# --- skip is not pass ------------------------------------------------------------------------

# A reference is a pytest file, and only pytest runs it. A reference with all its tests skipped
# and none passed is a skip. A rule with one reference that passes and another that skips passes;
# any failing reference fails the rule.
PASSING_PY = "def test_x():\n    assert True\n"
SKIPPING_PY = "import pytest\n\n\ndef test_x():\n    pytest.skip('not today')\n"
MIXED_PY = (
    "import pytest\n\n\ndef test_a():\n    assert True\n\n\n"
    "def test_b():\n    pytest.skip('not today')\n"
)
FAILING_PY = "def test_x():\n    assert False, 'R07: boom'\n"
ALL_SKIPPED_PY = (
    "import pytest\n\n\ndef test_a():\n    pytest.skip('one')\n\n\n"
    "def test_b():\n    pytest.skip('two')\n"
)
ALL_LANGUAGES = ["python", "bash", "javascript", "r"]


def sample_prumo(tmp_path, files, release=None, language="bash", optional=None, languages=None):
    """A prumo copy with a one-rule catalog (R07, mandatory) whose references are `files`.

    `files` maps a file name to its text; the file goes to `references/`. The catalog lists the
    names in order, in the `languages` given (the language of the sample by default); `release`
    lists the names of the `release` key. `optional` adds the optional rule R05 with the given
    names, the same languages and no `release` key.
    """
    found = [language] if languages is None else languages
    rules = [("R07", True, list(files), found, release)]
    if optional:
        rules.append(("R05", False, list(optional), found, None))
    prumo = prumo_copy(tmp_path, rules_toml=catalog_text(*rules))
    for name, text in {**files, **(optional or {})}.items():
        add_reference(prumo, name, text)
    return prumo


def test_a_reference_that_only_skipped_reports_skip_not_pass(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": SKIPPING_PY}, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "skip", lines
    assert "R07 pass" not in lines


def test_a_reference_with_all_tests_skipped_reports_skip(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": ALL_SKIPPED_PY}, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "skip", lines


def test_a_reference_with_a_pass_and_a_skip_reports_pass(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": MIXED_PY}, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines


def test_a_reference_that_passes_reports_pass(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": PASSING_PY}, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines


@pytest.mark.parametrize(
    ("first", "second", "want"),
    [
        (PASSING_PY, SKIPPING_PY, "pass"),
        (SKIPPING_PY, PASSING_PY, "pass"),
        (SKIPPING_PY, SKIPPING_PY, "skip"),
        (FAILING_PY, SKIPPING_PY, "fail"),
        (SKIPPING_PY, FAILING_PY, "fail"),
        (PASSING_PY, FAILING_PY, "fail"),
    ],
)
def test_a_rule_with_two_references_takes_pass_over_skip_and_fail_over_both(
    tmp_path, first, second, want
):
    files = {"test_r07_a.py": first, "test_r07_b.py": second}
    prumo = sample_prumo(tmp_path, files, release=list(files))
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert status(lines, "R07") == want, lines
    assert code == (1 if want == "fail" else 0), lines


def test_a_failing_reference_shows_its_output_under_the_fail_line(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": FAILING_PY}, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 1, lines
    at = lines.index("R07 fail")
    assert lines[at + 1].startswith("    "), lines
    assert "R07: boom" in text(lines[at + 1 :]), lines


# --- only pytest runs a reference ------------------------------------------------------------


def test_the_runner_has_no_interpreters_and_no_script_protocol():
    source = (ROOT / "prumo" / "__main__.py").read_text()
    for gone in ("INTERPRETERS", "script_outcome", "Rscript", '"node"'):
        assert gone not in source, gone
    assert "[folder]" not in source
    assert "RNN: skipped" not in source


def test_a_non_python_file_in_the_files_of_a_rule_is_not_run(tmp_path):
    marker = SHEBANG + 'touch "$PRUMO_ROOT/ran.sh"\n'
    files = {"test_r07_a.py": PASSING_PY, "test_r07_b.sh": marker}
    prumo = sample_prumo(tmp_path, files, release=list(files))
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines
    assert not (repo / "ran.sh").exists()


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_a_pytest_reference_runs_for_each_of_the_four_languages(tmp_path, language):
    prumo = sample_prumo(
        tmp_path,
        {"test_r07_a.py": MARK_A},
        release=["test_r07_a.py"],
        languages=ALL_LANGUAGES,
    )
    repo = make_sample(tmp_path, language=language, toml=decl(language))
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines
    assert (repo / "ran.a").is_file()


# --- the languages of a rule -----------------------------------------------------------------


def test_a_rule_not_listed_for_the_language_does_not_run_in_full_scope(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": MARK_A}, languages=["python"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "skip", lines
    assert "R07 skip: prumo has no bash check for it" in lines, lines
    assert not (repo / "ran.a").exists()


def test_a_rule_not_listed_for_the_language_does_not_run_in_release_scope(tmp_path):
    prumo = sample_prumo(
        tmp_path, {"test_r07_a.py": MARK_A}, release=["test_r07_a.py"], languages=["python"]
    )
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") is None, lines
    assert not (repo / "ran.a").exists()


def test_a_rule_listed_for_the_language_runs(tmp_path):
    prumo = sample_prumo(
        tmp_path, {"test_r07_a.py": MARK_A}, release=["test_r07_a.py"], languages=["python", "bash"]
    )
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines
    assert (repo / "ran.a").is_file()


def test_the_same_catalog_runs_a_python_sample_and_skips_a_bash_sample(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": MARK_A}, languages=["python"])
    py_repo = make_sample(tmp_path, language="python", name="py")
    code, lines = run_prumo(py_repo, prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines
    assert (py_repo / "ran.a").is_file()
    sh_repo = make_sample(tmp_path, name="sh")
    code, lines = run_prumo(sh_repo, prumo=prumo)
    assert code == 0, lines
    assert status(lines, "R07") == "skip", lines
    assert not (sh_repo / "ran.a").exists()


def test_the_real_catalog_skips_a_rule_that_has_no_check_for_the_language(tmp_path):
    # R20 checks the S3 contracts of R; a bash repo that lists it gets a skip line.
    repo = make_sample(tmp_path, toml=decl(rules=["R20"]))
    code, lines = run_prumo(repo)
    assert code == 0, lines
    assert status(lines, "R20") == "skip", lines
    assert "R20 skip: prumo has no bash check for it" in lines, lines


@pytest.mark.parametrize("language", ["bash", "python"])
def test_a_declaration_with_multi_line_lists_and_comments_is_read(tmp_path, language, light):
    toml = (
        f'language = "{language}"\n# the rules this repo adopts\nrules = [\n    "R18",\n]\n'
        'code = [\n    "lib",\n]\n'
    )
    repo = make_sample(tmp_path, language=language, toml=toml)
    code, lines = run_prumo(repo, "--release", prumo=light)
    assert code == 0, lines
    assert not [ln for ln in lines if "unknown key" in ln or "TOML" in ln], lines


# --- the files of the catalog ----------------------------------------------------------------

MARK_A = (
    "import os\nimport pathlib\n\n\ndef test_x():\n"
    '    pathlib.Path(os.environ["PRUMO_ROOT"], "ran.a").touch()\n'
)
MARK_B = MARK_A.replace("ran.a", "ran.b")
MARK_OPT = MARK_A.replace("ran.a", "ran.opt") + "    assert False\n"


def test_release_scope_runs_only_the_files_of_the_release_key(tmp_path):
    files = {"test_r07_a.py": MARK_A, "test_r07_b.py": MARK_B}
    prumo = sample_prumo(tmp_path, files, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert (repo / "ran.a").is_file()
    assert not (repo / "ran.b").exists()


def test_full_scope_runs_every_file_of_the_rule(tmp_path):
    files = {"test_r07_a.py": MARK_A, "test_r07_b.py": MARK_B}
    prumo = sample_prumo(tmp_path, files, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, prumo=prumo)
    assert code == 0, lines
    assert (repo / "ran.a").is_file()
    assert (repo / "ran.b").is_file()


def test_the_release_key_is_the_only_source_of_the_release_set(tmp_path):
    # R07 is not special: a catalog that releases a file of another name runs that file.
    files = {"test_r07_a.py": MARK_A, "test_r07_b.py": MARK_B}
    prumo = sample_prumo(tmp_path, files, release=["test_r07_b.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert (repo / "ran.b").is_file()
    assert not (repo / "ran.a").exists()


def test_a_rule_without_a_release_key_does_not_run_in_release_scope(tmp_path):
    prumo = sample_prumo(
        tmp_path, {"test_r07_a.py": PASSING_PY}, optional={"test_r05_x.py": MARK_OPT}
    )
    repo = make_sample(tmp_path, toml=decl(rules=["R05"]))
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert not (repo / "ran.opt").exists()
    assert status(lines, "R05") is None, lines
    code, lines = run_prumo(repo, prumo=prumo)
    assert code == 1, lines
    assert (repo / "ran.opt").is_file()
    assert status(lines, "R05") == "fail", lines


def test_a_mandatory_rule_without_a_release_key_does_not_run_in_release_scope(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": MARK_A})
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo)
    assert code == 0, lines
    assert not (repo / "ran.a").exists()
    assert status(lines, "R07") is None, lines


# --- references run without third-party plugins ----------------------------------------------

# A fake installed plugin: a module and a dist-info folder with a pytest11 entry point. When it
# loads, it adds one line with the pytest arguments to the marker file.
PLUGIN_PY = (
    "import os\nimport pathlib\n\n\ndef pytest_configure(config):\n"
    '    with pathlib.Path(os.environ["FAKE_PLUGIN_MARKER"]).open("a") as out:\n'
    '        out.write(" ".join(map(str, config.invocation_params.args)) + "\\n")\n'
)
LOCAL_TEST = "def test_local():\n    assert True\n"


def fake_plugin(tmp_path):
    """Install the fake plugin in a folder; return the env that puts it on PYTHONPATH."""
    folder = tmp_path / "site"
    write(folder, "fakeplug.py", PLUGIN_PY)
    info = "fakeplug-1.0.dist-info"
    write(folder, f"{info}/METADATA", "Metadata-Version: 2.1\nName: fakeplug\nVersion: 1.0\n")
    write(folder, f"{info}/entry_points.txt", "[pytest11]\nfakeplug = fakeplug\n")
    marker = tmp_path / "plugin.marker"
    return marker, {"PYTHONPATH": str(folder), "FAKE_PLUGIN_MARKER": str(marker)}


def test_the_runner_starts_its_references_without_third_party_plugins(tmp_path):
    marker, extra = fake_plugin(tmp_path)
    code, out, _ = run_group(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(tmp_path)]
        + [str(write(tmp_path, "plain/test_plain.py", LOCAL_TEST))],
        cwd=tmp_path,
        env={**os.environ, **extra},
    )
    assert code == 0, out
    assert marker.is_file(), "a plain pytest does not load the fake plugin"
    marker.unlink()
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", env_extra=extra)
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines
    assert not marker.exists(), marker.read_text()


# --- a reference that hangs ------------------------------------------------------------------

# The seam: PRUMO_TIMEOUT is the number of seconds one reference may run (a decimal is fine). When
# it passes, the runner stops the reference, prints "timed out" with the rule's fail line and the
# exit code is 1. It is read from the environment of the runner; the default is long.
HANGING_PY = "import time\n\n\ndef test_x():\n    time.sleep(60)\n"


def test_a_reference_that_hangs_is_stopped_and_reported_as_fail(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": HANGING_PY}, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo, env_extra={"PRUMO_TIMEOUT": "1"})
    assert code == 1, lines
    assert status(lines, "R07") == "fail", lines
    assert "timed out" in text(lines).lower(), lines


def test_a_hanging_reference_does_not_stop_the_other_rules(tmp_path):
    rules = [
        ("R07", True, ["test_r07_a.py"], ["bash"], ["test_r07_a.py"]),
        ("R08", True, ["test_r08_a.py"], ["bash"], ["test_r08_a.py"]),
    ]
    prumo = prumo_copy(tmp_path, rules_toml=catalog_text(*rules))
    add_reference(prumo, "test_r07_a.py", HANGING_PY)
    add_reference(prumo, "test_r08_a.py", PASSING_PY)
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo, env_extra={"PRUMO_TIMEOUT": "10"})
    assert code == 1, lines
    assert status(lines, "R07") == "fail", lines
    assert status(lines, "R08") == "pass", lines


def assert_bad_timeout(tmp_path, value, flags, prumo):
    script = SHEBANG + 'cd "$(dirname "$0")/.." && touch ran.marker\n'
    repo = make_sample(tmp_path, check=script)
    code, lines = run_prumo(repo, *flags, env_extra={"PRUMO_TIMEOUT": value}, prumo=prumo)
    assert code == 1, lines
    assert "PRUMO_TIMEOUT: must be a number of seconds above 0" in lines, lines
    assert statuses(lines) == {}, lines
    assert not (repo / "ran.marker").exists(), lines
    assert "Traceback" not in text(lines), lines


@pytest.mark.parametrize("value", ["abc", "0", "-1", "nan", "inf"])
@pytest.mark.parametrize("flags", [(), ("--release",)], ids=["full", "release"])
def test_a_bad_timeout_is_a_fault_and_no_rule_runs(tmp_path, value, flags, light):
    assert_bad_timeout(tmp_path, value, flags, light)


@pytest.mark.parametrize("flags", [(), ("--release",)], ids=["full", "release"])
def test_a_bad_timeout_runs_no_rule_of_the_real_catalog(tmp_path, flags):
    assert_bad_timeout(tmp_path, "abc", flags, None)


# Two background children that would outlive the reference; each writes its pid to a file.
SPAWNING_PY = (
    "import os\nimport pathlib\nimport subprocess\n\n\ndef test_x():\n"
    '    log = pathlib.Path(os.environ["PRUMO_ROOT"], "pids")\n'
    "    for _ in range(2):\n"
    '        proc = subprocess.Popen(["sleep", "100"])\n'
    '        with log.open("a") as out:\n'
    '            out.write(f"{proc.pid}\\n")\n'
    "    proc.wait()\n"
)


def alive(pid):
    """True when the process runs (a zombie, ended but not yet reaped, counts as ended)."""
    try:
        state = pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, ProcessLookupError):
        return False
    return state != "Z"


def wait_until_gone(pids, limit=5.0):
    """The pids still alive after waiting for them to end, polling for up to `limit` seconds."""
    deadline = time.monotonic() + limit
    left = [pid for pid in pids if alive(pid)]
    while left and time.monotonic() < deadline:
        time.sleep(0.05)
        left = [pid for pid in left if alive(pid)]
    return left


def test_a_timed_out_reference_is_stopped_with_its_children(tmp_path):
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": SPAWNING_PY}, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    # Enough time for a busy machine to start the two children.
    code, lines = run_prumo(repo, "--release", prumo=prumo, env_extra={"PRUMO_TIMEOUT": "5"})
    assert code == 1, lines
    assert status(lines, "R07") == "fail", lines
    assert "test_r07_a.py: timed out after 5 seconds" in text(lines), lines
    pids = [int(n) for n in (repo / "pids").read_text().split()]
    assert len(pids) == 2, pids
    # A child that was not stopped would sleep for much longer than this waits.
    assert wait_until_gone(pids) == [], pids


def test_a_reference_that_ends_in_time_is_not_stopped(tmp_path):
    ends = "import time\n\n\ndef test_x():\n    time.sleep(1)\n"
    prumo = sample_prumo(tmp_path, {"test_r07_a.py": ends}, release=["test_r07_a.py"])
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, "--release", prumo=prumo, env_extra={"PRUMO_TIMEOUT": "30"})
    assert code == 0, lines
    assert status(lines, "R07") == "pass", lines


# --- a git that hangs is stopped once, before the rules ---------------------------------------

HANGING_GIT = "#!/bin/sh\nsleep 30\n"


def test_a_git_that_hangs_gives_one_fault_and_no_rule_runs(tmp_path, light):
    repo = make_sample(tmp_path)
    write(tmp_path, "bin/git", HANGING_GIT).chmod(0o755)
    env = {"PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}", "PRUMO_GIT_TIMEOUT": "1"}
    start = time.monotonic()
    code, lines = run_prumo(repo, prumo=light, env_extra=env)
    assert code == 1, lines
    assert "git: no answer within 1 seconds; no rule runs" in lines, lines
    assert not [line for line in lines if re.match(r"R\d\d (pass|fail|skip)", line)], lines
    assert time.monotonic() - start < 25, "the runner waited for the git that hangs"


@pytest.mark.parametrize("value", ["abc", "0", "-3"])
def test_a_bad_git_timeout_is_a_fault(tmp_path, value, light):
    repo = make_sample(tmp_path)
    code, lines = run_prumo(repo, prumo=light, env_extra={"PRUMO_GIT_TIMEOUT": value})
    assert code == 1, lines
    assert "PRUMO_GIT_TIMEOUT: must be a number of seconds above 0" in lines, lines


def test_the_r08_transition_skip_line_says_its_reason_once(tmp_path):
    repo = make_sample(tmp_path, toml='language = "bash"\n')
    code, lines = run_prumo(repo)
    assert code == 0, lines
    assert "R08 skip: declare private in .prumo.toml; from 0.14.0 this skip ends" in lines, lines


def test_a_missing_git_is_no_traceback(tmp_path, light):
    repo = make_sample(tmp_path)
    empty = tmp_path / "nogit"
    empty.mkdir()
    code, lines = run_prumo(repo, prumo=light, env_extra={"PATH": str(empty)})
    assert "Traceback" not in "\n".join(lines), lines
