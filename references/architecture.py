# prumo R01 R02 R03 R06 R20: the architecture facts of the package.
"""The facts the architecture checks share: the table file and the imports and names of a package.

The tables of a repo are in .prumo.toml, the consumer file at the repo top. The package is flat: its
modules are the .py files in its folder. The file is read when a test runs, never at import.
A bash repo has other tables (`prefix`, `code`, [owners], [modules]); the shell part below reads
them and the files under the code folders. An R repo uses `code`, [owners], [modules], [prefixes],
[imports] and [contracts]; the R part below reads its code and its NAMESPACE file with R's own
parsers.
"""

import ast
import fnmatch
import functools
import re
import shutil
import subprocess

import pytest
from files import DECLARATION as TABLE_FILE
from files import ROOT, DeclarationError, declaration

KINDS = {
    "package": str,
    "pure": list,
    "owners": dict,
    "imports": dict,
    "restricted": dict,
    "packages": dict,
}


class TableError(AssertionError):
    """The table file is missing, not valid, or lacks a key a rule needs."""


def clean_faults(test):
    """Wrap a test: a TableError fails it with its one line, with no traceback."""

    @functools.wraps(test)
    def run(*args, **kwargs):
        try:
            test(*args, **kwargs)
        except TableError as error:
            message = str(error)
        else:
            return
        pytest.fail(message, pytrace=False)

    return run


def _read(rule):
    """The declaration, read by files.py; a wrong file fails as a TableError."""
    try:
        return declaration(rule)
    except DeclarationError as error:
        raise TableError(str(error)) from error


def load_table(rule, *keys):
    """The table of the repo; fails with a clear message when the file or a key is wrong."""
    table = _read(rule)
    for key in ("package", *keys):
        if key not in table:
            raise TableError(f"{rule}: {TABLE_FILE} has no '{key}'")
    for key, kind in KINDS.items():
        if key in table and not isinstance(table[key], kind):
            raise TableError(f"{rule}: {TABLE_FILE} has a wrong type for '{key}'")
    _check_sisters(rule, table)
    return table


def _check_sisters(rule, table):
    """Fail when a sister package spec is not a table with a modules list and a users table."""
    for name, spec in table.get("packages", {}).items():
        where = f"packages.{name}"
        if not isinstance(spec, dict):
            raise TableError(f"{rule}: {TABLE_FILE}: '{where}' must be a table")
        for key, kind in (("modules", list), ("users", dict)):
            if key not in spec:
                raise TableError(f"{rule}: {TABLE_FILE} has no '{where}.{key}'")
            if not isinstance(spec[key], kind):
                raise TableError(f"{rule}: {TABLE_FILE} has a wrong type for '{where}.{key}'")


def package_dir(rule, table):
    """The folder of the package."""
    folder = ROOT / table["package"]
    if not folder.is_dir():
        raise TableError(f"{rule}: the package folder {table['package']} is missing")
    return folder


def module_names(folder):
    """The modules of a flat package: the stems of its top-level .py files, sorted."""
    return sorted(path.stem for path in folder.glob("*.py"))


def subpackages(folder):
    """The subfolders that hold a .py file, other than __pycache__."""
    found = []
    for sub in sorted(folder.iterdir()):
        if not sub.is_dir() or sub.name == "__pycache__":
            continue
        if any("__pycache__" not in p.parts for p in sub.rglob("*.py")):
            found.append(sub.name)
    return found


def sisters(table):
    """The declared sister packages: name -> {"modules": [...], "users": {...}}."""
    found = {}
    for name, spec in table.get("packages", {}).items():
        found[name] = {"modules": list(spec["modules"]), "users": dict(spec["users"])}
    return found


def parse(rule, folder, name):
    """The syntax tree of one module."""
    path = folder / f"{name}.py"
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError, OSError) as error:
        raise TableError(f"{rule}: {name}.py cannot be parsed: {error}") from error


def is_private(name):
    """A name that starts with an underscore and is not a dunder name."""
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def internal_targets(node, modules):
    """The internal modules an ImportFrom of level 1 names; None for a higher level."""
    if node.level != 1:
        return None
    if node.module:
        return {node.module.split(".")[0]}
    return {a.name if a.name in modules else "__init__" for a in node.names}


def facts(tree, package, modules):
    """The imports and bindings of one module.

    Keys: externals (dotted names), internals (target modules), bad_internal (texts),
    package_imports (texts), private_imports (texts), names (local name -> dotted external
    name) and aliases (local name -> internal module).
    """
    found = {
        "externals": [],
        "internals": set(),
        "bad_internal": [],
        "package_imports": [],
        "private_imports": [],
        "names": {},
        "aliases": {},
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                found["externals"].append(a.name)
                top = a.name.split(".")[0]
                found["names"][a.asname or top] = a.name if a.asname else top
                if a.name.split(".")[0] == package:
                    found["package_imports"].append(f"import {a.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                _relative(node, modules, found)
                continue
            for a in node.names:
                dotted = f"{node.module}.{a.name}"
                found["externals"].append(dotted)
                found["names"][a.asname or a.name] = dotted
            if node.module.split(".")[0] == package:
                found["package_imports"].append(f"from {node.module} import ...")
    return found


def _relative(node, modules, found):
    """Record a relative import."""
    targets = internal_targets(node, modules)
    if targets is None:
        found["bad_internal"].append(f"relative import of level {node.level}")
        return
    for target in sorted(targets):
        if target != "__init__" and target not in modules:
            found["bad_internal"].append(f".{target}, which is not a module")
        found["internals"].add(target)
    for a in node.names:
        if node.module:
            if is_private(a.name):
                found["private_imports"].append(f"{node.module}.{a.name}")
        elif a.name in modules:
            found["aliases"][a.asname or a.name] = a.name
        elif is_private(a.name):
            found["private_imports"].append(a.name)


def sister_imports(tree, name, sister_modules):
    """(submodules of the sister package this module imports, problems) of one tree."""
    used = set()
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == name:
                    problems.append(f"import {a.name}; use a from import")
        elif isinstance(node, ast.ImportFrom) and not node.level:
            parts = node.module.split(".")
            if parts[0] != name:
                continue
            if len(parts) > 1:
                if parts[1] in sister_modules:
                    used.add(parts[1])
                else:
                    problems.append(f"from {node.module} import ...; {parts[1]} is not listed")
                continue
            for a in node.names:
                if a.name in sister_modules:
                    used.add(a.name)
                else:
                    problems.append(f"from {name} import {a.name}; {a.name} is not listed")
    return used, problems


def resolve(node, names):
    """The dotted use of an attribute chain rooted at a name, or None.

    The root name is replaced by what it is bound to.
    """
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    root = names.get(node.id, node.id)
    return ".".join([root, *reversed(parts)])


def uses(tree, names):
    """The set of dotted uses: the longest chain at each place, and each from import."""
    found = set()
    inner = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and id(node) not in inner:
            use = resolve(node, names)
            if use is not None:
                found.add(use)
        elif isinstance(node, ast.ImportFrom) and not node.level:
            found.update(f"{node.module}.{a.name}" for a in node.names)
    return found


def attribute_names(tree):
    """The names of all attributes in a tree, on any base."""
    return {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}


def best_key(use, keys):
    """The key of the most parts that matches the first parts of the use, or None."""
    parts = use.split(".")
    best = None
    for key in keys:
        if key.startswith("*."):
            continue
        key_parts = key.split(".")
        if len(key_parts) > len(parts):
            continue
        if all(fnmatch.fnmatchcase(p, k) for p, k in zip(parts, key_parts, strict=False)):
            if best is None or len(key_parts) > len(best.split(".")):
                best = key
    return best


# --- the shell part: the tables and files of a bash repo -----------------------------------------


def load_shell_table(rule, texts=(), lists=(), sections=(), required=()):
    """The table of a bash repo; fails when a key is missing or a value has the wrong type.

    texts and lists name the top keys that must be a text or a list. Each section is a
    table of texts; it may be missing, unless required also names it.
    """
    table = _read(rule)
    for keys, kind, word in ((texts, str, "text"), (lists, list, "list")):
        for key in keys:
            if key not in table:
                raise TableError(f"{rule}: {TABLE_FILE}: missing key {key}")
            if not isinstance(table[key], kind):
                raise TableError(f"{rule}: {TABLE_FILE}: {key} must be a {word}")
    for name in sections:
        if name in required and name not in table:
            raise TableError(f"{rule}: {TABLE_FILE}: missing key {name}")
        rows = table.setdefault(name, {})
        if not isinstance(rows, dict):
            raise TableError(f"{rule}: {TABLE_FILE}: {name} must be a table")
        bad = [
            f"{rule}: {TABLE_FILE}: {name}.{key} must be a text"
            for key, value in rows.items()
            if not isinstance(value, str)
        ]
        if bad:
            raise TableError("\n".join(bad))
    return table


def code_files(table, suffix=""):
    """The files under the code folders, as sorted relative paths; a missing folder is skipped."""
    found = set()
    for folder in table["code"]:
        if not isinstance(folder, str) or not folder.rstrip("/"):
            continue
        folder = folder.rstrip("/")
        base = ROOT / folder
        if not base.is_dir():
            continue
        for path in base.rglob(f"*{suffix}"):
            if path.is_file() and not path.is_symlink():
                found.add(f"{folder}/{path.relative_to(base).as_posix()}")
    return sorted(found)


def shell_lines(rel):
    """The lines of a file, numbered from 1, split on newlines only, read as text in any case."""
    try:
        data = (ROOT / rel).read_bytes()
    except OSError:
        return []
    text = data.decode("utf-8", errors="replace")
    return list(enumerate(text.split("\n"), 1))


# --- the R part: the tables, modules and code facts of an R package ------------------------------

R_SUFFIXES = (".R", ".r")
# A [modules] key with one of these characters is a glob.
GLOB = re.compile(r"[*?[]")
# A valid module name of [modules].
R_MODULE_NAME = re.compile(r"[A-Za-z0-9._-]+")
# The file that says what an R package exports and imports.
NAMESPACE = "NAMESPACE"
# The R code that reads the files and NAMESPACE: the repo top is its argument, the files come on
# stdin. Each output line is tab-separated: file, kind, then the fields of the kind. The fields are
# escaped as R shows a string, so a tab or a line end in a name does not split a line.
#   def <name> <generic|plain> <line>   a top-level `name <- function` or `name = function`
#   use <name> <line>            a symbol, function call or %op%, not after $, @, :: or :::;
#                                a symbol that an enclosing function binds (a formal argument,
#                                a loop variable, or a `<-` or `=` target at any depth of its
#                                body, outside its nested functions) is not a use
#   ns <package> <name> <line>   package::name or package:::name
#   lib <package> <line>         library, require, requireNamespace or loadNamespace
#   error <message>              the file does not parse, or R cannot read NAMESPACE
# The lines of NAMESPACE, which R's parseNamespaceFile reads:
#   export <name>                a name of export, or a function that exportPattern matches
#   import <package>             import(package)
#   from <package> <name>        importFrom(package, name); the name is the one the package uses
#   method <generic> <class> <function>   S3method(generic, class) or with a third argument
R_READER = r"""
root <- commandArgs(TRUE)[1]
rels <- readLines(file("stdin"), warn = FALSE)
loaders <- c("library", "require", "requireNamespace", "loadNamespace")
emit <- function(rel, kind, ...) {
  fields <- lapply(list(...), encodeString)
  if (0L %in% lengths(fields)) return(invisible())
  cat(paste0(do.call(paste, c(list(rel, kind), fields, sep = "\t")), "\n"), sep = "")
}
fail <- function(rel, e) {
  text <- strsplit(conditionMessage(e), "\n", fixed = TRUE)[[1]][1]
  text <- sub("^:", "", sub(file.path(root, rel), "", text, fixed = TRUE))
  cat(rel, "\terror\t", gsub("[\t\r]", " ", text), "\n", sep = "")
}
unquote <- function(x) gsub("^[`'\"]|[`'\"]$", "", x)
defined <- character()
for (rel in rels) {
  path <- file.path(root, rel)
  exprs <- tryCatch(
    parse(path, keep.source = TRUE, encoding = "UTF-8"),
    error = function(e) e
  )
  if (inherits(exprs, "error")) {
    fail(rel, exprs)
    next
  }
  starts <- vapply(attr(exprs, "srcref"), function(ref) ref[1L], 1L)
  for (k in seq_along(exprs)) {
    e <- exprs[[k]]
    if (!is.call(e) || length(e) != 3L) next
    if (!(as.character(e[[1]])[1] %in% c("<-", "=", "<<-"))) next
    lhs <- e[[2]]
    rhs <- e[[3]]
    if (!(is.symbol(lhs) || is.character(lhs))) next
    if (!is.call(rhs) || !identical(rhs[[1]], as.name("function"))) next
    kind <- if ("UseMethod" %in% all.names(rhs)) "generic" else "plain"
    emit(rel, "def", as.character(lhs), kind, starts[k])
    defined <- c(defined, as.character(lhs))
  }
  pd <- utils::getParseData(exprs, includeText = TRUE)
  if (is.null(pd) || nrow(pd) == 0L) next
  pd <- pd[order(pd$line1, pd$col1, -pd$line2, -pd$col2), ]
  tok <- pd$token
  txt <- pd$text
  par <- pd$parent
  line <- pd$line1
  after <- unique(par[tok %in% c("'$'", "'@'", "NS_GET", "NS_GET_INT")])
  for (i in which(tok == "SYMBOL_PACKAGE")) {
    kids <- which(par == par[i])
    name <- kids[tok[kids] %in% c("SYMBOL_FUNCTION_CALL", "SYMBOL", "STR_CONST")]
    emit(rel, "ns", unquote(txt[i]), if (length(name)) unquote(txt[name[1]]) else "", line[i])
  }
  for (i in which(tok == "SYMBOL_FUNCTION_CALL" & txt %in% loaders)) {
    call <- par[match(par[i], pd$id)]
    kids <- which(par == call)
    open <- match("'('", tok[kids])
    if (is.na(open)) next
    rest <- kids[-seq_len(open)]
    first <- rest[tok[rest] == "expr"]
    if (!length(first)) next
    leaf <- which(par == pd$id[first[1]])
    if (length(leaf) == 1L && tok[leaf] %in% c("SYMBOL", "STR_CONST")) {
      emit(rel, "lib", unquote(txt[leaf]), line[i])
    }
  }
  local <- rep(FALSE, length(tok))
  below <- function(top) {
    desc <- top
    repeat {
      more <- setdiff(pd$id[par %in% desc], desc)
      if (!length(more)) break
      desc <- c(desc, more)
    }
    desc
  }
  funs <- unique(par[tok == "FUNCTION" | startsWith(tok, "'\\")])
  scope <- lapply(funs, below)
  sets <- (tok == "EQ_ASSIGN" | tok == "LEFT_ASSIGN") & txt != "<<-"
  for (n in seq_along(funs)) {
    f <- funs[n]
    kids <- which(par == f)
    bound <- txt[kids[tok[kids] == "SYMBOL_FORMALS"]]
    body <- kids[tok[kids] == "expr"]
    own <- below(pd$id[body[length(body)]])
    for (g in setdiff(intersect(funs, own), f)) own <- setdiff(own, scope[[match(g, funs)]])
    mine <- pd$id %in% own
    loops <- which(mine & tok == "SYMBOL" & pd$token[match(par, pd$id)] %in% "forcond")
    bound <- c(bound, txt[loops])
    for (a in which(mine & sets)) {
      parts <- which(par == par[a])
      leaf <- which(par == pd$id[parts[1]])
      if (length(leaf) == 1L && tok[leaf] == "SYMBOL") bound <- c(bound, txt[leaf])
    }
    for (a in which(mine & tok == "RIGHT_ASSIGN" & txt != "->>")) {
      parts <- which(par == par[a] & tok == "expr")
      leaf <- which(par == pd$id[parts[length(parts)]])
      if (length(leaf) == 1L && tok[leaf] == "SYMBOL") bound <- c(bound, txt[leaf])
    }
    if (!length(bound)) next
    desc <- scope[[n]]
    local <- local | (tok == "SYMBOL" & pd$id %in% desc & unquote(txt) %in% unquote(bound))
  }
  calls <- c("SYMBOL_FUNCTION_CALL", "SYMBOL", "SPECIAL")
  use <- which(tok %in% calls & !(par %in% after) & !local)
  seen <- unique(data.frame(name = unquote(txt[use]), line = line[use]))
  emit(rel, "use", seen$name, seen$line)
}
ns <- tryCatch({
  ns <- parseNamespaceFile(basename(root), dirname(root), mustExist = FALSE)
  matched <- lapply(ns$exportPatterns, grep, defined, value = TRUE)
  ns$exports <- c(ns$exports, unlist(matched))
  ns
}, error = function(e) e)
if (inherits(ns, "error")) {
  fail("NAMESPACE", ns)
} else {
  emit("NAMESPACE", "export", ns$exports)
  for (i in ns$imports) {
    if (is.character(i) || !is.null(i$except)) {
      emit("NAMESPACE", "import", i[[1]])
    } else {
      new <- names(i[[2]])
      names <- if (is.null(new)) i[[2]] else ifelse(nzchar(new), new, i[[2]])
      emit("NAMESPACE", "from", i[[1]], names)
    }
  }
  s3 <- ns$S3methods
  fun <- ifelse(is.na(s3[, 3]), paste(s3[, 1], s3[, 2], sep = "."), s3[, 3])
  emit("NAMESPACE", "method", s3[, 1], s3[, 2], fun)
}
"""


def load_r_table(rule, sections=(), required=()):
    """The table of an R repo: `code` and the text tables [modules], sections and required ones."""
    names = ("modules", *sections, *required)
    return load_shell_table(rule, lists=("code",), sections=names, required=required)


def r_files(table):
    """The R files under the code folders, as sorted relative paths."""
    return [rel for rel in code_files(table) if rel.endswith(R_SUFFIXES)]


def glob_match(key, rel):
    """True when the path matches the glob key; `*` and `?` do not match `/`.

    A key that is not a valid pattern, such as `[z-a]`, matches nothing.
    """
    out = []
    i = 0
    while i < len(key):
        c = key[i]
        i += 1
        if c == "*":
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        elif c == "[":
            j = i + 1 if key[i : i + 1] == "!" else i
            j = key.find("]", j + 1 if key[j : j + 1] == "]" else j)
            if j < 0:
                out.append(r"\[")
                continue
            inside = key[i:j].replace("\\", "\\\\")
            i = j + 1
            if inside.startswith("!"):
                inside = "^" + inside[1:]
            elif inside.startswith("^"):
                inside = "\\" + inside
            out.append(f"[{inside}]")
        else:
            out.append(re.escape(c))
    try:
        return re.fullmatch("".join(out), rel) is not None
    except re.error:
        return False


def r_modules(rule, table, files):
    """(file -> module, faults) for the R files.

    A file is its own module, named by its file without .R, unless [modules] names it. A key is an
    exact path or a glob; an exact path beats a glob; between globs, the one with fewer wildcards,
    then the longer one, wins. A key that matches no file is a fault. A module name must match
    R_MODULE_NAME; a bad one is a TableError. Two files that no key names and that share one
    basename are a fault.
    """
    rows = table["modules"]
    bad = [
        f"{rule}: {TABLE_FILE}: modules.{key}: invalid module name {name}"
        for key, name in rows.items()
        if not R_MODULE_NAME.fullmatch(name)
    ]
    if bad:
        raise TableError("\n".join(bad))
    exact = {key: name for key, name in rows.items() if not GLOB.search(key)}
    globs = sorted(
        (key for key in rows if GLOB.search(key)),
        key=lambda key: (len(GLOB.findall(key)), -len(key), key),
    )
    module_of = {}
    for rel in files:
        if rel in exact:
            module_of[rel] = exact[rel]
            continue
        hit = next((key for key in globs if glob_match(key, rel)), None)
        module_of[rel] = rows[hit] if hit else rel.rsplit("/", 1)[-1][:-2]
    faults = [f"{rule}: {key}: module file is missing" for key in exact if key not in files]
    first = {}
    for rel in files:
        name = module_of[rel]
        if rel in exact or any(glob_match(key, rel) for key in globs):
            continue
        if name in first:
            also = f"module {name} is also {first[name]}"
            faults.append(f"{rule}: {rel}: {also}; name one in [modules]")
        else:
            first[name] = rel
    faults += [
        f"{rule}: {key}: matches no R file under code"
        for key in globs
        if not any(glob_match(key, rel) for rel in files)
    ]
    return module_of, faults


def r_facts(rule, files):
    """(file -> facts, namespace, faults) read by one Rscript run.

    The facts of a file: defs (name -> (True for a generic with UseMethod, line)), uses ((name,
    line) pairs), ns ((package, name, line)) and libs ((package, line)). A file that does not parse
    has no facts and gives a fault. A missing Rscript is a TableError.

    The namespace: present (the file exists), broken (R cannot read it, which is a fault), exports
    (the names of export and the functions that exportPattern matches), import_from (package ->
    names), import (packages), methods (the functions of the S3method lines: `generic.class`, or
    the one a third argument names) and method_pairs ((generic, class) of the same lines). A
    missing or broken NAMESPACE has none of them.
    """
    found = {rel: {"defs": {}, "uses": [], "ns": [], "libs": []} for rel in files}
    namespace = {
        "present": (ROOT / NAMESPACE).exists(),
        "broken": False,
        "exports": set(),
        "import_from": {},
        "import": set(),
        "methods": set(),
        "method_pairs": set(),
    }
    if not files and not namespace["present"]:
        return found, namespace, []
    faults = []
    for row in _r_rows(rule, files):
        rel, *fields = row.split("\t")
        if rel == NAMESPACE and fields[0] == "error":
            namespace["broken"] = True
            faults.append(f"{rule}: {NAMESPACE} cannot be read: {fields[1]}")
        elif rel == NAMESPACE:
            _namespace_row(namespace, *fields)
        elif rel in found and fields[0] == "error":
            faults.append(f"{rule}: {rel}: does not parse: {fields[1]}")
            del found[rel]
        elif rel in found:
            _code_row(found[rel], *fields)
    return found, namespace, faults


def _r_rows(rule, files):
    """The output lines of R_READER for the files; a missing or failed Rscript is a TableError."""
    if shutil.which("Rscript") is None:
        raise TableError(f"{rule}: Rscript is required and was not found")
    done = subprocess.run(
        ["Rscript", "--vanilla", "-e", R_READER, str(ROOT)],
        input="".join(f"{rel}\n" for rel in files),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines() or [f"exit code {done.returncode}"]
        raise TableError(f"{rule}: Rscript failed: {lines[-1]}")
    return done.stdout.split("\n")


def _code_row(facts, kind, name, *fields):
    """Record a def, use, ns or lib line of R_READER in the facts of its file."""
    if kind == "def":
        facts["defs"][name] = (fields[0] == "generic", int(fields[1]))
    elif kind == "use":
        facts["uses"].append((name, int(fields[0])))
    elif kind == "ns":
        facts["ns"].append((name, fields[0], int(fields[1])))
    elif kind == "lib":
        facts["libs"].append((name, int(fields[0])))


def _namespace_row(namespace, kind, name, *fields):
    """Record an export, import, from or method line of R_READER in the namespace."""
    if kind == "export":
        namespace["exports"].add(name)
    elif kind == "import":
        namespace["import"].add(name)
    elif kind == "from":
        namespace["import_from"].setdefault(name, set()).add(fields[0])
    elif kind == "method":
        namespace["method_pairs"].add((name, fields[0]))
        namespace["methods"].add(fields[1])


def _generic_names(facts):
    """The S3 generics of the package: the functions that call UseMethod."""
    return {name for f in facts.values() for name, (generic, _) in f["defs"].items() if generic}


def _generic_of(name, generics):
    """The longest generic that a name `generic.class` starts with, or None."""
    starts = [name[:i] for i, c in enumerate(name) if c == "." and name[:i] in generics]
    return starts[-1] if starts else None


def r_methods(facts, namespace):
    """The S3 methods of the package: registered in NAMESPACE, or `generic.class` of a generic."""
    generics = _generic_names(facts)
    defined = {name for f in facts.values() for name in f["defs"]}
    return namespace["methods"] | {name for name in defined if _generic_of(name, generics)}


def r_generic_classes(facts, namespace):
    """Each S3 generic of the package -> the set of classes it has a method for.

    Takes the facts and the namespace of r_facts. A generic is a function that calls UseMethod; one
    with no method has an empty set. A class counts when an S3method line registers it, or when the
    package defines the function `generic.class`. Between generics that start the same name, the
    longest wins. A function that is itself a generic is no method by its definition, only by an
    S3method line. The class `default` is in the set like any other.
    """
    found = {name: set() for name in _generic_names(facts)}
    for generic, name in namespace["method_pairs"]:
        if generic in found:
            found[generic].add(name)
    for f in facts.values():
        for name in f["defs"]:
            generic = None if name in found else _generic_of(name, found)
            if generic and name != f"{generic}.":
                found[generic].add(name[len(generic) + 1 :])
    return found


def r_definers(facts, module_of):
    """Each function name of the package -> the sorted modules that define it."""
    found = {}
    for rel, f in facts.items():
        for name in f["defs"]:
            found.setdefault(name, set()).add(module_of[rel])
    return {name: sorted(mods) for name, mods in found.items()}
