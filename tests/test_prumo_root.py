"""Tests that the R07 reference reads the repo top from PRUMO_ROOT when it is set.

There is one reference per rule, in `references/`, for every language: a sample of any language is
read by the same file.
"""

import pytest

from tests.helpers import ROOT, git, reference_env, run_pytest, write

pytestmark = pytest.mark.unit

# Built from parts so prumo's own checks do not flag this file.
SITE = "10." + "1.2.3"

REFERENCE = ROOT / "references" / "test_r07_no_site_data.py"
LANGUAGES = ["python", "bash", "javascript", "r"]


def run_reference(root):
    """Run the R07 reference from the prumo tree with PRUMO_ROOT set to root."""
    args = ["-q", "-p", "no:cacheprovider", str(REFERENCE)]
    return run_pytest(args, reference_env(root), ROOT)


def sample(tmp_path, files, language="python", name="sample"):
    """A git work tree outside the prumo tree, files committed, with a declaration."""
    repo = tmp_path / name
    repo.mkdir()
    write(repo, ".prumo.toml", f'language = "{language}"\n')
    for rel, text in files.items():
        write(repo, rel, text)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    return repo


@pytest.mark.parametrize("language", LANGUAGES)
def test_site_address_in_the_sample_fails_and_names_its_file(tmp_path, language):
    repo = sample(tmp_path, {"docs/net.txt": f"server {SITE}\n"}, language)
    code, out = run_reference(repo)
    assert code != 0, out
    assert "docs/net.txt" in out


@pytest.mark.parametrize("language", LANGUAGES)
def test_clean_sample_passes(tmp_path, language):
    repo = sample(tmp_path, {"docs/net.txt": "server 203.0.113.7\n"}, language)
    code, out = run_reference(repo)
    assert code == 0, out


def test_the_sample_is_read_not_the_prumo_tree(tmp_path):
    # The prumo tree is clean (prumo's own R07 passes) and the run starts there; the sample holds
    # a site address in a file only it has. Reading the prumo tree instead would pass.
    repo = sample(tmp_path, {"only-in-sample.txt": f"server {SITE}\n"})
    code, out = run_reference(repo)
    assert code != 0, out
    assert "only-in-sample.txt" in out


def test_a_root_that_is_not_a_work_tree_is_reported_by_name(tmp_path):
    plain = tmp_path / "plain-sample"
    plain.mkdir()
    write(plain, "a.txt", f"server {SITE}\n")
    code, out = run_reference(plain)
    assert code != 0, out
    assert "not a git work tree" in out
    assert "plain-sample" in out


def test_the_reference_sits_flat_in_the_references_folder():
    assert REFERENCE.is_file()
    assert REFERENCE.parent == ROOT / "references"
    assert not (ROOT / "tests" / "prumo").exists()


def test_a_sample_does_not_need_a_copy_of_the_reference(tmp_path):
    repo = sample(tmp_path, {"only.txt": "nothing here\n"})
    assert sorted(p.name for p in repo.iterdir() if p.name != ".git") == [".prumo.toml", "only.txt"]
    code, out = run_reference(repo)
    assert code == 0, out
