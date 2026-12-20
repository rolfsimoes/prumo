# prumo R03: internal imports follow the declared table.
"""The internal imports of each module equal its row in the table, and the table has no cycle.

In an R repo, a module is an R file under the `code` folders, named by its file without .R, or the
group of files that [modules] names. A module uses another when it uses a function that the other
defines. A call of an S3 method is not a use of the module that defines it. The modules a module
uses equal its row in [imports]. A fault of a use names its file, line and function.

The optional key `layers` lists the layers of a Python or R repo, from the top to the bottom, each
a list of modules. Then a module uses only modules of the next layer down: a use two layers down,
upwards or inside one layer is a fault, also when [imports] lists it.
"""

import architecture as arch
import pytest
from files import language

pytestmark = pytest.mark.unit

RULE = "R03"
NOT_LISTED = "which its row in imports does not list"
NOT_NEXT_LAYER = "which is not in the next layer down"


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


def check_layers_type(table):
    """Raise a TableError when `layers` is present and is not a list of lists of texts."""
    layers = table.get("layers", [])
    if not isinstance(layers, list) or not all(
        isinstance(layer, list) and all(isinstance(x, str) for x in layer) for layer in layers
    ):
        raise arch.TableError(f"{RULE}: {arch.TABLE_FILE}: layers must be a list of lists of texts")


def layer_order(table, modules):
    """(module -> the number of its layer, faults of the order); layer 1 is the top one.

    A module in no layer, or in more than one, has no number. With no `layers` no module has one.
    """
    if "layers" not in table:
        return {}, []
    layers = table["layers"]
    if not layers:
        return {}, [f"{RULE}: layers: no layer is declared"]
    places = {}
    for number, layer in enumerate(layers, 1):
        for name in set(layer):
            places.setdefault(name, []).append(number)
    faults = [f"{RULE}: layers: layer {n} is empty" for n, x in enumerate(layers, 1) if not x]
    for name in modules:
        if name not in places:
            faults.append(f"{RULE}: layers: {name} is in no layer")
        elif len(places[name]) > 1:
            faults.append(f"{RULE}: layers: {name} is in more than one layer")
    faults += [
        f"{RULE}: layers: {name} is not a module" for name in sorted(places) if name not in modules
    ]
    return {name: found[0] for name, found in places.items() if len(found) == 1}, faults


def breaks_order(layer_of, user, used):
    """True when both modules have a layer and the used one is not in the next layer down."""
    if user not in layer_of or used not in layer_of:
        return False
    return layer_of[used] != layer_of[user] + 1


def python_table():
    """The tables of a Python repo for R03."""
    table = arch.load_table(RULE, "imports")
    check_layers_type(table)
    return table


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
    check_layers_type(table)
    return table


def r_faults():
    """The faults of an R repo: the modules against [imports], their uses, and cycles."""
    table = r_imports_table()
    imports = table["imports"]
    files = arch.r_files(table)
    module_of, faults = arch.r_modules(RULE, table, files)
    facts, namespace, read_faults = arch.r_facts(RULE, files)
    faults += read_faults
    modules = sorted(set(module_of.values()))
    faults += [
        f"{RULE}: {m} is a module with no row in imports" for m in modules if m not in imports
    ]
    faults += [
        f"{RULE}: imports has a row for {m}, which is not a module"
        for m in imports
        if m not in modules
    ]
    layer_of, order_faults = layer_order(table, modules)
    faults += order_faults
    definers = arch.r_definers(facts, module_of)
    methods = arch.r_methods(facts, namespace)
    # A module with a file that does not parse has unknown uses: its unused rows are not checked.
    unknown = {module_of[rel] for rel in files if rel not in facts}
    used = {m: set() for m in modules}
    use_faults = []
    for rel, f in facts.items():
        module = module_of[rel]
        for name, line in sorted(f["uses"], key=lambda use: (use[1], use[0])):
            owners = [] if name in methods else definers.get(name, [])
            if module in owners:
                continue
            used[module].update(owners)
            for owner in owners:
                use = f"{RULE}: {rel}:{line}: {module} uses {name} of {owner}"
                if breaks_order(layer_of, module, owner):
                    use_faults.append(f"{use}, {NOT_NEXT_LAYER}")
                elif module in imports and owner not in imports[module]:
                    use_faults.append(f"{use}, {NOT_LISTED}")
    if not namespace["broken"]:  # with a broken one, a call of a method looks like a use
        faults += use_faults
    faults += [
        f"{RULE}: {m} lists {t} in imports but does not import it"
        for m in modules
        if m in imports and m not in unknown
        for t in sorted(set(imports[m]) - used[m])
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
    table = python_table()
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
    table = python_table()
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
    table = python_table()
    folder = arch.package_dir(RULE, table)
    modules = arch.module_names(folder)
    layer_of, faults = layer_order(table, modules)
    for name in modules:
        used = arch.facts(arch.parse(RULE, folder, name), table["package"], modules)["internals"]
        wrong = {t for t in used if breaks_order(layer_of, name, t)}
        faults += [f"{RULE}: {name} uses {t}, {NOT_NEXT_LAYER}" for t in sorted(wrong)]
        if name not in table["imports"]:
            continue
        listed = set(table["imports"][name])
        faults += [
            f"{RULE}: {name} imports {t}, {NOT_LISTED}" for t in sorted(used - listed - wrong)
        ]
        faults += [
            f"{RULE}: {name} lists {t} in imports but does not import it"
            for t in sorted(listed - used)
        ]
    assert not faults, "\n".join(faults)


@arch.clean_faults
def test_the_table_has_no_import_cycle():
    if language() == "r":
        return  # the first test checks an R repo, with one Rscript run
    table = python_table()
    found = cycles(table["imports"])
    assert not found, "\n".join(f"{RULE}: import cycle {' -> '.join(c)}" for c in found)


@arch.clean_faults
def test_sister_packages_are_imported_as_declared():
    if language() == "r":
        return  # the first test checks an R repo, with one Rscript run
    table = python_table()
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
