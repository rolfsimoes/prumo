# prumo R02: a private name does not cross a module.
"""A private name (one underscore) is not imported or used across modules or packages.

In a bash repo, each function carries the prefix of its module: `<prefix>_<module>_`. A module is
a .sh file under the `code` folders, named by its file; [modules] maps any other file to a name.

In an R repo, a private function is one whose name starts with a dot. A module is an R file under
the `code` folders, named by its file without .R, or the group of files that [modules] names. A
module uses no private function of another module. An S3 method is not a separate name.
"""

import ast
import re

import architecture as arch
import pytest
from files import language

pytestmark = pytest.mark.unit

RULE = "R02"


# A function definition at the start of a line: `function name` or `name ()`.
FUNCTION = re.compile(r"^(function\s+([A-Za-z0-9_:.@-]+)|([A-Za-z0-9_:.@-]+)\s*\(\))", re.ASCII)
MODULE_NAME = re.compile(r"[a-z0-9]+", re.ASCII)


def shell_faults():
    """The functions of a bash repo that are outside the prefix of their module, and bad modules."""
    table = arch.load_shell_table(RULE, texts=("prefix",), lists=("code",), sections=("modules",))
    module_of = {rel: rel.rsplit("/", 1)[-1][:-3] for rel in arch.code_files(table, ".sh")}
    faults = []
    for rel, name in table["modules"].items():
        if (arch.ROOT / rel).is_file():
            module_of[rel] = name
        else:
            faults.append(f"{RULE}: {rel}: module file is missing")
    first = {}
    for rel in sorted(module_of):
        name = module_of[rel]
        if not MODULE_NAME.fullmatch(name):
            faults.append(f"{RULE}: {rel}: invalid module name {name}")
            continue
        if name in first:
            faults.append(f"{RULE}: {rel}: duplicate module {name}; first in {first[name]}")
            continue
        first[name] = rel
        want = f"{table['prefix']}_{name}_"
        for number, line in arch.shell_lines(rel):
            match = FUNCTION.match(line)
            function = match and (match.group(2) or match.group(3))
            if function and not function.startswith(want):
                faults.append(
                    f"{RULE}: {rel}:{number}: function {function} is outside module prefix {want}"
                )
    return faults


def r_faults():
    """The uses of a private function of another module, and faults of the code or tables."""
    table = arch.load_r_table(RULE)
    files = arch.r_files(table)
    module_of, faults = arch.r_modules(RULE, table, files)
    facts, parse_faults = arch.r_facts(RULE, files)
    faults += parse_faults
    definers = arch.r_definers(facts, module_of)
    methods = arch.r_methods(facts, arch.r_namespace())
    for rel in sorted(facts):
        module = module_of[rel]
        for name, number in sorted(set(facts[rel]["uses"]), key=lambda use: (use[1], use[0])):
            owners = definers.get(name, [])
            if not name.startswith(".") or name in methods or not owners or module in owners:
                continue
            faults.append(f"{RULE}: {rel}:{number}: {module} uses private {name} of {owners[0]}")
    return faults


@arch.clean_faults
def test_no_private_name_crosses_a_module():
    if language() in ("bash", "r"):
        faults = shell_faults() if language() == "bash" else r_faults()
        if faults:
            pytest.fail("\n".join(faults), pytrace=False)
        return
    table = arch.load_table(RULE)
    folder = arch.package_dir(RULE, table)
    package = table["package"]
    others = arch.sisters(table)
    modules = arch.module_names(folder)
    faults = []
    for name in modules:
        tree = arch.parse(RULE, folder, name)
        found = arch.facts(tree, package, modules)
        faults += [f"{RULE}: {name} imports private {p}" for p in found["private_imports"]]
        bound = dict(found["aliases"])
        for local, dotted in found["names"].items():
            parts = dotted.split(".")
            if len(parts) > 1 and parts[1] in others.get(parts[0], {}).get("modules", []):
                if len(parts) == 2:
                    bound[local] = dotted
                if len(parts) > 2 and arch.is_private(parts[2]):
                    faults.append(f"{RULE}: {name} imports private {dotted}")
            elif parts[0] in others and arch.is_private(parts[-1]):
                faults.append(f"{RULE}: {name} imports private {dotted}")
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in bound
                and arch.is_private(node.attr)
            ):
                faults.append(f"{RULE}: {name} uses private {bound[node.value.id]}.{node.attr}")
    assert not faults, "\n".join(sorted(set(faults)))
