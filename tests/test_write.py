"""Writing: once, whole, atomically; the checker hook is called with the folder as it would be before every write, and a problem it
names refuses the write (exit 1) and writes nothing. The hook is the independent checker's: here it returns [] until it is wired in."""
import json
import os
import unittest
from unittest import mock

from loadoutlib import checkhook, write
from .records import action, put
from .support import inproc, tmp, write as put_file


class Once(unittest.TestCase):
    def test_a_record_is_written_whole_and_never_over_another(self):
        root = tmp(self)
        path = write.folder(str(root), "records")
        write.once(path, "action.a@1.json", "one")
        with self.assertRaises(FileExistsError):
            write.once(path, "action.a@1.json", "two")
        self.assertEqual((root / "records" / "action.a@1.json").read_text(), "one")
        self.assertEqual(os.listdir(path), ["action.a@1.json"])      # no temporary file is left

    def test_a_link_or_a_file_in_place_of_a_folder_is_refused(self):
        root = tmp(self)
        (root / "records").write_text("x")
        with self.assertRaises(write.FolderError):
            write.folder(str(root), "records")
        os.symlink(root, root / "decisions")
        with self.assertRaises(write.FolderError):
            write.folder(str(root), "decisions")


class Hook(unittest.TestCase):
    def hand(self):
        return put_file(tmp(self), "a.json", {"schema": "loadout-record/1", "kind": "action", "id": "action.h", "title": "H"})

    def test_it_is_the_independent_checker_over_the_folder_as_it_would_be(self):
        found = checkhook.check_before_write({"records/action.h@1.json": "{}"})
        self.assertTrue(found and all(isinstance(line, str) for line in found))
        self.assertTrue(any("missing key" in line for line in found))
        self.assertEqual(checkhook.check_before_write({}), [])

    def test_it_is_called_once_with_the_folder_as_it_would_be_before_the_write(self):
        root = tmp(self)
        seen = []
        with mock.patch.object(checkhook, "check_before_write", side_effect=lambda view: seen.append(dict(view)) or []):
            code, found, _ = inproc(["add", self.hand(), "--date", "2026-01-02", "--data", root])
        self.assertEqual(code, 0)
        self.assertEqual(len(seen), 1)
        self.assertEqual(json.loads(seen[0]["records/action.h@1.json"])["id"], "action.h")

    def test_it_is_called_once_per_write_command_and_never_for_a_dry_run(self):
        root = tmp(self)
        calls = []
        with mock.patch.object(checkhook, "check_before_write", side_effect=lambda view: calls.append(sorted(view)) or []):
            inproc(["add", self.hand(), "--date", "2026-01-02", "--data", root])
            inproc(["approve", "action.h", "--by", "y", "--date", "2026-01-03", "--data", root])
            inproc(["reject", "action.h", "--by", "y", "--date", "2026-01-04", "--reason", "n", "--data", root])
            inproc(["add", self.hand(), "--date", "2026-01-02"])
            inproc(["approve", "action.collect-evidence", "--by", "y", "--date", "2026-01-03"])
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[2], ["decisions/DEC-0001.json", "decisions/DEC-0002.json", "records/action.h@1.json"])

    def test_a_problem_it_names_refuses_the_write_and_writes_nothing(self):
        root = tmp(self)
        with mock.patch.object(checkhook, "check_before_write",
                               side_effect=lambda v: ["R01 a made-up problem"] if "records/action.h@1.json" in v else []):
            code, found, _ = inproc(["add", self.hand(), "--date", "2026-01-02", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))
        self.assertEqual(found["error"]["problems"], ["R01 a made-up problem"])
        self.assertEqual(os.listdir(root), [])
        put(root, action())
        with mock.patch.object(checkhook, "check_before_write",
                               side_effect=lambda v: ["R02 another"] if "decisions/DEC-0001.json" in v else []):
            code, found, _ = inproc(["approve", "action.look", "--by", "y", "--date", "2026-01-03", "--data", root])
        self.assertEqual(code, 1)
        self.assertFalse((root / "decisions").exists())

    def test_a_problem_the_folder_already_had_does_not_stop_a_write(self):
        root = tmp(self)
        with mock.patch.object(checkhook, "check_before_write", return_value=["R03 old damage"]):
            code, found, _ = inproc(["add", self.hand(), "--date", "2026-01-02", "--data", root])
        self.assertEqual(code, 0)

    def test_a_write_that_loses_a_race_overwrites_nothing(self):
        root = tmp(self)
        once = write.once

        def racing(path, name, text):
            if name.startswith("action.h"):
                (root / "records").mkdir(exist_ok=True)
                (root / "records" / name).write_text("someone else")
            return once(path, name, text)

        with mock.patch.object(write, "once", racing):
            code, found, _ = inproc(["add", self.hand(), "--date", "2026-01-02", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))
        self.assertEqual((root / "records" / "action.h@1.json").read_text(), "someone else")


if __name__ == "__main__":
    unittest.main()
