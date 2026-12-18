# prumo R18: llms.txt links every code file except __init__.py.
"""Every .py file of the import packages is linked in llms.txt as `](path)`.

The check reads Python code only. In a repo of another language it skips and says why.
"""

import pytest
from files import ROOT, language


def code_files():
    """Paths of the .py files in top-level folders that have an __init__.py, except tests."""
    found = []
    for folder in sorted(ROOT.iterdir()):
        if folder.name == "tests" or not (folder / "__init__.py").is_file():
            continue
        found += [
            p.relative_to(ROOT).as_posix()
            for p in sorted(folder.rglob("*.py"))
            if p.name != "__init__.py"
        ]
    return found


def test_llms_txt_links_every_code_file():
    if language() != "python":
        pytest.skip(f"R18: llms.txt coverage reads Python code only; the language is {language()}")
    path = ROOT / "llms.txt"
    assert path.is_file(), "llms.txt is missing"
    text = path.read_text(encoding="utf-8")
    missing = [rel for rel in code_files() if f"]({rel})" not in text]
    assert missing == [], f"not linked in llms.txt: {missing}"
