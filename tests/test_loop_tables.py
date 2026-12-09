"""The two tables of a loop record that the family's hub reads beside the steps: `[orient]` (ask_at, tell_at: ranks) and `[[rule]]`
(text, checked_by). Kept by `add`, checked by the independent checker, shown by get and the kit; a loop record with neither table is
read, hashed, checked and printed as it always was."""
import json
import unittest

from loadoutlib import describe, lint, model
from .records import action, loop, put, record, role
from .support import inproc, run, tmp, write
from .test_loop_keys import folder

ORIENT = {"ask_at": 1, "tell_at": 3}
RULES = [{"text": "A plan names the goal each item serves.", "checked_by": "goal-link"},
         {"text": "A person reads the plan before the week starts.", "checked_by": "nothing"}]


def hand_in(**top):
    return {"schema": "loadout-record/1", "kind": "loop", "id": "loop.tabled", "title": "A tabled loop", "trigger": "Now.",
            "automation_mode": "manual", "steps": [{"name": "s", "stop_condition": "Done."}], **top}


class Checked(unittest.TestCase):
    def check(self, **top):
        problems, notes = lint.check_folder(folder(self, lambda rec: rec.update(top)))
        return problems, [n for n in notes if "DEC-" not in n]

    def test_clean_tables_are_clean(self):
        self.assertEqual(self.check(orient=ORIENT, rule=RULES), ([], []))
        self.assertEqual(self.check(orient={"ask_at": 2}), ([], []))
        self.assertEqual(self.check(orient={"tell_at": 2}), ([], []))
        self.assertEqual(self.check(orient={"ask_at": 2, "tell_at": 2}), ([], []))
        self.assertEqual(self.check(orient={}), ([], []))
        self.assertEqual(self.check(rule=[]), ([], []))

    def test_a_rank_that_is_no_whole_number_of_one_or_more_is_a_problem(self):
        # (a fractional rank makes the whole file unreadable, as any float in a record does)
        for bad in (0, -1, "1", True, None, [1], {"a": 1}):
            for key in ("ask_at", "tell_at"):
                with self.subTest(key=key, bad=bad):
                    problems, _ = self.check(orient={key: bad})
                    self.assertTrue(any(key in p for p in problems), problems)

    def test_a_fractional_rank_is_a_problem_too(self):
        self.assertTrue(self.check(orient={"ask_at": 1.5})[0])

    def test_ask_at_above_tell_at_is_a_problem_and_says_which_is_stricter(self):
        problems, _ = self.check(orient={"ask_at": 4, "tell_at": 2})
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("ask_at", problems[0])
        self.assertIn("tell_at", problems[0])

    def test_orient_that_is_no_table_is_a_problem(self):
        for bad in ([], "x", 3, [{"ask_at": 1}]):
            with self.subTest(bad=bad):
                self.assertTrue(self.check(orient=bad)[0])

    def test_an_unknown_key_of_orient_is_kept_and_noted(self):
        problems, notes = self.check(orient={"ask_at": 1, "shout_at": 2})
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("unknown key `shout_at`", notes[0])
        self.assertIn("orient", notes[0])

    def test_a_rule_without_checked_by_is_a_problem(self):
        for bad in ({"text": "x"}, {"text": "x", "checked_by": ""}, {"text": "x", "checked_by": 4}, {"text": "x", "checked_by": ["a"]},
                    {"text": "x", "checked_by": "two words"}, {"text": "x", "checked_by": "a/b"}, {"text": "x", "checked_by": "A;B"}):
            with self.subTest(bad=bad):
                problems, _ = self.check(rule=[bad])
                self.assertTrue(any("checked_by" in p for p in problems), problems)

    def test_a_rule_without_a_text_or_with_a_bad_one_is_a_problem(self):
        for bad in ({"checked_by": "nothing"}, {"text": "", "checked_by": "nothing"}, {"text": 4, "checked_by": "nothing"},
                    {"text": "two\nlines", "checked_by": "nothing"}, {"text": "x" * 5000, "checked_by": "nothing"}):
            with self.subTest(bad=bad):
                problems, _ = self.check(rule=[bad])
                self.assertTrue(any("text" in p for p in problems), problems)

    def test_rule_that_is_no_list_of_tables_is_a_problem(self):
        for bad in ({"text": "x", "checked_by": "nothing"}, "x", ["x"], [4]):
            with self.subTest(bad=bad):
                self.assertTrue(self.check(rule=bad)[0])

    def test_the_name_of_a_check_is_not_judged(self):
        self.assertEqual(self.check(rule=[{"text": "x", "checked_by": "some-check-nobody-has"}]), ([], []))

    def test_an_unknown_key_of_a_rule_is_noted(self):
        problems, notes = self.check(rule=[{"text": "x", "checked_by": "nothing", "level": "high"}])
        self.assertEqual(problems, [])
        self.assertTrue(any("unknown key `level`" in n for n in notes), notes)

    def test_a_next_naming_no_step_says_a_hub_will_refuse_the_loop(self):
        _, notes = self.check(steps=[{"name": "a", "stop_condition": "Done.", "next": ["nowhere"]}])
        said = [n for n in notes if "no step of the loop" in n]
        self.assertEqual(len(said), 1, notes)
        self.assertIn("a hub will refuse to run a loop holding it", said[0])


class Kept(unittest.TestCase):
    def add(self, **top):
        root = tmp(self)
        path = write(tmp(self), "in.json", hand_in(**top))
        code, found, _ = inproc(["add", path, "--data", root, "--date", "2026-01-02"])
        return root, code, found

    def test_add_keeps_both_tables_and_get_shows_them(self):
        root, code, found = self.add(orient=ORIENT, rule=RULES)
        self.assertEqual(code, 0, found)
        _, found, _ = inproc(["get", "loop.tabled", "--data", root])
        record_ = found["data"]["record"]
        self.assertEqual(record_["orient"], ORIENT)
        self.assertEqual(record_["rule"], RULES)
        text = json.dumps(found["data"]["text"])
        self.assertIn("advisory: checked by nothing", text)
        self.assertIn("goal-link", text)
        self.assertNotIn("enforced", text.replace("never enforced", ""))
        self.assertEqual(found["gaps"] if "gaps" in found else [], [])

    def test_only_the_rule_checked_by_nothing_is_advisory(self):
        root, _, _ = self.add(rule=RULES)
        _, out, _ = run(["get", "loop.tabled", "--data", root])
        lines = [x for x in out.splitlines() if "rule" in x]
        self.assertEqual(sum("advisory: checked by nothing" in x for x in lines), 1, out)
        self.assertTrue(any("goal-link" in x and "advisory" not in x for x in lines), out)
        self.assertNotIn("enforced", out)

    def test_a_loop_without_the_tables_gains_none(self):
        root, _, _ = self.add()
        _, found, _ = inproc(["get", "loop.tabled", "--data", root])
        self.assertFalse({"orient", "rule"} & set(found["data"]["record"]))
        stored = json.loads(next((root / "records").glob("loop.tabled@1.json")).read_text(encoding="utf-8"))
        self.assertFalse({"orient", "rule"} & set(stored))

    def test_a_loop_without_the_tables_hashes_as_it_always_did(self):
        from loadoutlib import canon
        root, _, _ = self.add()
        stored = json.loads(next((root / "records").glob("loop.tabled@1.json")).read_text(encoding="utf-8"))
        body = {k: v for k, v in stored.items() if k != "content_hash"}
        self.assertEqual(canon.sha256(body), stored["content_hash"])

    def test_the_tables_change_the_hash(self):
        plain = self.add()[0]
        tabled = self.add(orient=ORIENT)[0]
        hashes = [json.loads(next((r / "records").glob("loop.tabled@1.json")).read_text(encoding="utf-8"))["content_hash"]
                  for r in (plain, tabled)]
        self.assertNotEqual(*hashes)

    def test_a_rank_out_of_order_is_refused_and_nothing_is_written(self):
        root, code, _ = self.add(orient={"ask_at": 5, "tell_at": 2})
        self.assertEqual(code, 1)
        self.assertFalse(list(root.glob("records/*")))

    def test_a_rule_without_checked_by_is_refused(self):
        root, code, _ = self.add(rule=[{"text": "x"}])
        self.assertEqual(code, 1)
        self.assertFalse(list(root.glob("records/*")))

    def test_hostile_texts_are_read_as_lines_and_the_unknown_key_is_kept(self):
        root, code, found = self.add(orient={"ask_at": 1, "x\ny": "a\x1b[31mred"},
                                     rule=[{"text": "line one\nline two ‮", "checked_by": "nothing", "z": {"deep": [1]}}] * 60)
        self.assertIn(code, (0, 1, 3), found)
        if code == 1:
            return
        _, got, _ = inproc(["get", "loop.tabled", "--data", root])
        blob = json.dumps(got["data"])
        self.assertNotIn("\\x1b", blob)
        self.assertNotIn("\\u202e", blob)
        self.assertLessEqual(len(got["data"]["record"]["rule"]), 50)

    def test_an_unknown_key_of_orient_survives(self):
        root, code, _ = self.add(orient={"ask_at": 1, "tell_at": 2, "shout_at": 3})
        self.assertEqual(code, 0)
        _, found, _ = inproc(["get", "loop.tabled", "--data", root])
        self.assertEqual(found["data"]["record"]["orient"], {"ask_at": 1, "tell_at": 2, "shout_at": 3})


class Shown(unittest.TestCase):
    def kit(self, **top):
        steps = [{"name": "s", "action": "action.look", "stop_condition": "Done."}]
        root = put(tmp(self), action("action.look"),
                   record("loop", "loop.hubby", title="L", trigger="Now.", automation_mode="manual", steps=steps, **top),
                   role("role.r", loops=["loop.hubby"], actions=["action.look"]))
        return root

    def test_the_kit_carries_the_tables_and_never_calls_a_rule_enforced(self):
        root = self.kit(orient=ORIENT, rule=RULES)
        code, found, _ = inproc(["kit", "--role", "role.r", "--data", root])
        row = found["loops"][0]
        self.assertEqual(row["orient"], ORIENT)
        self.assertEqual([r["text"] for r in row["rules"]], [r["text"] for r in RULES])
        self.assertEqual(row["rules"][1]["checked_by"], "nothing")
        self.assertEqual(row["rules"][1]["status"], "advisory: checked by nothing")
        self.assertNotIn("advisory", row["rules"][0]["status"])
        self.assertNotIn("enforced", json.dumps(found).replace("never enforced", "").replace("not enforced", ""))
        _, out, _ = run(["kit", "--role", "role.r", "--data", root])
        self.assertIn("advisory: checked by nothing", out)

    def test_the_kit_of_a_loop_without_the_tables_has_none(self):
        _, found, _ = inproc(["kit", "--role", "role.r", "--data", self.kit()])
        self.assertFalse({"orient", "rules"} & set(found["loops"][0]))

    def test_describe_knows_the_tables(self):
        said = describe.build()["vocab"]["loop_tables"]
        self.assertEqual(said["orient"], ["ask_at", "tell_at"])
        self.assertEqual(said["rule"], ["text", "checked_by"])
        self.assertEqual(model.LOOP_TABLE_KEYS, ("orient", "rule"))

    def test_the_template_shows_them(self):
        _, out, _ = run(["template", "loop"])
        self.assertIn("[orient]", out)
        self.assertIn("[[rule]]", out)


class Examples(unittest.TestCase):
    def test_the_shipped_loop_carries_both_tables(self):
        _, found, _ = inproc(["get", "loop.hub-weekly-plan"])
        record_ = found["data"]["record"]
        self.assertEqual(sorted(record_["orient"]), ["ask_at", "tell_at"])
        self.assertTrue(any(r["checked_by"] == "nothing" for r in record_["rule"]))
        self.assertTrue(any(r["checked_by"] != "nothing" for r in record_["rule"]))

    def test_the_other_shipped_loops_have_neither(self):
        _, found, _ = inproc(["list", "--kind", "loop"])
        for item in found["data"]["items"]:
            if item["id"].startswith("loop.hub-weekly-plan"):
                continue
            _, got, _ = inproc(["get", item["id"].split("@")[0]])
            self.assertFalse({"orient", "rule"} & set(got["data"]["record"]), item["id"])


if __name__ == "__main__":
    unittest.main()
