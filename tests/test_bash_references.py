"""Tests of the references on bash sample repos: one Python reference per rule, run with pytest."""

import shutil

import pytest

from tests.helpers import (
    DECLARATION,
    git,
    git_failing_on_listing,
    make_bash_repo,
    path_without,
    ref_fails,
    ref_passes,
    ref_skips,
)
from tests.test_shared_references import not_git_line

R01 = "test_r01_owners.py"
R02 = "test_r02_private_names.py"
R10 = "test_r10_lint.py"
R15 = "test_r15_release_tag.py"
CHECKS = [R01, R02, R10]
# The check that needs the root to be the top of a git work tree.
GIT_CHECKS = [R10]
SHEBANG = "#!/usr/bin/env bash\n"
TIME = "#!/usr/bin/env bash\napp_time_now() { date +%s; }\n"
SKIPPED_TAG = "RELEASE_TAG is not set"


def make_repo(tmp_path, mode, extra=None):
    """A sample bash repo."""
    return make_bash_repo(tmp_path, mode, extra)


def rule_of(name):
    """The rule id of a reference file name."""
    return name[5:8].upper()


def decl(text):
    """The text of .prumo.toml: the language line, then the tables; None leaves the file out."""
    return None if text is None else 'language = "bash"\n' + text


def table(prefix='"app"', code='["lib"]', modules=None, owners=None):
    """The tables of .prumo.toml; a None value leaves the line or section out."""
    lines = []
    if prefix is not None:
        lines.append(f"prefix = {prefix}")
    if code is not None:
        lines.append(f"code = {code}")
    if modules is not None:
        lines += ["", "[modules]", *[f'"{k}" = "{v}"' for k, v in modules.items()]]
    if owners is not None:
        lines += ["", "[owners]", *[f'{k} = "{v}"' for k, v in owners.items()]]
    return "\n".join(lines) + "\n"


# --- every check, clean repo ---------------------------------------------------------------------


@pytest.mark.parametrize("name", CHECKS)
def test_clean_repo_passes_every_check(tmp_path, name):
    repo = make_repo(tmp_path, "git")
    ref_passes(repo, name)


@pytest.mark.parametrize("name", CHECKS)
def test_every_check_runs_from_another_folder(tmp_path, name):
    repo = make_repo(tmp_path, "git")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_passes(repo, name, cwd=elsewhere)


@pytest.mark.parametrize("name", [R01, R02, R10])
def test_every_check_finds_its_fault_from_another_folder(tmp_path, name):
    extra = {
        "lib/other.sh": SHEBANG
        + "app_other_x() { date +%s; }\napp_other_y() { echo $1; }\nbad() { :; }\n",
    }
    repo = make_repo(tmp_path, "git", extra)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_fails(repo, name, cwd=elsewhere)


# --- the declaration is TOML ---------------------------------------------------------------------


def test_reader_accepts_comments_and_trailing_comments(tmp_path):
    text = (
        "# the table\n"
        'prefix = "app"   # the prefix\n'
        "\n"
        'code = ["lib", "bin"] # folders\n'
        "[modules] # none\n"
        "[owners]\n"
        "# a comment between rows\n"
        'date = "lib/time.sh" # the owner\n'
    )
    repo = make_repo(tmp_path, "git", {DECLARATION: decl(text)})
    ref_passes(repo, R01)
    ref_passes(repo, R02)


def test_reader_accepts_quoted_keys_and_an_empty_list(tmp_path):
    text = table(code="[]", owners={}) + '"lib/odd name" = "x"\n'
    repo = make_repo(tmp_path, "git", {DECLARATION: decl(text)})
    ref_passes(repo, R02)


def test_reader_accepts_a_multi_line_list_and_a_quoted_text_with_a_double_quote(tmp_path):
    text = (
        'prefix = "app"\n'
        'code = [\n  "lib",\n  "bin",\n]\n'
        'rules = [\n  "R17",\n]\n'
        '\n[owners]\ndate = "lib/time.sh"\n'
        '\n[exceptions]\nR08 = "say \\"hi\\" twice"\n'
    )
    repo = make_repo(tmp_path, "git", {DECLARATION: decl(text)})
    ref_passes(repo, R01)
    ref_passes(repo, R02)


def test_reader_reads_a_multi_line_code_list_as_the_code_folders(tmp_path):
    text = table(code='[\n  "lib",\n  "bin",\n]', owners={"date": "lib/time.sh"})
    extra = {DECLARATION: decl(text), "bin/run": SHEBANG + "date\n"}
    repo = make_repo(tmp_path, "git", extra)
    ref_fails(repo, R01, "R01: bin/run:2: date is called outside lib/time.sh")


@pytest.mark.parametrize("name", [R01, R02])
def test_a_declaration_that_is_not_toml_fails_and_never_skips(tmp_path, name):
    text = 'prefix = "app"\ncode = [\n  "lib",\n'
    repo = make_repo(tmp_path, "git", {DECLARATION: decl(text)})
    out = ref_fails(repo, name, f"{rule_of(name)}: .prumo.toml")
    assert "skipped" not in out, out


@pytest.mark.parametrize(
    ("name", "text", "key"),
    [
        (R02, table(prefix=None, modules={}), "prefix"),
        (R02, table(code=None, modules={}), "code"),
        (R01, table(code=None, owners={"date": "lib/time.sh"}), "code"),
    ],
    ids=["r02-prefix", "r02-code", "r01-code"],
)
def test_missing_key_is_named(tmp_path, name, text, key):
    repo = make_repo(tmp_path, "git", {DECLARATION: decl(text)})
    ref_fails(repo, name, f"{rule_of(name)}: .prumo.toml: missing key {key}")


TYPES = [
    (R01, table(code='"lib"', owners={"date": "lib/time.sh"}), "code must be a list"),
    (R02, table(code='"lib"'), "code must be a list"),
    (R02, table(prefix='["app"]'), "prefix must be a text"),
    (R01, 'code = ["lib"]\n[owners]\ndate = ["lib/time.sh"]\n', "owners.date must be a text"),
    (
        R02,
        'prefix = "app"\ncode = ["lib"]\n[modules]\n"lib/x" = ["m"]\n',
        "modules.lib/x must be a text",
    ),
    (R02, 'prefix = "app"\ncode = "lib"\n[modules]\n', "code must be a list"),
]


@pytest.mark.parametrize(("name", "text", "message"), TYPES)
def test_a_value_of_the_wrong_type_fails(tmp_path, name, text, message):
    repo = make_repo(tmp_path, "git", {DECLARATION: decl(text)})
    ref_fails(repo, name, f"{rule_of(name)}: .prumo.toml: {message}")


@pytest.mark.parametrize("name", [R01, R02])
def test_missing_table_file_fails(tmp_path, name):
    repo = make_repo(tmp_path, "git", {DECLARATION: decl(None)})
    ref_fails(repo, name, f"{rule_of(name)}: .prumo.toml is missing")


# --- R01 -----------------------------------------------------------------------------------------

# The call pattern is the one of check MO04 of a bash sandbox tool: a boundary before the
# command, and after it only white space or the end of the line.
CALLS = [
    "x=$(date +%s)",
    "date +%s",
    "echo | date",
    "a && date",
    "a; date",
    "(date -u)",
    "/usr/bin/date",
    "x=$(/usr/bin/date -u)",
    "date",
    "echo a & date",
]
NOT_CALLS = [
    "x=$(date)",
    "(date)",
    "date;",
    "echo a; date; echo b",
    "the helper (date) stopped",
    "date)",
    "/var/lib/update",
    "dated",
    "mydate",
    "date_now",
    "update date_",
    "x=--date=now",
    "echo today",
]


@pytest.mark.parametrize("call", CALLS)
def test_r01_call_outside_the_owner_fails(tmp_path, call):
    extra = {"lib/other.sh": f"{SHEBANG}app_other_x() {{ :; }}\n{call}\n"}
    repo = make_repo(tmp_path, "git", extra)
    ref_fails(repo, R01, "R01: lib/other.sh:3: date is called outside lib/time.sh")


@pytest.mark.parametrize("call", NOT_CALLS)
def test_r01_a_longer_word_is_not_a_call(tmp_path, call):
    extra = {"lib/other.sh": f"{SHEBANG}app_other_x() {{ :; }}\n{call}\n"}
    ref_passes(make_repo(tmp_path, "git", extra), R01)


def test_r01_reads_every_file_under_the_code_folders(tmp_path):
    extra = {
        "lib/tool": SHEBANG + "date\n",
        "lib/deep/er/x.sh": SHEBANG + "date\n",
    }
    repo = make_repo(tmp_path, "git", extra)
    ref_fails(
        repo,
        R01,
        "R01: lib/tool:2: date is called outside lib/time.sh",
        "R01: lib/deep/er/x.sh:2: date is called outside lib/time.sh",
    )


def test_r01_reports_each_line(tmp_path):
    repo = make_repo(tmp_path, "git", {"lib/other.sh": SHEBANG + "date\n:\ndate\n"})
    ref_fails(
        repo,
        R01,
        "R01: lib/other.sh:2: date is called outside lib/time.sh",
        "R01: lib/other.sh:4: date is called outside lib/time.sh",
    )


def test_r01_the_owner_alone_passes(tmp_path):
    ref_passes(make_repo(tmp_path, "git"), R01)


def test_r01_an_owner_that_does_not_call_its_command_fails(tmp_path):
    extra = {"lib/time.sh": SHEBANG + "app_time_now() { :; }\n"}
    ref_fails(make_repo(tmp_path, "git", extra), R01, "R01: lib/time.sh: does not call date")


def test_r01_the_owner_half_uses_the_same_call_pattern(tmp_path):
    extra = {"lib/time.sh": SHEBANG + "app_time_now() { x=$(date); }\n"}
    ref_fails(make_repo(tmp_path, "git", extra), R01, "R01: lib/time.sh: does not call date")


def test_r01_a_missing_owner_file_fails(tmp_path):
    repo = make_repo(tmp_path, "git", {"lib/time.sh": None})
    ref_fails(repo, R01, "R01: lib/time.sh: owner file of date is missing")


def test_r01_files_outside_the_code_folders_are_not_read(tmp_path):
    extra = {
        "tests/helper.sh": SHEBANG + "date\n",
        "docs/note.md": "date\n",
        "other/run.sh": SHEBANG + "date\n",
    }
    ref_passes(make_repo(tmp_path, "git", extra), R01)


@pytest.mark.parametrize(
    ("command", "hit", "miss"),
    [("g++", "g++ -o x main.c", "gxx -o x"), ("a.b", "a.b run", "axb run")],
)
def test_r01_a_command_with_regex_characters_is_matched_literally(tmp_path, command, hit, miss):
    text = table() + f'\n[owners]\n"{command}" = "lib/time.sh"\n'
    time = f"{SHEBANG}app_time_now() {{ :; }}\n{command} x\n"
    extra = {DECLARATION: decl(text), "lib/time.sh": time}
    ok = make_repo(tmp_path / "ok", "git", {**extra, "lib/o.sh": f"{SHEBANG}{miss}\n"})
    ref_passes(ok, R01)
    bad = make_repo(tmp_path / "bad", "git", {**extra, "lib/o.sh": f"{SHEBANG}{hit}\n"})
    ref_fails(bad, R01, f"R01: lib/o.sh:2: {command} is called outside lib/time.sh")


def test_r01_each_row_has_its_own_owner(tmp_path):
    text = table(owners={"date": "lib/time.sh", "sleep": "lib/wait.sh"})
    extra = {
        DECLARATION: decl(text),
        "lib/wait.sh": SHEBANG + "app_wait_now() { sleep 1; }\n",
        "lib/other.sh": SHEBANG + "app_other_x() { sleep 2; }\n",
    }
    repo = make_repo(tmp_path, "git", extra)
    out = ref_fails(repo, R01, "R01: lib/other.sh:2: sleep is called outside lib/wait.sh")
    assert "date is called outside" not in out, out


def test_r01_two_code_folders(tmp_path):
    text = table(code='["lib", "bin"]', owners={"date": "lib/time.sh"})
    extra = {DECLARATION: decl(text), "bin/run": SHEBANG + "date\n"}
    repo = make_repo(tmp_path, "git", extra)
    ref_fails(repo, R01, "R01: bin/run:2: date is called outside lib/time.sh")


# --- R02 -----------------------------------------------------------------------------------------

BAD_FORMS = [
    "badfn() { :; }",
    "badfn () { :; }",
    "badfn()   { :; }",
    "function badfn { :; }",
    "function badfn() { :; }",
    "function badfn () { :; }",
    "function  badfn { :; }",
]
GOOD_FORMS = [
    "app_time_a() { :; }",
    "app_time_b () { :; }",
    "function app_time_c { :; }",
    "function app_time_d() { :; }",
    "    nested() { :; }",
    "\tnested_tab() { :; }",
    "x=1",
]


@pytest.mark.parametrize("form", BAD_FORMS)
def test_r02_function_outside_the_prefix_fails(tmp_path, form):
    repo = make_repo(tmp_path, "git", {"lib/time.sh": TIME + form + "\n"})
    ref_fails(repo, R02, "R02: lib/time.sh:3: function badfn is outside module prefix app_time_")


@pytest.mark.parametrize("form", GOOD_FORMS)
def test_r02_valid_function_forms_pass(tmp_path, form):
    ref_passes(make_repo(tmp_path, "git", {"lib/time.sh": TIME + form + "\n"}), R02)


def test_r02_the_prefix_must_match_the_module(tmp_path):
    extra = {"lib/time.sh": TIME + "app_main_x() { :; }\n"}
    repo = make_repo(tmp_path, "git", extra)
    line = "R02: lib/time.sh:3: function app_main_x is outside module prefix app_time_"
    ref_fails(repo, R02, line)


def test_r02_the_prefix_ends_with_an_underscore(tmp_path):
    extra = {"lib/time.sh": TIME + "app_timex() { :; }\n"}
    repo = make_repo(tmp_path, "git", extra)
    line = "R02: lib/time.sh:3: function app_timex is outside module prefix app_time_"
    ref_fails(repo, R02, line)


@pytest.mark.parametrize(("file", "name"), [("my-mod.sh", "my-mod"), ("Mod.sh", "Mod")])
def test_r02_invalid_module_name_fails(tmp_path, file, name):
    repo = make_repo(tmp_path, "git", {f"lib/{file}": SHEBANG + ":\n"})
    ref_fails(repo, R02, f"R02: lib/{file}: invalid module name {name}")


def test_r02_duplicate_module_name_fails(tmp_path):
    extra = {
        "lib/a/dup.sh": SHEBANG + "app_dup_x() { :; }\n",
        "lib/b/dup.sh": SHEBANG + "app_dup_y() { :; }\n",
    }
    repo = make_repo(tmp_path, "git", extra)
    ref_fails(repo, R02, "R02: lib/b/dup.sh: duplicate module dup; first in lib/a/dup.sh")


def test_r02_a_modules_row_names_a_file_without_sh(tmp_path):
    text = table(modules={"lib/tool": "toolmod"}, owners={})
    extra = {DECLARATION: decl(text), "lib/tool": SHEBANG + "app_toolmod_run() { :; }\n"}
    ref_passes(make_repo(tmp_path, "git", extra), R02)


def test_r02_a_modules_row_sets_the_prefix_of_its_file(tmp_path):
    text = table(modules={"lib/tool": "toolmod"}, owners={})
    extra = {
        DECLARATION: decl(text),
        "lib/tool": SHEBANG + "app_toolmod_run() { :; }\nbad() { :; }\n",
    }
    repo = make_repo(tmp_path, "git", extra)
    ref_fails(repo, R02, "R02: lib/tool:3: function bad is outside module prefix app_toolmod_")


def test_r02_a_file_without_sh_and_no_row_is_not_a_module(tmp_path):
    extra = {"lib/loose": SHEBANG + "bad() { :; }\n"}
    ref_passes(make_repo(tmp_path, "git", extra), R02)


def test_r02_a_modules_row_name_is_checked(tmp_path):
    text = table(modules={"lib/tool": "Bad-Name"}, owners={})
    extra = {DECLARATION: decl(text), "lib/tool": SHEBANG + ":\n"}
    ref_fails(make_repo(tmp_path, "git", extra), R02, "R02: lib/tool: invalid module name Bad-Name")


def test_r02_a_modules_row_name_must_be_unique(tmp_path):
    text = table(modules={"lib/tool": "time"}, owners={})
    extra = {DECLARATION: decl(text), "lib/tool": SHEBANG + ":\n"}
    ref_fails(make_repo(tmp_path, "git", extra), R02, "duplicate module time")


def test_r02_a_modules_path_that_does_not_exist_fails(tmp_path):
    text = table(modules={"lib/nothing": "ghost"}, owners={})
    repo = make_repo(tmp_path, "git", {DECLARATION: decl(text)})
    ref_fails(repo, R02, "R02: lib/nothing: module file is missing")


def test_r02_an_absent_modules_section_is_fine(tmp_path):
    text = table()
    assert "[modules]" not in text
    ref_passes(make_repo(tmp_path, "git", {DECLARATION: decl(text)}), R02)


def test_r02_an_empty_modules_section_is_fine(tmp_path):
    ref_passes(make_repo(tmp_path, "git", {DECLARATION: decl(table(modules={}))}), R02)


def test_r02_files_outside_the_code_folders_are_not_read(tmp_path):
    extra = {
        "tests/helper.sh": SHEBANG + "bad() { :; }\n",
        "Other-Name.sh": SHEBANG + "x() { :; }\n",
    }
    ref_passes(make_repo(tmp_path, "git", extra), R02)


def test_r02_a_missing_code_folder_is_not_a_fault(tmp_path):
    text = table(code='["lib", "nothing"]')
    ref_passes(make_repo(tmp_path, "git", {DECLARATION: decl(text)}), R02)


# --- R10 -----------------------------------------------------------------------------------------

SYNTAX_ERROR = SHEBANG + "app_bad_f() {\n  if then\n}\n"
FINDING = SHEBANG + "app_bad_f() { echo $1; }\n"


def test_r10_clean_repo_passes_and_checks_the_copies_too(tmp_path):
    ref_passes(make_repo(tmp_path, "git"), R10)


def test_r10_a_syntax_error_fails(tmp_path):
    repo = make_repo(tmp_path, "git", {"lib/bad.sh": SYNTAX_ERROR})
    ref_fails(repo, R10, "lib/bad.sh")


def test_r10_a_shellcheck_finding_fails(tmp_path):
    repo = make_repo(tmp_path, "git", {"lib/bad.sh": FINDING})
    ref_fails(repo, R10, "lib/bad.sh", "SC2086")


def test_r10_the_repo_shellcheckrc_is_used(tmp_path):
    extra = {"lib/bad.sh": FINDING, ".shellcheckrc": "disable=SC2086\n"}
    ref_passes(make_repo(tmp_path, "git", extra), R10)


def test_r10_the_shellcheckrc_disables_only_what_it_names(tmp_path):
    extra = {"lib/bad.sh": FINDING, ".shellcheckrc": "disable=SC2154\n"}
    ref_fails(make_repo(tmp_path, "git", extra), R10, "SC2086")


@pytest.mark.parametrize("head", ["#!/usr/bin/env bash", "#!/bin/bash", "#!/bin/sh"])
def test_r10_a_script_without_extension_is_checked(tmp_path, head):
    repo = make_repo(tmp_path, "git", {"bin/tool": f"{head}\necho $1\n"})
    ref_fails(repo, R10, "bin/tool")


SOURCE_A = SHEBANG + "app_var=1\n# shellcheck source=b.sh\nsource ./b.sh\napp_b_f\n"
SOURCE_B = SHEBANG + 'app_b_f() { echo "${app_var:-}"; }\n'


def test_r10_one_shellcheck_call_follows_source_between_the_files(tmp_path):
    # Alone, lib/a.sh gets SC2034 (app_var unused); given with lib/b.sh it is clean. The
    # source path comes from the repo's own .shellcheckrc.
    extra = {"lib/a.sh": SOURCE_A, "lib/b.sh": SOURCE_B, ".shellcheckrc": "source-path=SCRIPTDIR\n"}
    ref_passes(make_repo(tmp_path, "git", extra), R10)


def test_r10_adds_no_source_path_of_its_own(tmp_path):
    repo = make_repo(tmp_path, "git", {"lib/a.sh": SOURCE_A, "lib/b.sh": SOURCE_B})
    ref_fails(repo, R10, "SC1091")


def test_r10_a_script_without_extension_that_is_clean_passes(tmp_path):
    ref_passes(make_repo(tmp_path, "git", {"bin/tool": SHEBANG + 'echo "$1"\n'}), R10)


@pytest.mark.parametrize("name", ["notes.txt", "data/list", "docs/run.md", "bin/other"])
def test_r10_a_text_file_is_not_checked(tmp_path, name):
    ref_passes(make_repo(tmp_path, "git", {name: "echo $1\nif then\n"}), R10)


def test_r10_a_python_script_is_not_checked(tmp_path):
    repo = make_repo(tmp_path, "git", {"bin/py": "#!/usr/bin/env python3\nprint(1)\n"})
    ref_passes(repo, R10)


def test_r10_a_bash_extension_is_checked(tmp_path):
    ref_fails(make_repo(tmp_path, "git", {"lib/x.bash": FINDING}), R10, "lib/x.bash")


def test_r10_skipped_folders_are_not_checked(tmp_path):
    extra = {"node_modules/x.sh": FINDING, ".venv/y.sh": FINDING}
    ref_passes(make_repo(tmp_path, "git", extra), R10)


def test_r10_fails_when_shellcheck_is_missing(tmp_path):
    repo = make_repo(tmp_path, "git")
    env = {"PATH": path_without(tmp_path / "bin", "shellcheck")}
    ref_fails(repo, R10, "R10: shellcheck is required and was not found", env_extra=env)


def test_r10_the_missing_tool_check_is_not_a_skip(tmp_path):
    repo = make_repo(tmp_path, "git")
    env = {"PATH": path_without(tmp_path / "bin", "shellcheck")}
    out = ref_fails(repo, R10, env_extra=env)
    assert "skipped" not in out, out


# --- R15 -----------------------------------------------------------------------------------------


def test_r15_is_skipped_without_the_tag(tmp_path):
    ref_skips(make_repo(tmp_path, "git"), R15, SKIPPED_TAG)


def test_r15_is_skipped_with_an_empty_tag(tmp_path):
    ref_skips(make_repo(tmp_path, "git"), R15, SKIPPED_TAG, env_extra={"RELEASE_TAG": ""})


@pytest.mark.parametrize("version", ["1.2.3\n", "1.2.3", "1.2.3\nsecond line\n"])
def test_r15_passes_when_the_tag_matches(tmp_path, version):
    repo = make_repo(tmp_path, "git", {"VERSION": version})
    ref_passes(repo, R15, tag="v1.2.3")


@pytest.mark.parametrize("tag", ["v1.2.4", "1.2.3", "v1.2.3 ", "v1.2", "V1.2.3", "vv1.2.3"])
def test_r15_fails_on_a_mismatch(tmp_path, tag):
    repo = make_repo(tmp_path, "git")
    ref_fails(repo, R15, "release tag", "does not match version v1.2.3", tag=tag)


def test_r15_reads_the_first_line_only(tmp_path):
    repo = make_repo(tmp_path, "git", {"VERSION": "1.2.3\n9.9.9\n"})
    ref_fails(repo, R15, "does not match version v1.2.3", tag="v9.9.9")


def test_r15_a_missing_version_file_with_a_tag_fails(tmp_path):
    repo = make_repo(tmp_path, "git", {"VERSION": None})
    ref_fails(repo, R15, "R15: VERSION is missing", tag="v1.2.3")


def test_r15_a_pyproject_is_not_the_version_of_a_bash_repo(tmp_path):
    other = '[project]\nname = "x"\nversion = "9.9.9"\n'
    repo = make_repo(tmp_path, "git", {"pyproject.toml": other})
    ref_passes(repo, R15, tag="v1.2.3")


def test_r15_is_skipped_without_the_tag_even_when_version_is_missing(tmp_path):
    ref_skips(make_repo(tmp_path, "git", {"VERSION": None}), R15, SKIPPED_TAG)


# --- R10 needs the root to be the top of a git work tree ----------------------------------------


@pytest.mark.parametrize("name", GIT_CHECKS)
def test_checks_fail_outside_a_git_work_tree(tmp_path, name):
    extra = {"docs/a.txt": "text\n", ".gitignore": "tmp/\n"}
    repo = make_repo(tmp_path, "plain", extra)
    out = ref_fails(repo, name, not_git_line(rule_of(name), repo))
    assert "docs/a.txt" not in out, out


@pytest.mark.parametrize("name", GIT_CHECKS)
def test_checks_fail_when_git_fails(tmp_path, name):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "text\n"})
    shutil.rmtree(repo / ".git")
    (repo / ".git").write_text("gitdir: /nonexistent\n")
    ref_fails(repo, name, not_git_line(rule_of(name), repo))


@pytest.mark.parametrize("name", GIT_CHECKS)
def test_checks_fail_in_a_folder_below_the_top_of_a_git_work_tree(tmp_path, name):
    outer = tmp_path / "outer"
    outer.mkdir()
    git(outer, "init", "-q")
    repo = make_repo(outer, "plain", {"docs/a.txt": "text\n"})
    ref_fails(repo, name, not_git_line(rule_of(name), repo))


@pytest.mark.parametrize("name", GIT_CHECKS)
def test_checks_fail_when_the_git_listing_fails(tmp_path, name):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "text\n"})
    env = git_failing_on_listing(tmp_path / "fakebin")
    ref_fails(repo, name, not_git_line(rule_of(name), repo), env_extra=env)
