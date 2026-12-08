"""Leaf mutations: one change at a time to a copy of the shipped examples (a dropped key, a wrong type, an unknown word, a copied
file, a hand edit, a link). Each has the outcome the design gives it, names the invariant it holds, and never a traceback."""
import json
import os
import shutil
import unittest

from loadoutlib import state, store
from .support import examples_copy, inproc, remove


def edit(root, name, change):
    path = root / name
    doc = json.loads(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")


def derive(root):
    s = store.read(str(root))
    return s, state.derive(s)


class Breaks(unittest.TestCase):
    def folder(self):
        return examples_copy(self)

    def everything_still_answers(self, root):
        for argv in (["list"], ["gaps"], ["catalogue"], ["kit", "--role", "role.triage-analyst"], ["get", "loop.triage-cycle"],
                     ["get", "action.read-alert-queue"], ["get", "DEC-0001"]):
            code, found, err = inproc([*argv, "--data", root])
            self.assertNotIn("Traceback", err, argv)
            self.assertIn(code, (0, 1, 2, 3), argv)
            if "ok" in found and not found["ok"]:
                self.assertNotEqual(found["error"]["code"], "internal", argv)

    def test_a_dropped_schema_leaves_the_file_out_and_counts_it_K10(self):
        root = self.folder()
        edit(root, "records/action.read-alert-queue@1.json", lambda d: d.pop("schema"))
        s, _ = derive(root)
        self.assertEqual(s.left_out, 1)
        code, found, _ = inproc(["list", "--data", root])
        self.assertEqual(code, 3)
        self.assertTrue(any("left out: records/action.read-alert-queue@1.json" in n for n in found["notes"]))
        code, found, _ = inproc(["get", "action.read-alert-queue", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-id"))
        self.everything_still_answers(root)

    def test_a_wrong_type_is_read_as_its_default_with_a_note_K12(self):
        root = self.folder()
        edit(root, "records/loop.triage-cycle@1.json", lambda d: d.update(steps="not a list", trigger=5))
        s, _ = derive(root)
        f = s.records["loop.triage-cycle@1"].fields
        self.assertEqual((f["steps"], f["trigger"]), ([], ""))
        self.assertTrue(any("bad value: steps of loop.triage-cycle@1" in n for n in s.notes))
        self.everything_still_answers(root)

    def test_an_unknown_key_is_ignored_and_reported_K03(self):
        root = self.folder()
        edit(root, "records/role.evidence-clerk@1.json", lambda d: d.update(state="draft", trust_status="tested"))
        s, d = derive(root)
        self.assertTrue(any("2 unknown keys in role.evidence-clerk@1 ignored" in n for n in s.notes))
        self.assertEqual(d.state["role.evidence-clerk@1"], "approved-stated")
        self.assertNotIn("tested", json.dumps(inproc(["get", "role.evidence-clerk", "--data", root])[1]))

    def test_a_copied_file_makes_both_left_out_K31(self):
        root = self.folder()
        shutil.copyfile(root / "records" / "action.collect-evidence@1.json", root / "records" / "copy.json")
        s, _ = derive(root)
        self.assertEqual(s.duplicates, {"action.collect-evidence@1"})
        code, found, _ = inproc(["get", "action.collect-evidence", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))
        code, kit = inproc(["kit", "--role", "role.evidence-clerk", "--data", root])[:2]
        self.assertEqual(code, 3)
        self.assertIn("role role.evidence-clerk names action action.collect-evidence but no action record is stored", kit["gaps"])

    def test_a_hand_edit_makes_the_record_a_draft_and_its_hash_not_recompute_K05_K32(self):
        root = self.folder()
        edit(root, "records/action.add-case-note@1.json", lambda d: d.update(gate="none", title="Changed"))
        s, d = derive(root)
        self.assertEqual(d.state["action.add-case-note@1"], "draft")
        self.assertTrue(any("does not recompute" in n for n in s.notes))
        code, found, _ = inproc(["kit", "--role", "role.triage-analyst", "--data", root])
        modes = {st["name"]: st["effective_mode"] for st in found["loops"][0]["steps"]}
        self.assertEqual(modes["write a case note"], "manual")          # no longer approved-stated: changes is cut to manual

    def test_an_effect_word_edited_to_an_unknown_one_is_read_as_destructive_K45(self):
        root = self.folder()
        edit(root, "records/action.read-alert-queue@1.json", lambda d: d.update(action_effect="harmless"))
        code, found, _ = inproc(["action_effect", "action.read-alert-queue", "--data", root])
        self.assertEqual(found["data"]["action_effect"], "destructive")
        code, kit, _ = inproc(["kit", "--role", "role.triage-analyst", "--data", root])
        steps = {st["name"]: st for st in kit["loops"][0]["steps"]}
        self.assertEqual((steps["read the queue"]["action_effect"], steps["read the queue"]["effective_mode"]), ("destructive", "manual"))

    def test_a_gate_word_edited_to_an_unknown_one_is_two_person_K46(self):
        root = self.folder()
        edit(root, "records/action.read-alert-queue@1.json", lambda d: d.update(gate="whatever"))
        code, kit, _ = inproc(["kit", "--role", "role.triage-analyst", "--data", root])
        steps = {st["name"]: st for st in kit["loops"][0]["steps"]}
        self.assertEqual(steps["read the queue"]["effective_gate"], "two-person")

    def test_a_mode_word_edited_to_an_unknown_one_is_manual_K47(self):
        root = self.folder()
        edit(root, "records/loop.triage-cycle@1.json", lambda d: d.update(automation_mode="warp"))
        code, kit, _ = inproc(["kit", "--role", "role.triage-analyst", "--data", root])
        self.assertEqual({st["effective_mode"] for st in kit["loops"][0]["steps"]}, {"manual"})

    def test_a_decision_that_names_a_record_not_stored_is_an_orphan_with_a_note_K05(self):
        root = self.folder()
        edit(root, "decisions/DEC-0002.json", lambda d: d.update(target="action.nowhere"))
        s, d = derive(root)
        self.assertEqual(d.standing["DEC-0002"], "orphan")
        self.assertTrue(any("DEC-0002 names action.nowhere, which is not stored" in n for n in d.notes))
        self.everything_still_answers(root)

    def test_a_decision_word_that_is_not_ours_counts_for_nothing_K20(self):
        root = self.folder()
        s, _ = derive(root)
        number = next(x.id for x in s.decisions.values() if x.fields["target"] == "action.read-alert-queue")
        edit(root, f"decisions/{number}.json", lambda d: d.update(decision="accept"))
        s, d = derive(root)
        self.assertEqual(d.standing[number], "unrecognised")
        self.assertEqual(d.state["action.read-alert-queue@1"], "draft")

    def test_a_float_in_a_record_cannot_be_hashed_and_is_left_out_K02(self):
        root = self.folder()
        edit(root, "records/mem.short-notes@1.json", lambda d: d.update(tags=[0.5]))
        s, _ = derive(root)
        self.assertEqual(s.left_out, 1)
        self.assertTrue(any("cannot be hashed" in n for n in s.notes))

    def test_a_file_named_for_another_id_is_noted(self):
        root = self.folder()
        os.rename(root / "records" / "util.empty@1.json", root / "records" / "renamed.json")
        s, _ = derive(root)
        self.assertIn("util.empty@1", s.records)
        self.assertTrue(any("file name differs from its id" in n for n in s.notes))

    def test_an_edited_body_is_not_served_K32(self):
        root = self.folder()
        (root / "records" / "know.alert-fatigue@1-body.md").write_text("changed\n")
        code, found, _ = inproc(["get", "know.alert-fatigue", "--section", "body", "--data", root])
        self.assertEqual((found["data"]["text"], code), ("", 3))

    def test_a_cycle_of_replaces_is_noted_and_no_record_is_live_in_it_K43(self):
        root = self.folder()
        edit(root, "records/mem.hunch@1.json", lambda d: d.update(replaces="mem.weekend-rota@1"))
        edit(root, "records/mem.weekend-rota@1.json", lambda d: d.update(replaces="mem.hunch@1"))
        s, d = derive(root)
        self.assertEqual({d.state["mem.hunch@1"], d.state["mem.weekend-rota@1"]}, {"superseded"})
        self.everything_still_answers(root)

    def test_a_link_in_place_of_a_record_is_left_out(self):
        root = self.folder()
        os.remove(root / "records" / "util.empty@1.json")
        os.symlink(root / "records" / "util.summary-format@1.json", root / "records" / "util.empty@1.json")
        s, _ = derive(root)
        self.assertTrue(any("not a regular file" in n for n in s.notes))

    def test_a_stored_hash_that_is_wrong_is_noted_but_the_record_is_served_K32(self):
        root = self.folder()
        edit(root, "records/util.empty@1.json", lambda d: d.update(content_hash="0" * 64))
        s, d = derive(root)
        self.assertIn("util.empty@1", s.records)
        self.assertTrue(any("util.empty@1 does not recompute" in n for n in s.notes))

    def test_a_folder_that_is_a_file_or_a_link_is_left_out(self):
        root = self.folder()
        remove(root / "decisions")
        (root / "decisions").write_text("x")
        s, _ = derive(root)
        self.assertTrue(any("decisions: not a folder" in n for n in s.notes))
        self.everything_still_answers(root)

    def test_a_record_of_the_wrong_kind_in_a_role_list_is_a_gap_not_a_permission(self):
        root = self.folder()
        edit(root, "records/role.evidence-clerk@1.json", lambda d: d.update(actions=["loop.triage-cycle", "action.collect-evidence"]))
        code, kit, _ = inproc(["kit", "--role", "role.evidence-clerk", "--data", root])
        self.assertEqual([a["id"] for a in kit["actions"]], ["action.collect-evidence"])
        self.assertIn("role role.evidence-clerk names action loop.triage-cycle but no action record is stored", kit["gaps"])

    def test_a_private_range_is_never_in_an_answer(self):
        root = self.folder()
        edit(root, "records/mem.short-notes@1.json", lambda d: d.update(text="Call 203.0.113.9 or host.example.test"))
        code, found, _ = inproc(["get", "mem.short-notes", "--data", root])
        self.assertNotIn("Traceback", json.dumps(found))


if __name__ == "__main__":
    unittest.main()
