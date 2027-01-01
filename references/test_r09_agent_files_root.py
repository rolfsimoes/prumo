# prumo R09: the agent files sit only at the repo top.
"""The agent files exist only at the repo top, so every agent reads the same ones."""

import pytest
from files import AGENT_FILES, ROOT, repo_files

pytestmark = pytest.mark.unit

RULE = "R09"


def faults():
    """One line for each agent file below the repo top."""
    for path in repo_files(RULE):
        rel = path.relative_to(ROOT).as_posix()
        if path.name in AGENT_FILES and "/" in rel:
            yield f"{RULE}: {rel}"


def test_the_agent_files_sit_only_at_the_top():
    try:
        found = list(faults())
    except RuntimeError as error:
        found = [str(error)]
    if found:
        pytest.fail("\n".join(found), pytrace=False)
