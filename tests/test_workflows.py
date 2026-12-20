"""Static checks of check.yml, r-checks.yml and .gitignore (the mirrored workflows)."""

import re

import pytest

from tests.helpers import ROOT

CHECK_YML = ROOT / ".github" / "workflows" / "check.yml"


def load_check():
    """Parse check.yml; fail with a clear message when PyYAML is missing."""
    try:
        import yaml
    except ImportError:
        pytest.fail("PyYAML is required to read check.yml", pytrace=False)
    return yaml.safe_load(CHECK_YML.read_text())


def check_steps():
    return load_check()["jobs"]["check"]["steps"]


def test_check_yml_installs_the_package_and_runs_the_package_tests_only():
    text = CHECK_YML.read_text()
    assert '".[test]"' in text
    assert "VERSION" not in text
    assert "inputs.tree" in text
    runs = [s["run"] for s in check_steps() if "run" in s]
    pytest_runs = [run for run in runs if "pytest" in run]
    assert len(pytest_runs) == 1, runs
    # `pytest tests`: the tests of the package and of the provider files, no private folder.
    assert re.search(r"pytest\b[^\n]*\btests\b", pytest_runs[0]), pytest_runs
    assert ".prumo" not in pytest_runs[0]


def test_check_yml_calls_the_local_action_in_release_scope_with_the_tag():
    steps = check_steps()
    calls = [(i, s) for i, s in enumerate(steps) if s.get("uses") == "./check"]
    assert len(calls) == 1, steps
    index, step = calls[0]
    assert str(step["with"]["release"]).lower() == "true"
    assert "inputs.tag" in str(step["with"]["tag"])
    assert "dir" in step["with"] and "steps.dir.outputs.path" in str(step["with"]["dir"])
    tests = [i for i, s in enumerate(steps) if "pytest" in s.get("run", "")]
    assert tests and tests[0] < index, "the package tests run before the action"


def test_check_yml_does_not_pass_the_tag_to_pytest_any_more():
    text = CHECK_YML.read_text()
    assert "RELEASE_TAG" not in text


def test_check_yml_installs_python_before_the_package_tests():
    steps = check_steps()
    uses = [i for i, s in enumerate(steps) if "actions/setup-python" in str(s.get("uses", ""))]
    tests = [i for i, s in enumerate(steps) if "pytest" in s.get("run", "")]
    assert uses and tests and uses[0] < tests[0]


def test_gitignore_lists_the_build_folders_of_the_check_script():
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert "build/" in lines
    assert "*.egg-info/" in lines


R_WORKFLOW = ROOT / ".github" / "workflows" / "r-checks.yml"
# The form of the pin, not its value: Dependabot moves the sha and the version.
SETUP_R = re.compile(r"uses: r-lib/actions/setup-r@[0-9a-f]{40} # v\d+\.\d+\.\d+$", re.M)


def test_r_checks_workflow_sets_up_r_with_a_pinned_action():
    text = R_WORKFLOW.read_text()
    assert SETUP_R.search(text)
    assert len(re.findall(r"uses: r-lib/actions/", text)) == 1


def test_r_checks_workflow_installs_lintr_and_pkgload_and_runs_the_r_tests():
    text = R_WORKFLOW.read_text()
    assert "lintr" in text
    assert "pkgload" in text
    assert text.index("pkgload") < text.index("python3 -m pytest tests/test_r_references.py")
    install = next(x for x in text.splitlines() if "install.packages" in x)
    assert '"lintr"' in install
    assert '"pkgload"' in install
    assert "install.packages" in text
    assert "python3 -m pytest tests/test_r_references.py" in text
    assert text.index("lintr") < text.index("python3 -m pytest tests/test_r_references.py")


def test_r_checks_workflow_has_its_name_and_the_old_file_is_gone():
    assert re.search(r"^name: R checks$", R_WORKFLOW.read_text(), flags=re.MULTILINE)
    assert not (R_WORKFLOW.parent / "r-references.yml").exists()


def test_r_checks_workflow_runs_on_pull_requests_only():
    text = R_WORKFLOW.read_text()
    assert re.search(r"^on:\n  pull_request:\n\n", text, flags=re.MULTILINE)


def test_r_checks_workflow_only_reads_the_repo():
    text = R_WORKFLOW.read_text()
    assert re.search(r"^permissions:\n  contents: read$", text, flags=re.MULTILINE)
    assert "persist-credentials: false" in text


def test_r_checks_workflow_is_only_for_the_r_tests():
    text = R_WORKFLOW.read_text()
    assert "R10" in text
    assert len(re.findall(r"python3 -m pytest", text)) == 1
    assert "bash" not in text.lower().replace("/bin/bash", "")


def test_r_checks_workflow_runs_the_r20_contracts_test_in_its_last_step():
    text = R_WORKFLOW.read_text()
    pytest_lines = [line for line in text.splitlines() if "python3 -m pytest" in line]
    assert len(pytest_lines) == 1, pytest_lines
    assert "tests/test_r20_contracts.py" in pytest_lines[0]
    assert text.rstrip().endswith(pytest_lines[0].strip()), text
