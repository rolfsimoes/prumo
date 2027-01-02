# Adopt prumo

Install prumo once per machine, from the public repo: `pipx install "git+https://github.com/rolfsimoes/prumo@vX.Y.Z"`, or `python3 -m pip install --user "git+https://github.com/rolfsimoes/prumo@vX.Y.Z"`. Use pipx on a system with an externally managed Python (Debian 12, Ubuntu 24.04, Homebrew). The command is `prumo`. It lands in the user's bin folder (`~/.local/bin` on Linux), which must be on `PATH`. pytest comes with the package. For a Python repo, ruff (R10) comes from your environment: the module of the same Python, or the `ruff` command on `PATH`. With pipx, R18 runs the private tests in the environment of pipx, so private tests that import the dependencies of the repo need them there (for example `pipx inject prumo-bot <package>`), or run in CI where the dependencies are installed. From a prumo clone, `python3 -m prumo` works as before.

`prumo init <repo>` (in a clone, `python3 -m prumo init <repo>`) does steps 1 and 3 below: init writes `.prumo.toml` and `.github/workflows/prumo.yml` where they are missing, and a short section of `AGENTS.md`, between the lines `<!-- prumo -->` and `<!-- /prumo -->`. When it writes the section, it also makes a `CLAUDE.md` with the line `@AGENTS.md` if there is none, and adds a link at the end of an `llms.txt` without one. Nothing else in a file that exists is changed. The private tests (step 2), the release check (step 4), the tables (step 7) and the lint tools (step 8) stay yours to add. Without the command, do all the steps by hand.

A repo holds no copy of prumo's files. It needs a declaration, its own private tests and a caller of the prumo action. The language of the repo is `python`, `bash`, `javascript` or `r`.

1. Write `.prumo.toml` at the top of the repo, with `language`, `rules`, `exceptions` and `private`. `rules` holds the rule ids the repo adopts, besides the mandatory ones. `private` is a list of paths from the repo top: the files that the public copy of the repo leaves out, besides the agent files (`AGENTS.md`, `CLAUDE.md`, `llms.txt`) and `.prumo/`. Each entry is a plain path of a file: no empty, `.` or `..` part, no leading or final `/`, and not a folder of the repo. A value that is not a list of texts, or an entry of another form, is a fault. R08 and R19 read it. The file has no `version`: the tag of the caller is the version. prumo reads the file with Python's `tomllib`, so any valid TOML works.
2. Write the private tests of the repo in `.prumo/tests/`, if it has any. R18 runs them by language, from the repo top, only when R18 is listed in `rules` of `.prumo.toml`. `prumo init` writes `rules = []`, so add R18 there. R18 runs the tests in the environment as it is: a repo whose private tests import its own dependencies installs them in its CI before the prumo step, for example with `pip install ".[test]"`. It does not run the suite of the repo: that is the job of the repo's own CI workflow.
3. Add the caller `.github/workflows/prumo.yml`. It calls the action by its tag:

```yaml
uses: rolfsimoes/prumo/check@vX.Y.Z
```

   The caller runs on each pull request, with the full history. It passes the base sha as the input `base-sha`, and the action gives it to the checks in `PRUMO_BASE_SHA`.
4. Keep `.github/workflows/check.yml`, the release check that is called with the release tag (R15). The tag must be `v` plus the package version. It calls the action with `release: true` and the release tag in `tag`, as its last step. Without this step no rule is checked in a release. `dir` is the folder with the files of the release, the top of a git work tree. `CHECK_DIR` stands for the name that your `check.yml` has for it; when the files are in the workspace, write `${{ github.workspace }}`. Do not leave `dir` empty: the action would check out the repo and check that.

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
7. Put the tables of R01, R02, R03, R06 and R20 in `.prumo.toml`: each language has the ones that the table below lists.
8. Install the lint tools of the language, as the table below says.
9. To run the checks locally, run `prumo check <repo>`. The folder defaults to the current one. Outside a prumo clone, the installed package reads the tag that `.github/workflows/prumo.yml` pins, fetches that tag of prumo once into a cache (`$XDG_CACHE_HOME/prumo/<tag>`, or `~/.cache/prumo/<tag>`), and runs it, so you measure with the version of the pull request. `PRUMO_MIRROR` sets another mirror. In a prumo clone, `python3 -m prumo check <repo>` runs that clone.

```bash
prumo check ../my-app
prumo check ../my-app --release --tag v0.13.1
prumo rule R08
```

When a rule fails, `prumo check` prints `RNN: see prumo rule RNN`. `prumo rule RNN` prints the title, the rule, the reason and the fix of that rule. It works in repos pinned at v0.13.0 or later, because older tags have no rule command.

| Language | Version file (R15) | Lint tools (R10) | Tables of R01, R02, R03, R06 and R20 in `.prumo.toml` |
| --- | --- | --- | --- |
| `python` | `pyproject.toml` | ruff | `package`, `pure`, `[owners]`, `[imports]`, `[packages]`, `[restricted]`, `layers` and `common` |
| `bash` | first line of `VERSION` | `bash -n` and shellcheck | `prefix`, `code`, `[owners]`, `[modules]`, `[imports]`, `[restricted]`, `layers` and `common` |
| `javascript` | `version` in `package.json` | eslint and prettier from `node_modules/.bin` | `code`, `pure`, `[owners]`, `[imports]`, `[restricted]`, `layers` and `common` |
| `r` | `Version` in `DESCRIPTION` | lintr, after pkgload | `code`, `[owners]`, `[modules]`, `[prefixes]`, `[imports]`, `[restricted]`, `[contracts]`, `layers` and `common` |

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

Every module needs a row in `[prefixes]` and in `[imports]`; a file with no `[modules]` entry is its own module, named by its file without `.R`. A function that NAMESPACE does not export starts with a dot, then the prefix of its module and `_`, as `.rst_open` in module `rst` with the prefix `rst`. A contract fails when a class in it has no method for one of its generics, or when a class that it does not list has one. The rules read a function from `NAME <- function`, or from `assign("NAME", function ...)` with a fixed name. Names of the package made at the top of a file in a way the rules cannot read, as `assign` in a loop, `delayedAssign` or `makeActiveBinding` with a computed name, or `list2env` into the package, are a fault.

A JavaScript repo declares its tables like this. A module is a `.js`, `.mjs` or `.cjs` file under `code`, named by its path there without the extension: `src/lib/util.mjs` with `code = ["src"]` is `lib/util`. A bare import (`lodash/fp`, `node:fs`) is an external package: it is in `pure`, or has one owner module in `[owners]`. A relative import uses the module it names, and `[imports]` lists the modules each module uses. A name with a leading `_` that a module exports is not imported by another module (R02). `[restricted]` maps a called name to the modules that may call it; an empty row forbids it.

```toml
language = "javascript"
code = ["src"]
rules = ["R01", "R02", "R03", "R06"]
pure = ["node:path"]

[owners]
lodash = "lib/util"

[imports]
main = ["lib/util"]
"lib/util" = []

[restricted]
eval = []
"child_process.exec" = ["main"]
```

A bash repo lists the modules the same way, with its files under `code` named by their path from the repo top. A file that sources another module file (`source` or `.`) uses it. `[restricted]` maps a command to the files that may call it.

```toml
language = "bash"
code = ["bin", "lib"]
rules = ["R01", "R03", "R06"]

[imports]
"bin/tool" = ["lib/io.sh"]
"lib/io.sh" = []

[restricted]
curl = ["lib/io.sh"]
```

`layers` is optional, for every language. It lists the layers from the top to the bottom. A module may use modules of the same layer and of the next layer down. A use two layers down or upwards is a fault, and so is a cycle, also inside one layer.

`common` is optional, and needs `layers`. It lists the modules that stand beside the layers. A module of any layer may use a common module. A common module may use only other common modules.

Every module is in one layer or in `common`. Without both keys, nothing changes. Both are top keys: write them before the first table of the file.

```toml
layers = [["cube"], ["op"], ["rst"]]
common = ["text"]
```

Each language also needs these:

- python: Ruff line length 100. The package's own ruff checks its code. A `test` extra in `[project.optional-dependencies]` with pytest and ruff, because the CI or the developer installs `.[test]` before R18 runs `pytest` on the private tests.
- bash: bash, git and shellcheck. R03 reads `source` lines, and R06 reads the commands of each file under `code`. The `.shellcheckrc` at the top must not turn on optional checks such as `enable=all`, or R10 fails. R18 runs each `.prumo/tests/test_*.sh` with `bash`.
- javascript: Node 20 or newer and npm. R18 runs `node --test` on each private test file (`test_*.js`, `.mjs` or `.cjs`). Before the checks, the action runs `npm ci --ignore-scripts` in the repo folder, so R10 finds eslint and prettier in `node_modules/.bin`; on a developer's machine, run `npm ci` first. Add `eslint` and `prettier` as dev dependencies, with a `package-lock.json` at the top. If the repo's `.mjs` files use node globals, such as `process`, give them in the `globals` of the ESLint config.
- r: R 4.1 or newer and git. R18 runs `Rscript` on each private `.prumo/tests/test_*.R`. Before the checks, the action installs the dependencies of the package with lintr and pkgload; on a developer's machine, install them first. R10 loads the package with `pkgload::load_all()`, so it need not be installed, then runs `lintr::lint_package()` with the repo's `.lintr`. A package with C code is compiled in `src/`: ignore `*.o`, `*.so` and `*.dll` there. `.Rbuildignore` at the top leaves out `.prumo` and the agent files; its patterns must not name the agent files, because R08 reads it. The checks run with `Rscript` from the repo top, outside `R CMD check`, which runs only the top-level `tests/*.R` files in an archive with no `.git`.

R16 and the R18 check of `llms.txt` run for every language. R16 reads the version file of the language, as R15 does, and the version must be MAJOR.MINOR.PATCH. R18 needs a link in `llms.txt` for every code file: the `.py` files of the import packages, the files under `code` (bash), the module files (JavaScript) or the `R/*.R` files.

R18 checks `CLAUDE.md` at the top of a repo that adopts it: it holds exactly `@AGENTS.md`.

The checks read the files git lists. They fail outside a git work tree, for example in an archive with no `.git`. The list is what `git ls-files --cached --others --exclude-standard` gives.

An exception for a rule that is not mandatory is a fault. An exception for a rule that is also adopted (listed in `rules`) is a fault too. An excepted R08 (`skips_when_excepted = true` in `rules.toml`) skips and shows the reason.

R18 runs the private tests in `.prumo/tests/` by language, from the repo top, and nothing when there is none: Python runs pytest on the folder, bash runs each `test_*.sh`, JavaScript runs `node --test` on each `test_*.js`, `.mjs` or `.cjs`, and R runs `Rscript` on each `test_*.R`. R18 runs the private tests, so remove a leftover `.prumo/check`: in 0.13.0 it gives a warning, and from 0.14.0 it is a fault. Declare `private` too: without it R08 skips in 0.13.0, and from 0.14.0 this skip ends.

## Update a repo

A repo gets a new prumo release by a new tag in its caller. Nothing in the repo is copied again. A change to a rule goes to prumo first, and then the repos take the new tag.

Dependabot moves the tag of the prumo action when a release comes. It also moves the sha pins of the repo's own workflows, and the bot-flow tag in the callers of the bot-flow flow.
