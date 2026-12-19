# prumo R19: a public file says the rule and its reason, not who decided.
"""No public file says who decided, asked for or approved something.

A reader cannot ask that person, and the sentence ages; the rule and its reason stay true. The
check looks for the decision and not for a word: a module that owns a dependency is no fault. It
reads the files that the public mirror of a repo keeps.
"""

import re

import pytest
from files import ROOT, repo_files

pytestmark = pytest.mark.unit

RULE = "R19"
# What the public mirror leaves out: these names in any folder, these files, the top folder .prumo/.
PRIVATE_NAMES = {"AGENTS.md", "CLAUDE.md", "llms.txt"}
PRIVATE_FILES = {
    ".github/dependabot.yml",
    ".github/workflows/sync-fork.yml",
    ".github/workflows/upstream-pr.yml",
    ".github/workflows/mirror.yml",
    ".github/workflows/prumo.yml",
}
ROLE = r"(?:product\s+owner|project\s+lead|owner|maintainer)"
DECIDES = (
    r"(?:decided|asked|chose|chosen|wants?|wanted|approved|said|says|prefers|preferred|rejected"
    r"|refused|requested|insisted|agreed)"
)
NOUN = r"(?:decision|request|wish|wishe|preference|choice)s?"
DECISION = re.compile(
    "|".join(
        (
            rf"\b(?:the|our)\s+{ROLE}s?\s+(?:(?:has|have|had)\s+)?{DECIDES}\b",
            r"\b(?:decided|asked\s+for|chosen|approved|refused|requested|rejected|wanted)"
            rf"\s+by\s+(?:the|our)\s+{ROLE}s?\b",
            rf"\b{ROLE}(?:['\u2019]s|s['\u2019])?\s+{NOUN}\b",
            rf"\b{NOUN}\s+of\s+(?:the|our)\s+{ROLE}s?\b",
            rf"\b(?:the|our)\s+{ROLE}s?,?\s+\(?\d{{4}}-\d\d-\d\d\b",
            r"\bas\s+the\s+user\s+(?:asked|requested|decided|wanted)\b",
        )
    ),
    re.IGNORECASE,
)


def is_public(rel):
    """True when the public mirror keeps the file at this path."""
    name = rel.rsplit("/", 1)[-1]
    return not (name in PRIVATE_NAMES or rel in PRIVATE_FILES or rel.startswith(".prumo/"))


def text_of(path):
    """The text of a file; None when it is binary, not UTF-8 or cannot be read."""
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return None if "\0" in text else text


def faults():
    """One line for each place that says who decided."""
    for path in repo_files(RULE):
        rel = path.relative_to(ROOT).as_posix()
        text = text_of(path) if is_public(rel) else None
        for match in DECISION.finditer(text or ""):
            line = text.count("\n", 0, match.start()) + 1
            words = " ".join(match.group().split())
            yield f'{RULE}: {rel}:{line}: "{words}": say the rule and its reason, not who decided'


def test_no_public_file_says_who_decided():
    try:
        found = list(faults())
    except RuntimeError as error:
        found = [str(error)]
    if found:
        pytest.fail("\n".join(found), pytrace=False)
