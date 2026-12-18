# prumo R08: a package names no agent file or fork workflow.
"""No file names the agent files or the fork workflows, so the package stands alone."""

from pathlib import Path

import pytest
from files import ROOT, declaration_or_empty, repo_files

pytestmark = pytest.mark.unit

# The names are built from parts, so this file does not hold them.
FORBIDDEN = [
    "AGENTS" + ".md",
    "CLAUDE" + ".md",
    "llms" + ".txt",
    "sync-fork" + ".yml",
    "upstream-pr" + ".yml",
    "mirror" + ".yml",
]
# Files that the public copy leaves out and that name the files above: the fork flow files
# and everything under .prumo/ (see R18).
FLOW_FILES = {".github/dependabot.yml"}


def excepted_reason():
    """A repo that names the agent files on purpose excepts R08 with a reason; the skip shows it."""
    table = declaration_or_empty().get("exceptions", {})
    reason = table.get("R08") if isinstance(table, dict) else None
    return reason.strip() if isinstance(reason, str) else ""


def test_no_file_names_the_agent_files_or_the_fork_workflows():
    reason = excepted_reason()
    if reason:
        pytest.skip(f"R08 excepted: {reason}")
    me = Path(__file__)
    found = []
    for path in repo_files("R08"):
        if path.resolve() == me.resolve() or path.name in FORBIDDEN:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel in FLOW_FILES or rel.startswith(".prumo/"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name in FORBIDDEN:
            if name in text:
                found.append(f"{rel}: {name}")
    assert found == [], "\n".join(found)
