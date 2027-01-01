# prumo R03: internal imports follow the declared table.
"""The internal imports of each module equal its row in the table, and the table has no cycle.

In an R repo, a module is an R file under the `code` folders, named by its file without .R, or the
group of files that [modules] names. A module uses another when it uses a function that the other
defines. A call of an S3 method is not a use of the module that defines it. The modules a module
uses equal its row in [imports]. A fault of a use names its file, line and function.

The optional key `layers` lists the layers of a Python or R repo, from the top to the bottom, each
a list of modules. Then a module uses only modules of its own layer and of the next layer down: a
use two layers down or upwards is a fault, also when [imports] lists it. The optional key `common`,
beside `layers`, lists the modules that any layer may use, and that use only common modules.
"""

import architecture as arch
import pytest
from files import language

pytestmark = pytest.mark.unit

RULE = "R03"
NOT_LISTED = "which its row in imports does not list"
NOT_NEXT_LAYER = "which is not in its own layer or in the next layer down"
NOT_COMMON = "which is in a layer, and a common module may use only common modules"
COMMON = 0  # the place of a common module; the layers count from 1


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
    """Raise a TableError when `layers` or `common` is present and has the wrong type."""
    layers = table.get("layers", [])
    if not isinstance(layers, list) or not all(
        isinstance(layer, list) and all(isinstance(x, str) for x in layer) for layer in layers
    ):
        raise arch.TableError(f"{RULE}: {arch.TABLE_FILE}: layers must be a list of lists of texts")
    common = table.get("common", [])
    if not isinstance(common, list) or not all(isinstance(x, str) for x in common):
        raise arch.TableError(f"{RULE}: {arch.TABLE_FILE}: common must be a list of texts")


def layer_order(table, modules):
    """(module -> its place, faults of the order); the place is the number of its layer, 1 on top.

    A module of `common` has the place COMMON. A module in no place, or in more than one, has no
    number. With no `layers` no module has one.
    """
    if "layers" not in table:
        return {}, [f"{RULE}: common: it needs layers"] if "common" in table else []
    layers = table["layers"]
    if not layers:
        return {}, [f"{RULE}: layers: no layer is declared"]
    places = {}
    for number, layer in enumerate(layers, 1):
        for name in set(layer):
            places.setdefault(name, []).append(number)
    common = set(table.get("common", []))
    faults = [f"{RULE}: layers: layer {n} is empty" for n, x in enumerate(layers, 1) if not x]
    for name in modules:
        if name not in places:
            if name not in common:
                faults.append(f"{RULE}: layers: {name} is in no layer")
            continue
        if len(places[name]) > 1:
            faults.append(f"{RULE}: layers: {name} is in more than one layer")
        if name in common:
            faults.append(f"{RULE}: layers: {name} is in a layer and in common")
    for key, names in (("layers", places), ("common", common)):
        faults += [
            f"{RULE}: {key}: {name} is not a module" for name in sorted(set(names) - set(modules))
        ]
    for name in common:
        places.setdefault(name, []).append(COMMON)
    return {name: found[0] for name, found in places.items() if len(found) == 1}, faults


def order_fault(layer_of, user, used):
    """Why the order bars this use, or None; it bars nothing when one of the two has no place."""
    if user not in layer_of or used not in layer_of or layer_of[used] == COMMON:
        return None
    if layer_of[user] == COMMON:
        return NOT_COMMON
    return None if layer_of[used] - layer_of[user] in (0, 1) else NOT_NEXT_LAYER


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
                if why := order_fault(layer_of, module, owner):
                    use_faults.append(f"{use}, {why}")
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


def check_imports_type(table):
    """Raise a TableError when [imports] is missing or is not a table of lists of texts."""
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


def bash_table():
    """The tables of a bash repo for R03."""
    table = arch.load_shell_table(RULE, lists=("code",))
    check_imports_type(table)
    return table


def js_imports_table():
    """The tables of a JavaScript repo for R03."""
    table = arch.js_table(RULE)
    check_imports_type(table)
    return table


def uses_of_bash(table):
    """(modules, uses): each module to [(file, line, used module)] of its file."""
    files = arch.code_files(table)
    uses = {rel: [(rel, n, t) for n, t in arch.bash_sources(table, rel)] for rel in files}
    return files, uses


def uses_of_js(table):
    """(modules, uses): each module name to [(file, line, used module)] of its file."""
    by_name = arch.js_modules(table)
    uses = {}
    for name, rel in by_name.items():
        uses[name] = [
            (rel, line, target)
            for line, spec in arch.js_imports(rel)
            if (target := arch.js_resolve(rel, spec, by_name))
        ]
    return sorted(by_name), uses


def module_faults(table, modules, uses):
    """The faults of a bash or JavaScript repo: [imports] against the modules, uses and cycles."""
    imports = table["imports"]
    faults = [
        f"{RULE}: {m} is a module with no row in imports" for m in modules if m not in imports
    ]
    faults += [
        f"{RULE}: imports has a row for {m}, which is not a module"
        for m in imports
        if m not in modules
    ]
    layer_of, order_faults = layer_order(table, modules)
    faults += order_faults
    used = {m: set() for m in modules}
    for module in modules:
        for rel, line, target in sorted(uses[module], key=lambda u: (u[0], u[1], u[2])):
            if target == module:
                continue
            used[module].add(target)
            use = f"{RULE}: {rel}:{line}: {module} uses {target}"
            if why := order_fault(layer_of, module, target):
                faults.append(f"{use}, {why}")
            elif module in imports and target not in imports[module]:
                faults.append(f"{use}, {NOT_LISTED}")
    faults += [
        f"{RULE}: {m} lists {t} in imports but does not import it"
        for m in modules
        if m in imports
        for t in sorted(set(imports[m]) - used[m])
    ]
    faults += [f"{RULE}: import cycle {' -> '.join(c)}" for c in cycles(imports)]
    return faults


@arch.clean_faults
def test_the_modules_are_the_ones_in_the_table():
    if language() in ("bash", "javascript"):
        if language() == "bash":
            table = bash_table()
            modules, uses = uses_of_bash(table)
        else:
            table = js_imports_table()
            modules, uses = uses_of_js(table)
        faults = module_faults(table, modules, uses)
        if faults:
            pytest.fail("\n".join(faults), pytrace=False)
        return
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
    if language() in ("r", "bash", "javascript"):
        return  # the first test checks a repo that is not Python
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
    if language() in ("r", "bash", "javascript"):
        return  # the first test checks a repo that is not Python
    table = python_table()
    folder = arch.package_dir(RULE, table)
    modules = arch.module_names(folder)
    layer_of, faults = layer_order(table, modules)
    for name in modules:
        used = arch.facts(arch.parse(RULE, folder, name), table["package"], modules)["internals"]
        wrong = {t: why for t in used if (why := order_fault(layer_of, name, t))}
        faults += [f"{RULE}: {name} uses {t}, {wrong[t]}" for t in sorted(wrong)]
        if name not in table["imports"]:
            continue
        listed = set(table["imports"][name])
        faults += [
            f"{RULE}: {name} imports {t}, {NOT_LISTED}" for t in sorted(used - listed - set(wrong))
        ]
        faults += [
            f"{RULE}: {name} lists {t} in imports but does not import it"
            for t in sorted(listed - used)
        ]
    assert not faults, "\n".join(faults)


@arch.clean_faults
def test_the_table_has_no_import_cycle():
    if language() in ("r", "bash", "javascript"):
        return  # the first test checks a repo that is not Python
    table = python_table()
    found = cycles(table["imports"])
    assert not found, "\n".join(f"{RULE}: import cycle {' -> '.join(c)}" for c in found)


@arch.clean_faults
def test_sister_packages_are_imported_as_declared():
    if language() in ("r", "bash", "javascript"):
        return  # the first test checks a repo that is not Python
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
