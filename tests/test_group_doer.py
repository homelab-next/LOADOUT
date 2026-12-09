"""A loop step's `doer` may name a `group` record: kept by the reader, checked (not held: a note; another kind: a problem; on a step
done by one doer: a note), shown by get and the kit. A doer without it reads, hashes and prints as before."""
import unittest

from loadoutlib import lint
from .records import action, loop, put, record, role
from .support import inproc, tmp
from .test_group import group, member


def folder(test, doer, *more):
    step = {"action": "action.look", "doer": doer}
    return str(put(tmp(test), action("action.look"), role("role.r", loops=["loop.l"], actions=["action.look"]), role("role.lead"),
                   loop("loop.l", [step], mode="manual"), *more))


class DoerGroup(unittest.TestCase):
    def check(self, doer, *more):
        return lint.check_folder(folder(self, doer, *more))

    def test_a_group_held_on_a_swarm_step_is_clean(self):
        g = group("group.sw", [member("role.lead"), member("role.r")], type="swarm")
        self.assertEqual(self.check({"role": "role.lead", "shape": "curated-swarm", "group": "group.sw"}, g), ([], []))

    def test_a_group_not_held_is_a_note(self):
        problems, notes = self.check({"role": "role.lead", "shape": "graph", "group": "group.nowhere"})
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("group.nowhere is not yet in this loadout", notes[0])

    def test_a_group_that_is_another_kind_is_a_problem(self):
        problems, _ = self.check({"role": "role.lead", "shape": "graph", "group": "role.lead"})
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("names a role record, not a group", problems[0])

    def test_a_group_on_a_step_done_by_one_doer_is_a_note(self):
        g = group("group.sw", [member("role.lead"), member("role.r")])
        for shape in ("person", "single-agent"):
            problems, notes = self.check({"role": "role.lead", "shape": shape, "group": "group.sw"}, g)
            self.assertEqual(problems, [])
            self.assertEqual(len(notes), 1, notes)
            self.assertIn("a group on a step done by one doer", notes[0])

    def test_a_group_that_is_no_text_is_left_out_by_the_reader(self):
        root = folder(self, {"role": "role.lead", "shape": "graph", "group": 5})
        _, found, _ = inproc(["get", "loop.l", "--data", root])
        self.assertNotIn("group", found["data"]["record"]["steps"][0]["doer"])

    def test_the_kit_and_get_show_it_and_a_doer_without_one_is_as_before(self):
        g = group("group.sw", [member("role.lead"), member("role.r")])
        root = folder(self, {"role": "role.lead", "shape": "curated-swarm", "group": "group.sw"}, g)
        _, found, _ = inproc(["kit", "--role", "role.r", "--data", root])
        self.assertEqual(found["loops"][0]["steps"][0]["doer"],
                         {"role": "role.lead", "shape": "curated-swarm", "role_found": True, "group": "group.sw", "group_found": True})
        _, found, _ = inproc(["get", "loop.l", "--data", root])
        self.assertIn("doer group: group.sw", found["data"]["text"])
        plain = folder(self, {"role": "role.lead", "shape": "person"})
        _, found, _ = inproc(["kit", "--role", "role.r", "--data", plain])
        self.assertEqual(found["loops"][0]["steps"][0]["doer"], {"role": "role.lead", "shape": "person", "role_found": True})
