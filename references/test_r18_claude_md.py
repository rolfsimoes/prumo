# prumo R18: CLAUDE.md holds only the line @AGENTS.md.
"""CLAUDE.md at the top of the repo holds exactly `@AGENTS.md`."""

from files import ROOT


def test_claude_md_is_only_the_agents_import():
    path = ROOT / "CLAUDE.md"
    assert path.is_file(), "CLAUDE.md is missing"
    text = path.read_text(encoding="utf-8")
    assert text in ("@AGENTS.md", "@AGENTS.md\n")
