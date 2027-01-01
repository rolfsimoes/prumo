# Contributing

## Report a problem

Open an issue at https://github.com/rolfsimoes/prumo/issues. Say what you ran, what you expected and what happened.

## Change a rule

A change to a rule edits `RULES.md` and `rules.toml` together. Titles and ids must match. See [RULES.md](RULES.md).

## Check prumo

Run `python3 -m pytest tests` at the top of prumo. It runs the package tests, and `.github/workflows/ci.yml` runs them on each pull request. The rules run on prumo itself through `python3 -m prumo check .`, and that includes ruff through R10 and the private tests in `.prumo/tests/` through R18. prumo needs no task runner, and it asks none of the repos that adopt it: each repo runs its checks with the runner of its language.

Run the suite under a cap on processes and time, so that a test that goes wrong cannot fill the machine: `ulimit -u $(( $(ps -u "$(id -u)" --no-headers | wc -l) + 300 )) && timeout -k 10 900 python3 -m pytest tests .prumo/tests`. A test that starts a process uses `run_group` in `tests/helpers.py`: the process runs in its own group, with a time limit (`PRUMO_TEST_TIMEOUT`, default 300 seconds), and at the limit the process and every process below it are killed, also one that started a group of its own.

prumo's own caller, `.github/workflows/prumo.yml`, uses the local action `./check`. prumo holds every reference file in `references/`. It adopts R01, R02, R03, R06, R07, R10, R15, R16, R18 and R19 through them, and R17 through its `llms.txt`. Its own tables are in `.prumo.toml`. It excepts R08, because it names the agent files to describe the rules; the R08 check skips and shows that reason.
