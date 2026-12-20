# prumo R20: S3 contracts are complete.
"""Each contract lists S3 generics and the classes that each of them must have a method for.

[contracts.NAME] has `generics` (names or patterns, matched against the S3 generics of the package)
and `classes`. A generic has a class when NAMESPACE registers a method for it, or the package
defines the function `generic.class`. The class `default` is never a fault and never completes a
contract. A generic with a missing class, or with a class that the contract does not list, is a
fault. A name that matches no generic is a fault, and so is a generic in two contracts.
"""

import architecture as arch
import pytest

pytestmark = pytest.mark.unit

RULE = "R20"
KEYS = ("generics", "classes")


def table_error(text):
    """A TableError for the declaration file, with the rule id."""
    return arch.TableError(f"{RULE}: {arch.TABLE_FILE}: {text}")


def check_contract(name, contract):
    """Raise a TableError when one contract is not a table of two non-empty lists of texts."""
    if not isinstance(contract, dict):
        raise table_error(f"contracts.{name} must be a table")
    for key in KEYS:
        if key not in contract:
            raise table_error(f"contracts.{name}: missing key {key}")
    for key in KEYS:
        value = contract[key]
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise table_error(f"contracts.{name}: {key} must be a list of texts")
        if not value:
            raise table_error(f"contracts.{name}: {key} is empty")
    for key in contract:
        if key not in KEYS:
            raise table_error(f"contracts.{name}: unknown key {key}")


def contracts_table():
    """The tables of an R repo for R20, with `contracts` checked."""
    table = arch.load_r_table(RULE)
    if "contracts" not in table:
        raise table_error("missing key contracts")
    if not isinstance(table["contracts"], dict):
        raise table_error("contracts must be a table")
    if not table["contracts"]:
        raise table_error("contracts has no contract")
    for name, contract in table["contracts"].items():
        check_contract(name, contract)
    return table


def contract_faults(name, contract, found, owner):
    """The faults of one contract; `owner` maps a generic to the first contract that holds it."""
    where = f"{RULE}: contracts.{name}"
    faults = []
    matched = set()
    for key in contract["generics"]:
        hits = {generic for generic in found if arch.glob_match(key, generic)}
        if not hits:
            faults.append(f"{where}: {key} matches no generic of the package")
        matched |= hits
    wanted = set(contract["classes"])
    for generic in sorted(matched):
        if owner.setdefault(generic, name) != name:
            faults.append(f"{where}: {generic} is also in contracts.{owner[generic]}")
        have = found[generic] - {"default"}
        faults += [f"{where}: {generic} has no method for {c}" for c in sorted(wanted - have)]
        faults += [
            f"{where}: {generic} has a method for {c}, which classes does not list"
            for c in sorted(have - wanted)
        ]
    return faults


@arch.clean_faults
def test_every_contract_is_complete():
    table = contracts_table()
    facts, namespace, faults = arch.r_facts(RULE, arch.r_files(table))
    if not faults and not namespace["present"]:
        faults = [f"{RULE}: {arch.NAMESPACE} is missing"]
    if not faults:
        found = arch.r_generic_classes(facts, namespace)
        owner = {}
        for name, contract in table["contracts"].items():
            faults += contract_faults(name, contract, found, owner)
    if faults:
        pytest.fail("\n".join(faults), pytrace=False)
