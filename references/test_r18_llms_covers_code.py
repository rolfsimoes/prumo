# prumo R18: llms.txt links every code file except __init__.py.
"""Every code file is linked in llms.txt as `](path)`.

Python: the .py files of the import packages. Bash: the files under the `code` folders.
JavaScript: the .js, .mjs and .cjs files under the `code` folders. R: the files R/*.R.
"""

import architecture as arch
import pytest
from files import ROOT, language


def python_files():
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


def r_code_files():
    """Paths of the R/*.R files (R/*.r too)."""
    folder = ROOT / "R"
    if not folder.is_dir():
        return []
    return [
        f"R/{p.name}" for p in sorted(folder.iterdir()) if p.is_file() and p.suffix in (".R", ".r")
    ]


def code_files():
    """Paths of the code files of the repo, by its language."""
    lang = language()
    if lang in ("bash", "javascript"):
        if "code" not in arch.load_shell_table("R18"):
            pytest.skip("llms.txt coverage needs the key code in .prumo.toml")
        table = arch.load_shell_table("R18", lists=("code",))
        if lang == "bash":
            return arch.code_files(table)
        return sorted(set(arch.js_modules(table).values()))
    if lang == "r":
        return r_code_files()
    return python_files()


@arch.clean_faults
def test_llms_txt_links_every_code_file():
    path = ROOT / "llms.txt"
    assert path.is_file(), "llms.txt is missing"
    text = path.read_text(encoding="utf-8")
    missing = [rel for rel in code_files() if f"]({rel})" not in text]
    assert missing == [], f"not linked in llms.txt: {missing}"
