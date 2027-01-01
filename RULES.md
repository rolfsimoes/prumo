# Rules

This file is the catalog of prumo. Each rule has an id, `R01` to `R20`. An id never changes meaning. A rule that is dropped keeps its id.

A rule is mandatory when it says `Mandatory: yes`. Every repo must adopt a mandatory rule. A repo may leave one out only by an exception in its `.prumo.toml`, with a reason.

A repo adopts the rules listed in `rules` of its `.prumo.toml`, besides the mandatory ones. A repo declares its language: `python`, `bash`, `javascript` or `r`. Each rule has one reference file in `references/`: a pytest file named `test_rNN_<subject>.py`, where NN is the id of the rule. The file runs for every language, and its part that depends on the language branches on the `language` of the repo. The checker `prumo/__main__.py` runs the files on the repo, so the repo holds no copy of them. `rules.toml` lists the rules; it must agree with this file. A `.prumo.toml` holds `language`, `rules`, `exceptions`, `private` and the architecture tables of R01, R02, R03, R06 and R20. It holds no version: the tag of the caller is the version. The reference files carry no version. R17 is adopted when `llms.txt` exists at the repo top.

## Principles

- Tables match the code in both directions. A table of owners, layers or names lists what the code does, and the code does only what the table lists.
- Exceptions are declared with a reason. A check has no silent skip.
- Ratchet lists may only shrink. A list of known gaps loses entries when they are fixed and never gains new ones.

## R01 One owner per dependency (ports and adapters)

Concept: Ports and adapters
Rule: Each external dependency (command, library, OS call) is used by one owner module, and other modules call the owner.
Why: A change of a dependency touches one file, and tests can replace it in one place.
Fix: Move the use of the dependency into its owner module, and make the other modules call the owner. Add the owner to the `[owners]` table of `.prumo.toml`.
Checked by: references/test_r01_owners.py, which reads `.prumo.toml` through `references/architecture.py`. For Python it uses the `pure` list and the `[owners]` table. For bash the `[owners]` table lists only the commands that need one owner, since every other command is external. For R, `[owners]` maps each package to its owner file; `pkg::`, `library`, `require`, `requireNamespace` and NAMESPACE `importFrom` outside the owner are faults, and the owner must use it. An `import(pkg)` line in NAMESPACE for a package in `[owners]` is a fault: use `importFrom`. For JavaScript a module is a `.js`, `.mjs` or `.cjs` file under the `code` folders, named by its path there without the extension; an import is `import ... from`, `export ... from`, `import "x"`, `import("x")` or `require("x")`, and a bare specifier (or `node:x`) names an external package (`lodash/fp` is `lodash`, `@a/b/c` is `@a/b`). The `pure` list and the `[owners]` table (package to owner module) apply: a package not in `pure` is imported only by its owner, and a package with no owner that is not pure is a fault.
Source: a bash sandbox tool, check MO04 (bash check); a Python API client, test_architecture OWNERS and PURE; a Python terminal client, test_architecture OWNERS; related: a JavaScript app, check S04 (a file has one owner component)

## R02 Information hiding

Concept: Information hiding
Rule: A private name (leading underscore) of a module is not used by another module. In R a dot means not exported: a function that NAMESPACE exports does not start with a dot, one that it does not export starts with a dot and the prefix of its module. In a language without a namespace per module (bash), the public names of a module also carry its prefix.
Why: Other modules depend only on the public surface, so the inside can change.
Fix: Rename the function to the form the rule asks (leading underscore, module prefix or dot), or export it in NAMESPACE. Do not use a private name of another module: call a public function of that module.
Checked by: references/test_r02_private_names.py. For JavaScript it checks that a name with a leading `_` that one module exports is not imported by another module. For Python it checks the modules of the package and the sister packages of `.prumo.toml`. For bash it checks that each function carries the prefix of the repo and its module name, as `<prefix>_<module>_`. For R it reads the exports of NAMESPACE and the `[prefixes]` table, which gives each module one prefix, so `backend = "bck"` means `.bck_`. A function that is exported and starts with a dot, one that is not exported and has no dot, and a dotted function outside the prefix of its module are faults. Free of these: S3 methods, infix operators such as `%||%`, and the hooks of R (`.onLoad`, `.onAttach`, `.onUnload`, `.onDetach`, `.Last.lib`). A fault names file, line and function. Who calls whom is checked by R03, not here. A function is read from `NAME <- function` at the top of a file, and from `assign("NAME", function ...)` or `delayedAssign("NAME", function ...)` with a fixed name into the package. A call at the top of a file that makes names of the package the rules cannot read (`assign` or `delayedAssign` with a name that is not fixed, `makeActiveBinding` with a name that is not fixed, or `list2env` into the package) is a fault of each R rule. Known limit: `f <- memoise(function(x) x)` is not seen as a function.
Source: a bash sandbox tool, checks MO01 to MO03 for bash (a function name carries the module prefix); a Python API client and a Python terminal client, test_architecture private names; an R package, functions with no dot and a prefix used by two files

## R03 Acyclic dependencies

Concept: Acyclic dependencies principle
Rule: Internal imports follow one declared table or layer order, and the import graph has no cycle. A sister package that several modules use is declared in the same table file, with the submodules each module imports.
Why: Modules can be understood, tested and released from the bottom up.
Fix: Remove the import that the tables do not allow, or move the shared code to a module lower in the order. If the use is wanted, add it to `[imports]` and keep the graph without a cycle.
Checked by: references/test_r03_imports.py, with the `[imports]` and `[packages]` tables of `.prumo.toml`. For R, `[imports]` gives the modules each module uses, from `[modules]`; no cycle is allowed, and a fault names file, line and function: `FILE:LINE: MODULE uses NAME of OWNER, which its row in imports does not list`. In R an argument, a loop variable or a local assignment of a function, with the name of a function, is not a use of that function there; a call of the name still is, and a call of an S3 method is not a use of its module. The optional top key `layers` lists the layers from the top to the bottom, each a list of modules. With it, a module may use only modules of its own layer and of the next layer down: a use two layers down or upwards is a fault, also when `[imports]` lists it. The optional top key `common`, beside `layers`, lists the common modules: a module of any layer may use them, and they use only common modules. For bash, the modules are the files under `code`, named by their path from the repo top; a file that sources (`source` or `.`) another module file uses it, with the path read from the repo top, or from the script's folder when it starts with `$(dirname "$0")` or `${BASH_SOURCE%/*}`. For JavaScript, a relative import uses the module it names. For both, `[imports]` maps each module to the list of modules it uses, with no cycle, and `layers` and `common` work as for Python and R.
Source: a Python API client and a Python terminal client, test_architecture ALLOWED_INTERNAL; a JavaScript app, checks S01 and S03

## R04 Single source of truth

Concept: DRY
Rule: Each behavior lives in one place, and a check fails when a second copy of it appears.
Why: Copies drift, and a wrong copy goes unnoticed.
Fix: Keep one copy of the behavior in one module, and make the other places call it. Add a test that fails when a second copy appears.
Checked by: not yet
Source: a Python API client and a Python terminal client, test_architecture (request line, default transport); a JavaScript app, checks S07 and S09

## R05 Entry point only dispatches

Concept: Single responsibility principle
Rule: An entry point only parses its input and calls other modules; the implementation lives elsewhere.
Why: The behavior can be tested without the command line, and the entry point stays small.
Fix: Move the implementation out of the entry point into another module. Leave in the entry point only the parsing of the input and the calls.
Checked by: not yet
Source: a Python API client and a Python terminal client, test_architecture (only cli imports argparse); a JavaScript app, check S02

## R06 Restricted calls stay with their owner

Concept: Ports and adapters
Rule: Process start, raw stdin and event loop calls appear only in the module that owns them.
Why: Side effects stay in a few known places that tests can replace.
Fix: Move the restricted call into the module that owns it, and call that module from the other places. If the owner is missing, name it in the `[restricted]` table of `.prumo.toml`.
Checked by: references/test_r06_restricted.py, with the `[restricted]` table of `.prumo.toml`. `[restricted]` maps a name to the modules that may use it; an empty row forbids it. For Python it is a name used. For bash the name is a command. For JavaScript it is a called name such as `eval` or `child_process.exec`. For R it is a called function, and the module is the file name without `.R`. A fault names file, line and module.
Source: a Python API client and a Python terminal client, test_architecture (forbidden os calls); a JavaScript app, check S15

## R07 No site data

Concept: Separation of code and site data
Rule: No file in the repo contains data of one site.
Why: A public repo must not leak where it runs, and the code must work on any site.
Fix: Remove the address, path or token from the file, or replace it with a placeholder such as `<host>` or `$HOME`. Keep a real value only in an untracked local file.
Checked by: references/test_r07_no_site_data.py, with the file list of `references/files.py`. The check runs the same for every language. It finds an IPv4 address that is not one of the accepted values listed below, a provider token (GitHub, PyPI) and an absolute home path. E-mail addresses, host names and a private deny list (as in a bash network tool, scrub.sh, and a JavaScript app, check_public): not yet. These values are not site data and the check does not report them: an address in `127.0.0.0/8`; `0.0.0.0`; an address in the RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24` and `203.0.113.0/24`); an address in `169.254.0.0/16` (link-local); the public resolvers `1.1.1.1`, `1.0.0.1`, `8.8.8.8`, `8.8.4.4` and `9.9.9.9`, only these exact addresses; a netmask, an address whose first octet is 255; an address that comes right after a letter and a slash, as a version in `Chrome/126.0.0.0` (after `http://` an address is still reported); and a home path whose name starts with `<`, `$` or `{`, as in `/home/<account>/`. Provider tokens are always reported.
Source: a Python API client, test_no_site_data; a JavaScript app, check_public; a bash network tool, scrub.sh
Mandatory: yes

## R08 Self-contained

Concept: Self-contained package
Rule: No public file of the repo names an agent file or a private file.
Why: The package must work and be understood without the files of the team that builds it.
Fix: Remove the name of the agent file or private file from the public file, or say what is needed without naming the file. If the name is a common word, rename the private entry in `private`.
Checked by: references/test_r08_self_contained.py, with the file list of `references/files.py`. The check reads `.prumo.toml`. When the repo has an exception for R08 with a reason, the check skips and shows the reason. The check forbids the names of the agent files and the base names of the `private` entries of `.prumo.toml`. It does not read the private files, `.prumo/` or `.prumo.toml`, which the public copy of the repo leaves out or which list them on purpose. A base name counts only as a file name: no letter, digit, `.`, `_` or `-` touches it, and a name with no dot counts only after a `/`. In 0.13.0 a repo with no `private` key skips R08, and from 0.14.0 this skip ends. The check runs the same for every language.
Source: a Python API client and a Python terminal client, test_self_contained
Mandatory: yes

## R09 Agent files only at the root

Concept: One place for agent files
Rule: The agent files (the agent rules, the Claude entry file and the llms index) exist only at the root of the repo.
Why: One place to read and to update, and no stale copy in a subfolder.
Fix: Delete the agent file in the subfolder, and move what it says into the file at the repo root.
Checked by: references/test_r09_agent_files_root.py, with the file list of `references/files.py`. The check runs the same for every language. It fails for each agent file (`AGENTS.md`, `CLAUDE.md`, `llms.txt`) found below the repo top, with the line `R09: <path>`.
Source: the repos that adopt prumo

## R10 Lint and format in the suite

Concept: Consistent style
Rule: The test suite runs the linter and the format check of the language, and fails on any finding.
Why: Style is checked by the machine on every change, not by review.
Fix: Install the tool of the language if it is missing, and fix the findings. For format findings, run the formatter of the language (for python, `ruff format`).
Checked by: references/test_r10_lint.py. The checks run through `python3 -m prumo check`. prumo asks for no task runner. The check runs one tool for each language, and fails on any finding or when the tool is not there:

- python: ruff check and the ruff format check.
- bash: `bash -n` and shellcheck, with the repo's `.shellcheckrc`, on each shell file.
- javascript: `eslint .` and `prettier --check .` from `node_modules/.bin` of the repo.
- r: `pkgload::load_all()`, then `lintr::lint_package()` with the `.lintr` of the repo. It fails when the package does not load, or when lintr or pkgload is not installed.

Source: a Python API client and a Python terminal client, test_lint; a bash sandbox tool, shellcheck; a JavaScript app, lint and S14
Mandatory: yes

## R11 The package ships only the product

Concept: Clean distribution
Rule: The built package holds the product files and none of the tests, docs, agent files or workflows.
Why: Users get only what they run, and nothing private is published by accident.
Fix: Change the build settings so that the package includes only the product files. Build the package and list its files to check that no test, doc, agent file or workflow is in it.
Checked by: not yet
Source: a Python API client and a Python terminal client, packaging tests; a JavaScript app, check S12

## R12 Each check failure names its id

Concept: Traceable checks
Rule: Every failure message of a check starts with the id of the check or the rule that failed.
Why: A failure can be found in the catalog and fixed without reading the check code.
Fix: Start the message of the failing check with its id, for example `R07: <path>`.
Checked by: not yet
Source: a bash sandbox tool, checks MO01-MO04; a JavaScript app, checks S01-S16

## R13 Docs links resolve

Concept: Living documentation
Rule: Every relative link in the Markdown files and in llms.txt points to a file that exists.
Why: A broken link means the docs no longer match the repo.
Fix: Correct the path of the link, or restore the file it points to. Remove the link when the file is gone for good.
Checked by: not yet
Source: a bash network tool, tests/test-docs-structure.sh

## R14 Mutation tests

Concept: Test adequacy
Rule: A listed set of modules is mutated, and the suite must fail for each mutation.
Why: A suite that still passes on broken code does not protect the code.
Fix: Add a test that fails for the mutation that survived. Keep the list of mutated modules up to date.
Checked by: not yet
Source: a bash network tool, tests/mutation/mutate.sh and modules.txt

## R15 Release tag matches the version

Concept: Release gate
Rule: With a release tag (`--tag`), the tag is `v` plus the package version, read from the version file of the language.
Why: A release is built only from code that carries the right version.
Fix: Set the version in the version file of the language to the tag without the `v`, or make a new tag that is `v` plus the version of the file.
Checked by: references/test_r15_release_tag.py. It reads the version from the file of each language: `pyproject.toml` for python, the first line of `VERSION` for bash, the `version` of `package.json` for javascript, and the `Version` of `DESCRIPTION` for r. It requires the tag, given to the runner by `--tag`, to be `v` plus that version.
Source: a Python API client, test_release_tag
Mandatory: yes

## R16 Semantic versioning

Concept: Semantic versioning
Rule: The version is MAJOR.MINOR.PATCH. A step is one of three: a PATCH step, a MINOR step or a MAJOR step. A PATCH step is PATCH + 1. A MINOR step is MINOR + 1 with PATCH 0. A MAJOR step is MAJOR + 1 with MINOR and PATCH 0. The version of each PR into the org main follows the last tag, in these cases:
  - The base of the PR has no version: the version is free. It is the first version.
  - The base has a version and no `vMAJOR.MINOR.PATCH` tag on its history: the same version, or one step above it. Never lower, and never more than one step.
  - The base has such a tag on its history: the last tag is the highest of them. The version is one step above the last tag. When the base is already one step above the last tag, the PR keeps that version or takes a step of a higher level (patch, then minor, then major). It never falls back to a lower level.
Why: The version tells adopters and users what a release can break, so each change of it is a known step.
Fix: Write the version as MAJOR.MINOR.PATCH. Set it to one step above the last tag, of the level that the change needs, and not lower than the version the base already has.
Checked by: references/test_r16_semver.py (the form of the version); references/test_r16_version_step.py (the step, on each PR, with the git history, the tags and the base sha that the PR workflow gives in PRUMO_BASE_SHA). It runs for every language: the version is read from the version file of the language, as R15 reads it (`pyproject.toml`, first line of `VERSION`, `version` of `package.json`, `Version` of `DESCRIPTION`), and must be MAJOR.MINOR.PATCH, so an R development version such as 1.2.3.9000 is a fault. The version step on a pull request is the same for every language.
Source: a Python API client, version rule

## R17 llms.txt follows the llms.txt format

Concept: Agent-readable map
Rule: The file `llms.txt` at the repo root follows the llms.txt format: an H1 name, an optional blockquote, and H2 sections of links. The relative links resolve inside the repo; links with a scheme (such as `https:`) are not checked. The item form is strict: each list item of a section is `- [name](url)` with optional `: notes`, one level, `-` only.
Why: An agent that has only this file can find what it needs in the repo.
Fix: Correct `llms.txt` to the format: an H1, then H2 sections with items `- [name](url)`. Fix or remove each link whose file does not exist.
Checked by: prumo/__main__.py checks the form and the links of `llms.txt`. A repo adopts R17 when `llms.txt` exists at its top, and then the checker checks it. At the last stage of a plan, an agent gets only `llms.txt` and answers questions about the project; a wrong or missing answer is a gap in the file. This step is written, not run by a tool.
Source: llmstxt.org v2.1

## R18 Private tests

Concept: Testing the private files
Rule: A repo keeps its own tests about its private files in `.prumo/tests/`, and prumo runs them, by the language of the repo, from the repo top: python runs `python3 -m pytest -q .prumo/tests`; bash runs each `test_*.sh` with bash; javascript runs `node --test` on each `test_*.js`, `test_*.mjs` and `test_*.cjs`; r runs `Rscript` on each `test_*.R`. There is no `.prumo/check` script: in 0.13.0 a leftover one gives a warning, and from 0.14.0 it is a fault. The private files are the agent files, the paths in `private` of `.prumo.toml` and `.prumo/`. Any file there named `test_rNN_*` (any extension) is a fault; the repo's own private tests use other names.
Why: The public copy of the repo leaves the private files out, so the own suite of the package cannot test them. Without this rule they go untested.
Fix: Put the tests of the private files in `.prumo/tests/`, named for the language as the rule says, and delete `.prumo/check`. Keep `CLAUDE.md` as exactly `@AGENTS.md`, and link each code file of the repo in `llms.txt`. Do not name a private test `test_rNN_*`.
Checked by: references/test_r18_claude_md.py (`CLAUDE.md` holds exactly `@AGENTS.md`, for every language), references/test_r18_llms_covers_code.py (every code file is linked in `llms.txt`: for python the .py files of the import packages except `__init__.py`, for bash the files under `code`, for javascript the module files, for r the `R/*.R` files) and references/test_r18_private_tests.py (the private tests of the repo run and pass); the runner warns about a leftover `.prumo/check`.
Source: the repos that adopt prumo

## R19 Decisions as rule and reason

Concept: Documented rationale
Rule: A public file says what the rule is and why. It does not say who decided it, asked for it or approved it.
Why: A reader cannot ask that person, and such a sentence ages. The rule and its reason stay useful. Agents often write it from a chat that the reader never sees.
Fix: Rewrite the sentence to say what the rule is and why, and remove who decided, asked for or approved it.
Checked by: references/test_r19_decisions.py, with the file list of `references/files.py`. The check runs the same for every language. It looks for a role (owner, maintainer, product owner, project lead) next to a verb or a noun of decision, in both orders, or before a date, and for "as the user" before such a verb. The word for a role alone is no fault, so a module that owns a dependency (R01) is free. It reads the files that the public copy of the repo keeps: the agent files, the `private` entries of `.prumo.toml` and `.prumo/` are private and are left out. A decision told in other words, or with the name of a person, is not found. A sentence about an approval step of the product itself can match: write it without the role.
Source: a JavaScript app, check_public

## R20 Complete S3 contracts

Concept: Interface contract
Rule: Each class of an S3 contract has a method for every generic of the contract, and no other class has one.
Why: Nothing warns about a missing S3 method until the call, so the contract is checked before it.
Fix: Add the missing method for the class, or register it in NAMESPACE. Remove a method that a class outside the contract defines, and fix a name or pattern in `[contracts.NAME]` that matches no generic.
Checked by: references/test_r20_contracts.py, with the `[contracts.NAME]` tables of `.prumo.toml`, each with `generics` (names or patterns) and `classes`, and the NAMESPACE of the package. R repos only. A generic is a function of the package that calls `UseMethod`. A class has a method when NAMESPACE registers it or the package defines `generic.class`; a `default` method never completes a contract and is never a fault. A name or pattern that matches no generic, and a generic in two contracts, are faults. Known limit: only `name <- function(...)` at the top of a file is a function, so `f <- memoise(function(x) x)` is not seen.
Source: an R package, four plan classes and a raster class that share sets of generics
