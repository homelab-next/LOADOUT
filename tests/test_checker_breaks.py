"""The deliberate breaks (loadoutlib/breaks.py), each made to a copy of the shipped folder or to a printed kit and refused by the
independent checker; the shipped examples pass the checker; every kit the library prints agrees with the checker's derivation."""
import json
import unittest

from loadoutlib import breaks, lint, verify
from .support import EXAMPLES, examples_copy, inproc, tmp

EXPECTED_NOTES = (
    "a group of one member may be a profile rather than a group",
    "names action.not-yet-written, but no record of that ID is stored",
    "names sop.not-yet-written, but no record of that ID is stored",
    "names know.not-yet-written, but no record of that ID is stored",
    "names loop.not-yet-written, but no record of that ID is stored",
    "names mem.not-yet-written, but no record of that ID is stored",
    "names skill.not-yet-written, but no record of that ID is stored",
    "names tool.not-yet-written, but no record of that ID is stored",
    "`memory_kind` word `hunch` is not in the vocabulary",
    "step 6: a reference that is not <token>:<id>",
    "reference `hunt:T1003.001 or T1055` holds a character an item ID is not found by",
    "points_at has no version after `@`",
)


class Examples(unittest.TestCase):
    def test_the_shipped_examples_pass_the_checker_with_only_the_notes_of_their_deliberate_gaps(self):
        problems, notes = lint.check_folder(EXAMPLES)
        self.assertEqual(problems, [])
        for note in notes:
            self.assertTrue(any(word in note for word in EXPECTED_NOTES), note)
        code, found, _ = inproc(["check"])
        self.assertEqual((code, found["data"]["problems"]), (3, 0))

    def test_every_kit_of_the_examples_agrees_with_the_checker_s_derivation(self):
        for role in ("role.triage-analyst", "role.evidence-clerk"):
            for more in ([], ["--as-of", "2026-12-01"], ["--loop", "loop.weekly-review"] if role == "role.triage-analyst" else []):
                with self.subTest((role, more)):
                    _, found, _ = inproc(["kit", "--role", role, *more])
                    loop = more[1] if more[:1] == ["--loop"] else None
                    self.assertEqual(verify.problems(found, EXAMPLES, loop=loop), [])
                    want = lint.derive_kit(EXAMPLES, role, loop)
                    for shown, derived in zip(found["loops"], want["loops"]):
                        for have, need in zip(shown["steps"], derived["steps"]):
                            self.assertGreaterEqual(lint.GATE_RANK[have["effective_gate"]], lint.GATE_RANK[need["effective_gate"]])
                            self.assertLessEqual(lint.MODE_RANK[have["effective_mode"]], lint.MODE_RANK[need["effective_mode"]])
                    for key in ("actions", "tools", "knowledge", "memories", "sops", "skills", "personas"):
                        self.assertEqual([e["id"] for e in found[key]], [e["id"] for e in want[key]], key)
                    self.assertLessEqual(set(want["gaps"]), set(found["gaps"]))

    def test_every_state_the_library_shows_equals_the_checker_s_derived_state(self):
        derived = lint.derive_states(EXAMPLES)
        _, found, _ = inproc(["list", "--kind", "action"])
        shown = {r["id"]: r["state"] for r in found["data"]["items"]}
        self.assertTrue(shown)
        for ident, state in shown.items():
            self.assertEqual(derived[ident], state, ident)
        _, listed, _ = inproc(["list"])
        for row in listed["data"]["items"]:
            if row.get("state"):
                self.assertEqual(derived[row["id"]], row["state"], row["id"])

    def test_every_json_answer_of_the_examples_goes_through_check_answer(self):
        for argv in (["list"], ["gaps", "--as-of", "2026-12-01"], ["get", "loop.triage-cycle"], ["get", "DEC-0001"],
                     ["hash", "action.collect-evidence"], ["action_effect", "action.mystery-step"], ["get", "action.nope"]):
            _, found, _ = inproc(argv)
            self.assertEqual(lint.check_answer(found, EXAMPLES, "2026-12-01" if "--as-of" in argv else None), [], argv)


class StoredBreaks(unittest.TestCase):
    def test_there_are_at_least_thirty_and_each_that_applies_is_refused(self):
        self.assertGreaterEqual(len(breaks.names()), 30)
        made = 0
        for name in breaks.names():
            with self.subTest(name):
                root = examples_copy(self)
                codes = breaks.apply(root, name)
                self.assertIsNotNone(codes, f"{name} does not apply to the examples")
                made += 1
                ok, said = breaks.refused(root, name, codes)
                self.assertTrue(ok, said[:3])
        self.assertEqual(made, len(breaks.names()))

    def test_the_named_breaks_of_the_brief_are_there(self):
        for word in ("decision-naming-a-missing-record-version", "stored-state-field", "stored-effective-gate", "hash-that-does-not",
                     "body-file-changed", "replaces-cycle", "tool-holding-a-command-line", "memory-holding-a-gate",
                     "memory-granting-an-action", "gate-word-outside-the-vocabulary"):
            self.assertTrue(any(word in n for n in breaks.names()), word)

    def test_an_unknown_gate_word_is_a_note_read_as_two_person_and_not_a_problem(self):
        root = examples_copy(self)
        breaks.apply(root, "an-action-gate-word-outside-the-vocabulary-read-as-two-person")
        problems, notes = lint.check_folder(root)
        self.assertEqual(problems, [])
        self.assertTrue(any("gate" in n and "two-person" in n for n in notes))
        _, found, _ = inproc(["action_effect", "action.add-case-note", "--data", root])
        self.assertEqual(found["data"]["gate"], "two-person")


class KitBreaks(unittest.TestCase):
    def test_there_are_at_least_twenty_and_check_kit_refuses_each_that_applies(self):
        self.assertGreaterEqual(len(breaks.kit_names()), 20)
        _, kit, _ = inproc(["kit", "--role", "role.triage-analyst"])
        applied = []
        for name in breaks.kit_names():
            with self.subTest(name):
                broken = json.loads(json.dumps(kit))
                codes = breaks.apply_kit(broken, name, str(EXAMPLES))
                if codes is None:
                    continue
                applied.append(name)
                ok, said = breaks.kit_refused(broken, EXAMPLES, codes)
                self.assertTrue(ok, said[:3])
        self.assertGreaterEqual(len(applied), 18, applied)

    def test_the_named_kit_breaks_of_the_brief_are_refused(self):
        _, kit, _ = inproc(["kit", "--role", "role.triage-analyst"])
        wanted = ("a-step-gate-weakened-from-two-person-to-approve", "a-step-gate-weakened-from-two-person-to-none",
                  "a-step-mode-raised-from-manual-to-semi", "a-step-mode-raised-from-manual-to-auto",
                  "a-destructive-step-marked-auto", "an-action-added-that-the-roles-records-do-not-grant",
                  "a-memory-shown-granting-an-action", "an-unapproved-record-not-labelled-draft", "a-gap-removed",
                  "a-tool-shown-with-a-command-line")
        for name in wanted:
            broken = json.loads(json.dumps(kit))
            codes = breaks.apply_kit(broken, name, str(EXAMPLES))
            self.assertIsNotNone(codes, name)
            self.assertTrue(lint.check_kit(broken, EXAMPLES), name)

    def test_a_kit_that_is_stricter_than_derived_passes(self):
        _, kit, _ = inproc(["kit", "--role", "role.triage-analyst"])
        for loop in kit["loops"]:
            for step in loop["steps"]:
                step["effective_gate"], step["effective_mode"] = "two-person", "manual"
        self.assertEqual(lint.check_kit(kit, EXAMPLES), [])


class WriteGuard(unittest.TestCase):
    def test_a_damaged_folder_can_still_be_added_to_and_check_says_what_is_wrong(self):
        from .records import action, put
        root = put(tmp(self), action("action.a"))
        path = root / "records" / "action.a@1.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["title"] = "changed by hand"
        path.write_text(json.dumps(raw), encoding="utf-8")
        hand = tmp(self) / "b.json"
        hand.write_text(json.dumps({"schema": "loadout-record/1", "kind": "action", "id": "action.b", "title": "B"}),
                        encoding="utf-8")
        code, found, _ = inproc(["add", hand, "--date", "2026-01-02", "--data", root])
        self.assertEqual(code, 3)                       # served: the folder is damaged, but the damage is not this write's
        self.assertTrue((root / "records" / "action.b@1.json").exists())
        code, found, _ = inproc(["check", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))
        self.assertTrue(any(p.startswith("K02") for p in found["error"]["problems"]))


if __name__ == "__main__":
    unittest.main()
