"""Tests that the public docs (README, docs/, CONTRIBUTING, RULES) say what the repo does."""

import re
import tomllib
import xml.etree.ElementTree as ET

import pytest

from tests.helpers import ROOT, git, ref_passes, run_ref, version, write


def section(name, title):
    """The text of the '## title' section of a doc."""
    text = (ROOT / name).read_text()
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    return next(s for s in sections if s.startswith(title))


def doc(name):
    """The whole text of a doc."""
    return (ROOT / name).read_text()


def adopt_text():
    """The whole text of docs/adopt.md."""
    return doc("docs/adopt.md")


def reference_text():
    """The whole text of docs/reference.md."""
    return doc("docs/reference.md")


def contributing_text():
    """The whole text of CONTRIBUTING.md."""
    return doc("CONTRIBUTING.md")


def sentences(text):
    """The sentences of a text, with white space made single."""
    return re.split(r"(?<=\.)\s", " ".join(text.split()))


def test_readme_version_states_the_release_rule():
    text = " ".join(reference_text().split())
    assert "changes when the rules or the references change" not in text
    part = text.split("- `pyproject.toml`", 1)[1].split(" - ", 1)[0].split(" ## ", 1)[0]
    assert "AGENTS.md" in part or "one step" in part


PUBLIC = ["README.md", "RULES.md", "docs/adopt.md", "docs/reference.md", "CONTRIBUTING.md"]


@pytest.mark.parametrize("name", PUBLIC)
def test_docs_do_not_ask_for_a_makefile(name):
    assert "Makefile" not in (ROOT / name).read_text()


def test_r10_says_prumo_asks_for_no_task_runner():
    text = (ROOT / "RULES.md").read_text()
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    body = next(s for s in sections if s.startswith("R10 "))
    assert "task runner" in body


def test_r10_why_does_not_hold_the_task_runner():
    lines = section("RULES.md", "R10 ").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Why:"))
    why = [lines[start]]
    for line in lines[start + 1 :]:
        if not line.startswith(" "):
            break
        why.append(line)
    assert "task runner" not in " ".join(why)


def test_no_makefile_file():
    assert not (ROOT / "Makefile").exists()


@pytest.mark.parametrize("name", PUBLIC)
def test_docs_name_the_declaration_place_and_not_the_old_one(name):
    text = (ROOT / name).read_text()
    assert ".prumo.toml" in text
    assert ".prumo/prumo.toml" not in text


def test_reference_says_prumo_has_three_roles_and_no_file_serves_two():
    body = " ".join(section("docs/reference.md", "Roles").split())
    for word in ["package", "provider", "consumer"]:
        assert word in body, word
    for path in [
        "prumo/",
        "pyproject.toml",
        "tests/",
        "check/action.yml",
        "references/",
        "rules.toml",
        ".prumo.toml",
        ".prumo/",
    ]:
        assert f"`{path}`" in body, path
    assert "mirror" in body


def test_reference_says_the_private_folder_is_only_the_private_circuit():
    body = " ".join(section("docs/reference.md", "Roles").split())
    assert "`.prumo/tests/`" in body
    assert "mirror" in body and "leaves out" in body or "drops" in body


def test_reference_says_the_declaration_is_public_and_kept_by_the_mirror():
    text = " ".join(reference_text().split())
    assert "`.prumo.toml`" in text
    found = [s for s in sentences(text) if "`.prumo.toml`" in s and "mirror" in s]
    assert found, "no sentence says the mirror keeps .prumo.toml"


def rule_sections():
    """Map each rule id to its text in RULES.md."""
    text = (ROOT / "RULES.md").read_text()
    found = {}
    for part in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        match = re.match(r"(R\d\d) ", part)
        if match:
            found[match.group(1)] = part
    return found


def catalog():
    return tomllib.loads((ROOT / "rules.toml").read_text())["rule"]


def test_rules_md_concepts_equal_the_catalog():
    sections = rule_sections()
    for rule in catalog():
        assert f"Concept: {rule['concept']}\n" in sections[rule["id"]], rule["id"]


def test_rules_md_mandatory_equals_the_catalog():
    sections = rule_sections()
    for rule in catalog():
        assert ("Mandatory: yes" in sections[rule["id"]]) == rule["mandatory"], rule["id"]


def test_r15_is_about_the_tag_and_the_version_and_names_no_workflow():
    body = " ".join(rule_sections()["R15"].split())
    assert "--tag" in body and "version" in body
    for gone in ["check.yml", "bot-flow"]:
        assert gone not in body, gone


def test_adopt_doc_names_package_needs_and_not_the_copy_model():
    body = adopt_text()
    assert "line length 100" in body or "line-length = 100" in body
    for gone in ["tests/__init__.py", "tests/prumo/__init__.py", "unit marker", "`unit` marker"]:
        assert gone not in body, gone
    assert ".prumo.toml" in body


def test_rules_md_r16_states_the_version_table():
    body = " ".join(rule_sections()["R16"].split())
    rule = body.split("Checked by:")[0].lower()
    assert "free" in rule
    assert "same" in rule
    assert "one step above the last tag" in rule
    assert "never fall" in rule
    checked = body.split("Checked by:")[1].split("Source:")[0]
    assert "references/test_r16_version_step.py" in checked
    assert "references/test_r16_semver.py" in checked
    assert ".prumo/tests/" not in checked
    assert "bot-flow" not in checked


def test_rules_md_r16_defines_the_step_before_the_cases():
    rule = " ".join(rule_sections()["R16"].split()).split("Checked by:")[0]
    step = rule.index("A PATCH step is PATCH + 1")
    assert step < rule.index("The base of the PR has no version")
    assert "A MINOR step is MINOR + 1 with PATCH 0" in rule
    assert "A MAJOR step is MAJOR + 1 with MINOR and PATCH 0" in rule


def test_adopt_doc_says_r18_runs_the_private_tests_and_asks_for_no_check_script():
    text = adopt_text()
    paragraphs = [" ".join(p.split()) for p in text.split("\n\n")]
    assert [p for p in paragraphs if "R18" in p and "`.prumo/tests/`" in p and "runs" in p]
    assert "Write `.prumo/check`" not in text
    assert not [p for p in paragraphs if ".prumo/check" in p and "leftover" not in p], paragraphs


@pytest.mark.parametrize("name", ["README.md", "docs/adopt.md", "docs/reference.md"])
def test_a_public_doc_names_the_check_script_only_as_a_leftover(name):
    for sentence in sentences(doc(name)):
        if ".prumo/check" in sentence:
            assert "leftover" in sentence, sentence


def test_adopt_doc_names_the_key_private():
    assert "`private`" in adopt_text()


def test_the_rule_texts_name_no_tool_of_the_fork_flow():
    # prumo knows the files of a fork flow only from the declaration of a repo.
    gone = ["bot" + "-flow", "sync" + "-fork", "upstream" + "-pr", "mirror" + ".yml"]
    sections = rule_sections()
    for rule, body in sections.items():
        for word in gone:
            assert word not in body, (rule, word)


def test_contributing_does_not_place_the_checker_on_prumo_in_test_lint():
    for sentence in sentences(contributing_text()):
        assert not ("checker" in sentence and "test_lint.py" in sentence), sentence


def test_reference_checker_bullet_names_llms_txt():
    text = reference_text()
    bullet = text.split("- `prumo/__main__.py`", 1)[1].split("\n- ", 1)[0]
    assert "llms.txt" in bullet


def test_r17_says_the_item_form_is_strict():
    body = " ".join(rule_sections()["R17"].split())
    assert "- [name](url)" in body
    assert ": notes" in body
    assert "one level" in body
    assert "`-`" in body


def test_r17_rule_says_relative_links_resolve_inside():
    body = " ".join(rule_sections()["R17"].split())
    rule = body.split("Rule:", 1)[1].split("Why:", 1)[0]
    assert "relative links" in rule


@pytest.mark.parametrize("name", PUBLIC)
def test_docs_have_no_language_gap_fault(name):
    assert "check yet" not in (ROOT / name).read_text().replace("python: not yet", "")


@pytest.mark.parametrize("name", PUBLIC)
def test_docs_use_the_prumo_package_and_not_tests_unit(name):
    text = (ROOT / name).read_text()
    assert "tests/unit/prumo_files" not in text
    assert "tests/unit/test_" not in text
    assert "tests/unit/__init__" not in text


def test_rules_md_says_a_repo_lists_its_rules_in_prumo_toml():
    text = " ".join((ROOT / "RULES.md").read_text().split())
    assert "`rules`" in text
    assert "file names" not in text


def test_adopt_doc_says_a_repo_lists_its_rules_in_prumo_toml():
    body = " ".join(adopt_text().split())
    assert "`rules`" in body
    assert "file names" not in body


def test_adopt_doc_does_not_ask_for_rules_or_root_in_prumo_toml():
    text = adopt_text()
    assert "optional `root`" not in text
    assert "`root` is" not in text


def test_adopt_doc_names_r17_adoption_by_llms_txt():
    text = " ".join(adopt_text().split())
    assert "R17" in text and "llms.txt" in text


@pytest.mark.parametrize("name", PUBLIC)
def test_docs_drop_the_copy_model(name):
    text = (ROOT / name).read_text()
    assert "Copied from prumo" not in text
    assert "do not edit here" not in text
    assert "`.prettierignore`" not in text
    assert "[adoption]" not in text
    assert not re.search(r"tests/prumo/(files|toml|architecture|__init__|test_r)", text)
    assert not re.search(r"\.prumo/tests/test_r\d\d", text)


@pytest.mark.parametrize("name", PUBLIC)
def test_docs_do_not_link_a_version_file(name):
    # A bash repo holds a VERSION file (R15), so README.md and RULES.md name it for bash.
    assert "](VERSION)" not in (ROOT / name).read_text()


def test_reference_says_prumo_is_a_package():
    text = " ".join(reference_text().split())
    assert "prumo is a package" in text or "prumo is a Python package" in text


def test_rules_md_r08_says_it_is_skipped_when_excepted():
    body = " ".join(rule_sections()["R08"].split())
    assert "skip" in body
    assert "exception" in body


def test_reference_says_rules_toml_lists_the_files_of_each_rule_and_the_release_files():
    text = " ".join(reference_text().split())
    assert "files of each rule" in text
    for key in ("`files`", "`languages`", "`release`"):
        assert key in text, key
    assert "[rule.release]" not in text
    assert "[rule.files]" not in text
    assert "[adoption]" not in text


def test_also_adopted_exception_names_the_r08_case():
    text = adopt_text()
    blocks = re.split(r"\n\s*\n|\n(?=\s*- )", text)
    found = [b for b in blocks if "also adopted" in b]
    assert found
    for block in found:
        assert "skips_when_excepted" in block or "R08" in block, block


def test_adopt_doc_mentions_the_test_extra():
    body = adopt_text()
    assert ".[test]" in body or "optional-dependencies" in body


@pytest.mark.parametrize("name", PUBLIC)
def test_docs_name_no_tools_folder_and_no_check_repo_script(name):
    text = (ROOT / name).read_text()
    assert "tools/" not in text.replace("the tools of", "")
    assert "check-repo.py" not in text


def test_readme_names_the_module_command():
    assert "python3 -m prumo" in (ROOT / "README.md").read_text()


def test_adopt_doc_step_names_the_check_command_and_the_action():
    body = " ".join(adopt_text().split())
    assert "python3 -m prumo check" in body
    assert "rolfsimoes/prumo/check@" in body


def test_adopt_doc_dependabot_moves_the_pins_of_the_own_workflows():
    text = adopt_text()
    assert "inside the workflows of each repo" not in text
    paragraphs = [" ".join(p.split()) for p in text.split("\n\n")]
    found = [p for p in paragraphs if "Dependabot moves" in p]
    assert found
    assert any("own workflows" in p for p in found)
    assert any("bot-flow tag" in p for p in found)
    assert "change only in bot-flow" not in text
    assert "leaves out the four bot-flow workflows" not in text


def test_adopt_doc_names_the_architecture_table():
    assert ".prumo.toml" in adopt_text()


def test_contributing_sentence_on_what_prumo_adopts_lists_the_architecture_rules():
    found = [s for s in sentences(contributing_text()) if "adopts" in s and "R07" in s]
    assert found
    for rid in ["R01", "R02", "R03", "R06"]:
        assert any(rid in s for s in found), rid


def must_section(name, title):
    """Like section, but a missing section is a plain failure."""
    try:
        return section(name, title)
    except StopIteration:
        pytest.fail(f"{name} has no section {title!r}", pytrace=False)


def collapse(text):
    return " ".join(text.split())


def test_rules_md_sources_name_the_bash_checks():
    r01 = collapse(rule_sections()["R01"]).split("Source:")[1]
    r02 = collapse(rule_sections()["R02"]).split("Source:")[1]
    assert "a bash sandbox tool, check MO04" in r01
    assert "a bash sandbox tool, checks MO01 to MO03" in r02


def quad(*parts):
    """A dotted quad built at run time, so prumo's own R07 does not read this file."""
    return ".".join(parts)


def test_adopt_doc_says_the_action_runs_npm_ci_for_javascript():
    text = collapse(adopt_text())
    assert "the action runs `npm ci --ignore-scripts`" in text
    assert "It installs no package: the CI step or the developer runs `npm ci`" not in text


def test_adopt_doc_language_line_names_javascript_and_r():
    text = collapse(adopt_text())
    assert "`python`, `bash`, `javascript` or `r`" in text


def test_rules_md_r07_states_what_is_accepted():
    body = collapse(rule_sections()["R07"].split("Checked by:")[1].split("Source:")[0])
    for word in [
        quad("127", "0", "0", "0") + "/8",
        quad("0", "0", "0", "0"),
        quad("192", "0", "2", "0") + "/24",
        quad("198", "51", "100", "0") + "/24",
        quad("203", "0", "113", "0") + "/24",
        "RFC 5737",
        quad("169", "254", "0", "0") + "/16",
        "link-local",
        quad("1", "1", "1", "1"),
        quad("1", "0", "0", "1"),
        quad("8", "8", "8", "8"),
        quad("8", "8", "4", "4"),
        quad("9", "9", "9", "9"),
        "netmask",
        "255",
        "slash",
    ]:
        assert word in body, word
    assert "<" in body and "$" in body and "{" in body


def test_rules_md_r07_does_not_say_other_than_loopback():
    body = collapse(rule_sections()["R07"])
    assert "other than 127.0.0.1" not in body


def test_adopt_doc_says_the_checks_need_a_git_work_tree():
    body = collapse(adopt_text())
    assert "the files git lists" in body
    assert "outside a git work tree" in body
    assert "fail" in body


# --- the references folder and the single adopt section ----------------------------------------

LANGUAGES = ["python", "bash", "javascript", "r"]
WITH_CHECK = [
    "R01",
    "R02",
    "R03",
    "R06",
    "R07",
    "R08",
    "R09",
    "R10",
    "R15",
    "R16",
    "R18",
    "R19",
    "R20",
]
OLD_PLACE = re.compile(r"\b(python|bash|javascript)/|\br/(?!\w*\.)|test_r\d\d_\w+\.(sh|mjs|R)\b")


def checked_text(rule):
    """The 'Checked by' text of a rule, with white space made single."""
    return collapse(rule_sections()[rule].split("Checked by:")[1].split("Source:")[0])


def adopt_table():
    """The rows of the table of docs/adopt.md, as lists of cells."""
    rows = []
    for line in adopt_text().splitlines():
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


def test_reference_parts_list_the_references_folder():
    assert "- `references/`" in reference_text()


@pytest.mark.parametrize("old", ["python", "bash", "javascript", "r"])
def test_reference_parts_do_not_list_a_language_folder(old):
    assert f"- `{old}/`" not in reference_text()


@pytest.mark.parametrize("rule", WITH_CHECK)
def test_rules_md_names_the_references_files_of_a_rule(rule):
    checked = checked_text(rule)
    assert f"references/test_{rule.lower()}_" in checked
    assert not OLD_PLACE.search(checked), checked
    assert "tests/prumo/" not in checked
    assert ".prumo/tests/" not in checked


def test_rules_md_names_no_language_folder_anywhere():
    assert not OLD_PLACE.search((ROOT / "RULES.md").read_text())


def test_rules_md_r18_names_both_references():
    checked = checked_text("R18")
    assert "references/test_r18_claude_md.py" in checked
    assert "references/test_r18_llms_covers_code.py" in checked


def test_rules_md_intro_names_the_references_folder():
    intro = collapse((ROOT / "RULES.md").read_text().split("## Principles")[0])
    assert "references/" in intro
    assert "test_rNN_<subject>.py" in intro
    assert ".prumo.toml" in intro
    assert "tests/prumo/" not in intro and ".prumo/tests/" not in intro
    for gone in ("test_rNN_<subject>.sh", "test_rNN_<subject>.mjs", "test_rNN_<subject>.R"):
        assert gone not in intro, gone


def test_rules_md_r10_names_the_lint_tool_of_each_language():
    checked = checked_text("R10")
    for word in ["ruff", "shellcheck", "eslint", "prettier", "lintr"]:
        assert word in checked, word
    assert "task runner" in rule_sections()["R10"]


def test_rules_md_r15_names_the_version_file_of_each_language():
    checked = checked_text("R15")
    for word in ["pyproject.toml", "VERSION", "package.json", "DESCRIPTION"]:
        assert word in checked, word


def test_rules_md_r07_names_the_provider_tokens():
    assert "token" in checked_text("R07")


def test_adopt_doc_has_one_adopt_title_and_no_per_language_one():
    text = adopt_text()
    assert text.startswith("# Adopt prumo\n")
    assert len(re.findall(r"^# ", text, flags=re.MULTILINE)) == 1
    titles = re.findall(r"^#+ (.+)$", text, flags=re.MULTILINE)
    assert not [t for t in titles if t.startswith("Adopt rules")], titles
    assert "Update a repo" in re.findall(r"^## (.+)$", text, flags=re.MULTILINE)
    for gone in ["a bash repo", "a JavaScript repo", "an R repo", "a Python repo"]:
        assert f"Adopt rules in {gone}" not in text, gone


@pytest.mark.parametrize("name", PUBLIC)
def test_docs_have_no_strict_form_section_and_no_strict_form(name):
    text = doc(name)
    titles = re.findall(r"^#+ (.+)$", text, flags=re.MULTILINE)
    assert not [t for t in titles if "strict form" in t.lower()], titles
    assert "strict form" not in collapse(text).lower()


def test_adopt_doc_table_has_a_row_for_each_language():
    rows = adopt_table()
    assert len(rows) >= 2 + len(LANGUAGES), rows
    body = [row for row in rows[2:]]
    for language in LANGUAGES:
        found = [row for row in body if row[0].strip("`") == language]
        assert len(found) == 1, (language, rows)
    assert len({len(row) for row in rows}) == 1, rows
    assert set(rows[1][0]) <= set("-: "), rows[1]


def test_adopt_doc_table_gives_the_version_file_and_the_lint_tools():
    rows = {row[0].strip("`"): " ".join(row) for row in adopt_table()[2:]}
    wanted = {
        "python": ["pyproject.toml", "ruff"],
        "bash": ["VERSION", "shellcheck"],
        "javascript": ["package.json", "eslint", "prettier"],
        "r": ["DESCRIPTION", "lintr", "pkgload"],
    }
    for language, words in wanted.items():
        for word in words:
            assert word in rows[language], (language, word)


def test_adopt_doc_table_header_names_the_columns_and_the_tables():
    header = adopt_table()[0]
    for word in ["version", "lint"]:
        assert word in " ".join(header).lower(), word
    assert header[-1] == "Tables of R01, R02, R03, R06 and R20 in `.prumo.toml`"


def test_adopt_doc_step_on_the_tables_names_the_tables_of_every_language():
    # R01, R02, R03 and R06 check every language since 0.13.0; R20 is for R.
    step = next(x for x in adopt_text().splitlines() if x.startswith("7. "))
    assert "tables of R01, R02, R03, R06 and R20" in step
    assert "Python repo also puts" not in step


def test_rules_md_r02_rule_line_says_a_private_name_starts_with_a_dot_in_r():
    line = next(x for x in rule_sections()["R02"].splitlines() if x.startswith("Rule: "))
    assert re.search(r"\bR\b[^.]*\bstarts with a dot\b", line), line


def test_reference_doc_names_the_r_checks_workflow():
    assert "`.github/workflows/r-checks.yml`" in reference_text()
    assert "r-references" not in reference_text()


def test_adopt_doc_says_the_caller_runs_on_each_pull_request_only():
    found = [s for s in sentences(adopt_text()) if "The caller runs on" in s]
    assert len(found) == 1, found
    assert "each pull request" in found[0]
    assert "push" not in found[0]


def test_readme_caller_runs_on_pull_requests_only_with_the_base_of_the_pull_request():
    blocks = [b for b in fenced_blocks(section("README.md", "Start"), "yaml") if CHECK_USE in b]
    assert len(blocks) == 1
    assert "on:\n  pull_request:\npermissions:\n" in blocks[0]
    assert "base-sha: ${{ github.event.pull_request.base.sha }}\n" in blocks[0]


def test_adopt_doc_table_row_of_bash_names_the_prefix_table():
    rows = {row[0].strip("`"): " ".join(row) for row in adopt_table()[2:]}
    assert "prefix" in rows["bash"]


# --- the README funnel and the plain-paragraph form of the docs --------------------------------

README_TITLES = ["Start", "See it work", "What it checks", "Learn more"]
OLD_TITLES = ["Roles", "Parts", "Adopt rules in a repo", "Update a repo", "Check prumo"]
FORBIDDEN_WORDS = ["private circuit", "package:", "provider:", "consumer:"]


def fenced_blocks(text, kind):
    """The text of each fenced block of a kind (yaml, toml)."""
    return re.findall(rf"^```{kind}\n(.*?)^```", text, flags=re.MULTILINE | re.DOTALL)


def test_readme_starts_with_the_title_and_the_bold_sentence():
    lines = doc("README.md").splitlines()
    assert lines[0] == "# prumo"
    assert "**Rules that keep your code in shape when an agent writes it.**" in lines[1:4]


def test_readme_has_the_overview_figure_and_the_svg_exists():
    match = re.search(r"!\[([^\]]+)\]\(docs/images/overview\.svg\)", doc("README.md"))
    assert match, "no figure link with alt text"
    svg = ROOT / "docs/images/overview.svg"
    assert svg.is_file()
    text = svg.read_text()
    assert "<svg" in text
    assert "<title>" in text and "<desc>" in text


def test_readme_sections_are_in_the_order_of_the_funnel():
    titles = re.findall(r"^## (.+)$", doc("README.md"), flags=re.MULTILINE)
    assert titles == README_TITLES


def test_readme_has_one_h1_only():
    assert len(re.findall(r"^# ", doc("README.md"), flags=re.MULTILINE)) == 1


@pytest.mark.parametrize("old", OLD_TITLES)
def test_readme_has_no_old_section(old):
    titles = re.findall(r"^#+ (.+)$", doc("README.md"), flags=re.MULTILINE)
    assert old not in titles


@pytest.mark.parametrize("word", FORBIDDEN_WORDS)
def test_readme_does_not_hold_the_old_words(word):
    assert word not in doc("README.md")


def test_readme_start_has_a_yaml_caller_and_a_toml_declaration():
    start = section("README.md", "Start")
    assert any("uses: rolfsimoes/prumo/check@v" in b for b in fenced_blocks(start, "yaml"))
    assert any("language =" in b for b in fenced_blocks(start, "toml"))
    assert "git+https://github.com/rolfsimoes/prumo@v" in start
    assert "PyPI" not in start


def test_readme_names_the_rule_command():
    assert "prumo rule R" in doc("README.md")


def test_readme_see_it_work_names_the_local_command():
    assert "prumo check" in section("README.md", "See it work")


def test_readme_what_it_checks_links_rules_md():
    body = section("README.md", "What it checks")
    assert "](RULES.md)" in body
    assert any(line.startswith("|") for line in body.splitlines())


@pytest.mark.parametrize(
    "target",
    [
        "docs/adopt.md",
        "docs/reference.md",
        "docs/llms-blind-test.md",
        "RULES.md",
        "CONTRIBUTING.md",
        "LICENSE",
    ],
)
def test_readme_links_the_doc(target):
    assert f"]({target})" in doc("README.md")


def test_readme_names_bot_flow_with_a_link():
    assert re.search(r"\[bot-flow\]\(https?://[^)]+\)", doc("README.md"))


def test_readme_says_it_is_free_software_under_the_mit_license():
    assert "MIT License" in section("README.md", "Learn more")


def test_adopt_doc_has_the_update_section():
    assert section("docs/adopt.md", "Update a repo")


def test_reference_doc_has_the_title_and_the_two_sections():
    text = reference_text()
    assert text.startswith("# Reference\n")
    assert section("docs/reference.md", "Roles")
    assert section("docs/reference.md", "Parts")


def test_contributing_has_the_title_and_the_check_content():
    text = contributing_text()
    assert text.startswith("# Contributing\n")
    body = collapse(text)
    assert "python3 -m pytest tests" in body
    assert "python3 -m prumo check ." in body
    assert "task runner" in body


def test_adopt_doc_names_the_r18_claude_md_line():
    body = collapse(adopt_text())
    assert "R18" in body and "@AGENTS.md" in body


def _starts_block(line):
    """True for a line that is not the plain continuation of a paragraph or list item."""
    stripped = line.lstrip()
    return (
        not stripped
        or stripped.startswith(("#", "|", "- ", "* ", "```", "~~~"))
        or re.match(r"\d+\. ", stripped) is not None
        or line.startswith("    ")
    )


def unwrapped_faults(name):
    """Lines of a doc that continue a paragraph or a list item on the next line (a hand wrap)."""
    lines = doc(name).splitlines()
    faults = []
    in_code = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
            continue
        if in_code or not line.strip() or line.startswith(("#", "|")):
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if not _starts_block(nxt):
            faults.append(i + 1)
    return faults


@pytest.mark.parametrize(
    "name",
    [
        "README.md",
        "docs/adopt.md",
        "docs/reference.md",
        "docs/llms-blind-test.md",
        "CONTRIBUTING.md",
    ],
)
def test_docs_hold_no_hand_wrapped_prose(name):
    assert unwrapped_faults(name) == []


# --- the README examples are tied to the code and the catalog ---------------------------------

CHECK_USE = "rolfsimoes/prumo/check@"
MD_DOCS = ["README.md", "docs/adopt.md", "docs/reference.md", "CONTRIBUTING.md"]


def action_inputs():
    """The input names of check/action.yml (the keys of its `inputs:` block)."""
    text = (ROOT / "check/action.yml").read_text()
    block = re.search(r"^inputs:\n((?:[ \t]+.*\n|\n)+)", text, flags=re.MULTILINE).group(1)
    return set(re.findall(r"^  ([\w-]+):", block, flags=re.MULTILINE))


def with_keys(block):
    """The keys under `with:` of a yaml block (lines indented deeper than `with:`)."""
    keys = []
    lines = block.splitlines()
    for i, line in enumerate(lines):
        if line.strip() == "with:":
            indent = len(line) - len(line.lstrip())
            for inner in lines[i + 1 :]:
                if not inner.strip():
                    continue
                if len(inner) - len(inner.lstrip()) <= indent:
                    break
                match = re.match(r"\s+([\w-]+):", inner)
                if match:
                    keys.append(match.group(1))
    return keys


def caller_keys(name):
    """The `with:` keys of each yaml block of a doc that uses the prumo check action."""
    return [
        key
        for block in fenced_blocks(doc(name), "yaml")
        if CHECK_USE in block
        for key in with_keys(block)
    ]


def test_action_inputs_are_read():
    assert {"dir", "release", "tag", "base-sha"} <= action_inputs()


@pytest.mark.parametrize("name", ["README.md", "docs/adopt.md"])
def test_doc_caller_with_keys_are_inputs_of_the_action(name):
    assert set(caller_keys(name)) <= action_inputs()


def test_a_caller_in_the_docs_passes_at_least_one_input():
    assert caller_keys("README.md")


def test_doc_caller_with_keys_check_catches_an_unknown_input():
    block = "- uses: rolfsimoes/prumo/check@v1.0.0\n  with:\n    base_sha: x\n    dir: y\n"
    assert with_keys(block) == ["base_sha", "dir"]
    assert not set(with_keys(block)) <= action_inputs()


def doc_versions():
    """(doc, text) of every version ref the docs give: the action tag and the clone branch."""
    found = []
    for path in [
        "README.md",
        "CONTRIBUTING.md",
        *sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "docs").glob("*.md")),
    ]:
        text = doc(path)
        found += [(path, v) for v in re.findall(re.escape(CHECK_USE) + r"([\w.-]+)", text)]
        found += [(path, v) for v in re.findall(r"--branch ([\w.-]+)", text)]
    return found


def test_doc_versions_equal_the_version_of_pyproject():
    found = [(path, ref) for path, ref in doc_versions() if ref != "vX.Y.Z"]
    assert found
    assert [(p, r) for p, r in found if r != f"v{version()}"] == []


def readme_table_rows():
    """The rows of the README 'What it checks' table, as lists of cells (header first)."""
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in section("README.md", "What it checks").splitlines()
        if line.startswith("|")
    ]
    return [row for row in rows if not set("".join(row)) <= set("-: ")]


def rule_mentions(cell):
    """(rule id, text up to the next comma) for each rule named in a table cell."""
    return [(m.group(1), m.group(2)) for m in re.finditer(r"\b(R\d\d)\b([^,]*)", cell)]


def catalog_by_id():
    """The rules of rules.toml by id."""
    data = tomllib.loads((ROOT / "rules.toml").read_text())
    return {r["id"]: r for r in data["rule"]}


def test_readme_table_marks_exactly_the_mandatory_rules():
    rules = catalog_by_id()
    seen = 0
    for row in readme_table_rows()[1:]:
        for rid, tail in rule_mentions(row[1]):
            seen += 1
            assert ("(mandatory)" in tail) == rules[rid]["mandatory"], rid
    assert seen


def test_readme_table_lists_every_rule_that_has_a_check():
    listed = {rid for row in readme_table_rows()[1:] for rid, _ in rule_mentions(row[1])}
    checked = {rid for rid, rule in catalog_by_id().items() if rule.get("languages")}
    assert listed == checked


def test_readme_table_has_a_languages_column_that_matches_the_catalog():
    rows = readme_table_rows()
    header = [c.lower() for c in rows[0]]
    col = next(i for i, c in enumerate(header) if "language" in c)
    rules = catalog_by_id()
    names = {"python", "bash", "javascript", "r"}
    for row in rows[1:]:
        mentioned = [rid for rid, _ in rule_mentions(row[1])]
        segments = [s.strip() for s in row[col].split(";")]
        for rid in mentioned:
            part = next((s for s in segments if s.startswith(rid)), None)
            if part is None:
                assert len(mentioned) == 1, (rid, row[col])
                part = row[col]
            words = {w for w in re.split(r"[^a-z]+", part.lower()) if w in names}
            assert words == set(rules[rid]["languages"]), rid


def test_readme_table_names_r18_as_private_tests():
    rows = [" ".join(row) for row in readme_table_rows()]
    assert any("R18 private tests" in row for row in rows)
    assert catalog_by_id()["R18"]["title"] == "Private tests"


def test_readme_start_says_a_release_needs_the_check_workflow():
    assert ".github/workflows/check.yml" in section("README.md", "Start")


@pytest.mark.parametrize("name", ["docs/adopt.md", "docs/reference.md"])
def test_public_docs_do_not_point_to_agents_md(name):
    # The mirror drops AGENTS.md, so a public doc may name the file but never send a reader there.
    text = " ".join(doc(name).split())
    assert not re.search(r"\b(see|in|read)\b[^.]{0,40}`?AGENTS\.md", text, re.IGNORECASE)


def test_agents_md_pointer_check_catches_a_pointer():
    text = 'See "The file list" in `AGENTS.md`.'
    assert re.search(r"\b(see|in|read)\b[^.]{0,40}`?AGENTS\.md", text, re.IGNORECASE)


def readme_example(tmp_path, cli):
    """A git repo built from the README Start example; `cli` is the text of my_app/cli.py."""
    declaration = fenced_blocks(section("README.md", "Start"), "toml")[0]
    repo = tmp_path / "my-app"
    repo.mkdir()
    write(repo, ".prumo.toml", declaration)
    write(repo, "my_app/__init__.py", "")
    write(repo, "my_app/client.py", "import requests\n")
    write(repo, "my_app/cli.py", cli)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    return repo


def readme_fault_line():
    """The line of the README 'See it work' text block that starts with 'R01: '."""
    blocks = re.findall(
        r"^```text\n(.*?)^```", section("README.md", "See it work"), flags=re.M | re.S
    )
    return next(line for b in blocks for line in b.splitlines() if line.startswith("R01: "))


@pytest.mark.parametrize(
    "ref", ["test_r01_owners.py", "test_r02_private_names.py", "test_r03_imports.py"]
)
def test_readme_example_passes_the_python_references(tmp_path, ref):
    repo = readme_example(tmp_path, "from . import client\n")
    ref_passes(repo, ref)


def test_readme_example_with_requests_in_cli_fails_r01_with_the_readme_line(tmp_path):
    repo = readme_example(tmp_path, "from . import client\nimport requests\n")
    code, out = run_ref(repo, "test_r01_owners.py")
    assert code != 0, out
    assert readme_fault_line() in out


def svg_texts():
    """The title and the desc of docs/images/overview.svg."""
    root = ET.parse(ROOT / "docs/images/overview.svg").getroot()
    ns = "{http://www.w3.org/2000/svg}"
    return root.find(f"{ns}title").text, root.find(f"{ns}desc").text


def test_svg_desc_is_the_readme_alt_text():
    match = re.search(r"!\[([^\]]+)\]\(docs/images/overview\.svg\)", doc("README.md"))
    title, desc = svg_texts()
    assert title.strip()
    assert desc.strip() == match.group(1).strip()


# --- the init command in the docs --------------------------------------------------------------


def test_readme_start_begins_with_the_init_command():
    start = section("README.md", "Start")
    first = fenced_blocks(start, "bash")[0]
    assert "python3 -m prumo init" in first
    assert start.index("python3 -m prumo init") < start.index("```toml")
    assert start.index("python3 -m prumo init") < start.index("```yaml")


def test_adopt_doc_says_init_writes_the_files_and_the_steps_stay_by_hand():
    text = adopt_text()
    assert "python3 -m prumo init" in text
    found = [s for s in sentences(text) if "init" in s and "prumo.yml" in s]
    assert found
    assert not [s for s in sentences(text) if "init" in s and ".prumo/check" in s]
    assert any(".prumo.toml" in s and "prumo.yml" in s and "AGENTS.md" in s for s in found)
    assert "by hand" in " ".join(text.split())
    assert "1. Write `.prumo.toml`" in text


def test_reference_names_the_templates_folder_in_roles_and_in_parts():
    roles = " ".join(section("docs/reference.md", "Roles").split())
    parts = " ".join(section("docs/reference.md", "Parts").split())
    provider = next(line for line in roles.split(" - ") if line.startswith("provider"))
    assert "`templates/`" in provider
    assert "`templates/`" in parts


def test_reference_parts_names_the_init_module_and_command():
    parts = section("docs/reference.md", "Parts")
    assert "`prumo/init.py`" in parts
    assert "python3 -m prumo init" in parts


def test_readme_table_lists_r19_in_the_docs_group():
    rows = [row for row in readme_table_rows()[1:] if any("R19" in cell for cell in row)]
    assert len(rows) == 1, rows
    assert rows[0][0] == "Docs"
    assert catalog_by_id()["R19"]["title"] == "Decisions as rule and reason"


def test_the_docs_say_the_catalog_ends_at_r20():
    for name in ("RULES.md", "docs/reference.md"):
        assert "`R01` to `R20`" in doc(name), name
        assert "`R01` to `R19`" not in doc(name), name


def test_contributing_names_r19_among_the_rules_prumo_adopts():
    found = [s for s in sentences(contributing_text()) if "adopts" in s and "R07" in s]
    assert found and all("R19" in s for s in found), found


# --- R20: the README row, the rule text, and the R example of docs/adopt.md --------------------


def test_readme_table_puts_r20_in_the_architecture_group_after_r06():
    rows = readme_table_rows()[1:]
    r20 = next((row for row in rows if row[1].startswith("R20 ")), None)
    assert r20 is not None, rows
    assert r20 == ["Architecture", "R20 complete S3 contracts", "r"], r20
    assert rows[rows.index(r20) - 1][1].startswith("R06 "), rows


def test_rules_md_r02_names_the_prefixes():
    body = collapse(rule_sections()["R02"])
    assert "prefixes" in body


def test_rules_md_and_the_adopt_doc_say_how_an_r_function_is_read():
    for body in (collapse(rule_sections()["R02"]), collapse(adopt_text())):
        assert "assign" in body and "list2env" in body, body[:200]


def test_rules_md_r03_names_the_layers_and_common():
    body = collapse(rule_sections()["R03"])
    assert "layers" in body
    assert "common" in body


def test_rules_md_r20_names_the_table_and_the_known_limit():
    body = collapse(rule_sections()["R20"])
    assert "contracts" in body
    assert "generics" in body and "classes" in body
    assert "at the top of a file" in body
    assert "is a function" in body


def r_example():
    """The parsed TOML of the R example of docs/adopt.md: the one block that holds [prefixes]."""
    blocks = [b for b in fenced_blocks(adopt_text(), "toml") if "[prefixes]" in b]
    assert len(blocks) == 1, len(blocks)
    return tomllib.loads(blocks[0])


def test_adopt_doc_r_row_and_python_row_list_the_new_tables():
    rows = {row[0].strip("`"): " ".join(row) for row in adopt_table()[2:]}
    for word in ["code", "[owners]", "[modules]", "[prefixes]", "[imports]", "[contracts]"]:
        assert word in rows["r"], word
    assert "layers" in rows["r"]
    assert "layers" in rows["python"]
    assert "common" in rows["r"]
    assert "common" in rows["python"]


def test_adopt_doc_r_example_parses_and_holds_prefixes_a_contract_and_r20():
    data = r_example()
    assert data["language"] == "r"
    assert "R20" in data["rules"]
    assert isinstance(data["prefixes"], dict) and data["prefixes"]
    contracts = data["contracts"]
    assert isinstance(contracts, dict) and contracts
    for name, contract in contracts.items():
        assert isinstance(contract["generics"], list) and contract["generics"], name
        assert isinstance(contract["classes"], list) and contract["classes"], name


def test_adopt_doc_explains_layers_with_an_example_and_the_same_layer_use():
    text = collapse(adopt_text())
    assert "may use modules of the same layer and of the next layer down" in text
    blocks = [b for b in fenced_blocks(adopt_text(), "toml") if "layers" in b]
    assert blocks, "no toml example of layers"
    layers = tomllib.loads(blocks[0])["layers"]
    assert len(layers) >= 2, layers
    for layer in layers:
        assert isinstance(layer, list) and layer, layer
        assert all(isinstance(name, str) for name in layer), layer
    common = tomllib.loads(blocks[0]).get("common")
    assert isinstance(common, list) and common, "no common in the example of layers"
    assert all(isinstance(name, str) for name in common), common


def test_adopt_doc_shows_the_release_step_of_check_yml():
    blocks = [b for b in fenced_blocks(adopt_text(), "yaml") if "release: true" in b]
    assert len(blocks) == 1, blocks
    assert "uses: rolfsimoes/prumo/check@vX.Y.Z" in blocks[0]
    assert "tag: ${{ inputs.tag }}" in blocks[0]
    assert "dir: ${{ env.CHECK_DIR }}" in blocks[0]
    assert "Do not leave `dir` empty" in collapse(adopt_text())
    assert "no rule is checked in a release" in collapse(adopt_text())


def test_the_readme_shows_no_check_script():
    blocks = [b for b in fenced_blocks(doc("README.md"), "bash") if 'cd "$(dirname' in b]
    assert blocks == [], blocks


# --- the blind test of llms.txt ---------------------------------------------------------------


@pytest.mark.parametrize(
    "point",
    [
        "never writes the questions",
        "reads the whole project",
        "only `llms.txt` and the questions",
        "a session of its own",
        "no copy of the repo",
        "content",
        "pointer",
        "checker",
        "new reader",
        "no answer key",
        "deep",
    ],
)
def test_the_blind_test_doc_holds_each_point_of_the_procedure(point):
    assert point in " ".join(doc("docs/llms-blind-test.md").split()), point


@pytest.mark.parametrize("name", ["README.md", "docs/adopt.md"])
def test_a_doc_promises_no_pypi_package_yet(name):
    assert "PyPI" not in doc(name)
