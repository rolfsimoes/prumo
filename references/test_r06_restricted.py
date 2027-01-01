# prumo R06: restricted names stay with their modules.
"""A restricted name is used only in the modules its row lists; an empty row forbids it."""

import fnmatch
import re

import architecture as arch
import pytest
from files import language

pytestmark = pytest.mark.unit

RULE = "R06"


def where(allowed):
    """The text of the modules a row allows."""
    return ", ".join(allowed) if allowed else "none"


def call_pattern(command):
    """A call of the command: a boundary or a path before it, a space or the line end after it."""
    word = re.escape(command)
    return re.compile(rf"(^|[;&|()\s])(/[A-Za-z0-9/_.-]*/)?{word}(\s|$|\))", re.ASCII)


def restricted_rows(table):
    """The [restricted] rows of a table; each row must be a list of texts."""
    rows = table.get("restricted", {})
    if not isinstance(rows, dict):
        raise arch.TableError(f"{RULE}: {arch.TABLE_FILE}: restricted must be a table")
    bad = [
        f"{RULE}: {arch.TABLE_FILE}: restricted.{key} must be a list of texts"
        for key, row in rows.items()
        if not isinstance(row, list) or not all(isinstance(x, str) for x in row)
    ]
    if bad:
        raise arch.TableError("\n".join(bad))
    return rows


def row_faults(restricted, modules):
    """A fault for each module a row names that is not a module."""
    return [
        f"{RULE}: row {key} names {m}, which is not a module"
        for key, row in restricted.items()
        for m in row
        if m not in modules
    ]


def use_fault(rel, line, module, name, row):
    """The fault text of a use of a restricted name."""
    return f"{RULE}: {rel}:{line}: {module} uses {name}; allowed in: {where(row)}"


def code_of(line):
    """The code of a bash line: no comment, no text in quotes. Text in single quotes is never
    code; in double quotes only what is inside `$(...)` is code."""
    out = []
    stack = []  # the open contexts: ["dq"], or ["sub", depth] for a `$(` inside double quotes
    single = False
    i = 0
    while i < len(line):
        c = line[i]
        nxt = line[i + 1 : i + 2]
        top = stack[-1][0] if stack else "code"
        if single:
            single = c != "'"
            out.append(" ")
        elif top == "dq":
            if c == "\\":
                out.append("  ")
                i += 1
            elif c == '"':
                stack.pop()
                out.append(" ")
            elif c == "$" and nxt == "(":
                stack.append(["sub", 1])
                out.append("$(")
                i += 1
            else:
                out.append(" ")
        elif c == "\\":
            out.append(line[i : i + 2])
            i += 1
        elif c == "'":
            single = True
            out.append(" ")
        elif c == '"':
            stack.append(["dq"])
            out.append(" ")
        elif c == "#" and (i == 0 or line[i - 1] in " \t;&|("):
            break
        else:
            if top == "sub" and c in "()":
                stack[-1][1] += 1 if c == "(" else -1
                if stack[-1][1] == 0:
                    stack.pop()
            out.append(c)
        i += 1
    return "".join(out)


def bash_faults():
    """The uses of a restricted command outside the files its row lists."""
    table = arch.load_shell_table(RULE, lists=("code",))
    restricted = restricted_rows(table)
    files = arch.code_files(table)
    faults = row_faults(restricted, files)
    for command, row in restricted.items():
        call = call_pattern(command)
        for rel in files:
            if rel in row:
                continue
            faults += [
                use_fault(rel, number, rel, command, row)
                for number, line in arch.shell_lines(rel)
                if call.search(code_of(line))
            ]
    return faults


def js_faults():
    """The calls of a restricted name outside the modules its row lists."""
    table = arch.js_table(RULE)
    restricted = restricted_rows(table)
    modules = arch.js_modules(table)
    faults = row_faults(restricted, modules)
    for module, rel in sorted(modules.items()):
        for line, name in arch.js_calls(rel):
            row = restricted.get(name)
            if row is not None and module not in row:
                faults.append(use_fault(rel, line, module, name, row))
    return faults


def r_faults():
    """The calls of a restricted function outside the modules its row lists."""
    table = arch.load_r_table(RULE)
    restricted = restricted_rows(table)
    files = arch.r_files(table)
    module_of, faults = arch.r_modules(RULE, table, files)
    facts, _, read_faults = arch.r_facts(RULE, files)
    faults += read_faults
    for found in facts.values():  # a call with a package prefix, `pkg::name(...)`, is a use too
        found["uses"] = [*found["uses"], *((name, line) for _, name, line in found["ns"])]
    faults += row_faults(restricted, set(module_of.values()))
    for rel, found in facts.items():
        for name, line in sorted(found["uses"], key=lambda use: (use[1], use[0])):
            row = restricted.get(name)
            if row is not None and module_of[rel] not in row:
                faults.append(use_fault(rel, line, module_of[rel], name, row))
    return faults


@arch.clean_faults
def test_restricted_names_stay_with_their_modules():
    others = {"bash": bash_faults, "javascript": js_faults, "r": r_faults}
    if language() in others:
        faults = others[language()]()
        if faults:
            pytest.fail("\n".join(faults), pytrace=False)
        return
    table = arch.load_table(RULE, "restricted")
    folder = arch.package_dir(RULE, table)
    package = table["package"]
    restricted = table["restricted"]
    modules = arch.module_names(folder)
    faults = [
        f"{RULE}: row {key} names {m}, which is not a module"
        for key, row in restricted.items()
        for m in row
        if m not in modules
    ]
    for name in modules:
        tree = arch.parse(RULE, folder, name)
        found = arch.facts(tree, package, modules)
        for use in sorted(arch.uses(tree, found["names"])):
            key = arch.best_key(use, restricted)
            if key is not None and name not in restricted[key]:
                faults.append(f"{RULE}: {name} uses {use}; allowed in: {where(restricted[key])}")
        attributes = arch.attribute_names(tree)
        for key, row in restricted.items():
            if not key.startswith("*."):
                continue
            hits = sorted(a for a in attributes if fnmatch.fnmatchcase(a, key[2:]))
            if name not in row:
                faults += [
                    f"{RULE}: {name} uses .{a} ({key}); allowed in: {where(row)}" for a in hits
                ]
    assert not faults, "\n".join(faults)
