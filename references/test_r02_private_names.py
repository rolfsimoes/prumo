# prumo R02: a private name does not cross a module.
"""A private name (one underscore) is not imported or used across modules or packages.

In a bash repo, each function carries the prefix of its module: `<prefix>_<module>_`. A module is
a .sh file under the `code` folders, named by its file; [modules] maps any other file to a name.

In an R repo, a dot at the start of a name means that NAMESPACE does not export the function. So an
exported one does not start with a dot, and any other starts with a dot and the module prefix:
[prefixes] `backend = "bck"` means `.bck_`. A module is an R file under the `code` folders, named by
its file without .R, or the group of files that [modules] names. S3 methods, infix operators and
the hooks of R are free of this. R03 checks which module uses which.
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
# R: a valid value of [prefixes], an infix operator, and the functions that R itself calls.
R_PREFIX = re.compile(r"[A-Za-z][A-Za-z0-9]*")
R_OPERATOR = re.compile(r"%.*%")
R_HOOKS = {".onLoad", ".onAttach", ".onUnload", ".onDetach", ".Last.lib"}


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


def r_prefixes(rows, modules):
    """(module -> its valid prefix, faults) of the [prefixes] rows of an R repo."""
    faults = [f"{RULE}: {m} is a module with no row in prefixes" for m in modules if m not in rows]
    valid = {}
    shared = {}
    for name, prefix in sorted(rows.items()):
        if name not in modules:
            faults.append(f"{RULE}: prefixes has a row for {name}, which is not a module")
        if not R_PREFIX.fullmatch(prefix):
            faults.append(f"{RULE}: prefixes.{name}: invalid prefix {prefix}")
        elif name in modules:
            valid[name] = prefix
            shared.setdefault(prefix, []).append(name)
    faults += [
        f"{RULE}: prefixes: {prefix} is the prefix of more than one module: {', '.join(names)}"
        for prefix, names in shared.items()
        if len(names) > 1
    ]
    return valid, faults


def r_name_fault(name, exported, module, prefix):
    """What is wrong with the name of an R function, or None; a prefix of None is not checked."""
    dotted = name.startswith(".")
    if exported:
        return "is exported and starts with a dot" if dotted else None
    if not dotted:
        return "is not exported and does not start with a dot"
    if prefix and not name.startswith(f".{prefix}_"):
        return f"is outside the prefix .{prefix}_ of module {module}"
    return None


def r_faults():
    """The function names of an R repo against NAMESPACE and [prefixes], and bad tables."""
    table = arch.load_r_table(RULE, required=("prefixes",))
    files = arch.r_files(table)
    module_of, faults = arch.r_modules(RULE, table, files)
    prefixes, prefix_faults = r_prefixes(table["prefixes"], sorted(set(module_of.values())))
    facts, namespace, read_faults = arch.r_facts(RULE, files)
    faults += prefix_faults + read_faults
    if not namespace["present"]:
        faults.append(f"{RULE}: {arch.NAMESPACE} is missing")
    if not namespace["present"] or namespace["broken"]:
        return faults
    free = arch.r_methods(facts, namespace) | R_HOOKS
    for rel, f in facts.items():
        module = module_of[rel]
        for name, (_, line) in sorted(f["defs"].items(), key=lambda row: row[1][1]):
            if name in free or R_OPERATOR.fullmatch(name):
                continue
            text = r_name_fault(name, name in namespace["exports"], module, prefixes.get(module))
            if text:
                faults.append(f"{RULE}: {rel}:{line}: {name} {text}")
    return faults


def js_faults():
    """The private names (a leading underscore) that a JavaScript module imports from another."""
    table = arch.js_table(RULE)
    modules = arch.js_modules(table)
    exports = {name: arch.js_exports(rel) for name, rel in modules.items()}
    faults = []
    for name, rel in sorted(modules.items()):
        for _, spec, imported in arch.js_imported_names(rel):
            target = arch.js_resolve(rel, spec, modules)
            if (
                target
                and target != name
                and imported.startswith("_")
                and imported in exports[target]
            ):
                faults.append(f"{RULE}: {name} imports private {target}.{imported}")
        for _, spec, used in arch.js_namespace_uses(rel):
            target = arch.js_resolve(rel, spec, modules)
            if target and target != name and used.startswith("_"):
                faults.append(f"{RULE}: {name} uses private {target}.{used}")
    return sorted(set(faults))


@arch.clean_faults
def test_no_private_name_crosses_a_module():
    if language() == "javascript":
        faults = js_faults()
        if faults:
            pytest.fail("\n".join(faults), pytrace=False)
        return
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
