"""Tests of `python3 -m prumo init DIR`: the files it writes in a repo and the section it adds to
AGENTS.md.

Each test runs init in a subprocess on a small git repo made in tmp_path. No test runs init on
the prumo tree itself.
"""

import os
import re
import resource
import shutil
import stat
import sys
import tomllib

import pytest
import yaml

from prumo import init
from prumo.__main__ import (
    check_declaration,
    check_leftovers,
    check_llms,
    load_catalog,
    load_declaration,
)
from tests.helpers import (
    DECLARATION,
    PACKAGE_JSON,
    PYPROJECT,
    ROOT,
    commit_all,
    git,
    make_r_repo,
    prumo_copy,
    run_check_in_err,
    run_group,
    run_ok,
    version,
    write,
)
from tests.runner_helpers import mirror_drops, run_prumo, status
from tests.test_r_references import r_has_package

LANGUAGES = ["python", "bash", "javascript", "r"]
MARKER_START = "<!-- prumo -->"
MARKER_END = "<!-- /prumo -->"
LLMS = "# Name\n\n> A short summary.\n\n## Docs\n\n- [README](README.md): the readme\n"
LLMS_ITEM = "- [AGENTS.md](AGENTS.md): how the repo is checked, and the rules for agents"
TEMPLATE_FILES = [
    "prumo.yml",
    "agents-section.md",
]
STATUS_LINE = re.compile(r"(wrote|updated|kept) (\S+)")


# --- helpers -----------------------------------------------------------------------------------


def make_repo(tmp_path, files=None, name="repo"):
    """A folder that is the top of a git work tree (no commit), with the given files."""
    repo = tmp_path / name
    repo.mkdir()
    for rel, data in (files or {}).items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
    git(repo, "init", "-q")
    return repo


def python_repo(tmp_path, files=None, name="repo"):
    """A repo that is detected as python."""
    return make_repo(tmp_path, {"pyproject.toml": PYPROJECT, **(files or {})}, name)


def run_init(repo, *args, prumo=ROOT, env_extra=None):
    """Run `python3 -m prumo init REPO ARGS` from a prumo tree; return (code, lines, error)."""
    return run_check_in_err(prumo, "init", repo, *args, env_extra=env_extra)


def init_ok(repo, *args):
    """Run init, expect exit 0, return the output lines."""
    code, out, err = run_init(repo, *args)
    assert code == 0, (out, err)
    return out


def tree(base):
    """Everything under a folder, but .git: path to a kind and its content or link target."""
    found = {}
    for top, folders, files in os.walk(base):
        folders[:] = [f for f in folders if f != ".git"]
        for name in folders + files:
            path = os.path.join(top, name)
            rel = os.path.relpath(path, base)
            if os.path.islink(path):
                found[rel] = ("link", os.readlink(path))
            elif os.path.isdir(path):
                found[rel] = ("dir", None)
            else:
                with open(path, "rb") as file:
                    found[rel] = ("file", file.read(), stat.S_IMODE(os.stat(path).st_mode))
    return found


def statuses(lines):
    """The status lines of an init run as a dict: path to the word."""
    return {m.group(2): m.group(1) for m in map(STATUS_LINE.fullmatch, lines) if m}


def template(name):
    """The text of a template file."""
    return (ROOT / "templates" / name).read_text()


def section_text():
    """The AGENTS.md section as the template holds it, with no final newline."""
    return template("agents-section.md").rstrip("\n")


def text_of(lines, err=""):
    """The output lines and the error text as one text."""
    return "\n".join([*lines, *err.splitlines()])


# --- the call ----------------------------------------------------------------------------------

WRONG_CALLS = [
    ["DIR", "--language"],
    ["DIR", "--language", "perl"],
    ["DIR", "--language", "python", "--language", "bash"],
    ["DIR", "--unknown"],
    ["DIR", "OTHER"],
]


@pytest.mark.parametrize("args", WRONG_CALLS, ids=lambda a: " ".join(a) or "no arguments")
def test_a_wrong_call_prints_the_usage_for_both_commands_and_exits_2(tmp_path, args):
    repo = python_repo(tmp_path)
    before = tree(repo)
    args = [str(repo) if a == "DIR" else str(tmp_path) if a == "OTHER" else a for a in args]
    code, out, err = run_check_in_err(ROOT, "init", *args)
    assert code == 2, (out, err)
    assert "prumo init [DIR]" in err
    assert "prumo check [DIR]" in err
    assert tree(repo) == before


def test_a_missing_folder_is_a_usage_error(tmp_path):
    code, _, err = run_check_in_err(ROOT, "init", tmp_path / "nothing")
    assert code == 2
    assert "prumo init [DIR]" in err


def test_a_file_instead_of_a_folder_is_a_usage_error(tmp_path):
    path = write(tmp_path, "plain.txt", "x")
    code, _, err = run_check_in_err(ROOT, "init", path)
    assert code == 2
    assert "prumo init [DIR]" in err


def test_outside_a_clone_with_no_templates_it_stops_with_2(tmp_path):
    repo = python_repo(tmp_path)
    before = tree(repo)
    # An empty cache and no mirror, so a prumo tree cached on this machine is not found.
    env = {"XDG_CACHE_HOME": str(tmp_path / "cache"), "PRUMO_MIRROR": (tmp_path / "x").as_uri()}
    code, out, err = run_init(repo, prumo=prumo_copy(tmp_path), env_extra=env)
    assert code == 2, (out, err)
    assert err.startswith("prumo:")
    assert tree(repo) == before


def test_outside_a_clone_with_no_tag_to_fetch_it_stops_with_2(tmp_path):
    # Outside a clone init launches the prumo of a tag; with no pinned tag and no installed
    # distribution there is none, so it stops and writes nothing.
    repo = python_repo(tmp_path)
    before = tree(repo)
    copy = prumo_copy(tmp_path)
    shutil.copytree(ROOT / "templates", copy / "templates")
    (copy / "rules.toml").unlink()
    env = {"XDG_CACHE_HOME": str(tmp_path / "cache"), "PRUMO_MIRROR": (tmp_path / "x").as_uri()}
    code, out, err = run_init(repo, prumo=copy, env_extra=env)
    # With no installed distribution there is no tag; with one (as in CI) its tag is not in the
    # stand-in mirror. Either way init stops with a prumo line and writes nothing.
    assert code == 2, (out, err)
    assert err.startswith("prumo: "), err
    assert tree(repo) == before


def test_it_runs_from_a_clone_that_holds_the_templates(tmp_path):
    repo = python_repo(tmp_path)
    copy = prumo_copy(tmp_path)
    shutil.copytree(ROOT / "templates", copy / "templates")
    code, out, err = run_init(repo, prumo=copy)
    assert code == 0, (out, err)
    assert (repo / DECLARATION).is_file()


# --- the folder --------------------------------------------------------------------------------


def test_a_folder_that_is_not_in_a_git_work_tree_is_refused_with_one_line(tmp_path):
    folder = tmp_path / "plain"
    folder.mkdir()
    code, out, err = run_init(folder)
    assert code == 1, (out, err)
    assert len(text_of(out, err).splitlines()) == 1
    assert "git work tree" in text_of(out, err)
    assert tree(folder) == {}


def test_a_folder_below_the_top_of_a_work_tree_is_refused(tmp_path):
    repo = python_repo(tmp_path)
    (repo / "sub").mkdir()
    code, out, err = run_init(repo / "sub")
    assert code == 1, (out, err)
    assert "git work tree" in text_of(out, err)
    assert tree(repo / "sub") == {}


# --- the language ------------------------------------------------------------------------------

DETECTED = [
    ({"pyproject.toml": PYPROJECT}, "python"),
    ({"DESCRIPTION": "Package: app\n"}, "r"),
    ({"package.json": PACKAGE_JSON}, "javascript"),
    ({"VERSION": "1.0.0\n"}, "bash"),
    ({"tests/run.sh": "#!/usr/bin/env bash\n:\n"}, "bash"),
    ({"build.sh": "#!/usr/bin/env bash\n:\n"}, "bash"),
]


@pytest.mark.parametrize(("files", "language"), DETECTED, ids=lambda v: str(v)[:30])
def test_the_language_comes_from_the_files_at_the_top(tmp_path, files, language):
    repo = make_repo(tmp_path, files)
    init_ok(repo)
    assert tomllib.loads((repo / DECLARATION).read_text())["language"] == language


def test_a_bash_file_is_not_looked_for_below_the_top(tmp_path):
    repo = make_repo(tmp_path, {"scripts/build.sh": "#!/usr/bin/env bash\n:\n"})
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    assert "--language" in text_of(out, err)


def test_a_python_file_wins_over_a_bash_file(tmp_path):
    repo = make_repo(tmp_path, {"pyproject.toml": PYPROJECT, "VERSION": "1.0.0\n"})
    init_ok(repo)
    assert tomllib.loads((repo / DECLARATION).read_text())["language"] == "python"


def test_two_languages_are_refused_with_the_files_found_and_the_option(tmp_path):
    repo = make_repo(tmp_path, {"pyproject.toml": PYPROJECT, "package.json": PACKAGE_JSON})
    before = tree(repo)
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    text = text_of(out, err)
    assert "pyproject.toml" in text
    assert "package.json" in text
    assert "--language" in text
    assert tree(repo) == before


def test_no_known_file_is_refused_with_the_option(tmp_path):
    repo = make_repo(tmp_path, {"notes.txt": "x\n"})
    before = tree(repo)
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    assert "--language" in text_of(out, err)
    assert tree(repo) == before


def test_the_option_gives_the_language_when_the_files_are_two(tmp_path):
    repo = make_repo(tmp_path, {"pyproject.toml": PYPROJECT, "package.json": PACKAGE_JSON})
    init_ok(repo, "--language", "javascript")
    assert tomllib.loads((repo / DECLARATION).read_text())["language"] == "javascript"


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_option_gives_the_language_when_no_file_does(tmp_path, language):
    repo = make_repo(tmp_path, {"notes.txt": "x\n"})
    init_ok(repo, "--language", language)
    assert tomllib.loads((repo / DECLARATION).read_text())["language"] == language


def test_an_existing_declaration_gives_the_language_over_the_detection(tmp_path):
    toml = 'language = "bash"\nrules = []\n'
    repo = python_repo(tmp_path, {DECLARATION: toml})
    out = init_ok(repo)
    assert (repo / DECLARATION).read_text() == toml
    assert statuses(out)[DECLARATION] == "kept"


def test_an_option_that_equals_the_declaration_is_accepted(tmp_path):
    repo = python_repo(tmp_path, {DECLARATION: 'language = "python"\nrules = []\n'})
    init_ok(repo, "--language", "python")


def test_an_option_that_differs_from_the_declaration_is_refused(tmp_path):
    repo = python_repo(tmp_path, {DECLARATION: 'language = "python"\nrules = []\n'})
    before = tree(repo)
    code, out, err = run_init(repo, "--language", "bash")
    assert code == 1, (out, err)
    assert text_of(out, err).strip()
    assert tree(repo) == before


# --- .prumo.toml -------------------------------------------------------------------------------


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_declaration_is_valid_and_passes_the_runner_checks(tmp_path, language):
    repo = make_repo(tmp_path)
    init_ok(repo, "--language", language)
    text = (repo / DECLARATION).read_text()
    decl = tomllib.loads(text)
    assert decl == {"language": language, "rules": []}
    assert check_declaration(decl, load_catalog()[1]) == []
    assert load_declaration(repo)[1] == []


def test_the_declaration_has_a_comment_that_points_to_the_adopt_doc(tmp_path):
    repo = python_repo(tmp_path)
    init_ok(repo)
    comments = [ln for ln in (repo / DECLARATION).read_text().splitlines() if ln.startswith("#")]
    assert any("docs/adopt.md" in ln for ln in comments), comments


# --- no check script ----------------------------------------------------------------------------


@pytest.mark.parametrize("language", LANGUAGES)
def test_init_writes_no_check_script(tmp_path, language):
    # R18 runs the private tests itself: the repo holds no script of prumo.
    repo = make_repo(tmp_path)
    out = init_ok(repo, "--language", language)
    assert not os.path.lexists(repo / ".prumo" / "check")
    assert ".prumo/check" not in statuses(out), out


def test_the_section_points_to_the_rule_command_and_not_to_a_check_script():
    text = template("agents-section.md")
    assert "prumo rule" in text, text
    assert ".prumo/check" not in text, text


# --- the caller --------------------------------------------------------------------------------


def workflow_of(text):
    """Parse a workflow; the key `on` is read by YAML as True."""
    data = yaml.safe_load(text)
    data["on"] = data.pop(True, data.get("on"))
    return data


def only_step(data):
    """The one step of the one job of a workflow."""
    jobs = list(data["jobs"].values())
    assert len(jobs) == 1
    assert len(jobs[0]["steps"]) == 1
    return jobs[0]["steps"][0]


def test_the_template_of_the_caller_holds_a_placeholder_version():
    assert "rolfsimoes/prumo/check@vX.Y.Z" in template("prumo.yml")


def test_the_caller_is_the_template_with_the_version_of_this_prumo(tmp_path):
    repo = python_repo(tmp_path)
    init_ok(repo)
    text = (repo / ".github" / "workflows" / "prumo.yml").read_text()
    assert text == template("prumo.yml").replace("vX.Y.Z", f"v{version()}")
    assert "X.Y.Z" not in text


def test_the_caller_runs_on_pull_requests_only_with_read_access(tmp_path):
    repo = python_repo(tmp_path)
    init_ok(repo)
    data = workflow_of((repo / ".github" / "workflows" / "prumo.yml").read_text())
    assert data["on"] == {"pull_request": None}
    assert data["permissions"] == {"contents": "read"}


def test_the_caller_cancels_an_older_run_of_the_same_pull_request(tmp_path):
    repo = python_repo(tmp_path)
    init_ok(repo)
    data = workflow_of((repo / ".github" / "workflows" / "prumo.yml").read_text())
    assert data["concurrency"] == {
        "group": "prumo-${{ github.event.pull_request.number }}",
        "cancel-in-progress": True,
    }


def test_the_caller_has_one_step_that_calls_the_action_by_the_tag_of_this_prumo(tmp_path):
    repo = python_repo(tmp_path)
    init_ok(repo)
    data = workflow_of((repo / ".github" / "workflows" / "prumo.yml").read_text())
    step = only_step(data)
    assert step["uses"] == f"rolfsimoes/prumo/check@v{version()}"
    assert step["with"] == {"base-sha": "${{ github.event.pull_request.base.sha }}"}


def test_the_template_and_the_readme_example_say_the_same_steps():
    start = re.split(r"^## ", (ROOT / "README.md").read_text(), flags=re.M)[1:]
    start = next(s for s in start if s.startswith("Start"))
    blocks = re.findall(r"^```yaml\n(.*?)^```", start, flags=re.M | re.S)
    example = next(b for b in blocks if "rolfsimoes/prumo/check@" in b)
    steps = []
    for text in (example, template("prumo.yml")):
        step = only_step(workflow_of(re.sub(r"@v\d+\.\d+\.\d+", "@vX.Y.Z", text)))
        steps.append(step)
    assert steps[0] == steps[1]


# --- files that exist are kept -----------------------------------------------------------------


def test_files_that_exist_are_never_changed(tmp_path):
    existing = {
        DECLARATION: 'language = "python"\nrules = ["R16"]\n',
        ".github/workflows/prumo.yml": "name: mine\non: push\n",
        "AGENTS.md": f"# Mine\n\n{MARKER_START}\nown text\n{MARKER_END}\n",
    }
    repo = python_repo(tmp_path, existing)
    before = tree(repo)
    out = init_ok(repo)
    after = tree(repo)
    for rel in (DECLARATION, ".github/workflows/prumo.yml"):
        assert after[rel] == before[rel], rel
        assert statuses(out)[rel] == "kept", rel
    assert statuses(out)["AGENTS.md"] == "updated"


# --- AGENTS.md ---------------------------------------------------------------------------------


def test_the_template_of_the_section_is_marked_and_short():
    lines = template("agents-section.md").splitlines()
    assert lines[0] == MARKER_START
    assert lines[-1] == MARKER_END
    assert "## Checks" in lines
    items = [ln for ln in lines if ln.startswith("- ")]
    assert 1 <= len(items) <= 6, items
    assert not re.search(r"\d+\.\d+\.\d+|\bv\d", "\n".join(lines)), "the section holds no version"


def test_a_missing_agents_file_is_created_with_a_title_and_the_section(tmp_path):
    repo = python_repo(tmp_path)
    out = init_ok(repo)
    assert (repo / "AGENTS.md").read_text() == f"# Agent rules\n\n{section_text()}\n"
    assert statuses(out)["AGENTS.md"] == "wrote"


def test_a_missing_section_is_added_at_the_end_after_an_empty_line(tmp_path):
    repo = python_repo(tmp_path, {"AGENTS.md": "# Rules\n\n- be kind\n"})
    out = init_ok(repo)
    assert (repo / "AGENTS.md").read_text() == f"# Rules\n\n- be kind\n\n{section_text()}\n"
    assert statuses(out)["AGENTS.md"] == "updated"


def test_a_missing_final_newline_is_added_before_the_section(tmp_path):
    repo = python_repo(tmp_path, {"AGENTS.md": "# Rules\n\n- be kind"})
    init_ok(repo)
    assert (repo / "AGENTS.md").read_text() == f"# Rules\n\n- be kind\n\n{section_text()}\n"


def test_a_different_section_is_replaced_and_the_rest_stays(tmp_path):
    old = f"# Rules\n\n- first\n\n{MARKER_START}\nold text\n{MARKER_END}\n\n## After\n\n- last\n"
    repo = python_repo(tmp_path, {"AGENTS.md": old})
    out = init_ok(repo)
    expected = f"# Rules\n\n- first\n\n{section_text()}\n\n## After\n\n- last\n"
    assert (repo / "AGENTS.md").read_text() == expected
    assert statuses(out)["AGENTS.md"] == "updated"


def test_an_equal_section_leaves_the_file_as_it_is(tmp_path):
    text = f"# Rules\n\n{section_text()}\n\n## After\n\n- last\n"
    repo = python_repo(tmp_path, {"AGENTS.md": text})
    out = init_ok(repo)
    assert (repo / "AGENTS.md").read_text() == text
    assert statuses(out)["AGENTS.md"] == "kept"


def test_a_crlf_file_keeps_its_line_ends_outside_the_section(tmp_path):
    before = "# Rules\r\n\r\n- first\r\n\r\n"
    after = "\r\n\r\n## After\r\n\r\n- last\r\n"
    old = f"{before}{MARKER_START}\r\nold text\r\n{MARKER_END}{after}"
    repo = python_repo(tmp_path, {"AGENTS.md": old.encode()})
    init_ok(repo)
    data = (repo / "AGENTS.md").read_bytes()
    assert data.startswith(before.encode())
    assert data.endswith(after.encode())
    middle = data[len(before) : len(data) - len(after)].decode()
    assert middle.replace("\r\n", "\n") == section_text()


def test_a_section_is_added_to_a_crlf_file_after_its_bytes(tmp_path):
    old = "# Rules\r\n\r\n- first\r\n"
    repo = python_repo(tmp_path, {"AGENTS.md": old.encode()})
    init_ok(repo)
    data = (repo / "AGENTS.md").read_bytes()
    assert data.startswith(old.encode())
    assert section_text() in data.decode().replace("\r\n", "\n")


def test_a_section_of_another_tool_is_not_touched(tmp_path):
    other = "<!-- bot-flow -->\n## Flow\n\n- push to dev\n<!-- /bot-flow -->\n"
    repo = python_repo(tmp_path, {"AGENTS.md": f"# Rules\n\n{other}"})
    init_ok(repo)
    text = (repo / "AGENTS.md").read_text()
    assert text == f"# Rules\n\n{other}\n{section_text()}\n"


def test_a_section_between_other_sections_is_replaced_alone(tmp_path):
    flow = "<!-- bot-flow -->\n- push\n<!-- /bot-flow -->\n"
    old = f"{flow}\n{MARKER_START}\nold\n{MARKER_END}\n\n{flow}"
    repo = python_repo(tmp_path, {"AGENTS.md": old})
    init_ok(repo)
    assert (repo / "AGENTS.md").read_text() == f"{flow}\n{section_text()}\n\n{flow}"


def test_a_start_marker_with_no_end_marker_is_an_error_and_nothing_is_written(tmp_path):
    repo = python_repo(tmp_path, {"AGENTS.md": f"# Rules\n\n{MARKER_START}\nold\n"})
    before = tree(repo)
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    assert "AGENTS.md" in text_of(out, err)
    assert tree(repo) == before


def test_a_second_start_marker_is_an_error_and_the_text_between_stays(tmp_path):
    text = f"{MARKER_START}\nkeep me\n{section_text()}\n"
    repo = python_repo(tmp_path, {"AGENTS.md": text})
    before = tree(repo)
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    assert "AGENTS.md" in text_of(out, err)
    assert tree(repo) == before


@pytest.mark.parametrize("fence", ["```", "~~~~"])
def test_markers_in_a_code_block_are_not_the_section(tmp_path, fence):
    example = f"# Rules\n\n{fence}text\n{MARKER_START}\nan example\n{MARKER_END}\n{fence}\n"
    repo = python_repo(tmp_path, {"AGENTS.md": example})
    init_ok(repo)
    assert (repo / "AGENTS.md").read_text() == f"{example}\n{section_text()}\n"
    assert statuses(init_ok(repo))["AGENTS.md"] == "kept"


def test_a_code_block_with_no_end_does_not_hide_the_section(tmp_path):
    repo = python_repo(tmp_path, {"AGENTS.md": "# Rules\n\n```\nno end\n"})
    init_ok(repo)
    assert statuses(init_ok(repo))["AGENTS.md"] == "kept"


def test_a_crlf_file_gets_the_section_with_crlf_and_is_then_kept(tmp_path):
    text = b"# Rules\r\n\r\n- one\r\n"
    repo = python_repo(tmp_path, {"AGENTS.md": text})
    init_ok(repo)
    section = section_text().replace("\n", "\r\n").encode()
    assert (repo / "AGENTS.md").read_bytes() == text + b"\r\n" + section + b"\r\n"
    assert statuses(init_ok(repo))["AGENTS.md"] == "kept"


def test_an_equal_section_with_no_final_newline_is_kept(tmp_path):
    text = f"# Rules\n\n{section_text()}"
    repo = python_repo(tmp_path, {"AGENTS.md": text})
    assert statuses(init_ok(repo))["AGENTS.md"] == "kept"
    assert (repo / "AGENTS.md").read_text() == text


# --- CLAUDE.md and llms.txt --------------------------------------------------------------------


def test_a_missing_claude_file_is_created_with_the_include_line(tmp_path):
    repo = python_repo(tmp_path)
    out = init_ok(repo)
    assert (repo / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    assert statuses(out)["CLAUDE.md"] == "wrote"


def test_a_claude_file_without_the_line_stays_and_the_output_tells_to_add_it(tmp_path):
    repo = python_repo(tmp_path, {"CLAUDE.md": "# Notes\n\nhello\n"})
    out = init_ok(repo)
    assert (repo / "CLAUDE.md").read_text() == "# Notes\n\nhello\n"
    assert statuses(out).get("CLAUDE.md") not in ("wrote", "updated")
    tells = [ln for ln in out if "@AGENTS.md" in ln and "add" in ln.lower()]
    assert tells, out


def test_a_claude_file_with_the_line_stays_and_the_output_does_not_tell_to_add_it(tmp_path):
    repo = python_repo(tmp_path, {"CLAUDE.md": "@AGENTS.md\n"})
    out = init_ok(repo)
    assert (repo / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    assert not [ln for ln in out if "@AGENTS.md" in ln]


def test_claude_and_llms_stay_when_agents_does_not_change(tmp_path):
    files = {"AGENTS.md": f"# Rules\n\n{section_text()}\n", "llms.txt": LLMS, "README.md": "x\n"}
    repo = python_repo(tmp_path, files)
    out = init_ok(repo)
    assert not (repo / "CLAUDE.md").exists()
    assert (repo / "llms.txt").read_text() == LLMS
    assert statuses(out)["AGENTS.md"] == "kept"
    assert not [ln for ln in out if "@AGENTS.md" in ln]


@pytest.mark.parametrize("ending", ["\n", ""], ids=["newline", "no final newline"])
def test_llms_gets_the_agents_item_at_its_end_and_still_passes_r17(tmp_path, ending):
    old = LLMS.rstrip("\n") + ending
    repo = python_repo(tmp_path, {"llms.txt": old, "README.md": "x\n"})
    assert check_llms(repo) == []
    out = init_ok(repo)
    text = (repo / "llms.txt").read_text()
    assert text.startswith(old)
    tail = [ln for ln in text[len(old) :].splitlines() if ln.strip()]
    assert tail == ["## For agents", LLMS_ITEM]
    assert check_llms(repo) == []
    assert statuses(out)["llms.txt"] == "updated"


def test_llms_that_links_agents_is_not_changed(tmp_path):
    text = LLMS + "\n## For agents\n\n- [AGENTS.md](AGENTS.md): the rules\n"
    repo = python_repo(tmp_path, {"llms.txt": text, "README.md": "x\n"})
    init_ok(repo)
    assert (repo / "llms.txt").read_text() == text


@pytest.mark.parametrize("link", ["./AGENTS.md", "AGENTS.md#checks"])
def test_llms_with_another_form_of_the_link_is_not_changed(tmp_path, link):
    text = LLMS + f"- [Rules]({link}): the rules\n"
    repo = python_repo(tmp_path, {"llms.txt": text, "README.md": ""})
    assert statuses(init_ok(repo))["AGENTS.md"] == "wrote"
    assert (repo / "llms.txt").read_text() == text


def test_a_caller_that_does_not_call_prumo_is_kept_and_named(tmp_path):
    rel = ".github/workflows/prumo.yml"
    repo = python_repo(tmp_path, {rel: "name: Prumo\non: pull_request\njobs: {}\n"})
    out = init_ok(repo)
    assert statuses(out)[rel] == "kept"
    assert [line for line in out if rel in line and "templates/prumo.yml" in line], out


def test_a_caller_that_init_wrote_gets_no_such_line(tmp_path):
    repo = python_repo(tmp_path)
    init_ok(repo)
    assert not [line for line in init_ok(repo) if "templates/prumo.yml" in line]


def test_no_llms_file_is_created(tmp_path):
    repo = python_repo(tmp_path)
    out = init_ok(repo)
    assert not (repo / "llms.txt").exists()
    assert "llms.txt" not in statuses(out)


# --- all or nothing ----------------------------------------------------------------------------


def link_to_file(repo, rel, tmp_path):
    outside = write(tmp_path / "outside", "target.txt", "outside\n")
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).symlink_to(outside)


def link_to_folder(repo, rel, tmp_path):
    outside = tmp_path / "outside" / "folder"
    outside.mkdir(parents=True, exist_ok=True)
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).symlink_to(outside, target_is_directory=True)


def make_folder(repo, rel, tmp_path):
    (repo / rel).mkdir(parents=True)


BAD_TARGETS = [
    (link_to_file, DECLARATION),
    (link_to_file, "AGENTS.md"),
    (link_to_file, "llms.txt"),
    (link_to_folder, ".github"),
    (link_to_folder, ".github/workflows"),
    (make_folder, DECLARATION),
    (make_folder, "AGENTS.md"),
    (make_folder, ".github/workflows/prumo.yml"),
]


@pytest.mark.parametrize(("make", "rel"), BAD_TARGETS, ids=lambda v: getattr(v, "__name__", v))
def test_a_link_or_a_folder_as_target_is_an_error_that_names_it_and_writes_nothing(
    tmp_path, make, rel
):
    repo = python_repo(tmp_path)
    make(repo, rel, tmp_path)
    before, outside = tree(repo), tree(tmp_path / "outside") if make is not make_folder else {}
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    assert rel in text_of(out, err)
    assert tree(repo) == before
    if outside:
        assert tree(tmp_path / "outside") == outside


def run_with_file_limit(repo, limit):
    """Run init when no file may grow over `limit` bytes, as on a full disk: (code, output)."""
    code, out, err = run_group(
        [sys.executable, "-m", "prumo", "init", str(repo)],
        cwd=ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit)),
    )
    return code, out + err


@pytest.mark.parametrize("limit", [0, 1024])
def test_a_write_that_fails_leaves_the_repo_as_it_was_and_names_the_file(tmp_path, limit):
    text = "# Rules\n\n" + "- A rule of the project.\n" * 200
    repo = python_repo(tmp_path, {"AGENTS.md": text, "llms.txt": LLMS})
    before = tree(repo)
    code, out = run_with_file_limit(repo, limit)
    assert code == 1, out
    assert (DECLARATION if limit == 0 else "AGENTS.md") in out
    assert "Traceback" not in out
    assert tree(repo) == before
    assert statuses(init_ok(repo))["AGENTS.md"] == "updated"


def adopt_here(repo):
    """Run the code of init in this process, for a fault that a test puts in it."""
    return init.run(repo, "python", version(), None, [], ROOT / "templates")


def test_a_file_that_cannot_be_put_in_place_leaves_no_new_file_and_a_second_run_ends_it(
    tmp_path, monkeypatch, capsys
):
    repo = python_repo(tmp_path, {"AGENTS.md": "# Rules\n", "llms.txt": LLMS})
    replace = os.replace

    def fail_on_agents(new, path):
        if path.name == "AGENTS.md":
            raise PermissionError(1, "Operation not permitted", str(new))
        replace(new, path)

    monkeypatch.setattr(init.os, "replace", fail_on_agents)
    assert adopt_here(repo) == 1
    assert "AGENTS.md: cannot be written" in capsys.readouterr().err
    assert not [rel for rel in tree(repo) if "prumo-init" in rel]
    assert (repo / "AGENTS.md").read_text() == "# Rules\n"
    monkeypatch.undo()
    init_ok(repo)
    assert MARKER_START in (repo / "AGENTS.md").read_text()
    assert (repo / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    assert LLMS_ITEM in (repo / "llms.txt").read_text()


def test_an_interrupted_run_leaves_the_repo_as_it_was(tmp_path, monkeypatch):
    repo = python_repo(tmp_path, {"AGENTS.md": "# Rules\n"})
    before, stage = tree(repo), init.stage

    def stop_at_claude(path, *args):
        if path.name == "CLAUDE.md":
            raise KeyboardInterrupt
        stage(path, *args)

    monkeypatch.setattr(init, "stage", stop_at_claude)
    with pytest.raises(KeyboardInterrupt):
        adopt_here(repo)
    assert tree(repo) == before


def test_a_claude_file_that_links_to_itself_is_not_a_traceback(tmp_path):
    repo = python_repo(tmp_path)
    (repo / "CLAUDE.md").symlink_to("CLAUDE.md")
    assert [line for line in init_ok(repo) if "@AGENTS.md" in line]


def test_a_read_only_llms_file_is_an_error_and_nothing_is_written(tmp_path):
    if os.geteuid() == 0:
        pytest.skip("root writes read-only files")
    repo = python_repo(tmp_path, {"llms.txt": LLMS})
    (repo / "llms.txt").chmod(0o444)
    before = tree(repo)
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    assert "llms.txt" in text_of(out, err)
    assert tree(repo) == before


def test_a_line_of_inline_code_does_not_open_a_code_block(tmp_path):
    text = f"# Rules\n\n```x``` is code\n\n{section_text()}\n\n```\nblock\n```\n"
    repo = python_repo(tmp_path, {"AGENTS.md": text})
    assert statuses(init_ok(repo))["AGENTS.md"] == "kept"


def test_a_read_only_agents_file_is_an_error_and_nothing_is_written(tmp_path):
    if os.geteuid() == 0:
        pytest.skip("root writes read-only files")
    repo = python_repo(tmp_path, {"AGENTS.md": "# Rules\n"})
    (repo / "AGENTS.md").chmod(0o444)
    before = tree(repo)
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    assert "AGENTS.md" in text_of(out, err)
    assert tree(repo) == before


def test_the_mode_of_agents_md_stays(tmp_path):
    repo = python_repo(tmp_path, {"AGENTS.md": "# Rules\n"})
    (repo / "AGENTS.md").chmod(0o640)
    init_ok(repo)
    assert stat.S_IMODE((repo / "AGENTS.md").stat().st_mode) == 0o640


def test_a_claude_file_that_is_a_link_to_agents_is_fine_and_stays(tmp_path):
    repo = python_repo(tmp_path, {"AGENTS.md": "# Rules\n"})
    (repo / "CLAUDE.md").symlink_to("AGENTS.md")
    out = init_ok(repo)
    assert (repo / "CLAUDE.md").is_symlink()
    assert not [line for line in out if "@AGENTS.md" in line], out


def test_a_claude_file_that_is_another_link_is_not_written_through(tmp_path):
    repo = python_repo(tmp_path)
    (repo / "CLAUDE.md").symlink_to(tmp_path / "nowhere.md")
    out = init_ok(repo)
    assert not (tmp_path / "nowhere.md").exists()
    assert [line for line in out if "@AGENTS.md" in line], out


def test_a_git_file_marks_the_top_of_a_work_tree(tmp_path):
    repo = python_repo(tmp_path)
    shutil.rmtree(repo / ".git")
    (repo / ".git").write_text("gitdir: elsewhere\n")
    init_ok(repo)


# --- the old model -----------------------------------------------------------------------------

OLD_MODEL = [
    ".prumo/prumo.toml",
    "prumo.toml",
    "tests/prumo/test_x.py",
    ".prumo/tests/test_r01_owners.py",
    "tests/architecture.toml",
]


@pytest.mark.parametrize("rel", OLD_MODEL)
def test_a_leftover_of_the_old_model_gives_the_check_fault_and_writes_nothing(tmp_path, rel):
    repo = python_repo(tmp_path, {rel: 'language = "python"\n'})
    expected = check_leftovers(repo) + [f for f in load_declaration(repo)[1] if f.startswith(rel)]
    assert expected
    before = tree(repo)
    code, out, err = run_init(repo)
    assert code == 1, (out, err)
    for line in expected:
        assert line in text_of(out, err).splitlines(), line
    assert tree(repo) == before


def test_a_leftover_check_script_warns_and_init_still_writes(tmp_path):
    repo = python_repo(tmp_path, {".prumo/check": "#!/bin/sh\nexit 0\n"})
    code, out, err = run_init(repo)
    assert code == 0, (out, err)
    assert [ln for ln in text_of(out, err).splitlines() if "warning: .prumo/check" in ln]
    assert (repo / DECLARATION).is_file()


# --- the output --------------------------------------------------------------------------------


def test_the_output_links_the_page_that_says_what_the_language_needs(tmp_path):
    repo = python_repo(tmp_path, {".github/workflows/check.yml": "name: check\n"})
    assert [line for line in init_ok(repo) if "docs/adopt.md" in line and "needs" in line]


def test_a_first_run_reports_each_file_then_the_next_step(tmp_path):
    repo = python_repo(tmp_path)
    out = init_ok(repo)
    assert statuses(out) == {
        DECLARATION: "wrote",
        ".github/workflows/prumo.yml": "wrote",
        "AGENTS.md": "wrote",
        "CLAUDE.md": "wrote",
    }
    last = max(n for n, ln in enumerate(out) if STATUS_LINE.fullmatch(ln))
    step = [n for n, ln in enumerate(out) if f"python3 -m prumo check {repo}" in ln]
    assert step and step[0] > last, out


def test_the_output_tells_that_a_release_needs_the_check_workflow_when_it_is_missing(tmp_path):
    repo = python_repo(tmp_path)
    out = init_ok(repo)
    assert [ln for ln in out if ".github/workflows/check.yml" in ln], out


def test_the_output_leaves_out_the_check_workflow_line_when_the_file_exists(tmp_path):
    repo = python_repo(tmp_path, {".github/workflows/check.yml": "name: x\non: push\njobs: {}\n"})
    out = init_ok(repo)
    assert not [ln for ln in out if ".github/workflows/check.yml" in ln], out


def test_a_second_run_writes_nothing_and_reports_kept(tmp_path):
    repo = python_repo(tmp_path, {"llms.txt": LLMS, "README.md": "x\n"})
    init_ok(repo)
    before = tree(repo)
    out = init_ok(repo)
    assert tree(repo) == before
    words = statuses(out)
    for rel in (DECLARATION, ".github/workflows/prumo.yml", "AGENTS.md"):
        assert words[rel] == "kept", (rel, out)
    assert not [w for w in words.values() if w in ("wrote", "updated")], out


def test_init_makes_no_commit_and_stages_nothing(tmp_path):
    repo = python_repo(tmp_path)
    commit_all(repo)
    init_ok(repo)
    log = run_ok(["git", "log", "--oneline"], cwd=repo)
    assert len(log.splitlines()) == 1
    status_out = run_ok(["git", "status", "--porcelain"], cwd=repo)
    assert all(ln.startswith("??") for ln in status_out.splitlines()), status_out


# --- after init the release check passes -------------------------------------------------------


def release_passes(repo):
    code, out = run_prumo(repo, "--release")
    assert code == 0, out
    assert status(out, "R07") == "pass", out


def test_after_init_a_python_repo_passes_the_release_check(tmp_path):
    repo = make_repo(tmp_path, {"pyproject.toml": PYPROJECT, "pkg/__init__.py": '"""Pkg."""\n'})
    commit_all(repo)
    init_ok(repo)
    release_passes(repo)


def test_after_init_an_r_repo_passes_the_release_check(tmp_path):
    if shutil.which("Rscript") is None:
        pytest.skip("Rscript is not installed")
    if not (r_has_package({}, "lintr") and r_has_package({}, "pkgload")):
        pytest.skip("lintr and pkgload are not installed")
    repo = make_r_repo(tmp_path, "git", extra={DECLARATION: None, "CLAUDE.md": None})
    init_ok(repo)
    release_passes(repo)


# --- prumo itself ------------------------------------------------------------------------------


def test_the_command_lives_in_its_own_module_that_imports_nothing_of_the_package():
    assert (ROOT / "prumo" / "init.py").is_file()
    imports = tomllib.loads((ROOT / DECLARATION).read_text())["imports"]
    assert imports["init"] == []
    assert imports["__main__"] == ["init"]


def test_the_templates_are_provider_files_that_the_mirror_keeps():
    for name in TEMPLATE_FILES:
        assert (ROOT / "templates" / name).is_file(), name
        assert not mirror_drops(f"templates/{name}"), name
    assert sorted(p.name for p in (ROOT / "templates").iterdir()) == sorted(TEMPLATE_FILES)
