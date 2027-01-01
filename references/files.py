# prumo R01 R02 R03 R06 R07 R08 R09 R10 R15 R16 R18 R19 R20: the repo top, declaration and files.
"""The facts every prumo check shares: the repo top, its declaration and its file list.

ROOT is the repo top: PRUMO_ROOT, or the folder above this file. The declaration is .prumo.toml at
the repo top; this file is the one place that reads it.

The list is what git knows: tracked files and files not ignored. Cache, environment, build
and metadata folders are skipped. The package root must be the top of a git work tree. When it
is not, or when git fails, the list raises an error that says so.
"""

import os
import pathlib
import subprocess
import tomllib

ROOT = pathlib.Path(os.environ.get("PRUMO_ROOT") or pathlib.Path(__file__).parents[1]).resolve()
DECLARATION = ".prumo.toml"
# The version file of a Python repo.
PYPROJECT = "pyproject.toml"
# The language of a repo whose declaration is missing, cannot be read or names no language.
DEFAULT_LANGUAGE = "python"
# The agent files; the names are built from parts, so this file does not hold them.
AGENT_FILES = ("AGENTS" + ".md", "CLAUDE" + ".md", "llms" + ".txt")
SKIPPED_FOLDERS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".tox",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "build",
    "dist",
}


class DeclarationError(AssertionError):
    """The declaration is missing or is not valid TOML."""


def declaration(rule):
    """The declaration as a table; raises DeclarationError, named by the rule, when it is wrong."""
    path = ROOT / DECLARATION
    if not path.is_file():
        raise DeclarationError(f"{rule}: {DECLARATION} is missing")
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise DeclarationError(f"{rule}: {DECLARATION} cannot be read: {error}") from error


def declaration_or_empty():
    """The declaration as a table; an empty table when it is missing or cannot be read."""
    try:
        return declaration("files")
    except DeclarationError:
        return {}


def private_files():
    """The paths in the declaration's `private`: files the public copy leaves out.

    Besides these, the public copy leaves out the agent files and .prumo/. Entries that are not
    text are left out; the runner reports them as a declaration fault.
    """
    value = declaration_or_empty().get("private", [])
    if not isinstance(value, list):
        return []
    return [path for path in value if isinstance(path, str)]


def language():
    """The language that the declaration names; DEFAULT_LANGUAGE when there is none."""
    value = declaration_or_empty().get("language")
    return value if isinstance(value, str) else DEFAULT_LANGUAGE


def python_version(text=None):
    """The [project] version of a pyproject.toml text; None when there is no such text version.

    Without a text, the file at the repo top is read; a missing file raises OSError.
    """
    if text is None:
        text = (ROOT / PYPROJECT).read_text(encoding="utf-8")
    try:
        project = tomllib.loads(text).get("project")
    except tomllib.TOMLDecodeError:
        return None
    version = project.get("version") if isinstance(project, dict) else None
    return version if isinstance(version, str) and version else None


def _git(*args):
    """The output of a git command run in ROOT, as bytes; None when git fails."""
    try:
        done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def _git_names(rule):
    """Names from git ls-files; raises when ROOT is not the top of a git work tree."""
    message = f"{rule}: not a git work tree: {ROOT}"
    top = _git("rev-parse", "--show-toplevel")
    if top is None:
        raise RuntimeError(message)
    try:
        is_top = pathlib.Path(os.fsdecode(top.strip())).resolve() == ROOT
    except (OSError, ValueError):
        is_top = False
    listing = _git("ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if not is_top or listing is None:
        raise RuntimeError(message)
    return [os.fsdecode(name) for name in listing.split(b"\0") if name]


def _skipped(path):
    parts = path.relative_to(ROOT).parts
    return bool(SKIPPED_FOLDERS & set(parts)) or any(p.endswith(".egg-info") for p in parts)


def repo_files(rule):
    """The paths of the repository files. The rule id is required; the error names it."""
    paths = (ROOT / name for name in _git_names(rule))
    return [path for path in paths if path.is_file() and not _skipped(path)]


def text_lines(rule):
    """Yield (where, line) for each line of each text file; where is "path:number"."""
    for path in repo_files(rule):
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data:
            continue
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            yield f"{path.relative_to(ROOT).as_posix()}:{number}", line
