"""Helpers of the tests: temporary folders that are removed by their exact path, and a fresh process of the command."""

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXAMPLES = REPO / "loadoutlib" / "data" / "examples"
INBOX = REPO / "loadoutlib" / "data" / "inbox"
CATALOGUES = REPO / "loadoutlib" / "data" / "catalogues"
_made = []


def place():
    """Where the test folders go: the folder TMPDIR names, else /dev/shm, else the default place."""
    return os.environ.get("TMPDIR") or ("/dev/shm" if os.path.isdir("/dev/shm") else None)


def tmp(test=None):
    """A new folder; removed by its exact path when `test` ends (else at the end of the process)."""
    path = Path(tempfile.mkdtemp(dir=place()))
    _made.append(path)
    if test is not None:
        test.addCleanup(release, path)
    return path


def remove(path):
    """Remove a folder this process made, by its exact path (the one place a test removes a folder)."""
    shutil.rmtree(path, ignore_errors=True)


def replace_tree(source, dest):
    """Make dest a copy of source: the folder dest is removed by its exact path first."""
    remove(dest)
    shutil.copytree(source, dest)


def release(path):
    remove(path)
    if path in _made:
        _made.remove(path)


atexit.register(lambda: [release(path) for path in list(_made)])


def write(folder, name, value):
    """A file `name` (a path under folder) holding value: JSON for a table or list, else the bytes/text given."""
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, bytes):
        path.write_bytes(value)
    elif isinstance(value, str):
        path.write_text(value, encoding="utf-8")
    else:
        path.write_text(json.dumps(value, indent=1, sort_keys=True), encoding="utf-8")
    return path


def checked(argv, document):
    """Every `--json` answer a test gets is given to the independent checker: AssertionError with what it says. A kit is
    compared with lint.derive_kit; the folder is the one the command named, else the shipped examples."""
    from loadoutlib import lint, verify
    argv = [str(a) for a in argv]

    def after(flag):
        return argv[argv.index(flag) + 1] if flag in argv and argv.index(flag) + 1 < len(argv) else None
    if not argv or argv[0] in ("describe", "scenarios", "template", "catalogue") or not isinstance(document, dict):
        return
    folder = after("--data") or str(EXAMPLES)
    if not os.path.isdir(folder):
        return
    if "--context" in argv:
        return                       # a private overlay is not in the data folder: the checker cannot see it
    if lint.check_folder(folder)[0]:
        return                       # a hand-damaged folder (a test made it so): the checker's oracle holds for sound ones
    cats = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--catalogue"]
    found = verify.problems(document, folder, after("--as-of"), cats, after("--loop"))
    assert not found, f"the checker refuses the answer of {argv[0]}: {found[:3]}"


def inproc(argv):
    """(exit code, the parsed answer, standard error) of a command run in this process (much faster than a fresh one). The
    command is given --json; the answer is given to the independent checker (see `checked`)."""
    import io
    from unittest import mock
    from loadoutlib import cli
    out, err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8"), io.StringIO()
    with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
        code = cli.main([*map(str, argv), "--json"])
    out.flush()
    document = json.loads(out.buffer.getvalue().decode("utf-8"))
    checked(argv, document)
    return code, document, err.getvalue()


def examples_copy(test):
    """A copy of the shipped examples in a temporary folder that is removed when the test ends."""
    root = tmp(test)
    for kind in ("records", "decisions"):
        shutil.copytree(EXAMPLES / kind, root / kind)
    return root


def run(argv, env=None, cwd=None):
    """(exit code, stdout, stderr) of a fresh process of the command."""
    base = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO)}
    done = subprocess.run([sys.executable, "-B", "-m", "loadoutlib", *map(str, argv)], capture_output=True,
                          env={**base, **(env or {})}, cwd=cwd or REPO, timeout=300)
    return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")


def run_json(argv, **kw):
    """(exit code, the parsed answer, standard error) of a fresh process of the command, with --json."""
    code, out, err = run([*argv, "--json"], **kw)
    document = json.loads(out)
    checked(argv, document)
    return code, document, err
