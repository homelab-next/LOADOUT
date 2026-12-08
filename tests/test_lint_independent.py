"""The checker shares nothing with the library: it imports the standard library only, and no loadoutlib module. And the tests
make temporary folders only through the one helper in tests/lintdata.py."""
import ast
import pathlib
import re
import subprocess
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
LINT = REPO / "loadoutlib" / "lint.py"
TESTS = REPO / "tests"
OWN_TESTS = ("lintdata.py", "test_lint.py", "test_lint_independent.py", "test_lint_leaf_mutation.py")
NETWORK_OR_PROCESS = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "telnetlib", "xmlrpc", "socketserver",
                      "subprocess", "multiprocessing", "asyncio", "pty", "ctypes", "webbrowser", "requests"}


def imported_roots(tree):
    roots = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots += [(a.name.split(".")[0], 0) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            roots.append(((node.module or "").split(".")[0], node.level))
    return roots


class Independent(unittest.TestCase):
    def setUp(self):
        self.tree = ast.parse(LINT.read_text(encoding="utf-8"))

    def test_only_the_standard_library_is_imported(self):
        names = imported_roots(self.tree)
        self.assertTrue(names)
        for name, level in names:
            with self.subTest(name):
                self.assertEqual(level, 0, "a relative import")
                self.assertIn(name, sys.stdlib_module_names)
                self.assertNotEqual(name, "loadoutlib")

    def test_no_network_or_process_library(self):
        for name, _ in imported_roots(self.tree):
            self.assertNotIn(name, NETWORK_OR_PROCESS)

    def test_no_import_is_hidden_in_a_call(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
                self.assertNotIn(name, ("__import__", "import_module", "exec", "eval", "system", "popen", "Popen"))

    def test_it_names_no_other_module_of_the_package(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotRegex(node.value, r"\bloadoutlib\.(store|state|serve|answer|text|danger|canon|intake|kit|"
                                                r"decide|cli|mcp|catalogue|describe|contract|model|records)\b")

    def test_importing_it_pulls_in_no_other_module_of_the_package(self):
        code = ("import sys; import loadoutlib.lint; "
                "print(sorted(m for m in sys.modules if m.startswith('loadoutlib') and m not in "
                "('loadoutlib', 'loadoutlib.lint')))")
        done = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(REPO), capture_output=True, timeout=60,
                              env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO)})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.decode().strip(), "[]", "importing the checker pulled in the library")

    def test_the_checker_reads_no_clock_and_runs_no_command(self):
        text = LINT.read_text(encoding="utf-8")
        for bad in ("datetime.now", "datetime.date.today", "time.time(", "date.today", "utcnow"):
            self.assertNotIn(bad, text)


class TestsMakeTempFoldersOnlyThroughTheHelper(unittest.TestCase):
    def test_no_other_test_module_makes_a_temporary_folder(self):
        for path in sorted(TESTS.glob("*.py")):
            if path.name in ("lintdata.py", "__init__.py"):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for name, _ in imported_roots(tree):
                with self.subTest((path.name, name)):
                    self.assertNotIn(name, ("tempfile", "shutil"), "a test makes or removes folders by itself")
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr in ("mkdtemp", "mkstemp", "TemporaryDirectory",
                                                                     "NamedTemporaryFile", "gettempdir", "rmtree",
                                                                     "mktemp"):
                    self.fail(f"{path.name} uses {node.attr}")
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertNotRegex(node.value, r"^/(tmp|dev/shm|var/tmp)\b", f"{path.name} names a temporary folder")

    def test_the_helper_makes_exactly_one_kind_of_folder_and_registers_its_removal(self):
        tree = ast.parse((TESTS / "lintdata.py").read_text(encoding="utf-8"))
        made = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in ("mkdtemp", "mkstemp",
                                                                                         "TemporaryDirectory")]
        self.assertEqual([n.attr for n in made], ["mkdtemp"])
        text = (TESTS / "lintdata.py").read_text(encoding="utf-8")
        self.assertIn("addCleanup(shutil.rmtree, path", text)
        self.assertNotRegex(text, r"rmtree\([^)]*\*|glob")

    def test_every_test_that_writes_uses_a_folder_from_the_helper(self):
        for name in ("test_lint.py", "test_lint_leaf_mutation.py"):
            text = (TESTS / name).read_text(encoding="utf-8")
            self.assertIn("L.tmp(self)", text)
            self.assertNotRegex(text, r"\bopen\([\"'](/|~)")


class NothingPrivateIsWritten(unittest.TestCase):
    def test_no_private_range_address_no_home_path_in_what_this_slice_wrote(self):
        files = [LINT, REPO / "docs" / "notes.md"] + [TESTS / n for n in OWN_TESTS]
        for path in files:
            if not path.exists():
                continue
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                self.assertNotRegex(text, r"\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|"
                                          r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b")
                self.assertNotRegex(text, r"/home/[A-Za-z]")
                self.assertNotRegex(text, r"/Users/[A-Za-z]")


if __name__ == "__main__":
    unittest.main()
