# prumo R03: internal imports follow the declared table.
"""The internal imports of each module equal its row in the table, and the table has no cycle.

In an R repo, a module is an R file under the `code` folders, named by its file without .R, or the
group of files that [modules] names. A module uses another when it uses a function that the other
defines. A call of an S3 method is not a use of the module that defines it. The modules a module
uses equal its row in [imports].
"""

import architecture as arch
import pytest
from files import language

pytestmark = pytest.mark.unit

RULE = "R03"


def cycles(graph):
    """The import cycles of a table, each as a list of names that starts and ends alike."""
    found = []
    state = {}

    def visit(node, path):
        state[node] = "open"
        for target in graph.get(node, []):
            if state.get(target) == "open":
                found.append(
                    [*path[path.index(target) :], target] if target in path else [node, target]
                )
            elif target not in state:
                visit(target, [*path, target])
        state[node] = "done"

    for start in sorted(graph):
        if start not in state:
            visit(start, [start])
    return found


def r_imports_table():
    """The tables of an R repo for R03; [imports] maps a module to a list of module names."""
    table = arch.load_r_table(RULE)
    if "imports" not in table:
        raise arch.TableError(f"{RULE}: {arch.TABLE_FILE}: missing key imports")
    if not isinstance(table["imports"], dict):
        raise arch.TableError(f"{RULE}: {arch.TABLE_FILE}: imports must be a table")
    bad = [
        f"{RULE}: {arch.TABLE_FILE}: imports.{key} must be a list of texts"
        for key, row in table["imports"].items()
        if not isinstance(row, list) or not all(isinstance(x, str) for x in row)
    ]
    if bad:
        raise arch.TableError("\n".join(bad))
    return table


def r_faults():
    """The faults of an R repo: the modules against [imports], their uses, and cycles."""
    table = r_imports_table()
    imports = table["imports"]
    files = arch.r_files(table)
    module_of, faults = arch.r_modules(RULE, table, files)
    facts, parse_faults = arch.r_facts(RULE, files)
    faults += parse_faults
    modules = sorted(set(module_of.values()))
    faults += [
        f"{RULE}: {m} is a module with no row in imports" for m in modules if m not in imports
    ]
    faults += [
        f"{RULE}: imports has a row for {m}, which is not a module"
        for m in imports
        if m not in modules
    ]
    definers = arch.r_definers(facts, module_of)
    methods = arch.r_methods(facts, arch.r_namespace())
    # A module with a file that does not parse has unknown uses: its unused rows are not checked.
    unknown = {module_of[rel] for rel in files if rel not in facts}
    used = {m: set() for m in modules}
    for rel, f in facts.items():
        module = module_of[rel]
        for name, _ in f["uses"]:
            owners = [] if name in methods else definers.get(name, [])
            if owners and module not in owners:
                used[module].update(owners)
    for m in modules:
        if m not in imports:
            continue
        listed = set(imports[m])
        faults += [
            f"{RULE}: {m} uses {t}, which its row in imports does not list"
            for t in sorted(used[m] - listed)
        ]
        faults += [
            f"{RULE}: {m} lists {t} in imports but does not import it"
            for t in sorted(listed - used[m])
            if m not in unknown
        ]
    faults += [f"{RULE}: import cycle {' -> '.join(c)}" for c in cycles(imports)]
    return faults


@arch.clean_faults
def test_the_modules_are_the_ones_in_the_table():
    if language() == "r":
        faults = r_faults()
        if faults:
            pytest.fail("\n".join(faults), pytrace=False)
        return
    table = arch.load_table(RULE, "imports")
    folder = arch.package_dir(RULE, table)
    modules = arch.module_names(folder)
    faults = [
        f"{RULE}: {table['package']}/{sub} is a subpackage; only a flat package is supported"
        for sub in arch.subpackages(folder)
    ]
    faults += [
        f"{RULE}: {m} is a module with no row in imports"
        for m in modules
        if m not in table["imports"]
    ]
    faults += [
        f"{RULE}: imports has a row for {m}, which is not a module"
        for m in table["imports"]
        if m not in modules
    ]
    assert not faults, "\n".join(faults)


@arch.clean_faults
def test_internal_imports_are_relative_and_exist():
    if language() == "r":
        return  # the first test checks an R repo, with one Rscript run
    table = arch.load_table(RULE, "imports")
    folder = arch.package_dir(RULE, table)
    modules = arch.module_names(folder)
    faults = []
    for name in modules:
        found = arch.facts(arch.parse(RULE, folder, name), table["package"], modules)
        faults += [f"{RULE}: {name} has a {text}" for text in found["bad_internal"]]
        faults += [
            f"{RULE}: {name} has {text}; use a relative import" for text in found["package_imports"]
        ]
    assert not faults, "\n".join(faults)


@arch.clean_faults
def test_internal_imports_equal_the_table():
    if language() == "r":
        return  # the first test checks an R repo, with one Rscript run
    table = arch.load_table(RULE, "imports")
    folder = arch.package_dir(RULE, table)
    modules = arch.module_names(folder)
    faults = []
    for name in modules:
        if name not in table["imports"]:
            continue
        found = arch.facts(arch.parse(RULE, folder, name), table["package"], modules)
        listed = set(table["imports"][name])
        faults += [
            f"{RULE}: {name} imports {t}, which its row in imports does not list"
            for t in sorted(found["internals"] - listed)
        ]
        faults += [
            f"{RULE}: {name} lists {t} in imports but does not import it"
            for t in sorted(listed - found["internals"])
        ]
    assert not faults, "\n".join(faults)


@arch.clean_faults
def test_the_table_has_no_import_cycle():
    if language() == "r":
        return  # the first test checks an R repo, with one Rscript run
    table = arch.load_table(RULE, "imports")
    found = cycles(table["imports"])
    assert not found, "\n".join(f"{RULE}: import cycle {' -> '.join(c)}" for c in found)


@arch.clean_faults
def test_sister_packages_are_imported_as_declared():
    if language() == "r":
        return  # the first test checks an R repo, with one Rscript run
    table = arch.load_table(RULE, "imports")
    folder = arch.package_dir(RULE, table)
    modules = arch.module_names(folder)
    faults = []
    for sister, spec in arch.sisters(table).items():
        listed = set(spec["modules"])
        for owner, row in spec["users"].items():
            where = f"packages.{sister}.users"
            if owner not in modules:
                faults.append(f"{RULE}: {where} has a row for {owner}, which is not a module")
            if not row:
                faults.append(f"{RULE}: {where} has an empty row for {owner}")
            faults += [
                f"{RULE}: {where} lists {sister}.{x} for {owner}, which is not in modules"
                for x in row
                if x not in listed
            ]
        for name in modules:
            used, problems = arch.sister_imports(arch.parse(RULE, folder, name), sister, listed)
            faults += [f"{RULE}: {name}: {text}" for text in problems]
            row = set(spec["users"].get(name, []))
            faults += [
                f"{RULE}: {name} imports {sister}.{x}, which users does not list for it"
                for x in sorted(used - row)
            ]
            faults += [
                f"{RULE}: {name} lists {sister}.{x} in users but does not import it"
                for x in sorted(row - used)
            ]
    assert not faults, "\n".join(faults)
