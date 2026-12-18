"""Adopt prumo in a repo: python3 -m prumo init DIR [--language LANGUAGE].

It writes the files a repo needs, only the ones that are missing: .prumo.toml, .prumo/check (from
templates/check-<language>) and .github/workflows/prumo.yml (from templates/prumo.yml, with the
tag of this prumo). It also adds a short marked section (templates/agents-section.md) to AGENTS.md,
so that an agent that opens the repo knows prumo is there. When AGENTS.md changes, it creates
CLAUDE.md with `@AGENTS.md` when that file is missing, and adds a link to AGENTS.md at the end of
llms.txt when that file exists.

It uses only local files: no network, no git change. It plans all, writes each new text to a file
next to its target, and only then puts these files in place, AGENTS.md last. An error while it plans
or writes leaves the repo as it was; after one while it puts them in place, a second run ends it. It
refuses a folder that is not the top of a git work tree, a language that is not clear, a
declaration or leftovers with faults, a section with a start marker and no end marker, and a target
that is read-only, a folder or a symbolic link, or has a link on its way. Only a CLAUDE.md that is a
link is fine: init never changes a CLAUDE.md that exists. __main__ reads the arguments, the version,
the declaration and its faults, and passes them.
"""

import contextlib
import os
import pathlib
import re
import sys

DECLARATION = ".prumo.toml"
CHECK = ".prumo/check"
CALLER = ".github/workflows/prumo.yml"
RELEASE_CHECK = ".github/workflows/check.yml"
AGENTS = "AGENTS.md"
CLAUDE = "CLAUDE.md"
LLMS = "llms.txt"
MARKER_START = b"<!-- prumo -->"
MARKER_END = b"<!-- /prumo -->"
FENCE = re.compile(rb" {0,3}(`{3,}(?=[^`]*$)|~{3,})(.*)")
INCLUDE = b"@AGENTS.md"
LLMS_LINK = re.compile(rb"\]\((\./)?AGENTS\.md(#[^)]*)?\)")
CALLS_PRUMO = b"rolfsimoes/prumo/check@"
LLMS_ITEM = b"- [AGENTS.md](AGENTS.md): how the repo is checked, and the rules for agents"
DOC = "https://github.com/rolfsimoes/prumo/blob/main/docs/adopt.md"
DECLARATION_TEXT = (
    f"# The rules of this repo for prumo: {DOC}\n"
    '# Optional rules such as "R01" go in `rules`.\n'
    'language = "{language}"\n'
    "rules = []\n"
)
# The files whose name tells the language, in the order they are tried.
LANGUAGE_FILES = (
    ("pyproject.toml", "python"),
    ("DESCRIPTION", "r"),
    ("package.json", "javascript"),
)
BASH_FILES = ("VERSION", "tests/run.sh")


class Refusal(Exception):
    """An error that stops init before any file is written; its lines are the message."""

    def __init__(self, *lines):
        super().__init__("\n".join(lines))
        self.lines = list(lines)


# --- language --------------------------------------------------------------------------------


def detect(repo):
    """The language from the files at the top of the repo, or a Refusal that asks for the option."""
    found = [(name, language) for name, language in LANGUAGE_FILES if (repo / name).is_file()]
    if len(found) == 1:
        return found[0][1]
    if not found:
        bash = [name for name in BASH_FILES if (repo / name).is_file()]
        if bash or any(path.is_file() for path in repo.glob("*.sh")):
            return "bash"
        raise Refusal(
            "no pyproject.toml, DESCRIPTION, package.json, VERSION, tests/run.sh or *.sh at the "
            "top: say the language with --language"
        )
    names = ", ".join(name for name, _ in found)
    raise Refusal(f"found {names} at the top: say the language with --language")


def choose_language(repo, option, declaration):
    """The language: from the declaration, else the option, else the files at the top."""
    if declaration is not None:
        language = declaration.get("language")
        if option is not None and option != language:
            raise Refusal(f"{DECLARATION} has language {language!r}, not {option!r}")
        return language
    return option or detect(repo)


# --- targets ---------------------------------------------------------------------------------


def check_target(repo, rel):
    """Refuse a target or a folder on its way that is a link, and a target that is a folder."""
    path = repo
    parts = pathlib.PurePosixPath(rel).parts
    for number, part in enumerate(parts, 1):
        path = path / part
        here = "/".join(parts[:number])
        if path.is_symlink():
            raise Refusal(f"{here}: is a symbolic link; init does not follow it")
        if number < len(parts) and path.exists() and not path.is_dir():
            raise Refusal(f"{here}: is not a folder")
    if path.exists() and not path.is_file():
        raise Refusal(f"{rel}: is not a file")


def check_writable(repo, rel):
    """Refuse a file that exists and is read-only."""
    if (repo / rel).exists() and not os.access(repo / rel, os.W_OK):
        raise Refusal(f"{rel}: is read-only")


def read(path):
    """The bytes of a file, or None when it is missing."""
    return path.read_bytes() if path.is_file() else None


def eol_of(data):
    """The line end of a file: CRLF when it has one, else LF."""
    return b"\r\n" if b"\r\n" in data else b"\n"


# --- AGENTS.md -------------------------------------------------------------------------------


def code_lines(lines):
    """The numbers of the lines in code blocks; a block with no end does not count."""
    inside, opened, fence = set(), 0, None
    for number, line in enumerate(lines):
        match = FENCE.fullmatch(line.rstrip())
        if match is None:
            continue
        mark, rest = match.groups()
        if fence is None:
            opened, fence = number, mark
        elif mark[:1] == fence[:1] and len(mark) >= len(fence) and not rest:
            inside.update(range(opened, number + 1))
            fence = None
    return inside


def find_section(data):
    """(start, end) of the marked section in the bytes, end after the end marker; or None.

    Markers in a code block are an example, not the section.
    """
    start, offset = None, 0
    lines = data.split(b"\n")
    code = code_lines(lines)
    for number, line in enumerate(lines):
        mark = b"" if number in code else line.strip()
        if start is None and mark == MARKER_START:
            start = offset
        elif start is not None and mark == MARKER_START:
            raise Refusal(
                f"{AGENTS}: has {MARKER_START.decode()} twice before {MARKER_END.decode()}"
            )
        elif start is not None and mark == MARKER_END:
            return start, offset + len(line.rstrip())
        offset += len(line) + 1
    if start is not None:
        raise Refusal(f"{AGENTS}: has {MARKER_START.decode()} and no {MARKER_END.decode()}")
    return None


def new_agents(data, section):
    """The new bytes of AGENTS.md: the section added, or replaced when it differs."""
    if data is None:
        return b"# Agent rules\n\n" + section + b"\n"
    eol = eol_of(data)
    wanted = section.replace(b"\n", eol)
    found = find_section(data)
    if found is not None:
        start, end = found
        return data[:start] + wanted + data[end:]
    if not data:
        return wanted + eol
    if not data.endswith(b"\n"):
        data += eol
    return data + eol + wanted + eol


def plan_agents(repo, section):
    """(old bytes, new bytes) of AGENTS.md."""
    check_target(repo, AGENTS)
    data = read(repo / AGENTS)
    new = new_agents(data, section)
    if new != data:
        check_writable(repo, AGENTS)
    return data, new


# --- CLAUDE.md and llms.txt ------------------------------------------------------------------


def plan_claude(repo):
    """(bytes to write or None, message lines) for CLAUDE.md when AGENTS.md changes."""
    path = repo / CLAUDE
    if path.is_symlink():
        if os.path.realpath(path) == os.path.realpath(repo / AGENTS):
            return None, []
    else:
        check_target(repo, CLAUDE)
    data = read(path)
    if data is None and not path.is_symlink():
        return b"@AGENTS.md\n", []
    if any(line.strip() == INCLUDE for line in (data or b"").split(b"\n")):
        return None, []
    return None, [f"{CLAUDE} has no {INCLUDE.decode()}: add it, as the first line"]


def plan_llms(repo):
    """The new bytes of llms.txt when it exists and has no link to AGENTS.md; else None."""
    check_target(repo, LLMS)
    data = read(repo / LLMS)
    if data is None or LLMS_LINK.search(data):
        return None
    check_writable(repo, LLMS)
    eol = eol_of(data)
    if data and not data.endswith(b"\n"):
        data += eol
    return data + eol + b"## For agents" + eol + eol + LLMS_ITEM + eol


# --- the plan --------------------------------------------------------------------------------


def plan_caller_note(repo):
    """A message line when the caller that exists does not call the prumo action."""
    data = read(repo / CALLER)
    if data is None or CALLS_PRUMO in data:
        return []
    return [f"{CALLER} does not call prumo: see templates/prumo.yml"]


def make(repo, language, version, templates):
    """The plan: a list of (path, bytes to write or None, mode), and the message lines."""
    for rel in (DECLARATION, CHECK, CALLER):
        check_target(repo, rel)
    section = (templates / "agents-section.md").read_bytes().rstrip(b"\n")
    text = DECLARATION_TEXT.format(language=language).encode()
    script = (templates / f"check-{language}").read_bytes()
    caller = (templates / "prumo.yml").read_bytes().replace(b"vX.Y.Z", f"v{version}".encode())
    plan = [
        (rel, None if (repo / rel).exists() else data, mode)
        for rel, data, mode in (
            (DECLARATION, text, None),
            (CHECK, script, 0o755),
            (CALLER, caller, None),
        )
    ]
    old, new = plan_agents(repo, section)
    notes = plan_caller_note(repo)
    plan.append((AGENTS, new if new != old else None, None))
    if new != old:
        claude, claude_notes = plan_claude(repo)
        notes += claude_notes
        plan.append((CLAUDE, claude, None))
        plan.append((LLMS, plan_llms(repo), None))
    return plan, notes


def word(repo, rel, data):
    """The status word of a target: wrote, updated or kept."""
    if data is None:
        return "kept"
    return "updated" if (repo / rel).exists() else "wrote"


def make_folders(folder, made):
    """Make a folder and the missing ones above it; add each to the list `made`."""
    if not folder.is_dir():
        make_folders(folder.parent, made)
        folder.mkdir()
        made.append(folder)


def stage(path, data, mode, made, staged):
    """Write the new bytes next to the target; add (new file, target) to the list `staged`."""
    make_folders(path.parent, made)
    new = path.with_name(f".{path.name}.prumo-init-{os.getpid()}")
    staged.append((new, path))
    with new.open("xb") as file:
        file.write(data)
    if mode is None and path.exists():
        mode = path.stat().st_mode & 0o7777
    if mode is not None:
        new.chmod(mode)


def undo(made, staged):
    """Remove the new files and the folders that this run made."""
    for new, _ in staged:
        new.unlink(missing_ok=True)
    for folder in reversed(made):
        with contextlib.suppress(OSError):  # another program put a file there meanwhile
            folder.rmdir()


def apply(repo, plan):
    """Write the plan; return the status lines. AGENTS.md comes last: a run with no change there
    does not look at CLAUDE.md and llms.txt, so a second run must find it still to do."""
    lines, made, staged, rel = [], [], [], None
    try:
        for rel, data, mode in plan:
            if data is None and rel in (CLAUDE, LLMS) and not (repo / rel).exists():
                continue
            lines.append(f"{word(repo, rel, data)} {rel}")
            if data is not None:
                stage(repo / rel, data, mode, made, staged)
        for new, path in sorted(staged, key=lambda pair: pair[1].name == AGENTS):
            rel = path.relative_to(repo).as_posix()
            os.replace(new, path)
    except BaseException as error:
        undo(made, staged)
        if isinstance(error, OSError):
            raise Refusal(f"{rel}: cannot be written: {error.strerror}") from error
        raise
    return lines


# --- entry point -----------------------------------------------------------------------------


def run(repo, option, version, declaration, faults, templates):
    """Adopt prumo in a repo; print the lines; return the exit code.

    repo is the resolved folder, option the --language value or None, declaration the parsed
    .prumo.toml or None, faults the faults of the declaration and of the leftovers.
    """
    try:
        if not os.path.lexists(repo / ".git"):
            raise Refusal(f"{repo}: not the top of a git work tree")
        if faults:
            raise Refusal(*faults)
        language = choose_language(repo, option, declaration)
        plan, notes = make(repo, language, version, templates)
        lines = apply(repo, plan)
    except Refusal as refusal:
        print("\n".join(refusal.lines), file=sys.stderr)
        return 1
    except OSError as error:
        print(f"{error.filename or repo}: {error.strerror}", file=sys.stderr)
        return 1
    print("\n".join(lines + notes))
    print(f"next: python3 -m prumo check {repo}")
    print(f"what a {language} repo needs to pass: {DOC}")
    if not os.path.lexists(repo / RELEASE_CHECK):
        print(f"a release also needs {RELEASE_CHECK}")
    return 0
