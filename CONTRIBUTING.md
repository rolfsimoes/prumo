# Contributing

## Report a problem

Open an issue at https://github.com/rolfsimoes/prumo/issues. Say what you ran, what you expected and what happened.

## Change a rule

A change to a rule edits `RULES.md` and `rules.toml` together. Titles and ids must match. See [RULES.md](RULES.md).

## Check prumo

Run `python3 -m pytest tests` at the top of prumo. It runs the package tests. `.prumo/check` runs `pytest tests` and then `pytest .prumo/tests`. The rules run on prumo itself through `python3 -m prumo check .`, and that includes ruff through R10. `.prumo/check` installs `.[test]`, runs the full suite of the repo and then its private tests. The suite runs in parallel with `-n auto` (pytest-xdist). prumo needs no task runner, and it asks none of the repos that adopt it: each repo runs its checks with the runner of its language.

prumo's own caller, `.github/workflows/prumo.yml`, uses the local action `./check`. prumo holds every reference file in `references/`. It adopts R01, R02, R03, R06, R07, R10, R15, R16, R18 and R19 through them, and R17 through its `llms.txt`. Its own tables are in `.prumo.toml`. It excepts R08, because it names the agent files to describe the rules; the R08 check skips and shows that reason.
