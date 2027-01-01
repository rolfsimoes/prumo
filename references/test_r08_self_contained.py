# prumo R08: a package names no agent file and no private file.
"""No public file names the agent files or the private files, so the package stands alone.

The private files are the paths in the declaration's `private`: the public copy leaves them out,
with the agent files and everything under .prumo/ (see R18). These files are not read, and
neither is the declaration, which lists them.
"""

import re
from pathlib import Path

import pytest
from files import AGENT_FILES, DECLARATION, ROOT, declaration_or_empty, private_files, repo_files

pytestmark = pytest.mark.unit


def excepted_reason():
    """A repo that names the agent files on purpose excepts R08 with a reason; the skip shows it."""
    table = declaration_or_empty().get("exceptions", {})
    reason = table.get("R08") if isinstance(table, dict) else None
    return reason.strip() if isinstance(reason, str) else ""


def mentions(text, name):
    """True when the text names the file: no letter, digit, `_` or `-` touches the name, and no
    dot before it or a dot and a letter after it. A name with no dot counts only after a `/`."""
    before = r"(?<![\w.-])" if "." in name else r"(?<=/)"
    return re.search(before + re.escape(name) + r"(?![\w-])(?!\.\w)", text) is not None


def test_no_file_names_the_agent_files_or_the_private_files():
    reason = excepted_reason()
    if reason:
        pytest.skip(f"R08 excepted: {reason}")
    if "private" not in declaration_or_empty():
        # In 0.13.0 a repo that has not listed its private files yet is not failed on them.
        pytest.skip("declare private in .prumo.toml; from 0.14.0 this skip ends")
    private = set(private_files())
    forbidden = list(AGENT_FILES)
    names = {rel.rsplit("/", 1)[-1] for rel in private} - {""}
    forbidden += sorted(names - set(forbidden))
    me = Path(__file__)
    found = []
    for path in repo_files("R08"):
        if path.resolve() == me.resolve() or path.name in AGENT_FILES:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel in private or rel == DECLARATION or rel.startswith(".prumo/"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name in forbidden:
            if mentions(text, name):
                found.append(f"{rel}: {name}")
    assert found == [], "\n".join(found)
