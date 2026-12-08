"""The caution tables of design 4 and docs/decisions.md, every row, and the unknown values (K38 to K47)."""
import itertools
import unittest

from loadoutlib import rules
from loadoutlib.model import EFFECTS, GATES, MODES

# design 4.1: the rows the design prints (action gate, step gate, overlay gate, effective gate)
GATE_ROWS = [("none", "none", "none", "none"), ("none", "none", "approve", "approve"), ("none", "approve", "none", "approve"),
             ("none", "two-person", "none", "two-person"), ("approve", "approve", "none", "approve"),
             ("approve", "two-person", "none", "two-person"), ("two-person", "none", "none", "two-person"),
             ("two-person", "two-person", "none", "two-person")]
# design 4.2 as corrected: (loop mode, effect, action approved-stated, effective mode)
MODE_ROWS = [("auto", "read-only", True, "auto"), ("auto", "read-only", False, "auto"), ("auto", "changes", True, "semi"),
             ("auto", "changes", False, "manual"), ("auto", "destructive", True, "manual"), ("auto", "destructive", False, "manual"),
             ("semi", "read-only", True, "semi"), ("semi", "read-only", False, "semi"), ("semi", "changes", True, "semi"),
             ("semi", "changes", False, "manual"), ("semi", "destructive", True, "manual"), ("semi", "destructive", False, "manual"),
             ("manual", "read-only", True, "manual"), ("manual", "read-only", False, "manual"),
             ("manual", "changes", True, "manual"), ("manual", "changes", False, "manual"),
             ("manual", "destructive", True, "manual"), ("manual", "destructive", False, "manual")]


class Gates(unittest.TestCase):
    def test_the_rows_of_the_design(self):
        for action, step, overlay, want in GATE_ROWS:
            with self.subTest((action, step, overlay)):
                self.assertEqual(rules.effective_gate(action, step, overlay), want)

    def test_an_overlay_of_two_person_is_always_two_person(self):
        for action, step in itertools.product(GATES, (*GATES, None)):
            self.assertEqual(rules.effective_gate(action, step, "two-person"), "two-person")

    def test_never_weaker_than_any_of_the_three(self):
        for a, s, o in itertools.product(GATES, (*GATES, None), (*GATES, None)):
            got = GATES.index(rules.effective_gate(a, s, o))
            for word in (a, s, o):
                if word is not None:
                    self.assertGreaterEqual(got, GATES.index(word))

    def test_unknown_is_two_person(self):
        for word in ("maybe", "", None, 3, "NONE ", ["none"]):
            self.assertEqual(rules.read_gate(word), "two-person")
            self.assertEqual(rules.effective_gate(word, None), "two-person")
            self.assertEqual(rules.effective_gate("none", word if word is not None else "x"), "two-person")

    def test_no_gate_stated_by_a_step_is_none_not_a_word(self):
        self.assertEqual(rules.effective_gate("none", None), "none")


class Modes(unittest.TestCase):
    def test_every_row_of_the_corrected_table(self):
        for loop, effect, approved, want in MODE_ROWS:
            with self.subTest((loop, effect, approved)):
                self.assertEqual(rules.effective_mode(loop, effect, approved), want)

    def test_a_semi_loop_with_a_changes_action_not_approved_is_manual(self):
        self.assertEqual(rules.effective_mode("semi", "changes", False), "manual")

    def test_destructive_is_never_auto_and_never_more_than_manual(self):
        for mode, approved, overlay in itertools.product((*MODES, "turbo"), (True, False), (None, *MODES)):
            self.assertEqual(rules.effective_mode(mode, "destructive", approved, overlay), "manual")

    def test_unknown_values(self):
        self.assertEqual(rules.read_effect("sideways"), "destructive")
        self.assertEqual(rules.read_effect(None), "destructive")
        self.assertEqual(rules.read_mode("turbo"), "manual")
        self.assertEqual(rules.effective_mode("turbo", "read-only", True), "manual")
        self.assertEqual(rules.effective_mode("auto", "sideways", True), "manual")

    def test_an_overlay_mode_only_lowers_autonomy(self):
        for loop, effect, approved, want in MODE_ROWS:
            for over in MODES:
                got = rules.effective_mode(loop, effect, approved, over)
                self.assertLessEqual(MODES.index(got), MODES.index(want))
                self.assertLessEqual(MODES.index(got), MODES.index(over))

    def test_never_more_automatic_than_the_request(self):
        for loop, effect, approved in itertools.product(MODES, (*EFFECTS, "x"), (True, False)):
            self.assertLessEqual(MODES.index(rules.effective_mode(loop, effect, approved)), MODES.index(loop))


if __name__ == "__main__":
    unittest.main()
