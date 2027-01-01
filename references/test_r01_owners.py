# prumo R01: each external import has one owner module.
"""Each external import is free (pure) or has one owner module; the owner imports it.

In a bash repo, the owner of a command is a file: [owners] maps a command to its file, and the
command is called only there, in the files under the `code` folders.

In an R repo, the owner of a package is a file: [owners] maps a package to its file. Only the owner
uses the package: `pkg::name`, `pkg:::name`, library, require or requireNamespace of it, or a call
of a name that NAMESPACE imports from it with importFrom. The owner uses its package. NAMESPACE does
not import a package of [owners] whole with import(): that hides which names come from it.
"""

import re

import architecture as arch
import pytest
from files import language

pytestmark = pytest.mark.unit

RULE = "R01"


def covers(name, key):
    """True when the name is the key or lives under it."""
    return name == key or name.startswith(key + ".")


def shell_table():
    """The tables of a bash repo for R01; a fault in them fails the test."""
    return arch.load_shell_table(RULE, lists=("code",), sections=("owners",))


def call_pattern(command):
    """A call of the command: a boundary or a path before it, a space or the line end after it."""
    word = re.escape(command)
    return re.compile(rf"(^|[;&|()\s])(/[A-Za-z0-9/_.-]*/)?{word}(\s|$)", re.ASCII)


def shell_calls_outside_their_owner():
    """The lines of the code files, other than the owner, that call a command of [owners]."""
    table = shell_table()
    files = arch.code_files(table)
    faults = []
    for command, owner in table["owners"].items():
        call = call_pattern(command)
        for rel in files:
            if rel == owner:
                continue
            faults += [
                f"{RULE}: {rel}:{number}: {command} is called outside {owner}"
                for number, line in arch.shell_lines(rel)
                if call.search(line)
            ]
    return faults


def shell_owners_that_do_not_call():
    """The owner files of [owners] that are missing or do not call their command."""
    faults = []
    for command, owner in shell_table()["owners"].items():
        if not (arch.ROOT / owner).is_file():
            faults.append(f"{RULE}: {owner}: owner file of {command} is missing")
        elif not any(call_pattern(command).search(line) for _, line in arch.shell_lines(owner)):
            faults.append(f"{RULE}: {owner}: does not call {command}")
    return faults


def r_faults():
    """The uses of an [owners] package outside its owner file, and owners that do not use it."""
    table = arch.load_r_table(RULE, sections=("owners",))
    files = arch.r_files(table)
    _, faults = arch.r_modules(RULE, table, files)
    owners = table["owners"]
    extra = [
        owner
        for owner in sorted(set(owners.values()))
        if owner not in files and owner.endswith(arch.R_SUFFIXES) and (arch.ROOT / owner).is_file()
    ]
    facts, namespace, read_faults = arch.r_facts(RULE, files + extra)
    faults += read_faults
    defined = {name for f in facts.values() for name in f["defs"]}
    faults += [
        f"{RULE}: NAMESPACE: import({package}) hides which names come from {package}; "
        "use importFrom"
        for package in sorted(namespace["import"])
        if package in owners
    ]
    for package, owner in owners.items():
        imported = namespace["import_from"].get(package, set()) - defined
        lines = {}
        for rel, f in facts.items():
            found = {n for p, _, n in f["ns"] if p == package}
            found |= {n for p, n in f["libs"] if p == package}
            found |= {n for name, n in f["uses"] if name in imported}
            lines[rel] = found
        faults += [
            f"{RULE}: {rel}:{number}: {package} is used outside {owner}"
            for rel in sorted(lines)
            if rel != owner
            for number in sorted(lines[rel])
        ]
        if not (arch.ROOT / owner).is_file():
            faults.append(f"{RULE}: {owner}: owner file of {package} is missing")
        elif namespace["broken"]:
            continue  # the owner may use the package by an importFrom that R cannot read
        elif owner in facts and not lines[owner] and package not in namespace["import"]:
            faults.append(f"{RULE}: {owner}: does not use {package}")
    return faults


def js_packages():
    """(table, modules, packages): the packages each JavaScript module imports."""
    table = arch.load_shell_table(RULE, lists=("code", "pure"), sections=("owners",))
    modules = arch.js_modules(table)
    packages = {}
    for name, rel in modules.items():
        found = {arch.js_package(spec) for _, spec in arch.js_imports(rel)}
        packages[name] = {p for p in found if not p.startswith((".", "/")) and p}
    return table, modules, packages


def js_import_faults():
    """The packages a module imports that are not pure and not its own."""
    table, modules, packages = js_packages()
    faults = []
    for name in sorted(modules):
        for package in sorted(packages[name]):
            if package in table["pure"]:
                continue
            owner = table["owners"].get(package)
            if owner is None:
                faults.append(
                    f"{RULE}: {name} imports {package}, which has no owner and is not pure"
                )
            elif owner != name:
                faults.append(f"{RULE}: {name} imports {package}, owned by {owner}; call {owner}")
    return faults


def js_owner_faults():
    """The owner rows whose owner is not a module or does not import its package."""
    table, modules, packages = js_packages()
    faults = []
    for package, owner in table["owners"].items():
        if owner not in modules:
            faults.append(f"{RULE}: {owner} does not import {package}; {owner} is not a module")
        elif package not in packages[owner]:
            faults.append(f"{RULE}: {owner} does not import {package}")
    return faults


def report(faults):
    """Fail with one line for each fault."""
    if faults:
        pytest.fail("\n".join(faults), pytrace=False)


@arch.clean_faults
def test_external_imports_are_pure_or_owned_by_their_module():
    if language() == "bash":
        report(shell_calls_outside_their_owner())
        return
    if language() == "r":
        report(r_faults())
        return
    if language() == "javascript":
        report(js_import_faults())
        return
    table = arch.load_table(RULE, "pure", "owners")
    folder = arch.package_dir(RULE, table)
    package = table["package"]
    others = set(arch.sisters(table))
    modules = arch.module_names(folder)
    faults = []
    for name in modules:
        found = arch.facts(arch.parse(RULE, folder, name), package, modules)
        for dotted in sorted(set(found["externals"])):
            if dotted.split(".")[0] in {package, *others}:
                continue
            if any(covers(dotted, free) for free in table["pure"]):
                continue
            keys = [k for k in table["owners"] if covers(dotted, k)]
            if not keys:
                faults.append(
                    f"{RULE}: {name} imports {dotted}, which has no owner and is not pure"
                )
                continue
            owner = table["owners"][max(keys, key=len)]
            if owner != name:
                faults.append(f"{RULE}: {name} imports {dotted}, owned by {owner}; call {owner}")
    assert not faults, "\n".join(faults)


@arch.clean_faults
def test_every_owner_row_is_used_by_its_owner():
    if language() == "bash":
        report(shell_owners_that_do_not_call())
        return
    if language() == "r":
        # The R check of owners runs with the uses, in the test above, so one Rscript run gives
        # all the faults.
        return
    if language() == "javascript":
        report(js_owner_faults())
        return
    table = arch.load_table(RULE, "pure", "owners")
    folder = arch.package_dir(RULE, table)
    modules = arch.module_names(folder)
    faults = []
    for key, owner in table["owners"].items():
        if owner not in modules:
            faults.append(f"{RULE}: {owner} does not import {key}; {owner} is not a module")
            continue
        found = arch.facts(arch.parse(RULE, folder, owner), table["package"], modules)
        if not any(covers(dotted, key) for dotted in found["externals"]):
            faults.append(f"{RULE}: {owner} does not import {key}")
    assert not faults, "\n".join(faults)
