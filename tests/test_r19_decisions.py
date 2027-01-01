"""Tests of R19: a public file says the rule and its reason, not who decided.

The full list of cases runs once on the Python sample. Each other language has one clean and one
faulty case. Sample texts are built from parts, so that this file does not trip the rule.
"""

import pytest

from tests.helpers import (
    commit_all,
    make_bash_repo,
    make_js_repo,
    make_package,
    make_r_repo,
    populate,
    ref_fails,
    ref_passes,
    run_ref,
)
from tests.test_shared_references import not_git_line

R19 = "test_r19_decisions.py"
SAMPLES = {"bash": make_bash_repo, "javascript": make_js_repo, "r": make_r_repo}


def say(*words):
    """Words joined by one space; built at run time, so this file holds no phrase of the rule."""
    return " ".join(words)


def fault_line(path, number, words):
    """The line that R19 prints for a hit."""
    return f'R19: {path}:{number}: "{words}": say the rule and its reason, not who decided'


def make_repo(tmp_path, mode, files=None):
    """The Python sample plus `files` (text, bytes or None), in a git tree or a plain folder."""
    pkg = make_package(tmp_path, "plain")
    populate(pkg, {"CLAUDE.md": "@AGENTS.md\n", **(files or {})})
    if mode == "git":
        commit_all(pkg)
    return pkg


# Each case: (the text of the hit, the words that R19 reports). The text may hold a line break,
# a tab or capital letters; the words have single spaces and the letters of the text.
ROLES = ["owner", "owners", "maintainer", "maintainers", "product owner", "project lead"]
FAULTS = [
    # a: the or our + role + optional has/have/had + verb
    (say("the", "owner", "decided"), say("the", "owner", "decided")),
    (say("our", "maintainers", "have", "chosen"), say("our", "maintainers", "have", "chosen")),
    (say("the", "project lead", "had", "insisted"), say("the", "project lead", "had", "insisted")),
    (say("the", "product owner", "wants"), say("the", "product owner", "wants")),
    (say("the", "owners", "agreed"), say("the", "owners", "agreed")),
    (say("the", "maintainer", "asked"), say("the", "maintainer", "asked")),
    (say("the", "owner", "chose"), say("the", "owner", "chose")),
    (say("the", "owner", "want"), say("the", "owner", "want")),
    (say("the", "owner", "wanted"), say("the", "owner", "wanted")),
    (say("the", "owner", "approved"), say("the", "owner", "approved")),
    (say("the", "owner", "said"), say("the", "owner", "said")),
    (say("the", "owner", "says"), say("the", "owner", "says")),
    (say("the", "owner", "prefers"), say("the", "owner", "prefers")),
    (say("the", "owner", "preferred"), say("the", "owner", "preferred")),
    (say("the", "owner", "rejected"), say("the", "owner", "rejected")),
    (say("the", "owner", "requested"), say("the", "owner", "requested")),
    (say("the", "owner", "refused"), say("the", "owner", "refused")),
    # a: letters, white space and a line break
    ("THE   OWNER\tDecided", say("THE", "OWNER", "Decided")),
    ("The Owner\nhas\n  asked", say("The", "Owner", "has", "asked")),
    ("note: (" + say("the", "owner", "decided") + ") here", say("the", "owner", "decided")),
    # b: verb + by + the or our + role
    (say("decided", "by", "the", "owner"), say("decided", "by", "the", "owner")),
    (say("asked", "for", "by", "our", "maintainer"), say("asked for", "by", "our", "maintainer")),
    (say("chosen", "by", "the", "project lead"), say("chosen", "by", "the", "project lead")),
    (say("approved", "by", "the", "product owner"), say("approved", "by", "the", "product owner")),
    (say("requested", "by", "the", "owners"), say("requested", "by", "the", "owners")),
    (say("rejected", "by", "the", "maintainers"), say("rejected", "by", "the", "maintainers")),
    (say("wanted", "by", "our", "owner"), say("wanted", "by", "our", "owner")),
    (say("refused", "by", "the", "owner"), say("refused", "by", "the", "owner")),
    # c: role + decision, request, wish, preference or choice
    (say("an", "owner", "decision"), say("owner", "decision")),
    (say("owner's", "decisions"), say("owner's", "decisions")),
    (say("each", "maintainer", "request"), say("maintainer", "request")),
    (say("the", "product owner's", "wish"), say("product owner's", "wish")),
    (say("a", "project lead", "preference"), say("project lead", "preference")),
    (say("owners'", "wishes"), say("owners'", "wishes")),
    (say("owner\u2019s", "decision"), say("owner\u2019s", "decision")),
    (say("maintainer's", "preferences"), say("maintainer's", "preferences")),
    (say("owner", "requests"), say("owner", "requests")),
    (say("the", "owner's", "choice"), say("owner's", "choice")),
    (say("a", "maintainer", "choice"), say("maintainer", "choice")),
    # c: the noun, then of + the or our + role
    (say("a", "decision", "of", "the", "owner"), say("decision", "of", "the", "owner")),
    (say("decisions", "of", "our", "maintainers"), say("decisions", "of", "our", "maintainers")),
    (say("the", "choice", "of", "the", "owner"), say("choice", "of", "the", "owner")),
    (say("wishes", "of", "the", "product owner"), say("wishes", "of", "the", "product owner")),
    # e: the or our + role + a date
    (say("(the", "owner,", "2026-11-16)"), say("the", "owner,", "2026-11-16")),
    (say("The", "owner,", "2026-11-16:", "a", "rule"), say("The", "owner,", "2026-11-16")),
    (say("our", "maintainers", "(2026-11-16)"), say("our", "maintainers", "(2026-11-16")),
    # d: as the user + verb
    (say("as", "the", "user", "asked"), say("as", "the", "user", "asked")),
    (say("as", "the", "user", "requested"), say("as", "the", "user", "requested")),
    (say("as", "the", "user", "decided"), say("as", "the", "user", "decided")),
    (say("as", "the", "user", "wanted"), say("as", "the", "user", "wanted")),
]
# Text that is not a fault.
CLEAN = [
    say("the", "owner", "imports", "it"),
    say("the", "owner", "module"),
    say("one", "owner", "per", "dependency"),
    say("the", "owner", "of", "the", "file"),
    say("the", "owner", "reviews", "and", "squashes"),
    say("the", "owner", "calls"),
    say("the", "user", "chose", "a", "folder"),
    say("chosen", "by", "the", "user"),
    say("a", "client", "request"),
    "ownership",
    say("the", "owner's", "name"),
    say("the", "owners", "table"),
    say("an", "ownership", "decision"),
    say("a", "homeowner", "decision"),
    say("approved", "by", "an", "owner"),
    # the role as a part of the product, or a step of the flow
    say("the", "owner", "of", "each", "page", "file"),
    say("a", "token", "of", "the", "owner"),
    say("if", "the", "tint", "pleases", "the", "owner"),
    say("the", "owner's", "phone"),
    say("the", "owner", "decides", "at", "the", "gate"),
    say("the", "maintainer", "fixed", "a", "bug"),
    say("the", "user", "account", "(the", "owner)"),
    say("a", "decision", "of", "an", "owner"),
    say("the", "indecision", "of", "the", "owner"),
    say("the", "owner,", "2026", "files"),
    say("the", "owner", "1000-10-100"),
    say("bathe", "owner", "decided"),
    say("the", "user", "decides", "nothing"),
    "owner",
]


def fault_text():
    """One file text with every fault of FAULTS, and the expected (line, words) of each."""
    lines, expected = [], []
    for text, words in FAULTS:
        expected.append((len(lines) + 1, words))
        lines.extend(text.split("\n"))
        lines.append("filler line")
    return "\n".join(lines) + "\n", expected


def hit_lines(out):
    """The lines of a run output that start with the rule id."""
    return [line for line in out.splitlines() if line.startswith("R19: ")]


# --- the full list of cases, on the Python sample ------------------------------------------------


def test_every_fault_is_reported_with_its_line_and_words(tmp_path):
    text, expected = fault_text()
    repo = make_repo(tmp_path, "git", {"docs/a.txt": text})
    out = ref_fails(repo, R19)
    lines = hit_lines(out)
    assert lines == [fault_line("docs/a.txt", n, words) for n, words in expected], out


def test_the_failure_has_no_traceback(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": f"ok\n{say('the', 'owner', 'decided')}\n"})
    out = ref_fails(repo, R19, fault_line("docs/a.txt", 2, say("the", "owner", "decided")))
    for noise in ("Traceback", "def test_", "AssertionError"):
        assert noise not in out, out


def test_text_that_is_not_a_fault_is_not_reported(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "\n".join(CLEAN) + "\n"})
    ref_passes(repo, R19)


def test_a_clean_repo_passes_from_another_folder(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "The rule is short, and here is why.\n"})
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref_passes(repo, R19, cwd=elsewhere)


def test_all_hits_of_all_files_come_in_one_failure(tmp_path):
    one, two = say("the", "owner", "decided"), say("our", "maintainer", "wants")
    three = say("decided", "by", "the", "project lead")
    files = {
        "README.md": f"a\nb\n{one}\n",
        "src/code.py": f"# {two} it\nx = 1\n# {three}\n",
        "docs/c.txt": f"fine\n{one} and {two}\n",
    }
    out = ref_fails(make_repo(tmp_path, "git", files), R19)
    assert sorted(hit_lines(out)) == sorted(
        [
            fault_line("README.md", 3, one),
            fault_line("src/code.py", 1, two),
            fault_line("src/code.py", 3, three),
            fault_line("docs/c.txt", 2, one),
            fault_line("docs/c.txt", 2, two),
        ]
    ), out


def test_a_hit_that_spans_a_line_break_is_reported_at_the_line_where_it_starts(tmp_path):
    repo = make_repo(tmp_path, "git", {"docs/a.txt": "x\nx\nthe owner\ndecided to\n"})
    out = ref_fails(repo, R19, fault_line("docs/a.txt", 3, say("the", "owner", "decided")))
    assert len(hit_lines(out)) == 1, out


# --- the files that are read ---------------------------------------------------------------------

# Paths from the repo top. The private files are the agent files (any folder), the top folder
# .prumo/ and the paths the declaration lists in `private`; R19 reads the others.
AGENT_NAMES = {"AGENTS.md", "CLAUDE.md", "llms.txt"}
DECLARED = [".github/dependabot.yml", ".github/workflows/flow.yml"]
PATHS = [
    "AGENTS.md",
    "CLAUDE.md",
    "llms.txt",
    "docs/AGENTS.md",
    "sub/CLAUDE.md",
    "a/b/llms.txt",
    ".prumo/check",
    ".prumo/tests/test_x.py",
    ".prumo/note.txt",
    *DECLARED,
    ".github/workflows/check.yml",
    ".github/workflows/other.yml",
    ".github/ISSUE_TEMPLATE/dependabot.yml",
    "sub/.github/dependabot.yml",
    "sub/.prumo/note.txt",
    "docs/flow.yml",
    "docs/AGENTS.md.txt",
    "README.md",
    "src/mod.py",
]


def is_private(path):
    name = path.rsplit("/", 1)[-1]
    return name in AGENT_NAMES or path.startswith(".prumo/") or path in DECLARED


def test_the_files_read_are_the_public_ones_of_the_declaration(tmp_path):
    bad = say("the", "owner", "decided") + "\n"
    files = {path: bad for path in PATHS}
    listed = ", ".join(f'"{p}"' for p in DECLARED)
    files[".prumo.toml"] = f'# {bad}language = "python"\nprivate = [{listed}]\n'
    repo = make_repo(tmp_path, "git", files)
    code, out = run_ref(repo, R19)
    assert code == 1, out
    reported = {line.split(":")[1].strip() for line in hit_lines(out)}
    expected = {path for path in PATHS if not is_private(path)} | {".prumo.toml"}
    assert reported == expected, out


def test_without_the_declaration_no_workflow_is_private(tmp_path):
    bad = say("the", "owner", "decided") + "\n"
    repo = make_repo(tmp_path, "git", {".github/workflows/flow.yml": bad})
    failed = run_ref(repo, R19)
    assert failed[0] == 1, failed[1]
    assert ".github/workflows/flow.yml" in failed[1]


def test_a_file_that_is_not_utf8_text_is_not_read(tmp_path):
    bad = say("the", "owner", "decided").encode()
    files = {
        "data/binary.bin": b"\0\1\2 " + bad + b"\n",
        "data/latin.txt": b"caf\xe9 " + bad + b"\n",
        "data/short.txt": b"\xff\xfe" + bad + b"\n",
    }
    ref_passes(make_repo(tmp_path, "git", files), R19)


def test_an_ignored_file_is_not_read(tmp_path):
    bad = say("the", "owner", "decided") + "\n"
    repo = make_repo(tmp_path, "git", {".gitignore": "ignored/\n", "ignored/a.txt": bad})
    ref_passes(repo, R19)


# --- outside a git work tree ---------------------------------------------------------------------


def test_it_fails_outside_a_git_work_tree_with_the_files_line(tmp_path):
    bad = say("the", "owner", "decided") + "\n"
    repo = make_repo(tmp_path, "plain", {"docs/a.txt": bad})
    out = ref_fails(repo, R19, not_git_line("R19", repo))
    assert "docs/a.txt" not in out, out


# --- the other languages: one clean case and one faulty case -------------------------------------


@pytest.mark.parametrize("language", SAMPLES)
def test_a_clean_repo_of_each_language_passes(tmp_path, language):
    ref_passes(SAMPLES[language](tmp_path, "git"), R19)


@pytest.mark.parametrize("language", SAMPLES)
def test_a_repo_of_each_language_with_a_fault_fails_and_names_it(tmp_path, language):
    words = say("our", "maintainers", "have", "chosen")
    extra = {"docs/a.txt": f"ok\n{words}\n"}
    repo = SAMPLES[language](tmp_path, "git", extra)
    ref_fails(repo, R19, fault_line("docs/a.txt", 2, words))
