"""Static checks of the composite action check/action.yml."""

import re

import pytest

from tests.helpers import ROOT

pytestmark = pytest.mark.unit

ACTION = ROOT / "check" / "action.yml"
INPUTS = ["dir", "release", "tag", "base-sha"]
PINNED = re.compile(r"uses:\s*[\w./-]+@[0-9a-f]{40}\s+# v\d+\.\d+(\.\d+)?\s*$")
USES = re.compile(r"^\s*(-\s+)?uses:\s*(\S+)")


def load(path):
    """Parse a YAML file; fail with a clear message when it or PyYAML is missing."""
    try:
        import yaml
    except ImportError:
        pytest.fail("PyYAML is required to read the action file", pytrace=False)
    if not path.is_file():
        pytest.fail(f"{path.relative_to(ROOT)} does not exist", pytrace=False)
    return yaml.safe_load(path.read_text())


def steps():
    return load(ACTION)["runs"]["steps"]


def uses_steps(name):
    """The steps whose `uses` names an action (a substring)."""
    return [s for s in steps() if name in str(s.get("uses", ""))]


def condition(step):
    return str(step.get("if", ""))


def test_action_is_composite():
    assert load(ACTION)["runs"]["using"] == "composite"


def test_action_has_a_name_and_description():
    data = load(ACTION)
    assert data.get("name")
    assert data.get("description")


def test_inputs_are_optional_strings():
    inputs = load(ACTION)["inputs"]
    assert sorted(inputs) == sorted(INPUTS)
    for name in INPUTS:
        assert not inputs[name].get("required", False), name
        assert isinstance(inputs[name].get("default", ""), str), name
        assert inputs[name].get("description"), name


def test_every_uses_is_pinned_by_a_full_sha_with_a_version_comment():
    lines = [ln for ln in ACTION.read_text().splitlines() if USES.match(ln)]
    assert lines, "the action uses no other action"
    for line in lines:
        assert PINNED.search(line.strip().removeprefix("- ")), line


def test_no_expression_inside_a_run_script():
    runs = [s["run"] for s in steps() if "run" in s]
    assert runs
    for script in runs:
        assert "${{" not in script, script


def test_inputs_reach_the_scripts_through_env():
    env_text = " ".join(str(v) for s in steps() for v in (s.get("env") or {}).values())
    for name in INPUTS:
        assert f"inputs.{name}" in env_text, name


def test_a_step_runs_the_checker_from_the_prumo_tree_of_the_action():
    scripts = [s["run"] for s in steps() if "python3 -m prumo check" in s.get("run", "")]
    assert len(scripts) == 1
    script = scripts[0]
    assert "$GITHUB_ACTION_PATH/.." in script
    assert "cd " in script or "PYTHONPATH" in script
    assert all(s.get("shell") == "bash" for s in steps() if "run" in s)


def test_checker_step_passes_release_tag_and_base_sha():
    script = next(s for s in steps() if "python3 -m prumo check" in s.get("run", ""))
    text = script["run"] + str(script.get("env", {}))
    assert "--release" in text
    assert "--tag" in text
    assert "PRUMO_BASE_SHA" in text


def test_python_is_set_up():
    assert uses_steps("actions/setup-python")


def test_node_is_set_up_only_for_javascript():
    found = uses_steps("actions/setup-node")
    assert len(found) == 1
    assert "javascript" in condition(found[0])


def npm_steps():
    return [s for s in steps() if "npm ci" in s.get("run", "")]


def test_npm_packages_are_installed_only_for_javascript():
    # R10 runs eslint and prettier from node_modules/.bin, so the action installs them.
    found = npm_steps()
    assert len(found) == 1, "one step runs npm ci"
    step = found[0]
    assert re.search(r"==\s*'javascript'", condition(step)), condition(step)
    assert "--ignore-scripts" in step["run"]
    index = steps().index(step)
    node = steps().index(uses_steps("actions/setup-node")[0])
    check = next(i for i, s in enumerate(steps()) if "python3 -m prumo check" in s.get("run", ""))
    assert node < index < check


def test_the_npm_step_honors_dir():
    step = npm_steps()[0]
    assert "inputs.dir" in str(step.get("working-directory", ""))


def test_r_is_set_up_only_for_r_with_lintr_and_pkgload():
    for name in ("r-lib/actions/setup-r@", "r-lib/actions/setup-r-dependencies@"):
        found = uses_steps(name)
        assert len(found) == 1, name
        assert re.search(r"==\s*'r'", condition(found[0])), condition(found[0])
    deps = uses_steps("setup-r-dependencies")[0]
    extra = deps["with"]["extra-packages"]
    assert "lintr" in extra
    assert "pkgload" in extra


def test_language_is_read_from_the_declaration_of_the_dir():
    text = ACTION.read_text()
    assert ".prumo.toml" in text
    assert ".prumo/prumo.toml" not in text
    assert "language" in text
    step = next(s for s in steps() if s.get("id") == "language")
    assert ".prumo.toml" in step["run"]


def installs(tool):
    """The steps that run pip install with a tool among the packages."""
    return [
        s
        for s in steps()
        if "pip install" in s.get("run", "") and re.search(rf"\b{tool}\b", s["run"])
    ]


def test_pytest_is_installed_for_every_language():
    found = installs("pytest")
    assert len(found) == 1, "one step installs pytest"
    assert not str(found[0].get("if", "")).strip(), "pytest is installed whatever the language"
    assert "ruff" not in found[0]["run"]
    assert "python3 -m prumo check" not in found[0]["run"]
    install = steps().index(found[0])
    check = next(i for i, s in enumerate(steps()) if "python3 -m prumo check" in s.get("run", ""))
    setup = next(i for i, s in enumerate(steps()) if "actions/setup-python" in str(s.get("uses")))
    assert setup < install < check


def test_ruff_is_installed_only_for_python():
    found = installs("ruff")
    assert len(found) == 1, "one step installs ruff"
    assert re.search(r"==\s*'python'", condition(found[0])), condition(found[0])
    check = next(i for i, s in enumerate(steps()) if "python3 -m prumo check" in s.get("run", ""))
    assert steps().index(found[0]) < check


def test_shellcheck_is_made_available_for_bash():
    found = [s for s in steps() if "shellcheck" in str(s)]
    assert found, "no step makes shellcheck available"
    assert any(re.search(r"==\s*'bash'", condition(s)) for s in found), found


def test_no_language_tool_is_set_up_for_the_other_rules():
    # Only R10 needs the tools of a language: node, R and shellcheck have a condition.
    for name in ("actions/setup-node", "r-lib/actions/setup-r"):
        for step in uses_steps(name):
            assert re.search(r"==\s*'(javascript|r)'", condition(step)), step


def test_the_r_dependencies_step_honors_dir():
    deps = uses_steps("setup-r-dependencies")[0]
    assert "working-directory" in deps["with"]
    assert "inputs.dir" in str(deps["with"]["working-directory"])


def test_checkout_is_full_and_without_credentials_only_when_dir_is_empty():
    found = uses_steps("actions/checkout")
    assert len(found) == 1
    step = found[0]
    assert "inputs.dir" in condition(step)
    assert "== ''" in condition(step)
    assert str(step["with"]["fetch-depth"]) == "0"
    assert step["with"]["persist-credentials"] is False


def test_the_last_step_drops_cdpath_before_it_looks_for_the_folder():
    lines = steps()[-1]["run"].splitlines()
    assert lines.index("unset CDPATH") < next(i for i, x in enumerate(lines) if "$(cd " in x)
