# Adopt prumo

From a prumo clone, `python3 -m prumo init <repo>` does steps 1 to 3 below: it writes `.prumo.toml`, `.prumo/check` and `.github/workflows/prumo.yml` where they are missing, and a short section of `AGENTS.md`, between the lines `<!-- prumo -->` and `<!-- /prumo -->`. When it writes the section, it also makes a `CLAUDE.md` with the line `@AGENTS.md` if there is none, and adds a link at the end of an `llms.txt` without one. Nothing else in a file that exists is changed. The release check (step 4), the tables (step 7) and the lint tools (step 8) stay yours to add. Without the command, do all the steps by hand.

A repo holds no copy of prumo's files. It needs a declaration, its own check script and a caller of the prumo action. The language of the repo is `python`, `bash`, `javascript` or `r`.

1. Write `.prumo.toml` at the top of the repo, with `language`, `rules` and `exceptions`. `rules` holds the rule ids the repo adopts, besides the mandatory ones. The file has no `version`: the tag of the caller is the version. prumo reads the file with Python's `tomllib`, so any valid TOML works.
2. Write `.prumo/check`, an executable script of the repo. It installs the repo's dependencies, runs its suite, and then runs its private tests in `.prumo/tests/`.
3. Add the caller `.github/workflows/prumo.yml`. It calls the action by its tag:

```yaml
uses: rolfsimoes/prumo/check@vX.Y.Z
```

   The caller runs on each pull request, with the full history. It passes the base sha as the input `base-sha`, and the action gives it to the checks in `PRUMO_BASE_SHA`.
4. Keep `.github/workflows/check.yml`, the release check that the flow calls with the tag (R15). It calls the action with `release: true` and the release tag in `tag`, as its last step. Without this step no rule is checked in a release. `dir` is the folder with the files of the release, the top of a git work tree. `CHECK_DIR` stands for the name that your `check.yml` has for it; when the files are in the workspace, write `${{ github.workspace }}`. Do not leave `dir` empty: the action would check out the repo and check that.

```yaml
- uses: rolfsimoes/prumo/check@vX.Y.Z
  with:
    dir: ${{ env.CHECK_DIR }}
    release: true
    tag: ${{ inputs.tag }}
```

5. Add an exception with a reason for each mandatory rule the repo leaves out:

```toml
[exceptions]
R08 = "The docs name the agent files to describe a rule."
```

6. R17 is adopted when `llms.txt` exists at the top of the repo, and then the checker checks it.
7. Put the tables of R01, R02, R03 and R20 in `.prumo.toml`: each language has the ones that the table below lists. A Python repo also puts the table of R06 there.
8. Install the lint tools of the language, as the table below says.
9. To run the checks locally, make a shallow clone of `rolfsimoes/prumo` at the tag the caller uses. From that clone folder, run `python3 -m prumo check <repo>`:

```bash
git clone --depth 1 --branch v0.12.1 https://github.com/rolfsimoes/prumo.git
cd prumo
python3 -m prumo check ../my-app
```

| Language | Version file (R15) | Lint tools (R10) | Tables of R01, R02, R03 and R20 in `.prumo.toml` |
| --- | --- | --- | --- |
| `python` | `pyproject.toml` | ruff | `package`, `pure`, `[owners]`, `[imports]`, `[packages]`, `[restricted]` and `layers` |
| `bash` | first line of `VERSION` | `bash -n` and shellcheck | `prefix`, `code`, `[owners]`, `[modules]` |
| `javascript` | `version` in `package.json` | eslint and prettier from `node_modules/.bin` | none |
| `r` | `Version` in `DESCRIPTION` | lintr, after pkgload | `code`, `[owners]`, `[modules]`, `[prefixes]`, `[imports]`, `[contracts]` and `layers` |

An R repo declares its tables like this:

```toml
language = "r"
code = ["R"]
rules = ["R01", "R02", "R03", "R20"]

[owners]
terra = "R/rst.R"

[modules]
"R/cube_*.R" = "cube"
"R/op_*.R" = "op"

[prefixes]
cube = "cube"
op = "op"
rst = "rst"

[imports]
cube = ["op"]
op = ["rst"]
rst = []

[contracts.op]
generics = [".op_*"]
classes = ["build", "eval"]
```

Every module needs a row in `[prefixes]` and in `[imports]`; a file with no `[modules]` entry is its own module, named by its file without `.R`. A function that NAMESPACE does not export starts with a dot, then the prefix of its module and `_`, as `.rst_open` in module `rst` with the prefix `rst`. A contract fails when a class in it has no method for one of its generics, or when a class that it does not list has one.

`layers` is optional, for Python and R. It lists the layers from the top to the bottom. A module may use only modules of the next layer down, so a use in the same layer, two layers down or upwards is a fault. Every module is in one layer. Without `layers`, nothing changes. It is a top key: write it before the first table of the file.

```toml
layers = [["cube"], ["op"], ["rst"]]
```

Each language also needs these:

- python: Ruff line length 100. The package's own ruff checks its code. A `test` extra in `[project.optional-dependencies]` with pytest and ruff, because `.prumo/check` runs `pip install ".[test]"`.
- bash: bash, git and shellcheck. The `.shellcheckrc` at the top must not turn on optional checks such as `enable=all`, or R10 fails. `tests/run.sh` runs the own tests of the repo, and `.prumo/check` runs it before the private tests.
- javascript: Node 20 or newer and npm. A `package-lock.json` at the top, because `.prumo/check` runs `npm ci`, then `npm test`, then the private tests. `npm test` runs the own tests of the repo with node. Add `eslint` and `prettier` as dev dependencies. If the repo's `.mjs` files use node globals, such as `process`, give them in the `globals` of the ESLint config.
- r: R 4.1 or newer and git. `.prumo/check` runs `R CMD build`, then `R CMD check --no-manual`, then the private tests. A WARNING or a NOTE of `R CMD check` does not fail it. It installs no package: the CI step or the developer does that. R10 loads the package with `pkgload::load_all()`, so it need not be installed, then runs `lintr::lint_package()` with the repo's `.lintr`. A package with C code is compiled in `src/`: ignore `*.o`, `*.so` and `*.dll` there. `.Rbuildignore` at the top leaves out `.prumo` and the agent files; its patterns must not name the agent files, because R08 reads it. The checks run with `Rscript` from the repo top, outside `R CMD check`, which runs only the top-level `tests/*.R` files in an archive with no `.git`.

R18 checks `CLAUDE.md` at the top of a repo that adopts it: it holds exactly `@AGENTS.md`.

The checks read the files git lists. They fail outside a git work tree, for example in an archive with no `.git`. The list is what `git ls-files --cached --others --exclude-standard` gives.

An exception for a rule that is not mandatory is a fault. An exception for a rule that is also adopted (listed in `rules`) is a fault too. An excepted R08 (`skips_when_excepted = true` in `rules.toml`) skips and shows the reason.

`.prumo/check` runs the full suite of the repo and then its private tests. The runner of prumo runs it first, in full scope, then the rules the repo adopts, then R17.

## Update a repo

A repo gets a new prumo release by a new tag in its caller. Nothing in the repo is copied again. A change to a rule goes to prumo first, and then the repos take the new tag.

Dependabot moves the tag of the prumo action when a release comes. It also moves the sha pins of the repo's own workflows, and the bot-flow tag in the callers of the bot-flow flow.
