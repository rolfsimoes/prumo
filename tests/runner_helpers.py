"""Helpers for the runner tests: small sample repos and a call of `python3 -m prumo check`."""

import atexit
import functools
import os
import pathlib
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib

from tests.helpers import (
    DECLARATION,
    ROOT,
    git,
    prumo_copy,
    run_check_in_err,
    version,
    write,
)

SHEBANG = "#!/usr/bin/env bash\n"
OK_CHECK = SHEBANG + "exit 0\n"
BASH_FILES = {
    "VERSION": "1.2.3\n",
    "tests/run.sh": SHEBANG + ":\n",
    ".shellcheckrc": "shell=bash\n",
}
PY_FILES = {
    "pyproject.toml": (
        '[project]\nname = "pkg"\nversion = "0.1.0"\n\n[tool.ruff]\nline-length = 100\n'
    ),
    "pkg/__init__.py": '"""A sample package."""\n',
}
# Built from parts so prumo's own checks do not flag this file. The address is not in a
# documentation range, so R07 reports it.
SITE = "10." + "1.2.3"
AGENT_FILE = "AGENTS" + ".md"


def decl(language="bash", rules=None, exceptions=None, extra=""):
    """The text of a .prumo.toml: language, rules, exceptions."""
    lines = [f'language = "{language}"']
    if rules is not None:
        lines.append("rules = [" + ", ".join(f'"{rid}"' for rid in rules) + "]")
    if extra:
        lines.append(extra)
    if exceptions:
        lines.append("[exceptions]")
        lines += [f'{rid} = "{why}"' for rid, why in exceptions.items()]
    return "\n".join(lines) + "\n"


def make_sample(tmp_path, language="bash", toml=None, files=None, check=OK_CHECK, name="sample"):
    """A sample repo in a git work tree, files committed.

    `files` maps a path to text; a value None removes a default file. `check` is the text of an
    executable `.prumo/check` (None leaves it out). A path in `files` ending in "*x" is not used:
    use make_executable to change a mode after the call.
    """
    repo = tmp_path / name
    repo.mkdir()
    base = dict(BASH_FILES if language == "bash" else PY_FILES)
    base[DECLARATION] = decl(language) if toml is None else toml
    base.update(files or {})
    for rel, text in base.items():
        if text is not None:
            write(repo, rel, text)
    if check is not None:
        path = write(repo, ".prumo/check", check)
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    return repo


def run_prumo(repo, *flags, prumo=None, env_extra=None):
    """Run `python3 -m prumo check REPO FLAGS` from the prumo tree (or from a prumo copy).

    Returns (code, lines): the exit code and the lines of stdout then stderr. RELEASE_TAG,
    PRUMO_ROOT, PRUMO_BASE_SHA and PRUMO_TIMEOUT are taken out of the environment unless
    env_extra sets them.
    """
    code, out, err = run_check_in_err(
        ROOT if prumo is None else prumo, "check", repo, *flags, env_extra=env_extra
    )
    return code, out + err.splitlines()


STATUS = re.compile(r"(R\d\d|\.prumo/check) (pass|fail|skip)\b(.*)")


def statuses(lines):
    """The status lines of a run as a dict: rule id (or .prumo/check) to (word, rest of line).

    A status line starts at the left margin with the id and then pass, fail or skip. Fault lines
    ("R07: ...") and the indented output of a failing reference do not match.
    """
    found = {}
    for line in lines:
        match = STATUS.fullmatch(line)
        if match:
            found[match.group(1)] = (match.group(2), match.group(3))
    return found


def status(lines, rid):
    """The status word (pass, fail or skip) of a rule in a run, or None when it did not run."""
    found = statuses(lines).get(rid)
    return found[0] if found else None


def rule_lines(lines, rid, *words):
    """The output lines that name the rule id and hold one of the words (any case)."""
    found = []
    for line in lines:
        if re.search(rf"\b{rid}\b", line) and (not words or any(w in line.lower() for w in words)):
            found.append(line)
    return found


def workflow(tmp_path_repo, name, *refs):
    """Write a workflow file under .github/workflows that uses the given action refs."""
    body = "name: x\non: push\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
    for ref in refs:
        body += f"      - uses: {ref}\n"
    return write(tmp_path_repo, f".github/workflows/{name}", body)


def tagged(tag, name="check"):
    """A ref of a prumo action: rolfsimoes/prumo/<name>@<tag>."""
    return f"rolfsimoes/prumo/{name}@{tag}"


def prumo_tag():
    """The tag that matches prumo's own version."""
    return f"v{version()}"


def toml_list(names):
    """A TOML list of strings."""
    return "[" + ", ".join(f'"{name}"' for name in names) + "]"


def catalog_text(*rules):
    """The text of a small rules.toml for a prumo copy.

    Each rule is (id, mandatory, files, languages, release): files, languages and release are
    lists of names; release may be None (the rule has no `release` key). There is no folder
    table: the files sit in `references/`.
    """
    lines = []
    for rid, mandatory, files, languages, release in rules:
        lines += ["[[rule]]", f'id = "{rid}"', f'title = "Rule {rid}"', 'concept = "Sample"']
        lines.append(f"mandatory = {str(mandatory).lower()}")
        lines.append(f"files = {toml_list(files)}")
        lines.append(f"languages = {toml_list(languages)}")
        if release is not None:
            lines.append(f"release = {toml_list(release)}")
        lines.append("")
    return "\n".join(lines)


LIGHT_KEYS = ("id", "title", "concept", "mandatory", "languages", "checker", "skips_when_excepted")


def toml_value(value):
    """A TOML value: a bool, a string or a list of strings."""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, list):
        return toml_list(value)
    return f'"{value}"'


def light_catalog_text():
    """The real rules.toml with each rule cut to its light keys: no `files`, no `release`.

    Without `files` a rule has no reference, so a run starts no pytest. In full scope a rule that
    is taken prints "skip: prumo has no <language> check for it". In release scope it prints
    nothing. An excepted rule prints its skip line in full scope only. The checker (R17) runs as
    in the real catalog.
    """
    data = tomllib.loads((ROOT / "rules.toml").read_text())
    lines = []
    for rule in data["rule"]:
        lines.append("[[rule]]")
        lines += [f"{k} = {toml_value(rule[k])}" for k in LIGHT_KEYS if k in rule]
        lines.append("")
    return "\n".join(lines)


@functools.lru_cache(maxsize=1)
def light_prumo():
    """A prumo copy with the real catalog without references, for tests that do not look at the
    result of a real reference. Built once for each process; a test never writes to it."""
    base = pathlib.Path(tempfile.mkdtemp(prefix="prumo-light-"))
    atexit.register(shutil.rmtree, base, ignore_errors=True)
    return prumo_copy(base, rules_toml=light_catalog_text())


# What the public mirror drops: the agent files at any depth, the top `.prumo/` folder, the flow
# workflows and the Dependabot file.
MIRROR_AGENT_FILES = ("AGENTS.md", "CLAUDE.md", "llms.txt")
MIRROR_DROPPED_FILES = (
    ".github/workflows/sync-fork.yml",
    ".github/workflows/upstream-pr.yml",
    ".github/workflows/mirror.yml",
    ".github/workflows/prumo.yml",
    ".github/dependabot.yml",
)


def mirror_drops(rel):
    """True when the public mirror leaves out the file at `rel` (a path from the repo top)."""
    if rel.startswith(".prumo/") or rel in MIRROR_DROPPED_FILES:
        return True
    return rel.rsplit("/", 1)[-1] in MIRROR_AGENT_FILES


def mirror_like(tmp_path, name="mirror"):
    """A git work tree with prumo's own files as the public mirror would hold them.

    It takes the files git lists in the prumo tree (tracked or new, not ignored) and leaves out
    what the mirror drops (see mirror_drops). It is committed.
    """
    listing = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout
    tree = tmp_path / name
    tree.mkdir()
    for raw in listing.split(b"\0"):
        rel = os.fsdecode(raw)
        if not rel or mirror_drops(rel) or not (ROOT / rel).is_file():
            continue
        target = tree / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    git(tree, "init", "-q")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "init")
    return tree
