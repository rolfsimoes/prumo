# prumo

**Rules that keep your code in shape when an agent writes it.**

An agent writes code fast. prumo writes the shape of your code in one file, `.prumo.toml`: who imports what, which module may use which library, no site data, lint and the release version. Each rule becomes a check that fails on the pull request. It works for Python, bash, JavaScript and R repos.

[bot-flow](https://github.com/rolfsimoes/gh-bot-flow) decides who accepts a change. prumo decides what can enter. You can use either alone.

![Your repo holds a .prumo.toml. A pull request runs the prumo check, with rules from prumo chosen by tag. If the check passes, you review the pull request. If it fails, the check shows the line that broke the rule.](docs/images/overview.svg)

## Start

```bash
git clone --depth 1 --branch v0.12.1 https://github.com/rolfsimoes/prumo.git
cd prumo
python3 -m prumo init ../my-app
```

prumo needs Python 3.11 or newer. The command writes the files below, when they are missing, and a short section in `AGENTS.md`, for the agents that work in the repo.

A Python repo gets three files. The command writes the language and an empty `rules` list in `.prumo.toml`. The rules and the tables are what you add.

`.prumo.toml`, at the top of the repo:

```toml
language = "python"
package = "my_app"
pure = ["os", "pathlib", "re", "sys"]
rules = ["R01", "R02", "R03"]

[owners]
"requests" = "client"

[imports]
"__init__" = []
"cli" = ["client"]
"client" = []
```

`.prumo/check`, an executable script. It runs the tests of your repo:

```bash
#!/usr/bin/env bash
set -euo pipefail
unset CDPATH
cd "$(dirname "$0")/.."
python3 -m pip install -q ".[test]"
python3 -m pytest -q tests
```

`.github/workflows/prumo.yml`:

```yaml
name: Prumo
on:
  pull_request:
permissions:
  contents: read
concurrency:
  group: prumo-${{ github.event.pull_request.number }}
  cancel-in-progress: true
jobs:
  prumo:
    runs-on: ubuntu-latest
    steps:
      - uses: rolfsimoes/prumo/check@v0.12.1
        with:
          base-sha: ${{ github.event.pull_request.base.sha }}
```

A release also needs `.github/workflows/check.yml` (R15), which the command does not write. For bash, JavaScript and R, and for the tables, see [Adopt prumo](docs/adopt.md).

## See it work

Open a pull request. The check `Prumo` runs. Say `cli` imports `requests`, which belongs to `client`. The check fails, and names the rule, the module and what to do:

```text
R01 fail
R01: cli imports requests, owned by client; call client
```

To run it on your computer, in the prumo clone from [Start](#start):

```bash
python3 -m prumo check ../my-app
```

## What it checks

| Group | Rule | Languages |
| --- | --- | --- |
| Architecture | R01 one owner per dependency | python, bash, r |
| Architecture | R02 information hiding | python, bash, r |
| Architecture | R03 acyclic dependencies | python, r |
| Architecture | R06 restricted calls | python |
| Architecture | R20 complete S3 contracts | r |
| Site data | R07 no site data (mandatory) | python, bash, javascript, r |
| Agent files | R08 self-contained (mandatory) | python, bash, javascript, r |
| Agent files | R18 private tests | python, bash, javascript, r |
| Docs | R19 decisions as rule and reason | python, bash, javascript, r |
| Lint | R10 lint and format in the suite (mandatory) | python, bash, javascript, r |
| Release | R15 release check (mandatory) | python, bash, javascript, r |
| Release | R16 semantic versioning | python |

R17 checks that `llms.txt` follows the llms.txt format, for a repo that has one. R18 checks that `CLAUDE.md` holds `@AGENTS.md`, and for Python that the llms.txt covers the code. R19 checks that a public file says the rule and its reason, not who decided.

A mandatory rule can be left out only with an exception and a reason. Each rule has its concept, reason and check in [RULES.md](RULES.md).

## Learn more

- [Adopt prumo](docs/adopt.md): by hand, for each language, and how to update.
- [Reference](docs/reference.md): the roles and the parts of prumo.
- [RULES.md](RULES.md): the catalog of rules.
- [Contributing](CONTRIBUTING.md): check prumo, report a problem or change a rule.
- [Issues](https://github.com/rolfsimoes/prumo/issues): questions and problems.

This repository is published with bot-flow. It is free software, under the [MIT License](LICENSE).
