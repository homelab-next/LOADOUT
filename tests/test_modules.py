"""K25, K48 and K17: no module of the library imports a network or process library, none runs anything, and `describe` reads no
data folder."""
import ast
import unittest

from .support import REPO, inproc

BANNED = {"socket", "subprocess", "urllib", "http", "ssl", "ftplib", "smtplib", "telnetlib", "multiprocessing", "asyncio", "requests",
          "xmlrpc", "socketserver", "webbrowser", "ctypes", "pty"}
CALLS = {"system", "popen", "exec", "eval", "execv", "execve", "spawn", "spawnv", "fork", "startfile"}


class Modules(unittest.TestCase):
    def test_no_module_imports_a_network_or_process_library_or_runs_anything(self):
        for path in sorted((REPO / "loadoutlib").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            with self.subTest(path.name):
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        self.assertFalse({a.name.split(".")[0] for a in node.names} & BANNED, ast.dump(node))
                    elif isinstance(node, ast.ImportFrom) and node.level == 0:
                        self.assertNotIn((node.module or "").split(".")[0], BANNED)
                    elif isinstance(node, ast.Call):
                        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                        self.assertNotIn(name, CALLS)

    def test_only_the_standard_library_is_imported(self):
        import sys
        standard = set(sys.stdlib_module_names)
        for path in sorted((REPO / "loadoutlib").glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        self.assertIn(a.name.split(".")[0], standard, path.name)
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    self.assertIn(node.module.split(".")[0], standard, path.name)

    def test_describe_and_template_read_no_data_folder(self):
        import json
        from .support import run
        for argv in (["describe", "--json", "--data", "/nonexistent-folder-for-a-test"],
                     ["template", "loop", "--json", "--data", "/nonexistent-folder-for-a-test", "--context", "/nonexistent-too"]):
            code, out, _ = run(argv)
            self.assertEqual(code, 0)
            self.assertFalse(json.loads(out).get("private", False))


if __name__ == "__main__":
    unittest.main()
