"""Tests for the references, run on sample Python packages inside temporary folders."""

import json
import re
import shutil
import sys

import pytest

from tests.helpers import (
    REFERENCES,
    ROOT,
    git,
    make_bash_repo,
    make_js_repo,
    make_package,
    make_r_repo,
    reference_env,
    run_group,
    run_ok,
    run_ref,
    write,
)
from tests.test_shared_references import IP


def test_a_python_reference_runs_from_any_folder_and_reads_the_sample(tmp_path):
    pkg = make_package(tmp_path, "git", {"docs/a.txt": f"value {IP} here\n"})
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    cmd.append(str(REFERENCES / "test_r07_no_site_data.py"))
    code, out, err = run_group(cmd, cwd=elsewhere, env=reference_env(pkg))
    out += err
    assert code == 1, out
    assert "docs/a.txt:1" in out


def test_every_reference_is_run_by_its_own_name_from_the_prumo_tree():
    names = sorted(p.name for p in (ROOT / "references").glob("test_r*.py"))
    assert names, "references/ holds no reference"
    assert not (ROOT / "references" / "__init__.py").exists()


@pytest.mark.parametrize("folder", ["python", "bash", "javascript", "r"])
def test_there_is_no_folder_per_language(folder):
    assert not (ROOT / folder).exists(), f"{folder}/ is gone: the references sit in references/"


# --- the file list comes from git only ----------------------------------------------------------

# One sample tree for the file list. A folder that .gitignore names is not listed, with git.
LIST_TREE = {
    "src/keep.txt": "keep\n",
    "tmp/leak.txt": f"{IP}\n",
    "src/tmp/leak.txt": f"{IP}\n",
    "debug.log": "x\n",
    "node_modules/m.txt": "x\n",
}
IGNORED = {"tmp/leak.txt", "src/tmp/leak.txt", "debug.log"}
# The cache and metadata folders stay left out of the git list.
SKIPPED = {"node_modules/m.txt"}


def list_repo(tmp_path, mode, gitignore=None):
    """A sample repo with the tree above, in a git work tree or a plain one.

    It holds no reference: the file list (references/files.py) runs from the prumo tree and reads
    the sample through PRUMO_ROOT.
    """
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    for rel, text in LIST_TREE.items():
        write(repo, rel, text)
    if gitignore is not None:
        write(repo, ".gitignore", gitignore)
    if mode == "git":
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "init")
    return repo


def py_listing(repo):
    """The files the Python list holds for the repo, as sorted relative paths."""
    code = (
        "import runpy, sys; m = runpy.run_path(sys.argv[1]); root = m['ROOT'];"
        " print('\\n'.join(sorted(p.relative_to(root).as_posix() for p in m['repo_files']('R07'))))"
    )
    cmd = [sys.executable, "-I", "-c", code, str(REFERENCES / "files.py")]
    return run_ok(cmd, cwd=repo, env=reference_env(repo)).splitlines()


def test_list_with_git_is_what_git_gives(tmp_path):
    repo = list_repo(tmp_path, "git", "tmp/\n*.log\n")
    write(repo, "src/tmp/new.txt", f"{IP}\n")
    write(repo, "src/new.txt", "new\n")
    listing = py_listing(repo)
    assert "src/keep.txt" in listing
    assert "src/new.txt" in listing
    assert not IGNORED & set(listing)
    assert "src/tmp/new.txt" not in listing
    assert not SKIPPED & set(listing)


@pytest.mark.parametrize("function", ["repo_files", "text_lines"])
def test_the_python_list_needs_a_rule_id(tmp_path, function):
    repo = list_repo(tmp_path, "git")
    code = f"import runpy, sys; m = runpy.run_path(sys.argv[1]); m['{function}']()"
    cmd = [sys.executable, "-I", "-c", code, str(REFERENCES / "files.py")]
    code, _, err = run_group(cmd, cwd=repo, env=reference_env(repo))
    assert code == 1
    assert "TypeError" in err


def private_package(tmp_path, mode, extra=None):
    """A sample package for the R18 references; they run from the prumo tree."""
    return make_package(tmp_path, mode, extra)


LLMS = "# pkg\n\n## Code\n\n- [a](mypkg/a.py): a\n- [b](mypkg/sub/b.py): b\n"
CODE = {
    "mypkg/__init__.py": "",
    "mypkg/a.py": "x = 1\n",
    "mypkg/sub/b.py": "y = 2\n",
}


def test_llms_covers_code_passes(tmp_path):
    pkg = private_package(tmp_path, "git", {**CODE, "llms.txt": LLMS})
    code, out = run_ref(pkg, "test_r18_llms_covers_code.py")
    assert code == 0, out
    assert "passed" in out


def test_llms_covers_code_names_the_missing_file(tmp_path):
    llms = "# pkg\n\n## Code\n\n- [a](mypkg/a.py): a\n"
    pkg = private_package(tmp_path, "git", {**CODE, "llms.txt": llms})
    code, out = run_ref(pkg, "test_r18_llms_covers_code.py")
    assert code == 1, out
    assert "mypkg/sub/b.py" in out


def test_llms_covers_code_ignores_tests_and_plain_folders(tmp_path):
    extra = {**CODE, "llms.txt": LLMS, "tools/script.py": "z = 3\n", "tests/test_q.py": "\n"}
    pkg = private_package(tmp_path, "git", extra)
    code, out = run_ref(pkg, "test_r18_llms_covers_code.py")
    assert code == 0, out


def test_llms_covers_code_without_llms_fails(tmp_path):
    pkg = private_package(tmp_path, "git", CODE)
    code, out = run_ref(pkg, "test_r18_llms_covers_code.py")
    assert code == 1, out


def test_lint_clean_tree_passes(tmp_path):
    pkg = make_package(tmp_path, "git", {"pkg_mod.py": "x = 1\n"})
    code, out = run_ref(pkg, "test_r10_lint.py")
    assert code == 0, out


def test_lint_format_violation_fails(tmp_path):
    pkg = make_package(tmp_path, "git", {"pkg_mod.py": "x   =   1\n"})
    code, out = run_ref(pkg, "test_r10_lint.py")
    assert code == 1, out
    assert "failed" in out


def test_release_tag_message_shows_the_expected_tag(tmp_path):
    pkg = make_package(tmp_path, "git")
    code, out = run_ref(pkg, "test_r15_release_tag.py", tag="v0.2.0")
    assert code == 1, out
    assert "does not match version v0.1.0" in out
    assert "v'0.1.0'" not in out


def test_release_tag_skips_without_tag(tmp_path):
    pkg = make_package(tmp_path, "git")
    code, out = run_ref(pkg, "test_r15_release_tag.py")
    assert code == 0, out
    assert "skipped" in out


def test_release_tag_matching_passes(tmp_path):
    pkg = make_package(tmp_path, "git")
    code, out = run_ref(pkg, "test_r15_release_tag.py", tag="v0.1.0")
    assert code == 0, out
    assert "passed" in out
    assert "skipped" not in out


def test_release_tag_other_version_fails(tmp_path):
    pkg = make_package(tmp_path, "git")
    code, out = run_ref(pkg, "test_r15_release_tag.py", tag="v0.2.0")
    assert code == 1, out
    assert "failed" in out


def semver_package(tmp_path, project):
    """A sample package with a pyproject.toml of the given text."""
    pkg = make_package(tmp_path, "git")
    write(pkg, "pyproject.toml", project)
    return pkg


@pytest.mark.parametrize("ver", ["0.1.0", "10.2.3", "1.0.0"])
def test_semver_valid_version_passes(tmp_path, ver):
    pkg = semver_package(tmp_path, f'[project]\nname = "pkg"\nversion = "{ver}"\n')
    code, out = run_ref(pkg, "test_r16_semver.py")
    assert code == 0, out
    assert "passed" in out


@pytest.mark.parametrize("ver", ["1.0", "01.2.3", "1.2.3-rc1", "v1.2.3", ""])
def test_semver_bad_version_fails(tmp_path, ver):
    pkg = semver_package(tmp_path, f'[project]\nname = "pkg"\nversion = "{ver}"\n')
    code, out = run_ref(pkg, "test_r16_semver.py")
    assert code == 1, out
    assert "failed" in out


def test_semver_missing_version_fails(tmp_path):
    pkg = semver_package(tmp_path, '[project]\nname = "pkg"\n')
    code, out = run_ref(pkg, "test_r16_semver.py")
    assert code == 1, out
    assert "failed" in out


SKIP = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv")


def test_prumo_has_no_site_data(tmp_path):
    pkg = tmp_path / "pkg"
    shutil.copytree(ROOT, pkg, ignore=SKIP)
    git(pkg, "init", "-q")
    code, out = run_ref(pkg, "test_r07_no_site_data.py")
    assert code == 0, out
    assert "3 passed" in out


# The architecture references (R01, R02, R03, R06), run in a sample package named mypkg.
ARCH_RULES = ["R01", "R02", "R03", "R06"]
ARCH_TESTS = {
    "R01": "test_r01_owners.py",
    "R02": "test_r02_private_names.py",
    "R03": "test_r03_imports.py",
    "R06": "test_r06_restricted.py",
}
BASE_MODULES = {
    "__init__": "",
    "transport": "import socket\nimport ssl\n\n\ndef connect():\n    return socket, ssl\n",
    "http": "import json\n\nfrom . import transport\n\n\ndef get():\n    return json, transport\n",
    "cli": "import argparse\n\nfrom .http import get\n\n\ndef main():\n    return argparse, get\n",
}
BASE_RESTRICTED = {
    "os.system": [],
    "os.fork": [],
    "os.popen": [],
    "os.exec*": [],
    "os.spawn*": [],
}
BASE_TABLE = {
    "package": "mypkg",
    "pure": ["json"],
    "owners": {"socket": "transport", "ssl": "transport", "argparse": "cli"},
    "imports": {"__init__": [], "transport": [], "http": ["transport"], "cli": ["http"]},
    "restricted": BASE_RESTRICTED,
    "packages": None,
}


def quote(value):
    return json.dumps(value)


def toml_value(value):
    if isinstance(value, str):
        return quote(value)
    return "[" + ", ".join(quote(item) for item in value) + "]"


def arch_toml(omit=(), packages=None, **table):
    """The text of a .prumo.toml; omit lists the keys left out."""
    data = {**BASE_TABLE, **table, "packages": packages}
    lines = ['language = "python"']
    for key in ("package", "pure"):
        if key not in omit:
            lines.append(f"{key} = {toml_value(data[key])}")
    for key in ("owners", "imports", "restricted"):
        if key in omit:
            continue
        lines.append(f"[{key}]")
        lines += [f"{quote(name)} = {toml_value(row)}" for name, row in data[key].items()]
    for name, spec in (data["packages"] or {}).items():
        lines.append(f"[packages.{name}]")
        lines.append(f"modules = {toml_value(spec['modules'])}")
        lines.append(f"[packages.{name}.users]")
        lines += [f"{quote(mod)} = {toml_value(row)}" for mod, row in spec["users"].items()]
    return "\n".join(lines) + "\n"


def arch_package(tmp_path, modules=None, toml=None, extra=None, **table):
    """A package with the architecture references, the sample modules and a table file.

    modules overrides or adds modules; toml is the raw table text, or False for no file.
    """
    pkg = make_package(tmp_path, "git", extra)
    for name, source in {**BASE_MODULES, **(modules or {})}.items():
        write(pkg, f"mypkg/{name}.py", source)
    if toml is None:
        toml = arch_toml(**table)
    if toml is False:
        (pkg / ".prumo.toml").unlink()
    else:
        write(pkg, ".prumo.toml", toml)
    return pkg


def arch_run(tmp_path, rid, **kwargs):
    return run_ref(arch_package(tmp_path, **kwargs), ARCH_TESTS[rid])


def assert_pass(result):
    code, out = result
    assert code == 0, out
    assert "passed" in out
    assert "skipped" not in out


def assert_fault(result, rid, *words):
    """The run failed and one fault line of the rule holds all the words."""
    code, out = result
    assert code == 1, out
    assert "ERROR collecting" not in out, out
    lines = re.findall(rf"{rid}: [^'\"\n]*", out)
    assert lines, out
    assert any(all(word in line for word in words) for line in lines), (words, out)


def assert_line(result, rid, *words):
    """The run failed and one line that holds the rule id also holds all the words."""
    code, out = result
    assert code == 1, out
    assert "ERROR collecting" not in out, out
    lines = re.findall(rf"{rid}: .*", out)
    assert lines, out
    assert any(all(word in line for word in words) for line in lines), (words, out)


def assert_message(result, rid, *words):
    """The run failed and the output holds the rule id and the words."""
    code, out = result
    assert code == 1, out
    assert "ERROR collecting" not in out, out
    assert f"{rid}: " in out, out
    for word in words:
        assert word in out, (word, out)


SISTER = {
    "apiclient": {
        "modules": ["auth", "http", "transport"],
        "users": {"http": ["transport"], "cli": ["auth", "http"]},
    }
}
SISTER_MODULES = {
    "http": "from . import transport\nfrom apiclient.transport import connect\n",
    "cli": (
        "from .http import get\nfrom apiclient.auth import login\n"
        "from apiclient import http as hc_http\n"
    ),
}


def sister_modules(**over):
    return {**SISTER_MODULES, **over}


def sister_run(tmp_path, rid, users=None, modules=None, sister_modules_list=None):
    spec = dict(SISTER["apiclient"])
    if users is not None:
        spec["users"] = users
    if sister_modules_list is not None:
        spec["modules"] = sister_modules_list
    return arch_run(
        tmp_path, rid, modules=sister_modules(**(modules or {})), packages={"apiclient": spec}
    )


@pytest.mark.parametrize("rid", ARCH_RULES)
def test_architecture_clean_sample_passes(tmp_path, rid):
    assert_pass(arch_run(tmp_path, rid))


@pytest.mark.parametrize("rid", ARCH_RULES)
@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("package", "1"),
        ("pure", '"x"'),
        ("owners", '"x"'),
        ("imports", "[]"),
        ("restricted", "[]"),
        ("packages", '"x"'),
    ],
)
def test_architecture_key_of_the_wrong_type_fails(tmp_path, rid, key, value):
    toml = f"{key} = {value}\n" + arch_toml(omit=[key])
    result = arch_run(tmp_path, rid, toml=toml)
    assert_line(result, rid, ".prumo.toml", "wrong type", f"'{key}'")


@pytest.mark.parametrize("rid", ARCH_RULES)
@pytest.mark.parametrize(
    ("extra", "key"),
    [
        ('[packages]\np = "x"\n', "packages.p"),
        ('[packages.p]\n[packages.p.users]\n"http" = ["a"]\n', "modules"),
        ('[packages.p]\nmodules = ["a"]\n', "users"),
    ],
    ids=["not-a-table", "no-modules", "no-users"],
)
def test_architecture_malformed_sister_spec_fails(tmp_path, rid, extra, key):
    result = arch_run(tmp_path, rid, toml=arch_toml() + extra)
    assert_line(result, rid, ".prumo.toml", "packages.p", key)


@pytest.mark.parametrize("rid", ARCH_RULES)
def test_architecture_missing_table_file_fails(tmp_path, rid):
    pkg = arch_package(tmp_path, toml=False)
    assert not (pkg / ".prumo.toml").exists()
    code, out = run_ref(pkg, ARCH_TESTS[rid])
    assert code == 1, out
    # The message itself (maybe after "E " and an exception name), not source text that holds it.
    message = re.compile(rf"(E\s+)?([\w.]+: )?{rid}: \.prumo\.toml is missing")
    assert [ln for ln in out.splitlines() if message.fullmatch(ln.strip())], out
    assert "failed" in out


@pytest.mark.parametrize("rid", ARCH_RULES)
def test_architecture_missing_package_key_fails(tmp_path, rid):
    assert_message(arch_run(tmp_path, rid, omit=["package"]), rid, ".prumo.toml", "package")


@pytest.mark.parametrize(
    ("rid", "key"), [("R01", "owners"), ("R01", "pure"), ("R03", "imports"), ("R06", "restricted")]
)
def test_architecture_missing_key_fails(tmp_path, rid, key):
    assert_message(arch_run(tmp_path, rid, omit=[key]), rid, ".prumo.toml", f"'{key}'")


@pytest.mark.parametrize(
    ("rid", "omit"),
    [
        ("R01", ["imports", "restricted"]),
        ("R02", ["pure", "owners", "imports", "restricted"]),
        ("R03", ["pure", "owners", "restricted"]),
        ("R06", ["pure", "owners", "imports"]),
    ],
)
def test_architecture_rule_needs_only_its_own_keys(tmp_path, rid, omit):
    assert_pass(arch_run(tmp_path, rid, omit=omit))


@pytest.mark.parametrize("rid", ARCH_RULES)
def test_architecture_empty_tables_are_allowed(tmp_path, rid):
    modules = {"transport": "", "http": "", "cli": ""}
    table = {
        "pure": [],
        "owners": {},
        "imports": {"__init__": [], "transport": [], "http": [], "cli": []},
        "restricted": {},
    }
    assert_pass(arch_run(tmp_path, rid, modules=modules, **table))


@pytest.mark.parametrize("rid", ["R01", "R02", "R06"])
def test_architecture_looks_only_at_top_level_files(tmp_path, rid):
    source = "import hashlib\nimport os\nfrom . import _x\nos.system('x')\n"
    assert_pass(arch_run(tmp_path, rid, extra={"mypkg/sub/x.py": source}))


# R01


def test_r01_unowned_import_fails(tmp_path):
    result = arch_run(tmp_path, "R01", modules={"http": "import hashlib\n"})
    assert_fault(result, "R01", "http", "hashlib")


def test_r01_import_inside_a_function_counts(tmp_path):
    source = "def f():\n    import hashlib\n"
    assert_fault(arch_run(tmp_path, "R01", modules={"http": source}), "R01", "http", "hashlib")


def test_r01_import_owned_by_another_module_fails(tmp_path):
    result = arch_run(tmp_path, "R01", modules={"http": "import ssl\n"})
    assert_fault(result, "R01", "http", "ssl", "transport")


def test_r01_from_import_takes_the_owner_of_its_module(tmp_path):
    result = arch_run(tmp_path, "R01", modules={"http": "from socket import AF_INET\n"})
    assert_fault(result, "R01", "http", "socket", "transport")


def test_r01_dotted_pure_frees_every_form(tmp_path):
    source = "import urllib.parse\nfrom urllib import parse\nfrom urllib.parse import quote\n"
    result = arch_run(tmp_path, "R01", modules={"http": source}, pure=["urllib.parse"])
    assert_pass(result)


def test_r01_dotted_pure_does_not_free_the_bare_package(tmp_path):
    result = arch_run(tmp_path, "R01", modules={"http": "import urllib\n"}, pure=["urllib.parse"])
    assert_fault(result, "R01", "http", "urllib")


def test_r01_dotted_pure_does_not_free_a_sibling(tmp_path):
    source = "from urllib import request\n"
    result = arch_run(tmp_path, "R01", modules={"http": source}, pure=["urllib.parse"])
    assert_fault(result, "R01", "http", "urllib.request")


def test_r01_pure_package_frees_its_submodules(tmp_path):
    source = "import os.path\nfrom os import path\n"
    assert_pass(arch_run(tmp_path, "R01", modules={"http": source}, pure=["os"]))


def test_r01_pure_entry_matches_whole_names_only(tmp_path):
    result = arch_run(tmp_path, "R01", modules={"http": "import osmosis\n"}, pure=["os"])
    assert_fault(result, "R01", "http", "osmosis")


def test_r01_owner_key_covers_its_submodules(tmp_path):
    owners = {"socket": "transport", "ssl": "transport", "argparse": "cli", "email": "cli"}
    modules = {"cli": "import argparse\nimport email.mime\n", "http": "import email.utils\n"}
    result = arch_run(tmp_path, "R01", modules=modules, owners=owners)
    assert_fault(result, "R01", "http", "email.utils", "cli")
    ok = {"cli": "import argparse\nimport email.mime\n"}
    assert_pass(arch_run(tmp_path / "ok", "R01", modules=ok, owners=owners))


def test_r01_stale_owner_row_fails(tmp_path):
    owners = {**BASE_TABLE["owners"], "zlib": "transport"}
    assert_fault(arch_run(tmp_path, "R01", owners=owners), "R01", "transport", "zlib")


def test_r01_owner_that_is_not_a_module_fails(tmp_path):
    owners = {**BASE_TABLE["owners"], "zlib": "nomod"}
    assert_fault(arch_run(tmp_path, "R01", owners=owners), "R01", "nomod", "zlib")


def test_r01_leaves_internal_and_package_imports_to_r03(tmp_path):
    source = (
        "from . import transport\nfrom .transport import connect\n"
        "from mypkg import cli\nimport mypkg.cli\n"
    )
    assert_pass(arch_run(tmp_path, "R01", modules={"http": source}))


def test_r01_leaves_sister_package_imports_to_r03(tmp_path):
    source = "import apiclient\nimport apiclient.http\nfrom apiclient import auth\n"
    sister = {"apiclient": {"modules": ["auth", "http"], "users": {}}}
    assert_pass(arch_run(tmp_path, "R01", modules={"http": source}, packages=sister))


def test_r01_sister_package_must_be_declared(tmp_path):
    result = arch_run(tmp_path, "R01", modules={"http": "import apiclient\n"})
    assert_fault(result, "R01", "http", "apiclient")


# R02


@pytest.mark.parametrize(
    ("source", "name"),
    [
        ("from .transport import _secret\n", "_secret"),
        ("from . import _hidden\n", "_hidden"),
        ("from . import transport\n\ntransport._secret()\n", "_secret"),
        ("from . import transport as t\n\nt._secret()\n", "_secret"),
    ],
    ids=["from-module", "from-package", "attribute", "alias"],
)
def test_r02_private_name_across_modules_fails(tmp_path, source, name):
    assert_fault(arch_run(tmp_path, "R02", modules={"http": source}), "R02", "http", name)


def test_r02_dunder_names_are_allowed(tmp_path):
    source = "from . import transport\nfrom .transport import __version__\nx = transport.__name__\n"
    assert_pass(arch_run(tmp_path, "R02", modules={"http": source}))


def test_r02_private_names_inside_a_module_are_allowed(tmp_path):
    source = (
        "import os\n\n_x = 1\n\n\nclass A:\n    def f(self, other):\n"
        "        return self._y, _x, other._z, os._exit\n"
    )
    assert_pass(arch_run(tmp_path, "R02", modules={"http": source}))


def test_r02_public_use_of_other_modules_is_allowed(tmp_path):
    source = "from . import transport\nfrom .transport import connect\n\ntransport.connect()\n"
    assert_pass(arch_run(tmp_path, "R02", modules={"http": source}))


@pytest.mark.parametrize(
    "source",
    [
        "from apiclient.transport import _secret\n",
        "from apiclient import _secret\n",
        "from apiclient import transport\n\ntransport._secret()\n",
        "from apiclient import transport as t\n\nt._secret()\n",
    ],
    ids=["from-module", "from-package", "attribute", "alias"],
)
def test_r02_private_name_of_a_sister_package_fails(tmp_path, source):
    sister = {"apiclient": {"modules": ["auth", "http", "transport"], "users": {}}}
    result = arch_run(tmp_path, "R02", modules={"http": source}, packages=sister)
    assert_fault(result, "R02", "http", "_secret")


def test_r02_name_from_a_sister_submodule_binds_no_module(tmp_path):
    source = "from apiclient.transport import connect\n\nconnect._pool\n"
    sister = {"apiclient": {"modules": ["auth", "http", "transport"], "users": {}}}
    assert_pass(arch_run(tmp_path, "R02", modules={"http": source}, packages=sister))


@pytest.mark.parametrize(
    "source",
    [
        "from apiclient import transport\n\ntransport._x\n",
        "from apiclient.transport import _x\n",
    ],
    ids=["module-attribute", "private-name"],
)
def test_r02_sister_module_binding_still_flags_private_names(tmp_path, source):
    sister = {"apiclient": {"modules": ["auth", "http", "transport"], "users": {}}}
    result = arch_run(tmp_path, "R02", modules={"http": source}, packages=sister)
    assert_fault(result, "R02", "http", "_x")


def test_r02_public_names_of_a_sister_package_are_allowed(tmp_path):
    source = "from apiclient import http\nfrom apiclient.http import get\n\nhttp.get()\n"
    sister = {"apiclient": {"modules": ["auth", "http", "transport"], "users": {}}}
    assert_pass(arch_run(tmp_path, "R02", modules={"http": source}, packages=sister))


# R03


def test_r03_module_missing_from_the_table_fails(tmp_path):
    imports = {"__init__": [], "transport": [], "http": ["transport"]}
    assert_fault(arch_run(tmp_path, "R03", imports=imports), "R03", "cli")


def test_r03_table_row_without_a_module_fails(tmp_path):
    imports = {**BASE_TABLE["imports"], "ghost": []}
    assert_fault(arch_run(tmp_path, "R03", imports=imports), "R03", "ghost")


def test_r03_subpackage_fails(tmp_path):
    result = arch_run(tmp_path, "R03", extra={"mypkg/sub/inner.py": "x = 1\n"})
    assert_fault(result, "R03", "mypkg/sub")


def test_r03_pycache_is_not_a_subpackage(tmp_path):
    assert_pass(arch_run(tmp_path, "R03", extra={"mypkg/__pycache__/x.py": "x = 1\n"}))


@pytest.mark.parametrize(
    "source",
    ["from .. import other\n", "from ..transport import connect\n", "from ... import other\n"],
)
def test_r03_relative_import_above_level_one_fails(tmp_path, source):
    result = arch_run(tmp_path, "R03", modules={"http": source})
    assert_fault(result, "R03", "http has a relative import of level")


@pytest.mark.parametrize(
    "source",
    [
        "import mypkg\n",
        "import mypkg.transport\n",
        "from mypkg import transport\n",
        "from mypkg.transport import connect\n",
    ],
)
def test_r03_absolute_import_of_the_package_fails(tmp_path, source):
    assert_fault(arch_run(tmp_path, "R03", modules={"http": source}), "R03", "http", "mypkg")


def test_r03_relative_import_of_a_missing_module_fails(tmp_path):
    source = "from . import transport\nfrom .nomod import x\n"
    imports = {**BASE_TABLE["imports"], "http": ["transport", "nomod"]}
    result = arch_run(tmp_path, "R03", modules={"http": source}, imports=imports)
    assert_fault(result, "R03", "http has a .nomod, which is not a module")


def util_table(http_row):
    return {**BASE_TABLE["imports"], "http": http_row, "util": []}


def test_r03_import_missing_from_the_row_fails(tmp_path):
    source = "from . import transport\nfrom . import util\n"
    result = arch_run(
        tmp_path, "R03", modules={"http": source, "util": ""}, imports=util_table(["transport"])
    )
    assert_fault(result, "R03", "http", "util")


def test_r03_row_entry_without_an_import_fails(tmp_path):
    result = arch_run(
        tmp_path, "R03", modules={"util": ""}, imports=util_table(["transport", "util"])
    )
    assert_fault(result, "R03", "http", "util")


def test_r03_exact_row_with_several_names_passes(tmp_path):
    source = "from . import transport, util\n"
    result = arch_run(
        tmp_path,
        "R03",
        modules={"http": source, "util": ""},
        imports=util_table(["transport", "util"]),
    )
    assert_pass(result)


def test_r03_name_from_the_package_is_the_init_target(tmp_path):
    source = "from . import Name\nfrom .http import get\n"
    imports = {**BASE_TABLE["imports"], "cli": ["http", "__init__"]}
    assert_pass(arch_run(tmp_path, "R03", modules={"cli": source}, imports=imports))
    result = arch_run(tmp_path / "bad", "R03", modules={"cli": source})
    assert_fault(result, "R03", "cli", "__init__")


def test_r03_cycle_fails(tmp_path):
    modules = {"a": "from . import b\n", "b": "from . import a\n"}
    imports = {**BASE_TABLE["imports"], "a": ["b"], "b": ["a"]}
    assert_fault(
        arch_run(tmp_path, "R03", modules=modules, imports=imports), "R03", "cycle", "a", "b"
    )


def test_r03_module_listing_itself_is_a_cycle(tmp_path):
    modules = {"a": "from .a import x\n"}
    imports = {**BASE_TABLE["imports"], "a": ["a"]}
    assert_fault(arch_run(tmp_path, "R03", modules=modules, imports=imports), "R03", "cycle", "a")


def test_r03_diamond_is_not_a_cycle(tmp_path):
    modules = {
        "a": "from . import b, c\n",
        "b": "from . import d\n",
        "c": "from . import d\n",
        "d": "",
    }
    imports = {**BASE_TABLE["imports"], "a": ["b", "c"], "b": ["d"], "c": ["d"], "d": []}
    assert_pass(arch_run(tmp_path, "R03", modules=modules, imports=imports))


def test_r03_sister_package_declared_and_exact_passes(tmp_path):
    assert_pass(sister_run(tmp_path, "R03"))


@pytest.mark.parametrize(
    "source",
    ["import apiclient\n", "import apiclient.transport\n", "import apiclient.transport as t\n"],
)
def test_r03_sister_package_plain_import_fails(tmp_path, source):
    result = sister_run(tmp_path, "R03", modules={"http": source})
    assert_fault(result, "R03", "http", "apiclient", "use a from import")


def test_r03_sister_package_name_that_is_not_a_module_fails(tmp_path):
    source = "from . import transport\nfrom apiclient import notamodule\n"
    result = sister_run(tmp_path, "R03", modules={"http": source})
    assert_fault(result, "R03", "http", "notamodule")


def test_r03_sister_package_submodule_outside_modules_fails(tmp_path):
    source = "from . import transport\nfrom apiclient.zzz import x\n"
    result = sister_run(tmp_path, "R03", modules={"http": source})
    assert_fault(result, "R03", "http", "zzz")


def test_r03_sister_package_use_not_in_the_row_fails(tmp_path):
    source = "from .http import get\nfrom apiclient import auth, http, transport\n"
    assert_fault(sister_run(tmp_path, "R03", modules={"cli": source}), "R03", "cli", "transport")


def test_r03_sister_package_row_entry_without_a_use_fails(tmp_path):
    source = "from . import transport\n"
    assert_fault(sister_run(tmp_path, "R03", modules={"http": source}), "R03", "http", "transport")


def test_r03_sister_package_use_by_an_unlisted_module_fails(tmp_path):
    source = "from apiclient import auth\n"
    assert_fault(
        sister_run(tmp_path, "R03", modules={"transport": source}), "R03", "transport", "auth"
    )


def test_r03_sister_package_empty_row_fails(tmp_path):
    users = {"http": [], "cli": ["auth", "http"]}
    result = sister_run(tmp_path, "R03", users=users)
    assert_fault(result, "R03", "has an empty row for http")


def test_r03_sister_package_row_of_a_non_module_fails(tmp_path):
    users = {**SISTER["apiclient"]["users"], "ghost": ["auth"]}
    assert_fault(sister_run(tmp_path, "R03", users=users), "R03", "ghost")


def test_r03_sister_package_row_entry_outside_modules_fails(tmp_path):
    users = {"http": ["transport", "zzz"], "cli": ["auth", "http"]}
    assert_line(sister_run(tmp_path, "R03", users=users), "R03", "zzz", "not in modules")


# R03, the layer order. The sample uses: cli -> http -> transport; __init__ uses nothing.

NOT_NEXT = "which is not in its own layer or in the next layer down"
IN_A_LAYER = "which is in a layer, and a common module may use only common modules"
TWO_DOWN = {"cli": "from .http import get\nfrom . import transport\n"}
TWO_DOWN_ROWS = {**BASE_TABLE["imports"], "cli": ["http", "transport"]}


def r03_lines(out):
    """The R03 fault lines of a run, without the pytest decoration, in order, with no repeat."""
    found = []
    for line in out.splitlines():
        line = line.strip().removeprefix("E").strip().removeprefix("AssertionError: ")
        if line.startswith("R03:") and line not in found:
            found.append(line)
    return found


def layers_toml(layers, common=None, **kwargs):
    """The .prumo.toml text of the sample with the top keys `layers` and `common`, if given."""
    top = "" if layers is None else f"layers = {layers}\n"
    top += "" if common is None else f"common = {common}\n"
    return top + arch_toml(**kwargs)


def layers_run(tmp_path, layers, common=None, **kwargs):
    """Run R03 on the sample with the keys `layers` and `common`; return its sorted fault lines."""
    toml = layers_toml(layers, common, packages=kwargs.pop("packages", None), **kwargs)
    code, out = arch_run(tmp_path, "R03", toml=toml, **kwargs)
    assert code == 1, out
    return sorted(r03_lines(out))


GOOD_LAYERS = '[["cli", "__init__"], ["http"], ["transport"]]'


def test_r03_layers_one_layer_down_passes(tmp_path):
    assert_pass(arch_run(tmp_path, "R03", toml=f"layers = {GOOD_LAYERS}\n" + arch_toml()))


def test_r03_layers_sister_packages_are_free(tmp_path):
    spec = dict(SISTER["apiclient"])
    toml = f"layers = {GOOD_LAYERS}\n" + arch_toml(packages={"apiclient": spec})
    assert_pass(arch_run(tmp_path, "R03", toml=toml, modules=sister_modules()))


def test_r03_without_layers_a_use_that_skips_a_layer_passes(tmp_path):
    assert_pass(arch_run(tmp_path, "R03", modules=TWO_DOWN, imports=TWO_DOWN_ROWS))


@pytest.mark.parametrize(
    ("layers", "modules", "imports", "expected"),
    [
        (
            '[["cli"], ["http"], ["transport"], ["__init__"]]',
            TWO_DOWN,
            TWO_DOWN_ROWS,
            [f"R03: cli uses transport, {NOT_NEXT}"],
        ),
        (
            '[["transport"], ["http"], ["cli"], ["__init__"]]',
            {},
            BASE_TABLE["imports"],
            [f"R03: cli uses http, {NOT_NEXT}", f"R03: http uses transport, {NOT_NEXT}"],
        ),
        (
            '[["cli"], ["http"], ["transport"], ["__init__"]]',
            TWO_DOWN,
            BASE_TABLE["imports"],
            [f"R03: cli uses transport, {NOT_NEXT}"],
        ),
    ],
    ids=["two-down", "upwards", "unlisted-and-wrong-layer"],
)
def test_r03_layers_a_use_that_is_not_in_the_layer_or_the_next_fails(
    tmp_path, layers, modules, imports, expected
):
    assert layers_run(tmp_path, layers, modules=modules, imports=imports) == sorted(expected)


def test_r03_layers_a_use_in_the_same_layer_passes(tmp_path):
    layers = '[["cli", "http"], ["transport"], ["__init__"]]'
    assert_pass(arch_run(tmp_path, "R03", toml=layers_toml(layers)))


def test_r03_layers_a_cycle_inside_one_layer_still_fails(tmp_path):
    modules = {"a": "from . import b\n", "b": "from . import a\n"}
    imports = {**BASE_TABLE["imports"], "a": ["b"], "b": ["a"]}
    layers = '[["cli", "__init__", "a", "b"], ["http"], ["transport"]]'
    toml = layers_toml(layers, imports=imports)
    assert_fault(arch_run(tmp_path, "R03", modules=modules, toml=toml), "R03", "cycle", "a", "b")


def test_r03_common_a_module_of_any_layer_may_use_a_common_module(tmp_path):
    layers = '[["cli", "__init__"], ["http"]]'
    toml = layers_toml(layers, '["transport"]', imports=TWO_DOWN_ROWS)
    assert_pass(arch_run(tmp_path, "R03", modules=TWO_DOWN, toml=toml))


def test_r03_common_a_common_module_may_use_common_modules(tmp_path):
    toml = layers_toml('[["cli", "__init__"]]', '["http", "transport"]')
    assert_pass(arch_run(tmp_path, "R03", toml=toml))


def test_r03_common_a_common_module_that_uses_a_layer_module_fails(tmp_path):
    layers = '[["cli", "__init__", "transport"]]'
    expected = [f"R03: http uses transport, {IN_A_LAYER}"]
    assert layers_run(tmp_path, layers, '["http"]') == expected


@pytest.mark.parametrize(
    ("layers", "common", "expected"),
    [
        (None, '["http"]', ["R03: common: it needs layers"]),
        (None, "[]", ["R03: common: it needs layers"]),
        (
            GOOD_LAYERS,
            '["ghost"]',
            ["R03: common: ghost is not a module"],
        ),
        (
            '[["cli", "__init__"], ["http"], ["transport"]]',
            '["http"]',
            ["R03: layers: http is in a layer and in common"],
        ),
        ("[]", '["http"]', ["R03: layers: no layer is declared"]),
    ],
    ids=["needs-layers", "empty-needs-layers", "ghost", "in-layer-and-common", "no-layer-declared"],
)
def test_r03_common_faults(tmp_path, layers, common, expected):
    assert layers_run(tmp_path, layers, common) == sorted(expected)


def test_r03_common_a_module_in_a_layer_and_in_common_is_checked_by_its_row_only(tmp_path):
    layers = '[["cli", "__init__"], ["http"], ["transport"]]'
    imports = {**BASE_TABLE["imports"], "http": []}
    expected = [
        "R03: layers: http is in a layer and in common",
        "R03: http imports transport, which its row in imports does not list",
    ]
    assert layers_run(tmp_path, layers, '["http"]', imports=imports) == sorted(expected)


def test_r03_common_a_module_in_two_places_has_no_place_in_the_order(tmp_path):
    layers = '[["cli", "__init__"], ["transport"], ["http"]]'
    expected = ["R03: layers: http is in a layer and in common"]
    assert layers_run(tmp_path, layers, '["http"]') == expected


def test_r03_common_a_module_in_two_layers_and_in_common_gives_both_faults(tmp_path):
    layers = '[["cli", "__init__"], ["http"], ["transport", "http"]]'
    expected = [
        "R03: layers: http is in a layer and in common",
        "R03: layers: http is in more than one layer",
    ]
    assert layers_run(tmp_path, layers, '["http"]') == expected


@pytest.mark.parametrize("common", ["[]", '["transport", "transport"]'])
def test_r03_common_an_empty_list_and_a_name_twice_are_no_fault(tmp_path, common):
    layers = '[["cli", "__init__"], ["http"], ["transport"]]'
    if common != "[]":
        layers = '[["cli", "__init__"], ["http"]]'
    assert_pass(arch_run(tmp_path, "R03", toml=layers_toml(layers, common)))


@pytest.mark.parametrize("common", ['"x"', '["http", 1]', "{}"])
def test_r03_common_of_the_wrong_type_stops_the_check(tmp_path, common):
    expected = ["R03: .prumo.toml: common must be a list of texts"]
    assert layers_run(tmp_path, GOOD_LAYERS, common) == expected


@pytest.mark.parametrize(
    ("layers", "expected"),
    [
        ("[]", ["R03: layers: no layer is declared"]),
        (
            '[["cli", "__init__"], [], ["http", "cli"], ["transport", "ghost"]]',
            [
                "R03: layers: layer 2 is empty",
                "R03: layers: cli is in more than one layer",
                "R03: layers: ghost is not a module",
            ],
        ),
        (
            '[["cli"], ["http"], ["transport"]]',
            ["R03: layers: __init__ is in no layer"],
        ),
        (
            '[["cli"], ["http"]]',
            ["R03: layers: __init__ is in no layer", "R03: layers: transport is in no layer"],
        ),
    ],
    ids=["no-layer", "empty-twice-and-ghost", "init-needs-a-layer", "two-in-no-layer"],
)
def test_r03_layers_faults_of_the_order(tmp_path, layers, expected):
    assert layers_run(tmp_path, layers) == sorted(expected)


def test_r03_layers_a_module_in_no_layer_keeps_the_check_of_imports(tmp_path):
    expected = [
        "R03: layers: cli is in no layer",
        "R03: cli imports transport, which its row in imports does not list",
    ]
    layers = '[["http"], ["transport"], ["__init__"]]'
    assert layers_run(tmp_path, layers, modules=TWO_DOWN) == sorted(expected)


def test_r03_layers_the_other_checks_of_imports_still_run(tmp_path):
    imports = {**BASE_TABLE["imports"], "cli": ["http", "transport"]}
    expected = ["R03: cli lists transport in imports but does not import it"]
    assert layers_run(tmp_path, GOOD_LAYERS, imports=imports) == expected


@pytest.mark.parametrize("layers", ['"x"', '["cli"]', '[["cli"], "http"]', "[[1]]", "{}"])
def test_r03_layers_of_the_wrong_type_stop_the_check(tmp_path, layers):
    expected = ["R03: .prumo.toml: layers must be a list of lists of texts"]
    assert layers_run(tmp_path, layers) == expected


# R06


@pytest.mark.parametrize(
    ("source", "use"),
    [
        ("import os\n\nos.system('x')\n", "os.system"),
        ("import os\n\nos.fork()\n", "os.fork"),
        ("import os\n\nos.popen('x')\n", "os.popen"),
        ("import os\n\nos.execv('a', [])\n", "os.execv"),
        ("import os\n\nos.spawnl(0, 'a')\n", "os.spawnl"),
        ("from os import system\n", "os.system"),
        ("from os import system as run\n\nrun('x')\n", "os.system"),
        ("import os as o\n\no.system('x')\n", "os.system"),
        ("import os\n\nrun = os.system\n", "os.system"),
    ],
    ids=["system", "fork", "popen", "exec-glob", "spawn-glob", "from", "from-as", "alias", "ref"],
)
def test_r06_empty_row_forbids_the_use_everywhere(tmp_path, source, use):
    result = arch_run(tmp_path, "R06", modules={"http": source})
    assert_fault(result, "R06", "http", use)


def test_r06_other_names_are_not_restricted(tmp_path):
    source = "import os\n\nx = os.path.join('a'), os.getcwd(), os.environ, os.getenv\n"
    assert_pass(arch_run(tmp_path, "R06", modules={"http": source}))


def test_r06_row_allows_its_modules_only(tmp_path):
    restricted = {**BASE_RESTRICTED, "os.environ": ["cli"]}
    source = "import os\n\nx = os.environ.get('A')\n"
    result = arch_run(tmp_path, "R06", modules={"http": source}, restricted=restricted)
    assert_fault(result, "R06", "http", "os.environ", "cli")
    result = arch_run(tmp_path / "ok", "R06", modules={"cli": source}, restricted=restricted)
    assert_pass(result)


def test_r06_from_import_is_a_use(tmp_path):
    restricted = {**BASE_RESTRICTED, "os.environ": ["cli"]}
    source = "from os import environ\n"
    result = arch_run(tmp_path, "R06", modules={"http": source}, restricted=restricted)
    assert_fault(result, "R06", "http", "os.environ")
    result = arch_run(tmp_path / "ok", "R06", modules={"cli": source}, restricted=restricted)
    assert_pass(result)


def test_r06_name_bound_by_from_import_resolves_to_its_origin(tmp_path):
    restricted = {**BASE_RESTRICTED, "os.environ": ["cli"]}
    source = "from os import environ\n\nx = environ.get('A')\n"
    result = arch_run(tmp_path, "R06", modules={"http": source}, restricted=restricted)
    assert_fault(result, "R06", "http", "os.environ.get")


def test_r06_alias_of_a_module_resolves_to_its_origin(tmp_path):
    restricted = {**BASE_RESTRICTED, "os.environ": ["cli"]}
    source = "import os as o\n\nx = o.environ.get('A')\n"
    result = arch_run(tmp_path, "R06", modules={"http": source}, restricted=restricted)
    assert_fault(result, "R06", "http", "os.environ")


STDIN = {
    "sys.stdin": ["cli"],
    "sys.stdin.readline": ["http", "cli"],
}


def test_r06_longest_key_wins_and_inner_parts_are_not_uses(tmp_path):
    source = "import sys\n\nline = sys.stdin.readline()\n"
    assert_pass(arch_run(tmp_path, "R06", modules={"http": source}, restricted=STDIN))


def test_r06_shorter_key_applies_to_other_uses(tmp_path):
    source = "import sys\n\ndata = sys.stdin.read()\n"
    result = arch_run(tmp_path, "R06", modules={"http": source}, restricted=STDIN)
    assert_fault(result, "R06", "http", "sys.stdin.read")


def test_r06_longest_key_still_limits_its_modules(tmp_path):
    source = "import sys\n\nline = sys.stdin.readline()\n"
    result = arch_run(tmp_path, "R06", modules={"transport": source}, restricted=STDIN)
    assert_fault(result, "R06", "transport", "sys.stdin.readline")


def test_r06_key_longer_than_the_use_does_not_match(tmp_path):
    restricted = {"sys.stdin.readline": []}
    source = "import sys\n\nx = sys.stdin\n"
    assert_pass(arch_run(tmp_path, "R06", modules={"http": source}, restricted=restricted))


LOOP = {**BASE_RESTRICTED, "*.open_connection": ["transport"]}


@pytest.mark.parametrize(
    "source",
    [
        "import asyncio\n\nasyncio.open_connection('h', 1)\n",
        "import asyncio\n\nasyncio.get_running_loop().open_connection('h', 1)\n",
        "def f(self):\n    return self.loop.open_connection('h', 1)\n",
    ],
    ids=["name-base", "call-base", "deep-base"],
)
def test_r06_any_base_key_applies_to_other_modules(tmp_path, source):
    result = arch_run(tmp_path, "R06", modules={"http": source}, restricted=LOOP)
    assert_fault(result, "R06", "http", "open_connection")
    result = arch_run(tmp_path / "ok", "R06", modules={"transport": source}, restricted=LOOP)
    assert_pass(result)


def test_r06_any_base_key_with_an_empty_row_forbids_everywhere(tmp_path):
    restricted = {**BASE_RESTRICTED, "*.start_tls": []}
    source = "def f(loop):\n    return loop.start_tls()\n"
    result = arch_run(tmp_path, "R06", modules={"transport": source}, restricted=restricted)
    assert_fault(result, "R06", "transport", "start_tls")


def test_r06_any_base_key_is_checked_on_its_own(tmp_path):
    source = "import os\n\nos.system('x')\n"
    result = arch_run(tmp_path, "R06", modules={"transport": source}, restricted=LOOP)
    assert_fault(result, "R06", "transport", "os.system")


def test_r06_row_module_that_does_not_exist_fails(tmp_path):
    restricted = {**BASE_RESTRICTED, "os.environ": ["nomod"]}
    assert_fault(arch_run(tmp_path, "R06", restricted=restricted), "R06", "nomod")


def test_r06_unused_rows_are_allowed(tmp_path):
    restricted = {**BASE_RESTRICTED, "os.environ": ["cli"], "*.add_reader": ["http"]}
    assert_pass(arch_run(tmp_path, "R06", restricted=restricted))


# The four references on packages that mirror the tables of real projects.

CLIENT_SAMPLE = {
    "package": "mypkg",
    "modules": {
        "__init__": "",
        "transport": (
            "import asyncio\nimport socket\nimport ssl\n\n\nasync def connect(host):\n"
            "    ctx = ssl.create_default_context()\n"
            "    return await asyncio.open_connection(host, 443, ssl=ctx), socket\n"
        ),
        "http": (
            "import json\nfrom urllib.parse import quote\n\nfrom . import transport\n\n\n"
            "def get(path):\n    return transport.connect(quote(path)), json\n"
        ),
        "auth": "from . import http\n\n\ndef login():\n    return http.get('/')\n",
        "contents": (
            "from . import auth, http, transport\n\n\ndef read():\n"
            "    return auth, http, transport\n"
        ),
        "cli": "import argparse\n\n\ndef main():\n    return argparse.ArgumentParser()\n",
    },
    "table": {
        "pure": ["__future__", "asyncio", "json", "os", "sys", "urllib.parse"],
        "owners": {"argparse": "cli", "ssl": "transport", "socket": "transport"},
        "imports": {
            "__init__": [],
            "transport": [],
            "http": ["transport"],
            "auth": ["http"],
            "contents": ["auth", "http", "transport"],
            "cli": [],
        },
        "restricted": {
            **BASE_RESTRICTED,
            "*.open_connection": ["transport"],
            "*.start_tls": ["transport"],
            "*.create_connection": ["transport"],
        },
    },
}

TERMINAL_SAMPLE = {
    "package": "mypkg",
    "modules": {
        "__init__": "from .connection import Connection\n",
        "protocol": "",
        "websocket": (
            "from apiclient import http, transport\n\n\ndef open_socket():\n"
            "    return http, transport\n"
        ),
        "connection": (
            "from . import protocol, websocket\n\n\nclass Connection:\n"
            "    parts = (protocol, websocket)\n"
        ),
        "config": (
            "import getpass\nimport os\nimport sys\n\n\ndef resolve_token():\n"
            "    token = os.environ.get('T') or getpass.getpass()\n"
            "    return token or sys.stdin.readline(), sys.stdin.isatty()\n"
        ),
        "local_console": (
            "import os\nimport shutil\nimport signal\nimport sys\nimport termios\nimport tty\n\n\n"
            "def run(loop):\n    loop.add_reader(0, print)\n"
            "    return os.read(0, 1), sys.stdin.fileno(), shutil, signal, termios, tty\n"
        ),
        "cli": (
            "import argparse\n\nfrom apiclient import transport\n\n"
            "from . import Connection, config, local_console\n\n\ndef main():\n"
            "    return argparse, transport, Connection, config, local_console\n"
        ),
    },
    "table": {
        "pure": ["__future__", "asyncio", "os", "sys"],
        "owners": {
            "argparse": "cli",
            "getpass": "config",
            "termios": "local_console",
            "tty": "local_console",
            "signal": "local_console",
            "shutil": "local_console",
        },
        "imports": {
            "__init__": ["connection"],
            "protocol": [],
            "websocket": [],
            "connection": ["protocol", "websocket"],
            "config": [],
            "local_console": [],
            "cli": ["__init__", "config", "local_console"],
        },
        "restricted": {
            **BASE_RESTRICTED,
            "os.environ": ["config"],
            "os.getenv": ["config"],
            "os.read": ["local_console"],
            "os.write": ["local_console"],
            "sys.stdin": ["local_console"],
            "sys.stdin.readline": ["config", "local_console"],
            "sys.stdin.isatty": ["config", "local_console"],
            "*.open_connection": [],
            "apiclient.transport.open_connection": [],
            "*.add_reader": ["local_console"],
        },
        "packages": {
            "apiclient": {
                "modules": ["auth", "contents", "http", "transport"],
                "users": {"websocket": ["http", "transport"], "cli": ["transport"]},
            }
        },
    },
}


def sample_package(tmp_path, sample):
    """A package built from a sample, with its own package folder name."""
    pkg = make_package(tmp_path, "git")
    for name, source in sample["modules"].items():
        write(pkg, f"mypkg/{name}.py", source)
    data = {**BASE_TABLE, **sample["table"]}
    write(pkg, ".prumo.toml", arch_toml(**{**data, "packages": data.get("packages")}))
    return pkg


@pytest.mark.parametrize("rid", ARCH_RULES)
@pytest.mark.parametrize("sample", [CLIENT_SAMPLE, TERMINAL_SAMPLE], ids=["client", "terminal"])
def test_architecture_references_pass_on_sample_tables(tmp_path, rid, sample):
    assert_pass(run_ref(sample_package(tmp_path, sample), ARCH_TESTS[rid]))


# --- a fault of a reference is one clean line ----------------------------------------------------


def assert_clean_fault(result, rid):
    """The run failed with a line that starts with the rule id and shows no traceback or source."""
    code, out = result
    assert code == 1, out
    lines = [ln.strip() for ln in out.splitlines()]
    assert [ln for ln in lines if re.match(rf"(E\s+)?(Failed: )?{rid}: \S", ln)], out
    assert "Traceback" not in out, out
    assert not re.search(r"^\s*(E\s+)?\s*def ", out, re.MULTILINE), out
    for gone in (
        "architecture.TableError",
        "files.DeclarationError",
        "TableError",
        "DeclarationError",
    ):
        assert gone not in out, (gone, out)
    assert "During handling of the above exception" not in out, out


@pytest.mark.parametrize("rid", ARCH_RULES)
def test_a_missing_declaration_is_one_clean_line(tmp_path, rid):
    pkg = arch_package(tmp_path, toml=False)
    assert_clean_fault(run_ref(pkg, ARCH_TESTS[rid]), rid)


@pytest.mark.parametrize("rid", ARCH_RULES)
def test_a_missing_key_is_one_clean_line(tmp_path, rid):
    result = arch_run(tmp_path, rid, omit=["package"])
    assert_clean_fault(result, rid)
    assert "package" in result[1]


VERSION_FILES = {
    "python": ("pyproject.toml", None),
    "bash": ("VERSION", make_bash_repo),
    "javascript": ("package.json", make_js_repo),
    "r": ("DESCRIPTION", make_r_repo),
}


@pytest.mark.parametrize("language", sorted(VERSION_FILES))
def test_r15_with_a_missing_version_file_is_one_clean_line(tmp_path, language):
    name, maker = VERSION_FILES[language]
    if maker is None:
        repo = make_package(tmp_path, "git")
        (repo / name).unlink()
    else:
        repo = maker(tmp_path, "git", extra={name: None})
    assert not (repo / name).exists()
    code, out = run_ref(repo, "test_r15_release_tag.py", tag="v1.2.3")
    assert code == 1, out
    assert f"R15: {name} is missing" in out, out
    assert "During handling of the above exception" not in out, out
    assert "Traceback" not in out, out
