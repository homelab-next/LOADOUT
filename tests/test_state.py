"""The derived state, in the order of design 6.1: superseded, approved-stated, rejected-stated, draft. Nothing computed is stored;
a hand edit cannot raise a state (K03, K04, K05, K20, K43)."""
import json
import unittest

from loadoutlib import state, store
from .records import action, bind, decision, put, record
from .support import inproc, tmp


def derive(root, as_of=None):
    return state.derive(store.read(str(root)), as_of)


class Table(unittest.TestCase):
    def folder(self, *records):
        return put(tmp(self), *records)

    def test_each_state(self):
        a1, a2, a3, a4 = (action(f"action.a{n}") for n in range(1, 5))
        old, new = action("action.old"), action("action.old", 2)
        root = self.folder(a1, a2, a3, a4, old, new, decision(1, a2), decision(2, a3, "reject"), decision(3, old))
        d = derive(root)
        self.assertEqual([d.state[f"action.a{n}@1"] for n in range(1, 5)],
                         ["draft", "approved-stated", "rejected-stated", "draft"])
        self.assertEqual((d.state["action.old@1"], d.state["action.old@2"]), ("superseded", "draft"))

    def test_the_highest_version_is_live_and_earlier_ones_are_superseded(self):
        root = self.folder(*(action("action.x", n) for n in (1, 2, 3)))
        d = derive(root)
        self.assertEqual([d.state[f"action.x@{n}"] for n in (1, 2, 3)], ["superseded", "superseded", "draft"])
        self.assertEqual(store.read(str(root)).live("action.x").version, 3)

    def test_another_record_naming_it_in_replaces_supersedes_it(self):
        root = self.folder(action("action.a"), action("action.b", replaces="action.a@1"))
        d = derive(root)
        self.assertEqual((d.state["action.a@1"], d.state["action.b@1"]), ("superseded", "draft"))
        self.assertEqual(d.replaced_by["action.a@1"], ["action.b@1"])

    def test_a_cycle_of_replaces_is_tolerated_and_noted(self):
        root = self.folder(action("action.a", replaces="action.b@1"), action("action.b", replaces="action.a@1"))
        d = derive(root)
        self.assertEqual({d.state["action.a@1"], d.state["action.b@1"]}, {"superseded"})

    def test_superseded_beats_approved(self):
        a1 = action("action.x")
        root = self.folder(a1, action("action.x", 2), decision(1, a1))
        d = derive(root)
        self.assertEqual(d.state["action.x@1"], "superseded")
        self.assertEqual(d.standing["DEC-0001"], "superseded")

    def test_the_later_date_wins_then_the_higher_number(self):
        a = action()
        for decisions, want in (([decision(1, a, "approve", "2026-02-01"), decision(2, a, "reject", "2026-02-02")], "rejected-stated"),
                                ([decision(1, a, "reject", "2026-02-03"), decision(2, a, "approve", "2026-02-02")], "rejected-stated"),
                                ([decision(1, a, "approve", "2026-02-02"), decision(2, a, "reject", "2026-02-02")], "rejected-stated"),
                                ([decision(2, a, "approve", "2026-02-02"), decision(1, a, "reject", "2026-02-02")], "approved-stated")):
            with self.subTest(want):
                d = derive(self.folder(a, *decisions))
                self.assertEqual(d.state["action.look@1"], want)
                self.assertEqual(list(d.standing.values()).count("counts"), 1)

    def test_a_decision_against_another_version_of_the_record_counts_for_nothing(self):
        a = action()
        d = decision(1, a)
        d["target_sha256"] = "0" * 64
        derived = derive(self.folder(a, d))
        self.assertEqual(derived.state["action.look@1"], "draft")
        self.assertEqual(derived.standing["DEC-0001"], "stale")
        self.assertEqual(derived.stale_decisions("action.look@1"), ["DEC-0001"])

    def test_a_hand_edit_makes_the_decision_stale_and_cannot_raise_a_state(self):
        a = action()
        root = self.folder(a, decision(1, a))
        self.assertEqual(derive(root).state["action.look@1"], "approved-stated")
        path = root / "records" / "action.look@1.json"
        edited = json.loads(path.read_text())
        edited["gate"] = "none"
        edited["authority"] = "someone else"
        path.write_text(json.dumps(edited))
        d = derive(root)
        self.assertEqual(d.state["action.look@1"], "draft")
        self.assertEqual(d.standing["DEC-0001"], "stale")

    def test_adding_a_key_changes_neither_hash_nor_state(self):
        a = action()
        root = self.folder(a, decision(1, a))
        path = root / "records" / "action.look@1.json"
        edited = json.loads(path.read_text())
        edited.update({"state": "approved-stated", "trust_status": "tested", "status": "reviewed", "approved": True})
        path.write_text(json.dumps(edited))
        s = store.read(str(root))
        self.assertEqual(derive(root).state["action.look@1"], "approved-stated")
        self.assertEqual(s.records["action.look@1"].sha, store.hashes("action", a)[0])
        self.assertTrue(any("unknown keys" in n for n in s.notes))

    def test_a_state_field_in_a_record_is_never_read(self):
        a = action()
        a["state"] = "approved-stated"
        self.assertEqual(derive(self.folder(a)).state["action.look@1"], "draft")

    def test_a_decision_naming_a_record_that_is_not_stored_is_an_orphan(self):
        a = action()
        d = decision(1, a)
        derived = derive(self.folder(d))
        self.assertEqual(derived.standing["DEC-0001"], "orphan")
        self.assertTrue(any("which is not stored" in n for n in derived.notes))

    def test_an_unrecognised_word_counts_for_nothing(self):
        a = action()
        d = decision(1, a)
        d["decision"] = "accept"
        derived = derive(self.folder(a, d))
        self.assertEqual((derived.state["action.look@1"], derived.standing["DEC-0001"]), ("draft", "unrecognised"))

    def test_flags_beside_the_state_never_replace_it(self):
        a = action(review_date="2026-03-01", valid_until="2026-02-01")
        root = self.folder(a, decision(1, a))
        self.assertEqual(derive(root).flags["action.look@1"], [])
        d = derive(root, "2026-06-01")
        self.assertEqual((d.state["action.look@1"], d.flags["action.look@1"]), ("approved-stated", ["review-due", "lapsed"]))
        self.assertEqual(derive(root, "2026-02-15").flags["action.look@1"], ["lapsed"])

    def test_trust_is_never_above_drafted(self):
        a = action()
        root = put(tmp(self), a, decision(1, a), record("utility", "util.empty"))
        d, s = derive(root), store.read(str(root))
        self.assertEqual(d.trust(s.records["action.look@1"]), "drafted")
        self.assertEqual(d.trust(s.records["util.empty@1"]), "skeleton")


class Shown(unittest.TestCase):
    def test_every_output_of_a_stated_decision_says_so(self):
        a = action()
        root = put(tmp(self), a, decision(1, a))
        for argv in (["get", "action.look"], ["get", "DEC-0001"], ["list"]):
            code, found, _ = inproc([*argv, "--data", root])
            self.assertIn("stated: this decision is a claim written in a file, not an authenticated record", found["notes"], argv)

    def test_a_stale_decision_is_served_with_a_note_never_refused(self):
        a = action()
        d = decision(1, a)
        d["target_sha256"] = "1" * 64
        root = put(tmp(self), a, d)
        code, found, _ = inproc(["get", "action.look", "--data", root])
        self.assertEqual((code, found["ok"], found["data"]["state"]), (3, True, "draft"))
        self.assertIn("stale: the decision was written against a different version of the record", found["notes"])


class Damage(unittest.TestCase):
    def test_a_file_that_is_not_a_record_is_left_out_and_counted(self):
        root = put(tmp(self), action())
        (root / "records" / "junk.json").write_text("{not json")
        (root / "records" / "notes.txt").write_text("hello")
        s = store.read(str(root))
        self.assertEqual(s.left_out, 2)
        self.assertEqual(len(s.records), 1)

    def test_two_files_of_one_id_and_version_are_both_left_out(self):
        root = put(tmp(self), action())
        data = (root / "records" / "action.look@1.json").read_text()
        (root / "records" / "copy.json").write_text(data)
        s = store.read(str(root))
        self.assertEqual((len(s.records), s.left_out, s.duplicates), (0, 2, {"action.look@1"}))
        code, found, _ = inproc(["get", "action.look@1", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))

    def test_a_hash_that_does_not_recompute_is_noted(self):
        a = action()
        root = put(tmp(self), a)
        path = root / "records" / "action.look@1.json"
        edited = json.loads(path.read_text())
        edited["title"] = "Another title"
        path.write_text(json.dumps(edited))
        self.assertTrue(any("does not recompute" in n for n in store.read(str(root)).notes))

    def test_a_float_in_a_record_cannot_be_hashed(self):
        root = put(tmp(self), action())
        path = root / "records" / "action.look@1.json"
        edited = json.loads(path.read_text())
        edited["tags"] = [1.5]
        path.write_text(json.dumps(edited))
        s = store.read(str(root))
        self.assertEqual((len(s.records), s.left_out), (0, 1))

    def test_a_folder_that_is_not_there_is_refused(self):
        with self.assertRaises(store.DataFolderError):
            store.read("/nonexistent-folder-for-a-test")


if __name__ == "__main__":
    unittest.main()
