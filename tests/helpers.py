"""Shared helpers for prumo's own tests."""

import atexit
import contextlib
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
# The reference files of every language: one folder, one Python file per rule.
REFERENCES = ROOT / "references"
DECLARATION = ".prumo.toml"

MANDATORY = ["R07", "R08", "R10", "R15"]
# The files and folders only the consumer prumo holds (private); a test in tests/ never opens them.
PRIVATE_NAMES = [
    "AGENTS.md",
    "CLAUDE.md",
    "llms.txt",
    ".github/workflows/prumo.yml",
    ".github/workflows/mirror.yml",
    ".github/workflows/sync-fork.yml",
    ".github/workflows/upstream-pr.yml",
    ".github/dependabot.yml",
    ".prumo",
    ".prumo/check",
]


def reference_env(repo, tag=None, env_extra=None):
    """The environment of a reference run: PRUMO_ROOT is the repo; RELEASE_TAG only from tag.

    The pytest settings of the caller are left out, as the runner does.
    """
    left_out = ("RELEASE_TAG", "PRUMO_ROOT", "PRUMO_BASE_SHA", "PYTEST_ADDOPTS", "PYTEST_PLUGINS")
    env = {k: v for k, v in os.environ.items() if k not in left_out}
    env["PRUMO_ROOT"] = str(repo)
    env.update(env_extra or {})
    if tag is not None:
        env["RELEASE_TAG"] = tag
    return env


def version():
    """The version held in pyproject.toml [project], as text."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    return data["project"]["version"]


def run_check(*args):
    """Run the checker the documented way; return (code, output lines)."""
    code, out, _ = run_check_err(*args)
    return code, out


def run_check_err(*args):
    """Run the checker; return (code, output lines, error text)."""
    return run_check_in_err(ROOT, *args)


def write(base, rel, text=""):
    """Write a text file under base, making folders."""
    path = pathlib.Path(base) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def toml_text(language="python", exceptions=None):
    """The text of a .prumo.toml: the language and the exceptions; it holds no version."""
    lines = []
    if language is not None:
        lines.append(f'language = "{language}"')
    if exceptions:
        lines.append("[exceptions]")
        lines += [f'{rid} = "{why}"' for rid, why in exceptions.items()]
    return "\n".join(lines) + "\n"


def git(folder, *args):
    """Run git in a folder with a fixed identity."""
    cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    subprocess.run(cmd, cwd=folder, check=True, capture_output=True)


def git_failing_on_listing(folder):
    """The env that puts a fake git first on PATH.

    The fake fails when `--exclude-standard` is given (the file list) and passes every other call
    to the real git. Returns a dict for the `env_extra` of a runner.
    """
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    real = shutil.which("git")
    fake = folder / "git"
    fake.write_text(
        '#!/bin/sh\nfor a in "$@"; do [ "$a" = --exclude-standard ] && exit 1; done\n'
        f'exec "{real}" "$@"\n'
    )
    fake.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


COPY_PARTS = ["prumo", "references", "check"]


def prumo_copy(tmp_path, ver=None, rules_toml=None, name="prumo"):
    """A copy of the prumo tree that runs a repo: the package, `references/` and the catalog.

    `ver` sets another version in pyproject.toml; `rules_toml` is the text of another catalog.
    The copy holds no tests and no private files.
    """
    base = tmp_path / name
    base.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__")
    for part in COPY_PARTS:
        shutil.copytree(ROOT / part, base / part, ignore=ignore)
    if rules_toml is None:
        shutil.copyfile(ROOT / "rules.toml", base / "rules.toml")
    else:
        (base / "rules.toml").write_text(rules_toml)
    text = (ROOT / "pyproject.toml").read_text()
    if ver is not None:
        text = re.sub(r'^version = ".*"$', f'version = "{ver}"', text, count=1, flags=re.MULTILINE)
    (base / "pyproject.toml").write_text(text)
    return base


def add_reference(prumo, rel, text):
    """Write a reference file into the `references/` folder of a prumo copy."""
    return write(prumo, f"references/{rel}", text)


def run_check_in(prumo, *args, env_extra=None):
    """Run the checker of a prumo copy; return (code, output lines)."""
    code, out, _ = run_check_in_err(prumo, *args, env_extra=env_extra)
    return code, out


def run_check_in_err(prumo, *args, env_extra=None):
    """Run the checker of a prumo copy; return (code, output lines, error text).

    RELEASE_TAG, PRUMO_ROOT, PRUMO_BASE_SHA and PRUMO_TIMEOUT are taken out of the environment
    unless env_extra sets them.
    """
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("RELEASE_TAG", "PRUMO_ROOT", "PRUMO_BASE_SHA", "PRUMO_TIMEOUT")
    }
    env.update(env_extra or {})
    cmd = [sys.executable, "-m", "prumo", *[str(a) for a in args]]
    done = subprocess.run(
        cmd, check=False, capture_output=True, text=True, cwd=prumo, env=env, timeout=120
    )
    return done.returncode, done.stdout.splitlines(), done.stderr


def make_package(tmp_path, mode, extra=None):
    """A sample Python package folder, in a git work tree or a plain folder.

    It holds no reference file: the references run from the prumo tree and read this folder
    through PRUMO_ROOT.
    """
    pkg = tmp_path / "pkg"
    pkg.mkdir(parents=True)
    write(pkg, "pyproject.toml", PYPROJECT)
    write(pkg, DECLARATION, toml_text(language="python"))
    for rel, text in (extra or {}).items():
        write(pkg, rel, text)
    if mode == "git":
        git(pkg, "init", "-q")
        git(pkg, "add", "-A")
        git(pkg, "commit", "-q", "-m", "init")
    return pkg


SERVER_SCRIPT = pathlib.Path(__file__).resolve().parent / "pytest_server.py"
_servers = []


def serves(env):
    """True when the warm server can run a job with this environment.

    Python reads PYTHON* variables only at start, so a value that differs from the server's
    sends the run to a plain subprocess. So does a system with no os.fork.
    """
    if not hasattr(os, "fork"):
        return False
    names = {k for k in (*env, *os.environ) if k.startswith("PYTHON")}
    return all(env.get(k) == os.environ.get(k) for k in names)


def _stop_server(kill=False):
    """End the server of this process: close its stdin and wait. Kill it first when it is broken."""
    while _servers:
        proc = _servers.pop()
        if kill:
            # The server leads its own process group, so the job it runs ends with it.
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
        for pipe in (proc.stdin, proc.stdout):
            with contextlib.suppress(OSError):
                pipe.close()
        proc.wait()


def _server():
    """The server of this process; start it at first use."""
    if not _servers:
        env = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
        _servers.append(
            subprocess.Popen(
                [sys.executable, str(SERVER_SCRIPT)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                env=env,
                start_new_session=True,
            )
        )
        atexit.register(_stop_server)
    return _servers[0]


def _warm_pytest(args, env, cwd):
    """Run one job in the server; return (exit code, output), or None when the server fails."""
    proc = _server()
    fd, out = tempfile.mkstemp(prefix="pytest-out-")
    os.close(fd)
    try:
        job = {"args": [str(a) for a in args], "env": env, "cwd": str(cwd), "out": out}
        try:
            proc.stdin.write(json.dumps(job) + "\n")
            proc.stdin.flush()
            answer = proc.stdout.readline()
        except OSError:
            answer = ""
        except BaseException:  # an interrupted job: its answer must not reach the next one
            _stop_server(kill=True)
            raise
        if not answer.strip():
            _stop_server(kill=True)
            return None
        return int(answer), pathlib.Path(out).read_text(errors="replace")
    finally:
        os.unlink(out)


def run_pytest(args, env, cwd):
    """Run pytest with these arguments, environment and folder; return (exit code, output).

    The output holds stdout and stderr. A warm server runs it when it can (see `serves`).
    """
    if serves(env):
        warm = _warm_pytest(args, env, cwd)
        if warm is not None:
            return warm
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *args],
        check=False,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
    )
    return done.returncode, done.stdout + done.stderr


def run_ref(pkg, name, tag=None, env_extra=None, cwd=None):
    """Run one reference of the prumo tree against a sample; return (code, output).

    The reference is references/<name>, run with pytest; PRUMO_ROOT is the sample; the run starts
    in the prumo tree unless cwd is given. The output holds stdout and stderr, with the reasons of
    skips (`-rs`). Pytest exits 4 when the reference file does not exist.
    """
    args = ["-q", "-rs", "-p", "no:cacheprovider", str(REFERENCES / name)]
    return run_pytest(args, reference_env(pkg, tag, env_extra), ROOT if cwd is None else cwd)


def ref_passes(repo, name, **kwargs):
    """Assert that a reference passes: exit 0, no failure and no skip in the output."""
    code, out = run_ref(repo, name, **kwargs)
    assert code == 0, out
    assert "failed" not in out, out
    assert "skipped" not in out, out
    return out


def ref_fails(repo, name, *texts, **kwargs):
    """Assert that a reference fails (exit 1) and that its output holds every text."""
    code, out = run_ref(repo, name, **kwargs)
    assert code == 1, out
    for text in texts:
        assert text in out, (text, out)
    return out


def ref_skips(repo, name, reason, **kwargs):
    """Assert that a reference skips (exit 0) with a reason that the output shows."""
    code, out = run_ref(repo, name, **kwargs)
    assert code == 0, out
    assert "skipped" in out, out
    assert reason in out, out
    assert "failed" not in out, out
    return out


# A small bash repo: the default files make every bash check pass.
BASH_TABLE = """\
prefix = "app"
code = ["lib"]

[modules]

[owners]
date = "lib/time.sh"
"""
TIME_SH = "#!/usr/bin/env bash\napp_time_now() { date +%s; }\n"
MAIN_SH = "#!/usr/bin/env bash\napp_main_run() { :; }\n"
PYPROJECT = '[project]\nname = "pkg"\nversion = "0.1.0"\n\n[tool.ruff]\nline-length = 100\n'


def make_bash_repo(tmp_path, mode, extra=None):
    """A sample bash repo in a git work tree or a plain folder; no reference file in it.

    It holds a declaration, the tables, `VERSION`, `CLAUDE.md` and two modules under lib/.
    `extra` maps a path to the text (or bytes) of a file; a value None leaves a default file out.
    """
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    files = {
        DECLARATION: toml_text(language="bash") + BASH_TABLE,
        "VERSION": "1.2.3\n",
        "CLAUDE.md": "@AGENTS.md\n",
        "lib/time.sh": TIME_SH,
        "lib/main.sh": MAIN_SH,
    }
    files.update(extra or {})
    for rel, data in files.items():
        if isinstance(data, bytes):
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        elif data is not None:
            write(repo, rel, data)
    if mode == "git":
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "init")
    return repo


def path_without(folder, tool):
    """A PATH value whose folder links every command of the current PATH except one tool."""
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for entry in os.environ["PATH"].split(os.pathsep):
        base = pathlib.Path(entry)
        if not base.is_dir():
            continue
        for item in base.iterdir():
            link = folder / item.name
            if item.name != tool and not link.exists() and not link.is_symlink():
                link.symlink_to(item)
    return str(folder)


def populate(repo, files):
    """Write the files of a sample repo: text, bytes, or None to leave a file out."""
    for rel, data in files.items():
        if isinstance(data, bytes):
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        elif data is not None:
            write(repo, rel, data)


def commit_all(repo):
    """Make the folder a git work tree with one commit that holds every file."""
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")


# A fake eslint or prettier: it logs its name, arguments and folder when LOG is set, and fails
# when FAKE_FAIL names it (or says "all").
FAKE_TOOL = """\
#!/bin/sh
name=$(basename "$0")
[ -z "${LOG:-}" ] || echo "$name $* in $(pwd -P)" >> "$LOG"
if [ "${FAKE_FAIL:-}" = "$name" ] || [ "${FAKE_FAIL:-}" = all ]; then
  echo "FINDING-$name"
  exit 1
fi
exit 0
"""
PACKAGE_JSON = '{\n  "name": "app",\n  "version": "1.2.3"\n}\n'


def make_js_repo(tmp_path, mode, extra=None, tools=True):
    """A sample JavaScript repo in a git work tree or a plain folder; no reference file in it.

    It holds a declaration, `package.json`, `CLAUDE.md` and one module. With `tools` it also holds
    a fake eslint and a fake prettier in `node_modules/.bin`. `extra` maps a path to the text (or
    bytes) of a file; a value None leaves a default file out.
    """
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    files = {
        DECLARATION: toml_text(language="javascript"),
        "package.json": PACKAGE_JSON,
        "CLAUDE.md": "@AGENTS.md\n",
        "src/index.mjs": "export const run = () => 1;\n",
    }
    files.update(extra or {})
    populate(repo, files)
    if tools:
        for name in ("eslint", "prettier"):
            tool = write(repo, f"node_modules/.bin/{name}", FAKE_TOOL)
            tool.chmod(0o755)
    if mode == "git":
        commit_all(repo)
    return repo


R_DESCRIPTION = """\
Package: app
Type: Package
Title: A Tiny Sample Package
Version: 1.2.3
Authors@R: person("Sample", "Author", email = "author@example.invalid", role = c("aut", "cre"))
Description: A tiny package used to test the checks of prumo.
License: GPL-3
Encoding: UTF-8
"""
HELLO_R = "#' Say hello\n#'\n#' @return A number.\n#' @export\nhello <- function() 1\n"
HELLO_RD = (
    "\\name{hello}\n\\alias{hello}\n\\title{Say hello}\n\\usage{\nhello()\n}\n"
    "\\value{\nA number.\n}\n\\description{\nSay hello.\n}\n"
)
LINTR = "linters: linters_with_defaults(line_length_linter(100))\n"


def make_r_repo(tmp_path, mode, extra=None):
    """A sample R repo in a git work tree or a plain folder; no reference file in it.

    It holds a declaration, a tiny valid package (`DESCRIPTION`, `NAMESPACE`, `R/hello.R`,
    `man/hello.Rd`), `.lintr` and `CLAUDE.md`. `extra` maps a path to the text (or bytes) of a
    file; a value None leaves a default file out.
    """
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    files = {
        DECLARATION: toml_text(language="r"),
        "DESCRIPTION": R_DESCRIPTION,
        "NAMESPACE": "export(hello)\n",
        "R/hello.R": HELLO_R,
        "man/hello.Rd": HELLO_RD,
        ".lintr": LINTR,
        "CLAUDE.md": "@AGENTS.md\n",
    }
    files.update(extra or {})
    populate(repo, files)
    if mode == "git":
        commit_all(repo)
    return repo
