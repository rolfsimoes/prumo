# Reference

## Roles

prumo has three roles. No file or folder serves two of them.

- package: a Python package. It holds `prumo/` (the runner), `pyproject.toml`, `tests/` (the tests of the package and of the provider files), and its CI: `.github/workflows/ci.yml` runs the package tests on each pull request, and `.github/workflows/r-checks.yml` runs the R checks.
- provider: what the other repos use. It holds `check/action.yml`, the reference files in `references/`, the files of `templates/`, and the catalog: `rules.toml` and `RULES.md`.
- consumer: a repo that adopts prumo, prumo included. It holds `.prumo.toml` at its top, the private tests in `.prumo/tests/`, and the caller `.github/workflows/prumo.yml`.

The declaration, `.prumo.toml`, is public, and the public mirror keeps it. The mirror, `rolfsimoes/prumo`, is published from this repo at each release. It leaves out `.prumo/` whole, the agent files (`AGENTS.md`, `CLAUDE.md`, `llms.txt`) and the paths that the repo lists in `private` in `.prumo.toml`. R18 runs the private tests in `.prumo/tests/`. A leftover `.prumo/check` gives a warning in 0.13.0 and is a fault from 0.14.0.

## Parts

- `RULES.md`: the catalog. Rules `R01` to `R20`, each with a concept, a testable rule, the reason, the check files and the source. Some rules are mandatory.
- `rules.toml`: the rules in a form the checker reads. For each rule: the concept, the mandatory flag, `files` (the files of each rule, in `references/`), `languages` (the languages its check runs for) and `release` (the files that also run on a release). A rule with `checker = true` is checked by `prumo/__main__.py` itself and has no reference files (R17 today). R08 has `skips_when_excepted = true`.
- `references/`: the reference files. Each rule has one pytest file, `test_rNN_*.py`, and there are two helpers: `files.py` (the repo top, the one reader of `.prumo.toml`, the language and the file list) and `architecture.py` (the reader of the tables of `.prumo.toml`). Each rule has one implementation for every language. The part that depends on the language branches on `language` in `.prumo.toml`. prumo runs the files on a repo, with the top of the repo given as `PRUMO_ROOT`. Its own suite runs them too. See [Adopt prumo](adopt.md).
- `check/action.yml`: the composite action that repos call by tag, `rolfsimoes/prumo/check@vX.Y.Z`. It runs `python3 -m prumo check`. `release: true` selects the release scope.
- `templates/`: the files that `python3 -m prumo init` copies into a repo: `prumo.yml` and `agents-section.md`.
- `prumo/__main__.py`: the checker and runner. `prumo init DIR` (in a clone, `python3 -m prumo init DIR`) is the command that makes a repo adopt prumo; its code is in `prumo/init.py`. `prumo check DIR` runs the rules the repo adopts, then R17, and R18 runs the private tests of the repo. `prumo rule RNN` prints the title, the rule, the reason and the fix of a rule. Outside a prumo clone, the installed package is a launcher: it reads the tag that `.github/workflows/prumo.yml` pins, fetches that tag once into a cache and runs it. prumo does not run or manage the CI of a repo. The runner runs only the pytest references. With `--release --tag TAG` it runs only the release files of the rules, for that tag. It also checks the declaration. When a repo adopts R17, it also checks the form and the links of `llms.txt`. A reference that runs longer than `PRUMO_TIMEOUT` seconds (default 600) is stopped and fails. A value that is not a number above 0 is a fault, and no rule runs.
- `pyproject.toml`: the settings of ruff and pytest, and the version of prumo (SemVer, `MAJOR.MINOR.PATCH`). Each PR into the org main follows R16 in `RULES.md`: one step above the last tag.

prumo is a Python package. It follows its own rules. Repos call the prumo action by tag, so no repo holds a copy of its files.
