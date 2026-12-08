"""The shipped example folder is made by running the library; a test makes it again and compares the bytes. It covers every kind,
every state, every caution row and every gap of the design."""
import json
import unittest

from loadoutlib import state, store
from loadoutlib.model import KINDS
from . import make_examples
from .support import EXAMPLES, REPO, inproc, release, tmp


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class Made(unittest.TestCase):
    def test_the_shipped_folder_is_what_the_library_makes_byte_for_byte(self):
        work = tmp(self)
        made = make_examples.build(work / "examples")
        self.assertEqual(files(made), files(EXAMPLES))
        self.assertTrue(files(made))

    def test_the_same_run_gives_the_same_bytes_whatever_the_machine(self):
        a, b = tmp(self), tmp(self)
        make_examples.build(a / "x")
        import os
        old = os.environ.get("TZ")
        os.environ["TZ"] = "Pacific/Kiritimati"
        try:
            make_examples.build(b / "x")
        finally:
            os.environ.pop("TZ") if old is None else os.environ.__setitem__("TZ", old)
        self.assertEqual(files(a / "x"), files(b / "x"))


class Covers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = store.read(str(EXAMPLES))
        cls.derived = state.derive(cls.store, "2026-12-01")

    def test_every_kind(self):
        kinds = {r.kind for r in self.store.records.values()}
        self.assertEqual(kinds, {*KINDS, "unknown"})

    def test_every_state_and_every_standing_that_a_library_can_make(self):
        self.assertEqual(set(self.derived.state.values()), {"draft", "approved-stated", "rejected-stated", "superseded"})
        self.assertLessEqual({"counts", "outweighed", "superseded"}, set(self.derived.standing.values()))

    def test_every_memory_kind_and_the_unknown_one(self):
        kinds = {r.fields["memory_kind"] for r in self.store.records.values() if r.kind == "memory"}
        self.assertEqual(kinds, {"fact", "preference", "correction", "pointer", "hunch"})

    def test_every_caution_row_in_the_kit(self):
        _, kit, _ = inproc(["kit", "--role", "role.triage-analyst"])
        seen = {(s["requested_mode"], s["action_effect"], s["action_state"] == "approved-stated", s["effective_mode"])
                for l in kit["loops"] for s in l["steps"]}
        for row in (("auto", "read-only", True, "auto"), ("auto", "changes", True, "semi"), ("auto", "changes", False, "manual"),
                    ("auto", "destructive", True, "manual"), ("semi", "read-only", True, "semi"), ("semi", "changes", True, "semi"),
                    ("semi", "changes", False, "manual"), ("manual", "read-only", True, "manual")):
            self.assertIn(row, seen)
        gates = {(s["own_gate"], s["action_gate"], s["effective_gate"]) for l in kit["loops"] for s in l["steps"]}
        for row in (("approve", "none", "approve"), (None, "two-person", "two-person"), (None, "none", "none"),
                    ("two-person", "none", "two-person"), (None, "approve", "approve")):
            self.assertIn(row, gates)

    def test_every_gap_of_design_7_1(self):
        _, kit, _ = inproc(["kit", "--role", "role.triage-analyst", "--as-of", "2026-12-01"])
        gaps = " | ".join(kit["gaps"])
        for pattern in ("names action action.not-yet-written but no action record is stored", "names loop loop.not-yet-written but",
                        "names skill skill.not-yet-written but", "names tool tool.not-yet-written but",
                        "names knowledge know.not-yet-written but", "names memory mem.not-yet-written but",
                        "names action action.not-yet-written but no action record is stored", "names sop sop.not-yet-written but",
                        "has no stop condition", "tool tool.no-pointer has no points_at",
                        "is not approved-stated (state: draft)", "is not approved-stated (state: rejected-stated)",
                        "uses action action.not-yet-written but no action record defines it", "names no item of the hunt catalogue",
                        "memory mem.empty-scope names no scope", "has a lapsed authority", "is due for review"):
            self.assertIn(pattern, gaps)

    def test_the_references_are_checked_against_a_snapshot_or_say_why_not(self):
        sop = self.store.records["sop.evidence-collection@1"].fields
        checked = [r["checked"] for r in sop["reference_checks"]]
        self.assertEqual(checked, [True, True, False, False, False, False])
        self.assertIn("references: not checked (no catalogue for detect)", sop["defaults"])
        self.assertIn("names 2 items of the hunt catalogue: a person must choose", sop["gap_notes"])
        tool = self.store.records["tool.queue-reader@1"].fields
        self.assertTrue(tool["reference_checks"][0]["checked"])

    def test_nothing_in_the_examples_is_a_command_a_product_or_a_private_thing(self):
        import re
        text = "\n".join(p.read_text(encoding="utf-8") for p in EXAMPLES.rglob("*") if p.is_file())
        text += "\n".join(p.read_text(encoding="utf-8") for p in (REPO / "loadoutlib" / "data" / "inbox").iterdir())
        for pattern in (r"https?://", r"\bsudo\b", r"\bcurl\b", r"\bchmod\b", r"(^|\s)--?[a-z]{2,}", r"[A-Za-z]:\\\\", r"\bexe\b",
                        r"\.(sh|ps1|bat)\b", "/" + "home/", "/" + "Users/", r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+"):
            self.assertIsNone(re.search(pattern, text, re.M), pattern)

    def test_the_decisions_in_the_examples_are_all_stated_and_bound(self):
        for d in self.store.decisions.values():
            target = self.store.records[f"{d.fields['target']}@{d.fields['target_version']}"]
            self.assertEqual(d.fields["target_sha256"], target.bind)
            self.assertIn(d.fields["decision"], ("approve", "reject"))

    def test_the_examples_read_without_a_note(self):
        self.assertEqual(self.store.notes, [])
        self.assertEqual(self.derived.notes, [])


if __name__ == "__main__":
    unittest.main()
