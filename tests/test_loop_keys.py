"""The step keys the family's hub reads (id, phase, hand_in, arguments, doer, needs_back, ask, next): kept by `add`, checked by the
independent checker, shown by get and the kit, described, and read back by the hub's loop reader where the hub is beside."""
import copy
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from loadoutlib import describe, lint, model
from . import lintdata as L
from .records import action, loop, put, record, role
from .support import REPO, inproc, run, tmp, write

HUB = REPO.parent / "HUB"
KEYS = ("id", "phase", "hand_in", "arguments", "doer", "needs_back", "ask", "next")
FULL = {"id": "plan-it", "phase": "plans", "hand_in": ["own-latest", "latest:goals", "inputs:limits.toml", "records:outcomes"],
        "arguments": ["--period", "next quarter"], "doer": {"role": "role.planner", "shape": "single-agent"},
        "needs_back": ["outcomes", "ledger"], "ask": {"path": True}, "next": ["plan-it", "learn-it"]}


def hand_in(steps, **top):
    return {"schema": "loadout-record/1", "kind": "loop", "id": "loop.hubby", "title": "A hub loop", "trigger": "Now.",
            "automation_mode": "manual", "steps": steps, **top}


def one(extra, name="plan-it"):
    return {"name": name, "stop_condition": "Done.", **extra}


class Kept(unittest.TestCase):
    def add(self, steps):
        root = tmp(self)
        path = write(tmp(self), "in.json", hand_in(steps))
        code, found, _ = inproc(["add", path, "--data", root, "--date", "2026-01-02"])
        self.assertIn(code, (0, 3), found)
        return root

    def test_add_keeps_every_key_and_get_shows_it(self):
        root = self.add([one(FULL), one({"id": "learn-it", "phase": "learn"}, "learn it")])
        code, found, _ = inproc(["get", "loop.hubby", "--data", root])
        step = found["data"]["record"]["steps"][0]
        for key in KEYS:
            self.assertEqual(step[key], FULL[key], key)
        self.assertEqual(step["name"], "plan-it")
        text = "\n".join(found["data"]["text"] if isinstance(found["data"]["text"], list) else [found["data"]["text"]])
        for word in ("plans", "latest:goals", "single-agent", "role.planner", "outcomes"):
            self.assertIn(word, text)

    def test_a_step_without_the_keys_gains_none(self):
        root = self.add([one({})])
        _, found, _ = inproc(["get", "loop.hubby", "--data", root])
        step = found["data"]["record"]["steps"][0]
        self.assertFalse(set(KEYS) & set(step))

    def test_list_and_catalogue_carry_the_loop(self):
        root = self.add([one(FULL)])
        _, found, _ = inproc(["list", "--kind", "loop", "--data", root])
        self.assertEqual([r["id"] for r in found["data"]["items"]], ["loop.hubby@1"])
        _, cat, _ = inproc(["catalogue", "--data", root])
        self.assertIn("loop.hubby", json.dumps(cat))

    def test_an_unknown_shape_is_read_as_person_with_a_note(self):
        root = self.add([one({"doer": {"role": "role.planner", "shape": "robot-army"}})])
        _, found, _ = inproc(["get", "loop.hubby", "--data", root])
        self.assertEqual(found["data"]["record"]["steps"][0]["doer"]["shape"], "person")
        self.assertTrue(any("doer shape" in n for n in found["data"]["record"]["gap_notes"]), found["data"]["record"]["gap_notes"])

    def test_the_template_shows_the_keys(self):
        _, found, _ = inproc(["template", "loop"])
        text = json.dumps(found["data"])
        for key in KEYS:
            self.assertIn(key, text)

    def test_a_path_or_a_metacharacter_in_arguments_is_refused_and_nothing_is_written(self):
        for bad in ("../x", "/etc/y", "~/z", "a;b", "a|b", "$(x)", "a`b`", "a&b", "a>b", "C:\\x"):
            with self.subTest(bad=bad):
                root = tmp(self)
                path = write(tmp(self), "in.json", hand_in([one({"arguments": ["--ok", bad]})]))
                code, found, _ = inproc(["add", path, "--data", root, "--date", "2026-01-02"])
                self.assertEqual(code, 1, found)
                self.assertFalse(list(Path(root).glob("records/*")))

    def test_a_plain_phrase_is_an_argument(self):
        root = self.add([one({"arguments": ["--period", "the first quarter of 2027", "plans"]})])
        _, found, _ = inproc(["get", "loop.hubby", "--data", root])
        self.assertEqual(found["data"]["record"]["steps"][0]["arguments"], ["--period", "the first quarter of 2027", "plans"])


def folder(test, mutate):
    recs = L.records()
    loop_rec = copy.deepcopy(recs["records"]["loop.sweep@1"])
    mutate(loop_rec)
    recs["records"]["loop.sweep@1"] = L.rehash(loop_rec)
    path = os.path.join(L.tmp(test), "f")
    L.write(path, recs)
    return path


class Checked(unittest.TestCase):
    def check(self, extra, **top):
        def mutate(rec):
            rec["steps"][0].update(extra)
            rec.update(top)
        problems, notes = lint.check_folder(folder(self, mutate))
        # a changed loop leaves the decision that named its old hash stale: that note is not ours
        return problems, [n for n in notes if "DEC-" not in n]

    def test_the_clean_keys_are_clean(self):
        extra = {**FULL, "id": "first", "next": ["first"], "doer": {"role": "role.analyst", "shape": "person"}}
        self.assertEqual(self.check(extra), ([], []))

    def test_each_oddity_is_said(self):
        base = {"doer": {"role": "role.analyst", "shape": "person"}}
        cases = [
            ({"phase": "nonsense"}, "`phase` `nonsense` is not a known module token"),
            ({"hand_in": ["latest:nonsense"]}, "`hand_in` rule `latest:nonsense` is of no known form"),
            ({"hand_in": ["whatever"]}, "`hand_in` rule `whatever` is of no known form"),
            ({"next": ["nowhere"]}, "`next` names `nowhere`, which is no step of the loop"),
            ({"doer": {"role": "role.nobody", "shape": "person"}}, "names role role.nobody as doer, but no record of that ID is stored"),
            ({"doer": {"role": "role.analyst", "shape": "swarm"}}, "`doer.shape` word `swarm` is not in the vocabulary"),
            ({"needs_back": ["vibes"]}, "`needs_back` word `vibes` is not in the vocabulary"),
            ({"ask": {"path": True}}, "`ask` names `path`: only plans may ask path"),
            ({"phase": "plans", "ask": {"other": True}}, "`ask` names `other`: only plans may ask path"),
        ]
        for extra, said in cases:
            with self.subTest(said=said):
                problems, notes = self.check({**base, **extra})
                self.assertEqual(problems, [])
                self.assertTrue(any(said in n for n in notes), (said, notes))

    def test_a_bare_role_token_names_the_role_record(self):
        problems, notes = self.check({"doer": {"role": "analyst", "shape": "person"}})
        self.assertEqual((problems, notes), ([], []))

    def test_the_hand_in_rules_of_the_spec_are_all_known(self):
        rules = ["own-latest", "latest:goals", "inputs:strategy", "catalogues:hunt", "catalogues:*", "records:outcomes",
                 "ledger:latest", "ledger:blank", "earlier:learn"]
        self.assertEqual(self.check({"hand_in": rules}), ([], []))

    def test_plans_may_ask_path(self):
        self.assertEqual(self.check({"phase": "plans", "ask": {"path": True}}), ([], []))

    def test_the_wrong_types_are_problems(self):
        for extra in ({"hand_in": "own-latest"}, {"arguments": "x"}, {"doer": "me"}, {"needs_back": "ledger"}, {"ask": []},
                      {"next": "x"}, {"id": 4}, {"phase": 4}, {"arguments": [4]}, {"doer": {"role": "r"}}):
            with self.subTest(extra=extra):
                self.assertTrue(self.check(extra)[0], extra)

    def test_a_path_or_metacharacter_in_arguments_is_a_problem(self):
        for bad in ("../x", "/etc/y", "~/z", "a;b", "a|b", "$(x)", "a`b`", "a&b", "a>b", "a<b", "a\\b", "C:x"):
            with self.subTest(bad=bad):
                problems, _ = self.check({"arguments": [bad]})
                self.assertTrue(any("ARGS" in p for p in problems), problems)

    def test_two_steps_with_one_id_are_noted(self):
        def mutate(rec):
            rec["steps"][0]["id"] = "dup"
            rec["steps"][1]["id"] = "dup"
        _, notes = lint.check_folder(folder(self, mutate))
        self.assertTrue(any("two steps of one loop share the id `dup`" in n for n in notes), notes)

    def test_the_keys_are_never_required(self):
        self.assertEqual(self.check({}), ([], []))


class Shown(unittest.TestCase):
    def folder(self):
        step = {"name": "plan", "action": "action.look", **FULL, "doer": {"role": "role.planner", "shape": "curated-swarm"},
                "next": ["plan"]}
        loop_rec = record("loop", "loop.hubby", title="A loop", trigger="Now.", automation_mode="auto",
                          steps=[{"stop_condition": "Done.", **step}])
        recs = [action("action.look"), loop_rec, role("role.r", loops=["loop.hubby"], actions=["action.look"]),
                role("role.planner")]
        return put(tmp(self), *recs)

    def test_the_kit_shows_the_keys_and_says_the_shape_is_a_request(self):
        code, found, _ = inproc(["kit", "--role", "role.r", "--data", self.folder()])
        step = found["loops"][0]["steps"][0]
        self.assertEqual(step["doer"], {"role": "role.planner", "shape": "curated-swarm", "role_found": True})
        for key in ("id", "phase", "hand_in", "arguments", "needs_back", "ask", "next"):
            self.assertEqual(step[key], FULL[key] if key != "next" else ["plan"], key)
        said = " ".join(found["notes"])
        self.assertIn("a doer shape is a request to whoever runs the loop", said)
        self.assertIn("LOADOUT starts nothing", said)
        self.assertIn("never grants an action, an authority or a gate", said)

    def test_a_doer_role_grants_nothing(self):
        _, found, _ = inproc(["kit", "--role", "role.r", "--data", self.folder()])
        self.assertEqual([a["id"] for a in found["actions"]], ["action.look"])
        self.assertNotIn("role.planner", [x["id"] for x in found["actions"]])
        self.assertEqual(found["loops"][0]["steps"][0]["effective_mode"], "auto")

    def test_a_doer_role_that_is_not_stored_is_a_gap_and_the_kit_is_served(self):
        root = tmp(self)
        put(root, action("action.look"), role("role.r", loops=["loop.hubby"], actions=["action.look"]),
            record("loop", "loop.hubby", title="L", trigger="Now.", automation_mode="manual",
                   steps=[{"name": "s", "action": "action.look", "stop_condition": "Done.",
                           "doer": {"role": "role.ghost", "shape": "person"}}]))
        code, found, _ = inproc(["kit", "--role", "role.r", "--data", root])
        self.assertEqual(code, 3)
        self.assertIn("step s of loop loop.hubby names doer role role.ghost but no role record is stored", found["gaps"])
        self.assertIs(found["loops"][0]["steps"][0]["doer"]["role_found"], False)

    def test_a_kit_without_a_doer_has_no_doer_note(self):
        root = put(tmp(self), action("action.look"), loop("loop.l", [{"action": "action.look"}]), role("role.r", loops=["loop.l"]))
        _, found, _ = inproc(["kit", "--role", "role.r", "--data", root])
        self.assertNotIn("doer", " ".join(found["notes"]))
        self.assertNotIn("doer", found["loops"][0]["steps"][0])

    def test_the_printed_kit_names_the_doer(self):
        code, out, _ = run(["kit", "--role", "role.r", "--data", self.folder()])
        self.assertIn("doer role.planner (curated-swarm)", out)

    def test_describe_knows_the_keys(self):
        said = describe.build()
        self.assertEqual(said["vocab"]["loop_step_keys"]["hub"], list(KEYS))
        self.assertEqual(said["vocab"]["doer_shapes"], ["person", "single-agent", "curated-swarm", "graph"])
        self.assertEqual(said["vocab"]["needs_back"], ["outcomes", "ledger", "decisions"])
        self.assertIn("plans", said["vocab"]["phases"])
        self.assertIn("own-latest", said["vocab"]["hand_in_forms"])
        self.assertEqual(model.PHASES, tuple(said["vocab"]["phases"]))


class Examples(unittest.TestCase):
    def test_a_shipped_loop_carries_the_keys(self):
        _, found, _ = inproc(["get", "loop.hub-weekly-plan"])
        steps = found["data"]["record"]["steps"]
        self.assertTrue(all("phase" in s and "doer" in s for s in steps))
        for key in KEYS:
            self.assertTrue(any(key in s for s in steps), key)


@unittest.skipUnless((HUB / "hublib" / "loop.py").is_file(), "the sibling HUB repository is not beside this one: the round trip is skipped")
class RoundTrip(unittest.TestCase):
    def test_hubs_example_loop_goes_through_add_and_get_and_back_into_the_hubs_reader(self):
        source = HUB / "examples" / "loops" / "main-loop.toml"
        data = tmp(self)
        code, found, _ = inproc(["add", source, "--data", data, "--date", "2026-01-02"])
        self.assertIn(code, (0, 3), found)
        _, got, _ = inproc(["get", "loop.main-loop", "--data", data])
        record = got["data"]["record"]
        out = write(tmp(self), "back.json", {"schema": "loadout-record/1", "kind": "loop", **record})
        reader = ("import json,sys\nfrom hublib import loop\nl=loop.read(sys.argv[1])\n"
                  "print(json.dumps([[s.id,s.phase,[r for r,_ in s.hand_in],s.arguments,s.doer,s.needs_back,s.ask,s.next] for s in l.steps]))")
        done = subprocess.run([sys.executable, "-B", "-c", reader, str(out)], capture_output=True, text=True, timeout=120,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(HUB)})
        self.assertEqual(done.returncode, 0, done.stderr)
        again = subprocess.run([sys.executable, "-B", "-c", reader, str(source)], capture_output=True, text=True, timeout=120,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(HUB)})
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(json.loads(done.stdout), json.loads(again.stdout))
        raw = [s for s in __import__("tomllib").loads(source.read_text(encoding="utf-8"))["steps"]]
        for mine, theirs in zip(record["steps"], raw):
            for key in KEYS:
                self.assertEqual(mine.get(key), theirs.get(key), key)


if __name__ == "__main__":
    unittest.main()
