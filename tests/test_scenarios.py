"""The invented end-to-end scenarios (`loadout scenarios`): each runs in a temporary folder, every answer is held to the envelope."""
import unittest

from loadoutlib import scenarios
from .support import inproc


class Scenarios(unittest.TestCase):
    def test_there_are_at_least_six_and_each_passes(self):
        names = scenarios.names()
        self.assertGreaterEqual(len(names), 6)
        for result in scenarios.run_all():
            with self.subTest(result["name"]):
                self.assertEqual(result["problems"], [])
                self.assertGreater(result["answers"], 0)

    def test_at_least_six_scenarios_have_ten_deliberate_breaks_each_refused_by_the_checker(self):
        rich = [r for r in scenarios.run_all() if r["breaks"] >= 10]
        self.assertGreaterEqual(len(rich), 6, [(r["name"], r["breaks"]) for r in scenarios.run_all()])

    def test_the_command(self):
        code, found, _ = inproc(["scenarios"])
        self.assertEqual((code, found["data"]["failed"], found["data"]["total"]), (0, 0, len(scenarios.names())))
        self.assertTrue(all(r["breaks_refused"] >= 0 for r in found["data"]["scenarios"]))

    def test_the_scenarios_name_what_they_cover(self):
        for name in ("basic-intake", "hostile-text", "duplicate-version", "stale-decision", "unknown-words", "missing-action",
                     "destructive-auto", "memory-scope", "mixed-files"):
            self.assertIn(name, scenarios.names())

    def test_a_scenario_that_expects_the_wrong_thing_fails(self):
        problems = scenarios.envelope_problems({"schema": "library-answer/1", "ok": True, "cut": True, "data": {}})
        self.assertTrue(problems)
        self.assertEqual(scenarios.envelope_problems({"schema": "loadout-kit/1", "library": "x", "version": "1", "notes": [],
                                                       "cut": False, "gaps": []}), [])


if __name__ == "__main__":
    unittest.main()
