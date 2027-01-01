"""The reader of references/architecture.py for the `source` lines of a bash repo. R03 builds on
it: a module file that sources another module file uses it.

Each test writes a small repo and asks the reader in a new Python process, with PRUMO_ROOT set to
the repo.
"""

import json
import sys

import pytest

from tests.helpers import REFERENCES, run_group, write

pytestmark = pytest.mark.unit

DECL = 'language = "bash"\nprivate = []\nprefix = "app"\ncode = ["lib", "bin"]\n'


def ask(repo, expr):
    """The value of an expression over the module `architecture`, read as JSON."""
    code = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(REFERENCES)!r})\n"
        "import architecture as a\n"
        f"print(json.dumps({expr}, sort_keys=True))\n"
    )
    status, out, err = run_group(
        [sys.executable, "-c", code], timeout=60, env={"PRUMO_ROOT": str(repo)}
    )
    assert status == 0, err
    return json.loads(out)


def test_the_sourced_modules_of_a_file_in_each_form(tmp_path):
    repo = tmp_path / "repo"
    write(repo, ".prumo.toml", DECL)
    write(repo, "lib/net.sh", "")
    write(repo, "lib/log.sh", "")
    write(repo, "lib/cfg.sh", "")
    write(
        repo,
        "bin/app",
        "#!/usr/bin/env bash\n"
        'source "$(dirname "$0")/../lib/net.sh"\n'
        '. "${BASH_SOURCE%/*}/../lib/log.sh"\n'
        "source lib/cfg.sh\n"
        "# source lib/net.sh\n"
        'echo "source lib/log.sh"\n'
        "source /etc/profile\n",
    )
    assert ask(
        repo, "a.bash_sources(a.load_shell_table('R03', ('prefix',), ('code',)), 'bin/app')"
    ) == [
        [2, "lib/net.sh"],
        [3, "lib/log.sh"],
        [4, "lib/cfg.sh"],
    ]
