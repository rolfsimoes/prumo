"""Tests of R07, R08 and R18: the same code runs for every language.

The full set runs on the Python sample. Each other language has one clean case and one fault case
for each rule.
"""

import os
import pathlib
import re
import shutil

import pytest

from tests.helpers import (
    DECLARATION,
    REFERENCES,
    ROOT,
    commit_all,
    git,
    git_failing_on_listing,
    make_bash_repo,
    make_js_repo,
    make_package,
    make_r_repo,
    populate,
    ref_fails,
    ref_passes,
    ref_skips,
    reference_env,
    run_pytest,
    toml_text,
    write,
)

R07 = "test_r07_no_site_data.py"
R08 = "test_r08_self_contained.py"
R18 = "test_r18_claude_md.py"
SHARED = [R07, R08, R18]
# The checks that need the root to be the top of a git work tree.
GIT_CHECKS = [R07, R08]

# Built from parts so prumo's own checks do not flag this file.
IP = "10." + "1.2.3"
TOKEN = "ghp_" + "A" * 36
HOME = "/" + "home/someone/x"
NAMES = [
    "AGENTS" + ".md",
    "CLAUDE" + ".md",
    "llms" + ".txt",
]
# A file the repo declares private; prumo knows its name only from the declaration.
PRIVATE_FILE = ".github/workflows/" + "flow" + ".yml"
PRIVATE_NAME = "flow" + ".yml"


def make_repo(tmp_path, mode, extra=None):
    """The Python sample with a CLAUDE.md, in a git work tree or a plain folder.

    `extra` maps a path to the text (or bytes) of a file; a value None leaves a file out.
    """
    files = {"CLAUDE.md": "@AGENTS.md\n", **(extra or {})}
    pkg = make_package(tmp_path, "plain")
    populate(pkg, files)
    for rel, data in files.items():
        if data is None:
            (pkg / rel).unlink(missing_ok=True)
    if mode == "git":
        commit_all(pkg)
    return pkg


def rule_of(name):
    """The rule id of a reference file name."""
    return name[5:8].upper()


def not_git_line(rule, folder):
    """The line a check prints when the folder is not the top of a git work tree."""
    return f"{rule}: not a git work tree: {pathlib.Path(folder).resolve()}"


def exception(reason="reason here"):
    """A declaration that excepts R08."""
    return toml_text("python", {"R08": reason})


def quad(*parts):
    """A dotted quad built at run time, so prumo's own R07 does not read it."""
    return ".".join(parts)


# Values that R07 does not report: loopback, the unspecified address, the documentation ranges
# (RFC 5737), netmasks, a version after a name and a slash, placeholder home paths, and text that
# only looks like an address or a token.
R07_ACCEPTED = {
    "loopback": "127.0.0.1",
    "loopback-with-port": "host 127.0.0.1:8080",
    "loopback-other": quad("127", "1", "2", "3"),
    "loopback-last": quad("127", "255", "255", "254"),
    "unspecified": quad("0", "0", "0", "0"),
    "doc-range-1": quad("192", "0", "2", "1"),
    "doc-range-1-last": quad("192", "0", "2", "255"),
    "doc-range-2": quad("198", "51", "100", "7"),
    "doc-range-3": quad("203", "0", "113", "99"),
    "netmask-24": quad("255", "255", "255", "0"),
    "netmask-16": quad("255", "255", "0", "0"),
    "netmask-all": quad("255", "255", "255", "255"),
    "first-octet-255": quad("255", "1", "2", "3"),
    "chrome-version": "Chrome/" + quad("126", "0", "0", "0"),
    "opera-version": "OPR/" + quad("83", "0", "0", "0"),
    "safari-version": "Safari/" + quad("537", "36", "1", "1"),
    "one-letter-and-slash": "x/" + IP,
    "five-parts": "1.2.3.4.5",
    "first-part-above-255": "999.1.1.1",
    "second-part-above-255": "1.256.1.1",
    "version-with-v": "v10.1.2",
    "version-with-word": "version 10.1.2",
    "letter-before-address": "x" + IP,
    "letter-after-address": IP + "x",
    "dot-after-address": IP + ".",
    "part-before-address": "1." + IP,
    "short-token": "ghp_short",
    "home-folder-alone": "/home/",
    "home-angle": "/" + "home/<account>/x",
    "home-dollar": "/" + "home/$a/x",
    "home-brace-variable": "/" + "home/${USER}/x",
    "users-angle": "/" + "Users/<name>/x",
    "users-brace": "/" + "Users/{name}/x",
    "users-dollar": "/" + "Users/$USER/x",
    "link-local-gateway": quad("169", "254", "1", "1"),
    "link-local-first": quad("169", "254", "0", "0"),
    "link-local-last": quad("169", "254", "255", "255"),
    "resolver-cloudflare-1": quad("1", "1", "1", "1"),
    "resolver-cloudflare-2": quad("1", "0", "0", "1"),
    "resolver-google-1": quad("8", "8", "8", "8"),
    "resolver-google-2": quad("8", "8", "4", "4"),
    "resolver-quad9": quad("9", "9", "9", "9"),
    "resolver-leading-zero": quad("08", "8", "8", "8"),
    # Arabic-Indic digits are not ASCII: they form no dotted quad.
    "arabic-indic-quad": quad("\u0661\u0660", "\u0662", "\u0663", "\u0664"),
}
# The neighbours of those values: each one is still site data.
R07_REFUSED = {
    "private-10": IP,
    "private-172": quad("172", "16", "0", "9"),
    "public": quad("8", "8", "8", "7"),
    "in-parentheses": f"({IP})",
    "before-a-comma": f"{IP},",
    "url-with-address": "http://" + IP,
    "url-with-public-address": "http://" + quad("8", "8", "8", "7"),
    "below-link-local": quad("169", "253", "255", "255"),
    "above-link-local": quad("169", "255", "0", "1"),
    "next-to-resolver-cloudflare-1": quad("1", "1", "1", "2"),
    "next-to-resolver-cloudflare-2": quad("1", "0", "0", "2"),
    "next-to-resolver-google-1": quad("8", "8", "8", "9"),
    "next-to-resolver-google-2": quad("8", "8", "4", "5"),
    "next-to-resolver-quad9": quad("9", "9", "9", "10"),
    "next-to-doc-range-1": quad("192", "0", "3", "1"),
    "next-to-doc-range-2": quad("198", "51", "101", "1"),
    "next-to-doc-range-3": quad("203", "0", "114", "1"),
    "below-loopback": quad("126", "0", "0", "1"),
    "above-loopback": quad("128", "0", "0", "1"),
    "unspecified-neighbour": quad("0", "0", "0", "1"),
    "first-octet-254": quad("254", "255", "255", "0"),
    "digit-and-slash": "9/" + IP,
    "dot-and-slash": "./" + IP,
    "name-and-colon": "Chrome:" + quad("126", "0", "0", "0"),
    "name-and-space": "Chrome " + IP,
    "version-line-with-a-site-address": "Chrome/" + quad("126", "0", "0", "0") + " and " + IP,
    "second-address-of-a-line": "127.0.0.1 and " + IP,
    "home-plain": "/" + "home/svc/x",
    "home-below-usr": "/usr/" + "home/x/y",
    "users-plain": "/" + "Users/someone/x",
    "home-name-with-angle-inside": "/" + "home/a<b/x",
    "home-name-with-dollar-inside": "/" + "home/a$b/x",
    # A home path right after a placeholder home path is still found.
    "home-right-after-placeholder-home": "/" + "home/<a>/" + "Users/svc/x",
    "home-after-placeholder-variable": "/" + "home/$x/" + "home/svc/x",
    "home-after-placeholder-users": "/" + "Users/{n}/" + "home/svc/x",
    # Only ASCII letters and digits count: an address right after a non-ASCII letter is found.
    "after-non-ascii-letter": "\u00e9" + IP,
    # Only ASCII whitespace ends a home name: these characters stay inside the name.
    "home-name-with-nbsp": "/" + "home/a" + chr(0xA0) + "b/x",
    "home-name-with-ideographic-space": "/" + "home/a" + chr(0x3000) + "b/x",
    "home-name-with-bom": "/" + "home/a" + chr(0xFEFF) + "b/x",
    "home-name-with-unit-separator": "/" + "home/a" + chr(0x1F) + "b/x",
}
# Folders that the file list leaves out.
SKIPPED_FOLDERS = [
    "__pycache__",
    ".venv",
    "node_modules",
    "thing.egg-info",
    "venv",
    "env",
    ".tox",
    ".mypy_cache",
    "build",
    "dist",
]
# Paths that R08 does not read, with names in them.
SKIPPED_PATHS = [
    ".prumo/note.txt",
    ".prumo/tests/test_x.txt",
    ".prumo/tests/test_x.py",
    "llms.txt",
    "AGENTS.md",
    "docs/AGENTS.md",
    "CLAUDE.md",
    "sub/CLAUDE.md",
]
# A multi-line list and a quoted text with a double quote: valid TOML, so they read in any repo.
MULTI_LINE = 'rules = [\n  "R17",\n  "R18",\n]\n'


def r07_reported_lines(pkg):
    """Run the R07 reference with -vv; return (exit code, set of line numbers of docs/a.txt)."""
    args = ["-vv", "-p", "no:cacheprovider", str(REFERENCES / R07)]
    code, out = run_pytest(args, reference_env(pkg), ROOT)
    found = set()
    for line in out.splitlines():
        if line.startswith("E"):
            found.update(int(n) for n in re.findall(r"docs/a\.txt:(\d+)", line))
    return code, found


def git_package_with_bad_name(tmp_path, extra=None):
    """A git package holding a file whose name is not valid UTF-8."""
    pkg = make_repo(tmp_path, "plain", extra)
    try:
        fd = os.open(os.fsencode(pkg) + b"/bad\xffname.txt", os.O_CREAT | os.O_WRONLY, 0o644)
    except OSError:
        pytest.skip("the filesystem refuses names that are not UTF-8")
    os.close(fd)
    commit_all(pkg)
    return pkg


# --- every shared check, on the Python sample ----------------------------------------------------


@pytest.mark.parametrize("name", SHARED)
def test_clean_repo_passes_the_shared_checks(tmp_path, name):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "host 127.0.0.1 is fine\n"})
    ref_passes(repo, name)


@pytest.mark.parametrize("name", SHARED)
def test_the_shared_checks_run_from_another_folder(tmp_path, name):
    repo = make_repo(tmp_path, "git")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_passes(repo, name, cwd=elsewhere)


@pytest.mark.parametrize("name", SHARED)
def test_the_shared_checks_find_their_fault_from_another_folder(tmp_path, name):
    extra = {"docs/a.txt": f"{IP} {TOKEN} {HOME} {NAMES[0]}\n", "CLAUDE.md": "other\n"}
    repo = make_repo(tmp_path, "git", extra)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_fails(repo, name, cwd=elsewhere)


# --- the same checks on the sample of each other language ----------------------------------------

SAMPLES = {"bash": make_bash_repo, "javascript": make_js_repo, "r": make_r_repo}
# For each rule: the files of a repo with a fault, and the text that the output holds.
FAULTS = {
    R07: ({"docs/a.txt": f"ok\nvalue {IP} here\n"}, "docs/a.txt:2"),
    R08: ({"docs/a.txt": f"see {NAMES[0]}\n"}, f"docs/a.txt: {NAMES[0]}"),
    R18: ({"CLAUDE.md": None}, "CLAUDE.md is missing"),
}


@pytest.mark.parametrize("name", SHARED)
@pytest.mark.parametrize("language", SAMPLES)
def test_a_clean_repo_of_each_language_passes(tmp_path, language, name):
    ref_passes(SAMPLES[language](tmp_path, "git"), name)


@pytest.mark.parametrize("name", SHARED)
@pytest.mark.parametrize("language", SAMPLES)
def test_a_repo_of_each_language_with_a_fault_fails_and_names_it(tmp_path, language, name):
    extra, text = FAULTS[name]
    ref_fails(SAMPLES[language](tmp_path, "git", extra), name, text)


# --- the declaration is TOML ---------------------------------------------------------------------


def test_r08_reads_a_multi_line_list_and_a_quoted_text_with_a_double_quote(tmp_path):
    text = f'language = "python"\n{MULTI_LINE}\n[exceptions]\nR08 = "say \\"hi\\" twice"\n'
    repo = make_repo(tmp_path, "git", {DECLARATION: text, "docs/a.txt": f"see {NAMES[0]}\n"})
    ref_skips(repo, R08, 'R08 excepted: say "hi" twice')


def test_r08_still_checks_when_the_declaration_has_a_multi_line_list(tmp_path):
    text = f'language = "python"\nprivate = []\n{MULTI_LINE}\n[exceptions]\nR07 = "a \\"b\\" c"\n'
    repo = make_repo(tmp_path, "git", {DECLARATION: text, "docs/a.txt": f"see {NAMES[1]}\n"})
    out = ref_fails(repo, R08, f"docs/a.txt: {NAMES[1]}")
    assert "skipped" not in out, out


# --- R07 -----------------------------------------------------------------------------------------


def test_r07_site_data_is_found(tmp_path):
    text = f"value {IP} here\nvalue {TOKEN} here\nvalue {HOME} here\n"
    repo = make_repo(tmp_path, "git", {"docs/a.txt": text})
    ref_fails(repo, R07, "docs/a.txt:1", "docs/a.txt:2", "docs/a.txt:3")


def test_r07_one_place_for_each_match_with_its_line_number(tmp_path):
    text = f"a\n{IP}\nb\n{TOKEN}\n{HOME}\n"
    repo = make_repo(tmp_path, "git", {"docs/a.txt": text})
    ref_fails(repo, R07, "docs/a.txt:2", "docs/a.txt:4", "docs/a.txt:5")


def test_r07_a_last_line_without_a_newline_is_read(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": f"a\n{IP}"})
    ref_fails(repo, R07, "docs/a.txt:2")


def test_r07_sample_values_are_not_reported(tmp_path):
    texts = list(R07_ACCEPTED.values())
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "".join(f"see {t} here\n" for t in texts)})
    code, found = r07_reported_lines(repo)
    assert code == 0, [texts[n - 1] for n in sorted(found)]


def test_r07_neighbours_of_the_sample_values_are_reported(tmp_path):
    refused = list(R07_REFUSED.values())
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "".join(f"see {t} here\n" for t in refused)})
    code, found = r07_reported_lines(repo)
    assert code == 1
    assert found == set(range(1, len(refused) + 1)), sorted(set(range(1, len(refused) + 1)) ^ found)


def test_r07_reports_the_refused_lines_among_the_accepted_ones(tmp_path):
    # Accepted and refused lines alternate, so a wrong line number shows at once.
    accepted = list(R07_ACCEPTED.values())
    refused = list(R07_REFUSED.values())
    lines, expected = [], set()
    for number in range(max(len(accepted), len(refused))):
        if number < len(accepted):
            lines.append(accepted[number])
        if number < len(refused):
            lines.append(refused[number])
            expected.add(len(lines))
    text = "".join(f"see {line} here\n" for line in lines)
    repo = make_repo(tmp_path, "git", {"docs/a.txt": text})
    code, found = r07_reported_lines(repo)
    assert code == 1
    assert found == expected, sorted(expected ^ found)


def test_r07_a_binary_file_is_not_read(tmp_path):
    data = f"{IP} {TOKEN} {HOME}\n".encode() + b"\0\x01\x02"
    repo = make_repo(tmp_path, "git", {"data/blob.bin": data})
    ref_passes(repo, R07)


def test_r07_a_file_that_is_not_utf8_is_read(tmp_path):
    repo = make_repo(tmp_path, "git", {"data/old.txt": b"\xff\xfe " + IP.encode() + b"\n"})
    ref_fails(repo, R07, "data/old.txt:1")


def test_r07_ignores_folders(tmp_path):
    files = {f"{folder}/x.txt": f"{IP} {TOKEN} {HOME}\n" for folder in SKIPPED_FOLDERS}
    ref_passes(make_repo(tmp_path, "git", files), R07)


def test_r07_ignores_the_git_folder(tmp_path):
    repo = make_repo(tmp_path, "git")
    write(repo, ".git/note.txt", f"{IP} {TOKEN} {HOME}\n")
    ref_passes(repo, R07)


def test_r07_leaves_git_ignored_files_out(tmp_path):
    extra = {".gitignore": "ignored.txt\n", "ignored.txt": f"{IP}\n"}
    ref_passes(make_repo(tmp_path, "git", extra), R07)


def test_r07_reads_files_git_does_not_track_yet(tmp_path):
    repo = make_repo(tmp_path, "git")
    write(repo, "new.txt", f"{IP}\n")
    ref_fails(repo, R07, "new.txt:1")


def test_r07_a_file_name_with_a_space_is_read(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/my file.txt": f"{IP}\n"})
    ref_fails(repo, R07, "docs/my file.txt:1")


def test_the_list_with_git_is_what_git_gives(tmp_path):
    # Every file of the sample tree holds an address, so R07 names the files the list holds.
    repo = make_repo(tmp_path, "git", {".gitignore": "tmp/\n*.log\n"})
    for rel in [
        "src/keep.txt",
        "src/tmp/new.txt",
        "src/new.txt",
        "node_modules/m.txt",
        "debug.log",
    ]:
        write(repo, rel, f"{IP}\n")
    git(repo, "add", "-A")
    write(repo, "src/untracked.txt", f"{IP}\n")
    out = ref_fails(repo, R07, "src/keep.txt:1", "src/new.txt:1", "src/untracked.txt:1")
    for left_out in ["src/tmp/new.txt", "node_modules/m.txt", "debug.log"]:
        assert left_out not in out, out


@pytest.mark.parametrize("name", GIT_CHECKS)
def test_checks_fail_outside_a_git_work_tree(tmp_path, name):
    extra = {"docs/a.txt": f"see {IP} {NAMES[0]} {HOME}\n", ".gitignore": "tmp/\n"}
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
    repo = make_repo(outer, "plain", {"docs/a.txt": f"{IP}\n"})
    ref_fails(repo, name, not_git_line(rule_of(name), repo))


@pytest.mark.parametrize("name", GIT_CHECKS)
def test_checks_fail_when_the_git_listing_fails(tmp_path, name):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": f"see {IP} {NAMES[0]}\n"})
    env = git_failing_on_listing(tmp_path / "fakebin")
    ref_fails(repo, name, not_git_line(rule_of(name), repo), env_extra=env)


@pytest.mark.parametrize("name", GIT_CHECKS)
def test_a_file_name_that_is_not_utf8_does_not_stop_a_clean_tree(tmp_path, name):
    ref_passes(git_package_with_bad_name(tmp_path), name)


def test_r07_reads_the_other_files_when_a_file_name_is_not_utf8(tmp_path):
    pkg = git_package_with_bad_name(tmp_path, {"docs/a.txt": f"value {HOME} here\n"})
    ref_fails(pkg, R07, "docs/a.txt")


# --- R08 -----------------------------------------------------------------------------------------


def test_r08_names_are_found(tmp_path):
    files = {f"docs/n{i}.txt": f"ok\nsee {name} for more\n" for i, name in enumerate(NAMES)}
    repo = make_repo(tmp_path, "git", files)
    ref_fails(repo, R08, *[f"docs/n{i}.txt: {name}" for i, name in enumerate(NAMES)])


def test_r08_every_name_of_a_file_is_reported(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": f"{NAMES[0]} and {NAMES[2]}\n"})
    ref_fails(repo, R08, f"docs/a.txt: {NAMES[0]}", f"docs/a.txt: {NAMES[2]}")


def private_decl(*paths):
    """A declaration that lists these paths as private."""
    return "private = [" + ", ".join(f'"{p}"' for p in paths) + "]\n"


def test_r08_a_declared_private_file_is_not_read(tmp_path):
    files = {DECLARATION: private_decl(PRIVATE_FILE), PRIVATE_FILE: f"# {NAMES[0]}\n"}
    ref_passes(make_repo(tmp_path, "git", files), R08)


def test_r08_an_undeclared_file_is_read(tmp_path):
    repo = make_repo(tmp_path, "git", {".github/dependabot.yml": f"# {NAMES[0]}\nversion: 2\n"})
    ref_fails(repo, R08, f".github/dependabot.yml: {NAMES[0]}")


def test_r08_the_name_of_a_declared_private_file_is_forbidden(tmp_path):
    files = {
        DECLARATION: private_decl(PRIVATE_FILE),
        PRIVATE_FILE: "on: push\n",
        "docs/a.txt": f"see {PRIVATE_NAME}\n",
    }
    ref_fails(make_repo(tmp_path, "git", files), R08, f"docs/a.txt: {PRIVATE_NAME}")


def test_r08_without_the_private_key_skips_with_the_transition_reason(tmp_path):
    # In 0.13.0 a repo that has not declared `private` yet is not failed on its flow files.
    repo = make_repo(tmp_path, "git", {DECLARATION: 'language = "python"\n'})
    ref_skips(repo, R08, "declare private in .prumo.toml; from 0.14.0 this skip ends")


@pytest.mark.parametrize(
    ("text", "fault"),
    [
        ("run the check before each push\n", False),
        ("see docs/check for the steps\n", True),
        ("the file `check` is private\n", False),
        ("see " + "flow" + ".yml\n", True),
        ("see my" + "flow" + ".yml or " + "flow" + ".yml.bak\n", False),
    ],
)
def test_r08_a_private_base_name_counts_only_as_a_file_name(tmp_path, text, fault):
    files = {
        DECLARATION: private_decl("docs/check", PRIVATE_FILE),
        "docs/check": "steps\n",
        PRIVATE_FILE: "on: push\n",
        "notes.txt": text,
    }
    repo = make_repo(tmp_path, "git", files)
    if fault:
        ref_fails(repo, R08, "notes.txt: ")
    else:
        ref_passes(repo, R08)


def test_r08_a_workflow_name_is_nothing_special_without_the_declaration(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "see " + "release" + ".yml\n"})
    ref_passes(repo, R08)


def test_r08_skipped_paths_are_not_read(tmp_path):
    files = {rel: f"see {NAMES[0]} {NAMES[2]}\n" for rel in SKIPPED_PATHS}
    ref_passes(make_repo(tmp_path, "git", files), R08)


def test_r08_still_fails_outside_the_private_folder(tmp_path):
    extra = {".prumo/tests/test_x.txt": f"see {NAMES[0]}\n", "docs/a.txt": f"see {NAMES[0]}\n"}
    repo = make_repo(tmp_path, "git", extra)
    out = ref_fails(repo, R08, f"docs/a.txt: {NAMES[0]}")
    assert ".prumo/tests/test_x.txt" not in out, out


def test_r08_other_workflow_files_are_read(tmp_path):
    repo = make_repo(tmp_path, "git", {".github/workflows/x.yml": f"# {NAMES[0]}\n"})
    ref_fails(repo, R08, ".github/workflows/x.yml")


# --- R09 -----------------------------------------------------------------------------------------

R09 = "test_r09_agent_files_root.py"


def test_r09_agent_files_at_the_top_pass(tmp_path):
    files = {name: "x\n" for name in NAMES}
    ref_passes(make_repo(tmp_path, "git", files), R09)


def test_r09_an_agent_file_below_the_top_is_a_fault(tmp_path):
    files = {f"docs/{NAMES[0]}": "x\n", f"a/b/{NAMES[2]}": "x\n", "docs/notes.md": "x\n"}
    repo = make_repo(tmp_path, "git", files)
    ref_fails(repo, R09, f"R09: docs/{NAMES[0]}", f"R09: a/b/{NAMES[2]}")


def test_r09_fails_outside_a_git_work_tree(tmp_path):
    repo = make_repo(tmp_path, "plain")
    ref_fails(repo, R09, not_git_line("R09", repo))


def test_r08_a_binary_file_is_not_read(tmp_path):
    repo = make_repo(tmp_path, "git", {"data/blob.bin": NAMES[0].encode() + b"\0\xff"})
    ref_passes(repo, R08)


def test_r08_a_file_that_is_not_utf8_is_not_a_fault(tmp_path):
    repo = make_repo(tmp_path, "git", {"data/old.txt": b"\xff " + NAMES[0].encode() + b"\n"})
    ref_passes(repo, R08)


def test_r08_is_skipped_when_excepted(tmp_path):
    repo = make_repo(tmp_path, "git", {DECLARATION: exception(), "docs/a.txt": f"see {NAMES[0]}\n"})
    ref_skips(repo, R08, "R08 excepted: reason here")


@pytest.mark.parametrize("mode", ["plain", "git"])
def test_r08_excepted_skips_with_or_without_git(tmp_path, mode):
    repo = make_repo(tmp_path, mode, {DECLARATION: exception(), "docs/a.txt": f"see {NAMES[0]}\n"})
    out = ref_skips(repo, R08, "R08 excepted: reason here")
    assert "not a git work tree" not in out, out


@pytest.mark.parametrize(
    "toml",
    [
        '[exceptions]\nR08 = ""\n',
        '[exceptions]\nR08 = "  "\n',
        '[exceptions]\nR07 = "other"\n',
        'version = "0.2.0"\n',
        'language = "python"\n',
        "",
    ],
    ids=["empty", "blank", "other-rule", "only-a-version", "no-exceptions", "empty-file"],
)
def test_r08_runs_without_an_r08_exception(tmp_path, toml):
    toml = "private = []\n" + toml
    repo = make_repo(tmp_path, "git", {DECLARATION: toml, "docs/a.txt": f"see {NAMES[1]}\n"})
    out = ref_fails(repo, R08, f"docs/a.txt: {NAMES[1]}")
    assert "skipped" not in out, out


def test_r08_an_exception_written_as_a_list_does_not_skip(tmp_path):
    toml = 'private = []\n[exceptions]\nR08 = ["a", "b"]\n'
    repo = make_repo(tmp_path, "git", {DECLARATION: toml, "docs/a.txt": f"see {NAMES[1]}\n"})
    out = ref_fails(repo, R08, f"docs/a.txt: {NAMES[1]}")
    assert "skipped" not in out, out


TRANSITION = "declare private in .prumo.toml; from 0.14.0 this skip ends"


def test_r08_without_the_declaration_file_skips_with_the_transition_reason(tmp_path):
    repo = make_repo(tmp_path, "git", {DECLARATION: None, "docs/a.txt": f"see {NAMES[1]}\n"})
    assert not (repo / DECLARATION).exists()
    ref_skips(repo, R08, TRANSITION)


@pytest.mark.parametrize(
    "toml",
    ['exceptions = "x"\n', b"\xff\xfe\x00bad", "this is [ not toml\n"],
    ids=["not-a-table", "not-utf8", "not-toml"],
)
def test_r08_with_an_unreadable_declaration_skips_with_the_transition_reason(tmp_path, toml):
    repo = make_repo(tmp_path, "git", {DECLARATION: toml})
    out = ref_skips(repo, R08, TRANSITION)
    assert "error" not in out.lower(), out


def test_r08_runs_without_the_private_folder(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": f"see {NAMES[1]}\n"})
    assert not (repo / ".prumo").exists()
    ref_fails(repo, R08, f"docs/a.txt: {NAMES[1]}")


# --- R18 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["@AGENTS.md\n", "@AGENTS.md", "@AGENTS.md\r\n"])
def test_r18_claude_md_exact_passes(tmp_path, text):
    repo = make_repo(tmp_path, "git", {"CLAUDE.md": text})
    ref_passes(repo, R18)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "\n",
        "# notes\n",
        "hello\n",
        "# T\n@AGENTS.md\n",
        "@AGENTS.md\n\n",
        "@AGENTS.md\n@x\n",
        " @AGENTS.md\n",
        "@AGENTS.md\r\n\r\n",
        "@AGENTS.md\r\r\n",
    ],
    ids=[
        "empty",
        "newline",
        "other",
        "word",
        "line-before",
        "two-newlines",
        "two-lines",
        "space",
        "two-crlf",
        "cr-crlf",
    ],
)
def test_r18_other_text_fails(tmp_path, text):
    repo = make_repo(tmp_path, "git", {"CLAUDE.md": text})
    ref_fails(repo, R18)


def test_r18_a_missing_file_fails(tmp_path):
    repo = make_repo(tmp_path, "git", {"CLAUDE.md": None})
    ref_fails(repo, R18, "CLAUDE.md is missing")
