# prumo

**Rules that keep your code in shape when an agent writes it.**

An agent writes code fast. prumo writes the shape of your code in one file, `.prumo.toml`: who imports what, which module may use which library, no site data, lint and the release version. Each rule becomes a check that fails on the pull request. It works for Python, bash, JavaScript and R repos.

[bot-flow](https://github.com/rolfsimoes/gh-bot-flow) decides who accepts a change. prumo decides what can enter. You can use either alone.

![Your repo holds a .prumo.toml. A pull request runs the prumo check, with rules from prumo chosen by tag. If the check passes, you review the pull request. If it fails, the check shows the line that broke the rule.](docs/images/overview.svg)

## Start

prumo needs Python 3.11 or newer. Install it once per machine, from the public repo: `pipx install "git+https://github.com/rolfsimoes/prumo@v0.13.0"`, or `python3 -m pip install --user "git+https://github.com/rolfsimoes/prumo@v0.13.0"`. Use pipx on a system with an externally managed Python (Debian 12, Ubuntu 24.04, Homebrew). The command is `prumo`. It lands in the user's bin folder (`~/.local/bin` on Linux), which must be on `PATH`. pytest comes with the package. For a Python repo, ruff (R10) comes from your environment: the module of the same Python, or the `ruff` command on `PATH`. With pipx, R18 runs the private tests in the environment of pipx, so private tests that import the dependencies of the repo need them there (for example `pipx inject prumo-bot <package>`), or run in CI where the dependencies are installed.

```bash
python3 -m prumo init ../my-app
```

With the installed package, run `prumo init ../my-app` instead. The command writes the files below, when they are missing, and a short section in `AGENTS.md`, for the agents that work in the repo.

A Python repo gets two files and the section of `AGENTS.md`. The command writes the language and an empty `rules` list in `.prumo.toml`. The rules and the tables are what you add. The command writes `rules = []`: list R18 in `rules` for the private tests in `.prumo/tests/` to run.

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
      - uses: rolfsimoes/prumo/check@v0.13.0
        with:
          base-sha: ${{ github.event.pull_request.base.sha }}
```

A release also needs `.github/workflows/check.yml`, which the command does not write. It calls the action with the release tag (R15). For bash, JavaScript and R, and for the tables, see [Adopt prumo](docs/adopt.md).

## See it work

Open a pull request. The check `Prumo` runs. Say `cli` imports `requests`, which belongs to `client`. The check fails, and names the rule, the module and what to do:

```text
R01 fail
R01: cli imports requests, owned by client; call client
```

To run it on your computer, use the same version as the pull request. `prumo check` reads the tag in `.github/workflows/prumo.yml`, fetches that tag once into a cache and runs it:

```bash
prumo check ../my-app
```

When a rule fails, `prumo check` prints `RNN: see prumo rule RNN`. Run `prumo rule R08`, for example, to read what the rule asks, why, and how to fix it. This works in repos pinned at v0.13.0 or later. When R18 is in `rules`, it runs the private tests of the repo in `.prumo/tests/`, in the environment as it is: a repo whose private tests import its own dependencies installs them in its CI before the prumo step, for example with `pip install ".[test]"`. prumo does not run the suite of your repo: that belongs to the CI of the repo.

## What it checks

| Group | Rule | Languages |
| --- | --- | --- |
| Architecture | R01 one owner per dependency | python, bash, javascript, r |
| Architecture | R02 information hiding | python, bash, javascript, r |
| Architecture | R03 acyclic dependencies | python, bash, javascript, r |
| Architecture | R06 restricted calls | python, bash, javascript, r |
| Architecture | R20 complete S3 contracts | r |
| Site data | R07 no site data (mandatory) | python, bash, javascript, r |
| Agent files | R08 self-contained (mandatory) | python, bash, javascript, r |
| Agent files | R09 agent files only at the root | python, bash, javascript, r |
| Agent files | R18 private tests | python, bash, javascript, r |
| Docs | R19 decisions as rule and reason | python, bash, javascript, r |
| Lint | R10 lint and format in the suite (mandatory) | python, bash, javascript, r |
| Release | R15 release check (mandatory) | python, bash, javascript, r |
| Release | R16 semantic versioning | python, bash, javascript, r |

R17 checks that `llms.txt` follows the llms.txt format, for a repo that has one. R18 checks that `CLAUDE.md` holds `@AGENTS.md`, that `llms.txt` links every code file, and runs the private tests. R19 checks that a public file says the rule and its reason, not who decided.

A mandatory rule can be left out only with an exception and a reason. Each rule has its concept, reason and check in [RULES.md](RULES.md).

## Learn more

- [Adopt prumo](docs/adopt.md): by hand, for each language, and how to update.
- [Reference](docs/reference.md): the roles and the parts of prumo.
- [The blind test of llms.txt](docs/llms-blind-test.md): how to check that an agent can find its way with `llms.txt` alone.
- [RULES.md](RULES.md): the catalog of rules.
- [Contributing](CONTRIBUTING.md): check prumo, report a problem or change a rule.
- [Issues](https://github.com/rolfsimoes/prumo/issues): questions and problems.

This repository is published with bot-flow. It is free software, under the [MIT License](LICENSE).
