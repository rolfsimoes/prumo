"""A warm pytest process for the tests of prumo: run as a script, never imported.

It loads pytest once. For each JSON line on stdin (args, env, cwd, out) it forks a child that acts
like `python3 -m pytest <args>` started in cwd, with stdout and stderr in the file `out`. It
answers the exit code of the child on stdout. It ends when stdin closes. It has one thread, so
fork is safe. It imports no reference and no sample.
"""

import gc
import json
import os
import sys
import tempfile
import traceback

import pytest

WARM_TEST = "import pytest\n\n\ndef test_a():\n    pytest.skip('x')\n"
QUIET = ["-q", "-rs", "-p", "no:cacheprovider", "-p", "no:unraisableexception"]


def warm_up():
    """Run one small session so that pytest and its imports are loaded and ready."""
    paths, modules = list(sys.path), set(sys.modules)
    keep, null = os.dup(1), os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    try:
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "test_warm.py"), "w") as handle:
                handle.write(WARM_TEST)
            pytest.main([*QUIET, "-p", "no:threadexception", "--rootdir", folder, folder])
    finally:
        sys.stdout.flush()
        os.dup2(keep, 1)
    sys.path[:] = paths
    for name in set(sys.modules) - modules:
        if name.startswith("test_warm"):
            del sys.modules[name]
    gc.collect()
    gc.freeze()


def run_child(job):
    """In the child: become `python3 -m pytest` in job["cwd"], then exit with its code."""
    code = 70
    try:
        fd = os.open(job["out"], os.O_WRONLY | os.O_TRUNC)
        os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
        os.dup2(fd, 1)
        os.dup2(fd, 2)
        os.environ.clear()
        os.environ.update(job["env"])
        os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        os.chdir(job["cwd"])
        sys.path[0] = job["cwd"]
        code = int(pytest.main(job["args"]))
    except BaseException:  # the caller must see every fault as a code and a text
        traceback.print_exc()
        code = 70
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)


def serve(line):
    """Run one job in a forked child; return the exit code."""
    try:
        job = json.loads(line)
    except ValueError:
        return 70
    pid = os.fork()
    if pid == 0:
        run_child(job)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])


def main():
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    warm_up()
    for line in sys.stdin:
        print(serve(line), flush=True)


if __name__ == "__main__":
    main()
