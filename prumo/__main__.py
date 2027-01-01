"""Run prumo's rules on a repo: prumo check [DIR] [--release] [--tag TAG].

The other commands: prumo init [DIR] [--language LANGUAGE] adopts prumo in a repo (prumo/init.py
writes the files; this module passes it what it reads), and prumo rule RNN [DIR] prints the
title, Rule, Why and Fix of a rule from RULES.md. DIR defaults to the current folder.

In a prumo tree, rules.toml and pyproject.toml sit next to this package folder. Installed alone,
the package is a launcher: it reads the tag that DIR/.github/workflows/prumo.yml pins (init takes
its own version when there is none), fetches that tag of prumo from the public mirror
(PRUMO_MIRROR sets another) once into $XDG_CACHE_HOME/prumo/<tag>, and runs the command there. The
references of the rules stay in that tree, in references/, and run from there with PRUMO_ROOT set
to DIR, so a repo holds no copy of them. Each rule has one implementation, a pytest file. The
version of prumo is the one of its pyproject.toml; a repo calls prumo by the tag v<version>, and
that tag is the only version.

The declaration is DIR/.prumo.toml: `language` (python, bash, javascript or r), `rules` (the ids
of the rules the repo adopts besides the mandatory ones), `exceptions` (rule id to a reason;
only for a mandatory rule) and `private` (the paths, from the repo top, of the files that the
public copy of the repo leaves out, besides the agent files and .prumo/). A `version` or `root`
key, another key, a bad rule id, an unknown rule, an exception without a text reason, for a
rule that is not mandatory or for a listed rule, and a `private` entry that is not a plain path
of a file (an empty, "." or ".." part, a leading or final "/", a folder of the repo) are faults.
The architecture keys of R01, R02, R03, R06 and R20 are also accepted: `package`, `pure`,
`prefix`, `code`, `layers`, `common` and the tables `owners`, `imports`, `modules`, `restricted`,
`packages`, `prefixes` and `contracts`.
A declaration at an old place (DIR/.prumo/prumo.toml or DIR/prumo.toml) is a fault. When the
declaration has a fault, no rule runs.

Faults also for leftover copies of the old model: any file under DIR/tests/prumo/, any
DIR/.prumo/tests/test_rNN_* file, and DIR/tests/architecture.toml (its tables go in
.prumo.toml). A leftover DIR/.prumo/check (R18 runs the private tests now) only prints a warning
in 0.13.0. A repo's own private tests in .prumo/tests/ use other names.

One tag: every `rolfsimoes/prumo/<name>@<ref>` in DIR/.github/workflows/*.yml must use the tag
v<prumo version>, so the terminal and the pull request run the same prumo.

Full scope (the default): each adopted rule runs:
the mandatory ones unless excepted and those in `rules`; R17, the checker, runs last when
DIR/llms.txt exists or R17 is listed. An excepted rule prints a skip line with its reason. A rule
runs its references (rules.toml `files`, the .py files named test_rNN_*) with pytest and no
installed plugin, when the repo's language is in the `languages` of the rule; else it prints "RNN
skip: prumo has no <language> check for it". R17 is checked here: llms.txt follows the llms.txt
format, and its fault lines start with "R17: llms.txt:N".

Release scope (--release): the tree of a public mirror. A rule runs only the
files that rules.toml `release` lists, and R17 when adopted. A rule with no such file, or whose
`languages` lack the repo's language, does not run and prints nothing. --tag TAG sets RELEASE_TAG
for R15 in both scopes; without --tag, R15 skips in both scopes.

Outcome of a reference: it fails on a non-zero exit. It skips when it has skipped tests and none
passed. Else it passes. A rule fails when one of its
references fails, passes when one passes, else skips; the status line names each skipped
reference of a rule that passes. A reference that runs longer than PRUMO_TIMEOUT seconds
(default 600) is stopped and fails with "timed out".

Output: fault lines (starting with "RNN: ", ".prumo.toml: " or a file path and
": "), then one status line per rule run: the id, then pass, fail or skip. The output of a
failing reference follows its status line, indented, and then the line "RNN: see prumo rule RNN".
Exit codes: 0 pass, 1 a fault or a failing rule, 2 a usage error (the usage line on stderr), an
unknown rule id, or a launcher that finds no pinned tag or cannot fetch it (a "prumo:" line on
stderr).
"""

import contextlib
import importlib.metadata
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tomllib
import urllib.parse

PRUMO = pathlib.Path(__file__).resolve().parents[1]
DECLARATION = ".prumo.toml"
OLD_PLACES = (".prumo/prumo.toml", "prumo.toml")
ARCHITECTURE_KEYS = (
    "package",
    "pure",
    "prefix",
    "code",
    "owners",
    "imports",
    "modules",
    "restricted",
    "packages",
    "prefixes",
    "contracts",
    "layers",
    "common",
)
KEYS = ("language", "rules", "exceptions", "private", *ARCHITECTURE_KEYS)
REMOVED = {
    "version": (
        f"{DECLARATION}: remove 'version'; the version is the tag of the prumo action the repo "
        "calls"
    ),
    "root": f"{DECLARATION}: remove 'root'; prumo files go at the repo top",
}
RULE_ID = re.compile(r"^R\d\d$")
RUNNABLE = re.compile(r"test_r\d\d_.*\.py")
LANGUAGES = ("python", "bash", "javascript", "r")
PRUMO_REF = re.compile(r"(?<![\w.-])rolfsimoes/prumo/[\w.-]+@([^\s\"'#]+)")
# The rule whose references compare the version with the release tag; it skips without --tag.
TAG_RULE = "R15"
TIMEOUT = 600.0
# The seconds the git calls of the file list may take, once, before the rules (PRUMO_GIT_TIMEOUT).
GIT_TIMEOUT = 30.0
PYTEST_SKIPPED = re.compile(r"SKIPPED \[\d+\] .+?:\d+: (.*)")
PYTEST_COUNT = re.compile(r"(\d+) (passed|skipped)")
PYTEST_TOTALS = re.compile(r"=*\s*\d+ \w+.* in [\d.]+s\b.*")
TITLE = re.compile(r" {0,3}#[ \t]+\S.*")
H1 = re.compile(r" {0,3}#([ \t]|$)")
H2 = re.compile(r" {0,3}##([ \t]|$)")
EMPTY_H2 = re.compile(r" {0,3}##([ \t]+#*)?[ \t]*")
HEADING = re.compile(r" {0,3}#{1,6}([ \t]|$)")
UNDERLINE = re.compile(r" {0,3}(=+|-+)[ \t]*")
QUOTE = re.compile(r" {0,3}>")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
LIST_ITEM = re.compile(r"[ \t]*([-*+]|\d+[.)])([ \t]|$)")
ITEM = re.compile(r"- \[[^\]]+\]\(([^)\s]+)\)(: .*)?")
EXTERNAL = re.compile(r"([a-z][a-z0-9+.-]*:|#)", re.IGNORECASE)
SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
LEFTOVER = re.compile(r"test_r\d\d_.*")
USAGE = (
    "usage: prumo check [DIR] [--release] [--tag TAG]\n"
    "       prumo init [DIR] [--language LANGUAGE]\n"
    "       prumo rule RNN [DIR]"
)
# The files of a prumo tree; without them the package is installed alone and launches the tree of
# the repo's tag (see launch).
NEXT_TO = ("rules.toml", "pyproject.toml")
RULES_MD = "RULES.md"
TEMPLATES = "templates"
# The public mirror of prumo, where the launcher fetches a tag; PRUMO_MIRROR sets another one.
MIRROR = "https://github.com/rolfsimoes/prumo"
# The name of the installed distribution, whose version init takes outside a clone.
DISTRIBUTION = "prumo-bot"
CALLER = ".github/workflows/prumo.yml"
RULE_FIELDS = ("Rule: ", "Why: ", "Fix: ")
# A field line of a rule in RULES.md, such as "Checked by: ...".
FIELD = re.compile(r"[A-Z][A-Za-z ]*: ")
# Set by the launcher for the run it starts, so a tree that is not a clone never launches again.
LAUNCHED = "PRUMO_LAUNCHED"
# The PYTHONPATH of the builder, kept by the launcher, so the references get it back.
CALLER_PATH = "PRUMO_CALLER_PYTHONPATH"


def load_catalog():
    """Return (version, rules by id) from prumo's files."""
    project = tomllib.loads((PRUMO / "pyproject.toml").read_text()).get("project", {})
    data = tomllib.loads((PRUMO / "rules.toml").read_text())
    rules = {rule["id"]: rule for rule in data["rule"]}
    return project.get("version"), rules


def read_timeout(name="PRUMO_TIMEOUT", default=TIMEOUT):
    """The seconds of a time limit from the environment (PRUMO_TIMEOUT: one reference), the
    default when it is not set, or None when the value is not usable."""
    value = os.environ.get(name, "").strip()
    if not value:
        return default
    try:
        seconds = float(value)
    except ValueError:
        return None
    return seconds if 0 < seconds < float("inf") else None


# --- declaration -----------------------------------------------------------------------------


def load_declaration(repo):
    """Return (declaration, faults); the declaration is None when missing or unreadable."""
    faults = [
        f"{old}: move it to {DECLARATION} at the repo top; prumo reads only {DECLARATION}"
        for old in OLD_PLACES
        if os.path.lexists(repo / old)
    ]
    path = repo / DECLARATION
    if not path.is_file():
        return None, [*faults, f"{DECLARATION}: missing, expected at the repo top"]
    try:
        with path.open("rb") as file:
            return tomllib.load(file), faults
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        return None, [*faults, f"{DECLARATION}: not valid TOML ({error})"]
    except OSError as error:
        return None, [*faults, f"{DECLARATION}: cannot be read ({error.strerror})"]


def check_declaration(decl, catalog, repo=None):
    """Faults for the keys, the language, the rules list, `private` and the exceptions.

    With the repo folder, a `private` entry that names a folder of the repo is also a fault.
    """
    faults = [REMOVED[key] for key in REMOVED if key in decl]
    faults += [
        f"{DECLARATION}: unknown key {key!r}" for key in decl if key not in KEYS + tuple(REMOVED)
    ]
    if decl.get("language") not in LANGUAGES:
        faults.append(f"{DECLARATION}: language must be one of {', '.join(LANGUAGES)}")
    listed = decl.get("rules", [])
    if not isinstance(listed, list) or not all(isinstance(rid, str) for rid in listed):
        faults.append(f'{DECLARATION}: rules must be a list of rule ids, for example ["R16"]')
        listed = []
    for rid in listed:
        if not RULE_ID.match(rid):
            faults.append(f"{DECLARATION}: badly formed rule id {rid!r} in rules")
        elif rid not in catalog:
            faults.append(f"{rid}: unknown rule")
    private = decl.get("private", [])
    if not isinstance(private, list) or not all(isinstance(path, str) for path in private):
        faults.append(f"{DECLARATION}: 'private' must be a list of paths")
    else:
        faults += [
            f"{DECLARATION}: 'private' entry '{path}' is not a file path"
            for path in private
            if not is_file_path(path, repo)
        ]
    return faults + check_exceptions(decl, catalog, listed)


def is_file_path(path, repo):
    """True for a plain path of a file from the repo top: no empty, "." or ".." part, no folder."""
    if not path.strip() or any(part in ("", ".", "..") for part in path.split("/")):
        return False
    if repo is None:
        return True
    try:
        return not (repo / path).is_dir()
    except OSError:
        return False


def check_exceptions(decl, catalog, listed):
    """Faults for the exceptions table."""
    exceptions = decl.get("exceptions", {})
    if not isinstance(exceptions, dict):
        return [f"{DECLARATION}: exceptions must be a table"]
    faults = []
    for rid, reason in exceptions.items():
        if not RULE_ID.match(rid):
            faults.append(f"{DECLARATION}: badly formed rule id {rid!r} in exceptions")
            continue
        if rid not in catalog:
            faults.append(f"{rid}: unknown rule")
            continue
        if not (isinstance(reason, str) and reason.strip()):
            faults.append(f"{rid}: exception needs a reason, as text")
        if not catalog[rid]["mandatory"]:
            faults.append(f"{rid}: exception for a rule that is not mandatory")
        if rid in listed:
            faults.append(f"{rid}: both listed in rules and excepted")
    return faults


# --- leftovers and the one tag ---------------------------------------------------------------


def entries(base):
    """The files and links under a folder, without following links; relative to the folder."""
    found = []
    for top, folders, files in os.walk(base):
        folders[:] = [f for f in folders if f != "__pycache__"]
        here = pathlib.Path(top)
        links = [f for f in folders if (here / f).is_symlink()]
        found += [here / name for name in files + links]
    return sorted(found)


# In 0.13.0 a leftover check script only warns, so a repo can move to this version first.
LEFTOVER_CHECK = (
    "prumo: warning: .prumo/check is left over; R18 runs the private tests, and the repo's suite"
    " belongs in its own CI; from 0.14.0 this is a fault"
)


def leftover_warnings(repo):
    """Warnings for a leftover of the old model that is not a fault yet."""
    return [LEFTOVER_CHECK] if os.path.lexists(repo / ".prumo" / "check") else []


def check_leftovers(repo):
    """Faults for copies left from the time repos held prumo's files."""
    faults = []
    copies = repo / "tests" / "prumo"
    if copies.is_symlink() or copies.is_file():
        faults.append("tests/prumo: leftover copy of prumo; remove it")
    elif copies.is_dir():
        faults += [
            f"{path.relative_to(repo).as_posix()}: leftover copy of prumo; remove it"
            for path in entries(copies)
        ]
    if (repo / "tests" / "architecture.toml").exists():
        faults.append("tests/architecture.toml: move its tables into .prumo.toml")
    private = repo / ".prumo" / "tests"
    if private.is_dir() and not private.is_symlink():
        faults += [
            f"{path.relative_to(repo).as_posix()}: leftover copy of a prumo rule; remove it"
            for path in entries(private)
            if LEFTOVER.fullmatch(path.name)
        ]
    return faults


def check_tags(repo, version):
    """Faults for prumo action refs in the workflows whose tag is not v<prumo version>."""
    want = f"v{version}"
    faults = []
    folder = repo / ".github" / "workflows"
    paths = sorted(folder.glob("*.yml")) + sorted(folder.glob("*.yaml")) if folder.is_dir() else []
    for path in paths:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        rel = path.relative_to(repo).as_posix()
        for number, line in enumerate(lines, 1):
            if line.lstrip().startswith("#"):
                continue
            for match in PRUMO_REF.finditer(line):
                if match.group(1) != want:
                    faults.append(
                        f"{rel}:{number}: {match.group(0)} must use {want}, the version of the "
                        "prumo that runs"
                    )
    return faults


# --- running the references ------------------------------------------------------------------


def adopted(decl, catalog, repo):
    """The ids of the adopted rules, in catalog order, and the excepted ones with the reason."""
    listed = set(decl.get("rules", []))
    exceptions = decl.get("exceptions", {})
    taken, excepted = [], {}
    for rid, rule in catalog.items():
        if rid in exceptions:
            excepted[rid] = exceptions[rid].strip()
        elif rule["mandatory"] or rid in listed:
            taken.append(rid)
        elif rule.get("checker") and (repo / "llms.txt").is_file():
            taken.append(rid)
    return taken, excepted


def scope_files(rule, language, release):
    """The references of a rule for a language in the scope: `files` in full scope, `release` in
    release scope; only the .py files named test_rNN_*, and none when the rule has no check for
    the language."""
    if language not in rule.get("languages", []):
        return []
    names = rule.get("release" if release else "files", [])
    return [name for name in names if RUNNABLE.fullmatch(pathlib.PurePath(name).name)]


def command(path):
    """The command that runs one reference file."""
    return [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-rs",
        "-p",
        "no:cacheprovider",
        "--import-mode=prepend",
        str(path),
    ]


def stop_group(proc):
    """Stop a reference and every process it started (they share its process group)."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        proc.kill()


def run_limited(cmd, env, timeout):
    """Run a command from the prumo tree; return (exit code, output lines).

    The exit code is None when the command ran longer than `timeout` seconds and was stopped.
    """
    with subprocess.Popen(
        cmd,
        cwd=PRUMO,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=True,
    ) as proc:
        try:
            out, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_group(proc)
            try:
                out, _ = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                out = ""
            return None, out.splitlines()
    return proc.returncode, out.splitlines()


def pytest_outcome(lines):
    """(outcome, skip reason) of a pytest run that exited 0: skip when none passed."""
    totals = next((ln for ln in reversed(lines) if PYTEST_TOTALS.fullmatch(ln.strip())), "")
    counts = {word: int(number) for number, word in PYTEST_COUNT.findall(totals)}
    if counts.get("passed", 0) or not counts.get("skipped", 0):
        return "pass", None
    reasons = [m.group(1).strip() for ln in lines if (m := PYTEST_SKIPPED.fullmatch(ln.strip()))]
    return "skip", "; ".join(dict.fromkeys(reasons)) or "all its tests skipped"


def run_reference(path, env, timeout):
    """Run one reference; return (outcome, skip reason, output lines of a failure)."""
    cmd = command(path)
    code, lines = run_limited(cmd, env, timeout)
    if code is None:
        return "fail", None, [*lines, f"{path.name}: timed out after {timeout:g} seconds"]
    if code != 0:
        return "fail", None, lines
    return (*pytest_outcome(lines), [])


def run_rule(rid, names, env, timeout):
    """Run the references of one rule; return (status line, failure output, passed)."""
    results, output = [], []
    for name in names:
        outcome, reason, lines = run_reference(PRUMO / "references" / name, env, timeout)
        results.append((pathlib.PurePath(name).stem, outcome, reason))
        output += lines
    outcomes = {outcome for _, outcome, _ in results}
    skipped = [(stem, reason) for stem, outcome, reason in results if outcome == "skip"]
    if outcomes == {"skip"}:
        if len(skipped) == 1:
            return f"{rid} skip: {skipped[0][1]}", [], True
        return f"{rid} skip: " + "; ".join(f"{s}: {r}" for s, r in skipped), [], True
    outcome = "fail" if "fail" in outcomes else "pass"
    line = f"{rid} {outcome}" + "".join(f"; {s} skip: {r}" for s, r in skipped)
    return line, output, outcome == "pass"


def child_env(repo, tag):
    """The environment of a reference: PRUMO_ROOT, and RELEASE_TAG only from --tag.

    Pytest loads no installed plugin: no reference needs one, and each one costs time. The pytest
    settings of the caller are left out: they are for the suite of the repo.
    """
    left_out = ("RELEASE_TAG", "PRUMO_ROOT", "PYTEST_ADDOPTS", "PYTEST_PLUGINS", LAUNCHED)
    env = {k: v for k, v in os.environ.items() if k not in left_out and k != CALLER_PATH}
    if CALLER_PATH in os.environ:
        env.pop("PYTHONPATH", None)
        if os.environ[CALLER_PATH]:
            env["PYTHONPATH"] = os.environ[CALLER_PATH]
    env["PRUMO_ROOT"] = str(repo)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    if tag is not None:
        env["RELEASE_TAG"] = tag
    return env


def git_answers(repo, limit):
    """True unless a git call of the file list hangs past `limit` seconds. Each rule reads the
    file list; a git that hangs would else cost the limit of every rule."""
    for args in (["rev-parse", "--show-toplevel"], ["ls-files", "--cached", "-z"]):
        try:
            code, _ = run_limited(["git", "-C", str(repo), *args], dict(os.environ), limit)
        except OSError:
            return True  # no git to run: the rules say that the folder is not a git work tree
        if code is None:
            return False
    return True


def run_checker(repo):
    """Run R17, the checker of llms.txt; print its status and faults; return True on pass."""
    faults = check_llms(repo)
    print(f"R17 {'fail' if faults else 'pass'}")
    for line in faults:
        print(line)
    if faults:
        print(hint("R17"))
    return not faults


def hint(rid):
    """The line after a failed rule: where the builder reads the rule, its reason and its fix."""
    return f"{rid}: see prumo rule {rid}"


def run_rules(repo, decl, catalog, release, tag, timeout):
    """Run the adopted rules in the scope, the checker last; return True when all pass."""
    language = decl["language"]
    env = child_env(repo, tag)
    taken, excepted = adopted(decl, catalog, repo)
    ok, checker = True, False
    for rid, rule in catalog.items():
        if rule.get("checker"):
            checker = checker or rid in taken
            continue
        names = scope_files(rule, language, release)
        if release and not names:
            continue
        if rid in excepted:
            print(f"{rid} skip: excepted: {excepted[rid]}")
            continue
        if rid not in taken:
            continue
        if not names:
            print(f"{rid} skip: prumo has no {language} check for it")
            continue
        if rid == TAG_RULE and tag is None:
            print(f"{rid} skip: no release tag (--tag)")
            continue
        line, output, passed = run_rule(rid, names, env, timeout)
        print(line)
        for item in output:
            print(f"    {item}")
        if not passed:
            print(hint(rid))
        ok = ok and passed
    if checker:
        ok = run_checker(repo) and ok
    return ok


# --- R17: llms.txt ---------------------------------------------------------------------------


def check_llms(repo):
    """Faults of R17: llms.txt follows the llms.txt format (llmstxt.org v2.1)."""
    try:
        lines = (repo / "llms.txt").read_text(encoding="utf-8").lstrip("\ufeff").splitlines()
    except (OSError, UnicodeDecodeError):
        return ["R17: llms.txt is missing or cannot be read"]
    first = next((n for n, line in enumerate(lines, 1) if line.strip()), None)
    if first is None:
        return ["R17: llms.txt is empty"]
    if not TITLE.fullmatch(lines[first - 1]):
        return [f"R17: llms.txt:{first} must start with '# Name'"]
    return check_body(repo, lines, first)


def check_body(repo, lines, first):
    """Faults for the lines after the title: headings, fences and strict items in H2 sections."""
    faults, fence, opened, in_section, text = [], None, 0, False, False
    for number, line in enumerate(lines[first:], first + 1):
        if fence or FENCE.match(line):
            opened = opened if fence else number
            fence = next_fence(fence, line)
            text = False
            continue
        if text and UNDERLINE.fullmatch(line):
            faults.append(f"R17: llms.txt:{number} use '# ' and '## ' headings, not underlines")
        elif H1.match(line):
            faults.append(f"R17: llms.txt:{number} has a second H1")
        elif H2.match(line):
            in_section = True
            faults += check_h2(line, number)
        elif in_section and LIST_ITEM.match(line):
            faults += check_item(repo, line, number)
        text = is_text(line)
    if fence:
        faults.append(f"R17: llms.txt:{opened} code fence is not closed")
    return faults


def is_text(line):
    """True for a paragraph line: an underline under it would make it a heading."""
    if not line.strip() or UNDERLINE.fullmatch(line):
        return False
    return not (HEADING.match(line) or LIST_ITEM.match(line) or QUOTE.match(line))


def check_h2(line, number):
    """Faults for one H2 heading: it must have text."""
    return [f"R17: llms.txt:{number} H2 heading has no text"] if EMPTY_H2.fullmatch(line) else []


def next_fence(fence, line):
    """The fence still open after this line, or None when the line closes it."""
    if fence is None:
        return FENCE.match(line).group(1)
    closing = rf" {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*"
    return None if re.fullmatch(closing, line) else fence


def check_item(repo, line, number):
    """Faults for one list item of an H2 section: only a top-level '- [name](url)' item."""
    match = ITEM.fullmatch(line.rstrip())
    if match is None:
        return [f"R17: llms.txt:{number} item must be '- [name](url)' with optional ': notes'"]
    return check_link(repo, match.group(1), number)


def check_link(repo, url, number):
    """Faults for one link of llms.txt: a relative target must exist inside the repo top."""
    if EXTERNAL.match(url):
        return []
    where = f"R17: llms.txt:{number} link {url}"
    target = urllib.parse.unquote(re.split(r"[?#]", url, maxsplit=1)[0])
    if target.startswith("/"):
        return [f"{where} must be a relative path"]
    try:
        path = (repo / target).resolve()
        inside = path.is_relative_to(repo.resolve())
        found = path.exists()
    except (OSError, ValueError, RuntimeError):
        return [f"{where} is not a usable path"]
    if not inside:
        return [f"{where} leaves the repo"]
    return [] if found else [f"{where} does not exist"]


# --- entry point -----------------------------------------------------------------------------


def parse_check(args):
    """Return (folder, release, tag) from the arguments of check, or None for a usage error."""
    folder, release, tag = None, False, None
    args = iter(args)
    for arg in args:
        if arg == "--release" and not release:
            release = True
        elif arg == "--tag" and tag is None:
            tag = next(args, None)
            if tag is None or tag.startswith("-") or not tag:
                return None
        elif not arg.startswith("-") and folder is None:
            folder = pathlib.Path(arg)
        else:
            return None
    folder = pathlib.Path(".") if folder is None else folder
    if not folder.is_dir():
        return None
    return folder.resolve(), release, tag


def parse_init(args):
    """Return (folder, language) from the arguments of init, or None for a usage error."""
    folder, language = None, None
    args = iter(args)
    for arg in args:
        if arg == "--language" and language is None:
            language = next(args, None)
            if language not in LANGUAGES:
                return None
        elif not arg.startswith("-") and folder is None:
            folder = pathlib.Path(arg)
        else:
            return None
    folder = pathlib.Path(".") if folder is None else folder
    if not folder.is_dir():
        return None
    return folder.resolve(), language


def parse_rule(args):
    """Return (rule id, folder) from the arguments of rule, or None for a usage error."""
    if not 1 <= len(args) <= 2 or not RULE_ID.fullmatch(args[0]):
        return None
    folder = pathlib.Path(args[1] if len(args) == 2 else ".")
    if not folder.is_dir():
        return None
    return args[0], folder.resolve()


def parse(argv):
    """Return (command, arguments of the command), or None for a usage error."""
    parsers = {"check": parse_check, "init": parse_init, "rule": parse_rule}
    if len(argv) < 2 or argv[1] not in parsers:
        return None
    parsed = parsers[argv[1]](argv[2:])
    return None if parsed is None else (argv[1], parsed)


def check(repo, release, tag):
    """Check and run the rules on a repo folder; print the lines; return the exit code."""
    version, catalog = load_catalog()
    if SEMVER.fullmatch(str(version)) is None:
        print(f"pyproject.toml: prumo version {version!r} is not MAJOR.MINOR.PATCH")
        return 1
    timeout = read_timeout()
    decl, faults = load_declaration(repo)
    if decl is not None:
        faults += check_declaration(decl, catalog, repo)
    if timeout is None:
        faults.append("PRUMO_TIMEOUT: must be a number of seconds above 0")
    git_timeout = read_timeout("PRUMO_GIT_TIMEOUT", GIT_TIMEOUT)
    if git_timeout is None:
        faults.append("PRUMO_GIT_TIMEOUT: must be a number of seconds above 0")
    stop = decl is None or bool(faults)
    faults += check_leftovers(repo)
    faults += check_tags(repo, version)
    for line in leftover_warnings(repo):
        print(line)
    for line in faults:
        print(line)
    if stop:
        return 1
    if not git_answers(repo, git_timeout):
        print(f"git: no answer within {git_timeout:g} seconds; no rule runs")
        return 1
    ok = not faults
    ok = run_rules(repo, decl, catalog, release, tag, timeout) and ok
    return 0 if ok else 1


def adopt(repo, language):
    """Adopt prumo in a repo folder: read what init needs and pass it; return the exit code."""
    from . import init  # only this command needs it; check runs without it

    version, catalog = load_catalog()
    if SEMVER.fullmatch(str(version)) is None:
        print(
            f"pyproject.toml: prumo version {version!r} is not MAJOR.MINOR.PATCH", file=sys.stderr
        )
        return 1
    decl, faults = load_declaration(repo)
    faults = [f for f in faults if not f.startswith(f"{DECLARATION}: missing")]
    if decl is not None:
        faults += check_declaration(decl, catalog, repo)
    faults += check_leftovers(repo)
    for line in leftover_warnings(repo):
        print(line, file=sys.stderr)
    return init.run(repo, language, version, decl, faults, PRUMO / TEMPLATES)


def rule(rid, root=PRUMO):
    """Print the title, Rule, Why and Fix of a rule from the RULES.md of a prumo tree; return the
    exit code. The launcher passes the tree of a tag, whose runner may have no rule command."""
    text = (root / RULES_MD).read_text(encoding="utf-8")
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    body = next((s for s in sections if s.startswith(rid + " ")), None)
    if body is None:
        print(f"prumo: {rid}: no such rule", file=sys.stderr)
        return 2
    lines = body.splitlines()
    print(lines[0])
    keep = False
    for line in lines[1:]:
        if FIELD.match(line):
            keep = line.startswith(RULE_FIELDS)
        elif not line.strip():
            keep = False
        if keep:
            print(line)
    return 0


def pinned_tag(repo):
    """The tag of prumo that the repo's caller pins, or None."""
    try:
        text = (repo / CALLER).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        for match in PRUMO_REF.finditer(line):
            tag = match.group(1)
            if tag.startswith("v") and SEMVER.fullmatch(tag[1:]):
                return tag
    return None


def own_tag():
    """The tag of the installed prumo, or None when no distribution is installed."""
    try:
        return "v" + importlib.metadata.version(DISTRIBUTION)
    except importlib.metadata.PackageNotFoundError:
        return None


def complete(tree):
    """True when a folder holds a whole prumo tree: catalog, version, rules and templates."""
    return (
        all((tree / name).is_file() for name in (*NEXT_TO, RULES_MD))
        and (tree / TEMPLATES).is_dir()
    )


def fetch(tag):
    """The prumo tree of a tag in the cache, fetched from the mirror once; None when it fails.

    The clone goes into a folder of its own and is then renamed into place. When another run put
    a whole tree there first, that tree is used.
    """
    cache = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache")
    target = cache / "prumo" / tag
    if complete(target):
        return target
    mirror = os.environ.get("PRUMO_MIRROR") or MIRROR
    part = target.with_name(f".{tag}.{os.getpid()}")
    reason = "the clone is not a whole prumo tree"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["git", "clone", "-q", "--depth", "1", "--branch", tag, mirror, str(part)]
        done = subprocess.run(cmd, check=False, capture_output=True, text=True)
        if done.returncode != 0:
            lines = done.stderr.strip().splitlines() or ["git failed"]
            reason = next((line for line in lines if line.startswith("fatal:")), lines[-1])
        elif complete(part):
            if not complete(target):
                shutil.rmtree(target, ignore_errors=True)
                with contextlib.suppress(OSError):
                    os.replace(part, target)
            if complete(target):
                return target
    except OSError as error:
        reason = error.strerror or str(error)
    finally:
        shutil.rmtree(part, ignore_errors=True)
    print(f"prumo: cannot fetch {tag} from {mirror}: {reason}", file=sys.stderr)
    return None


def launch(command, args):
    """Run the command with the prumo tree of the repo's tag; return the exit code.

    The installed package holds no rules: it reads the tag that the repo's caller pins (init takes
    its own version when there is none), fetches that tag of prumo once into the cache and runs it.
    """
    if command == "check":
        repo, release, tag = args
        argv = [
            "check",
            str(repo),
            *(["--release"] if release else []),
            *(["--tag", tag] * bool(tag)),
        ]
    elif command == "init":
        repo, language = args
        argv = ["init", str(repo), *(["--language", language] if language else [])]
    else:
        rid, repo = args
        argv = ["rule", rid, str(repo)]
    pinned = pinned_tag(repo) or (own_tag() if command == "init" else None)
    if pinned is None:
        print(
            f"prumo: {repo}: no rolfsimoes/prumo/check@vX.Y.Z in {CALLER}; pin the tag there, "
            "or run prumo from a prumo clone",
            file=sys.stderr,
        )
        return 2
    tree = fetch(pinned)
    if tree is None:
        return 2
    if command == "rule":
        return rule(args[0], tree)
    sys.stdout.flush()
    # The tree goes first on the path, so its own package runs even when the current folder is
    # not on the path (PYTHONSAFEPATH).
    path = os.pathsep.join(p for p in (str(tree), os.environ.get("PYTHONPATH", "")) if p)
    caller = os.environ.get("PYTHONPATH", "")
    env = {**os.environ, "PYTHONPATH": path, LAUNCHED: "1", CALLER_PATH: caller}
    cmd = [sys.executable, "-m", "prumo", *argv]
    return subprocess.run(cmd, check=False, cwd=tree, env=env).returncode


def main(argv):
    """Entry point: parse the arguments, run the command, return the exit code."""
    sys.stdout.reconfigure(line_buffering=True)
    parsed = parse(argv)
    if parsed is None:
        print(USAGE, file=sys.stderr)
        return 2
    command, args = parsed
    needed = [*NEXT_TO, {"init": TEMPLATES, "rule": RULES_MD}.get(command, NEXT_TO[0])]
    if not all((PRUMO / name).exists() for name in needed):
        if os.environ.get(LAUNCHED):
            print(f"prumo: {PRUMO} is not a whole prumo tree", file=sys.stderr)
            return 2
        return launch(command, args)
    if command == "rule":
        return rule(args[0])
    return check(*args) if command == "check" else adopt(*args)


def run():
    """The command `prumo` of the installed package."""
    sys.exit(main(sys.argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
