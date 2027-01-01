# prumo R10: the code passes the lint and format tools of its language.
"""The code passes the lint and format tools of the language that .prumo.toml declares.

- python: `ruff check` and `ruff format --check`, with the settings of the repo.
- bash: `bash -n` on each shell file of the shared file list (files.py), then one
  `shellcheck -f gcc` on all of them, at the repo top, so shellcheck reads the settings file of
  the repo and follows source between the files.
- javascript: `eslint .` and `prettier --check .` from node_modules/.bin, at the repo top.
- r: pkgload loads the package, so lintr sees its internal functions; then lintr lints it with
  the .lintr file of the repo.

A tool that is missing fails the check.
"""

import importlib
import os
import re
import shutil
import subprocess
import sys

import pytest
from files import ROOT, language, repo_files

pytestmark = pytest.mark.unit

RULE = "R10"
# A first line that starts a bash or sh script.
SHEBANG = re.compile(
    rb"^#!\s*(/\S*/)?(env\s+(-S\s+)?)?(ba)?sh(\s|$)",
    re.ASCII,
)
# The R code of the check: it gets the repo top as its argument.
R_CHECK = r"""
root <- normalizePath(commandArgs(TRUE)[1])
if (!requireNamespace("lintr", quietly = TRUE)) {
  writeLines("R10: lintr is required and was not found", con = stderr())
  quit(save = "no", status = 1L)
}
if (!requireNamespace("pkgload", quietly = TRUE)) {
  writeLines("R10: pkgload is required and was not found", con = stderr())
  quit(save = "no", status = 1L)
}
lint_line <- function(lint) {
  name <- normalizePath(lint$filename, mustWork = FALSE)
  if (startsWith(name, paste0(root, "/"))) name <- substring(name, nchar(root) + 2L)
  text <- gsub("[\r\n]+", " ", lint$message)
  sprintf("R10: %s:%d: %s: %s", name, as.integer(lint$line_number), lint$linter, text)
}
loaded <- tryCatch(
  {
    suppressMessages(suppressWarnings(
      pkgload::load_all(root, quiet = TRUE, helpers = FALSE, export_all = FALSE)
    ))
    TRUE
  },
  error = function(e) {
    text <- gsub("[\r\n]+", " ", conditionMessage(e))
    writeLines(sprintf("R10: the package does not load: %s", text), con = stderr())
    FALSE
  }
)
if (!loaded) quit(save = "no", status = 1L)
lints <- lintr::lint_package(root)
if (length(lints) > 0L) {
  writeLines(vapply(lints, lint_line, character(1), USE.NAMES = FALSE), con = stderr())
  quit(save = "no", status = 1L)
}
"""


def run(command):
    """Run a command at the repo top; return the exit code and the output, both streams."""
    done = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, errors="replace", check=False
    )
    return done.returncode, (done.stdout + done.stderr).rstrip("\n")


def finding(lines, title, output):
    """Add a failed tool and its output to the lines, each line with the rule id."""
    lines.append(f"{RULE}: {title}")
    lines += [f"{RULE}: {line}" for line in output.split("\n")]


# --- python --------------------------------------------------------------------------------------


def ruff_command():
    """How to run ruff: the module of this Python, else the ruff on PATH, else None.

    A prumo installed in its own environment (pipx) has no ruff module; the builder's ruff is
    then a command, as the lint tools of the other languages are.
    """
    try:
        importlib.import_module("ruff")
    except ImportError as error:
        found = shutil.which("ruff")
        return ([found], None) if found else (None, error)
    return [sys.executable, "-m", "ruff"], None


def python_lines():
    command, error = ruff_command()
    if command is None:
        return [f"{RULE}: ruff is required and cannot be imported or found on PATH: {error}"]
    lines = []
    for arguments in (["check", "."], ["format", "--check", "."]):
        code, output = run([*command, *arguments])
        if code != 0:
            finding(lines, f"ruff {' '.join(arguments)}: failed", output)
    return lines


# --- bash ----------------------------------------------------------------------------------------


def is_shell_file(rel):
    """A file named *.sh or *.bash, or one whose first line is a bash or sh shebang."""
    if rel.endswith((".sh", ".bash")):
        return True
    try:
        with open(ROOT / rel, "rb") as handle:
            first = handle.readline().rstrip(b"\n").replace(b"\0", b"")
    except OSError:
        return False
    return SHEBANG.match(first) is not None


def bash_lines():
    try:
        files = [path.relative_to(ROOT).as_posix() for path in repo_files(RULE)]
    except RuntimeError as error:
        return [str(error)]
    if shutil.which("shellcheck") is None:
        return [f"{RULE}: shellcheck is required and was not found"]
    lines = []
    shell = [rel for rel in files if is_shell_file(rel)]
    for rel in shell:
        code, output = run(["bash", "-n", "--", rel])
        if code != 0:
            finding(lines, f"{rel}: bash -n failed", output)
    if shell:
        code, output = run(["shellcheck", "-f", "gcc", "--", *shell])
        if code != 0:
            finding(lines, "shellcheck: failed", output)
    return lines


# --- javascript ----------------------------------------------------------------------------------


def javascript_lines():
    lines = []
    for name, arguments in (("eslint", ["."]), ("prettier", ["--check", "."])):
        tool = ROOT / "node_modules" / ".bin" / name
        if not (tool.is_file() and os.access(tool, os.X_OK)):
            lines.append(f"{RULE}: {name} is required and was not found")
            continue
        try:
            code, output = run([str(tool), *arguments])
        except OSError:
            lines.append(f"{RULE}: {name} is required and was not found")
            continue
        if code != 0:
            finding(lines, f"{name} {' '.join(arguments)}: failed", output)
    return lines


# --- r -------------------------------------------------------------------------------------------


def r_lines():
    if shutil.which("Rscript") is None:
        return [f"{RULE}: Rscript is required and was not found"]
    code, output = run(["Rscript", "-e", R_CHECK, str(ROOT)])
    if code == 0:
        return []
    return output.split("\n") if output else [f"{RULE}: Rscript failed with exit code {code}"]


CHECKS = {
    "python": python_lines,
    "bash": bash_lines,
    "javascript": javascript_lines,
    "r": r_lines,
}


def test_the_code_passes_the_lint_and_format_tools():
    check = CHECKS.get(language())
    if check is None:
        pytest.fail(f"{RULE}: no lint tools for language {language()!r}", pytrace=False)
    lines = check()
    if lines:
        pytest.fail("\n".join(lines), pytrace=False)
