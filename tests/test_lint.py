"""The checker (loadoutlib/lint.py) against a hand-built clean folder and one-break mutations of it, one per invariant, and the
derived kit against both caution tables row by row."""
import contextlib
import copy
import getpass
import io
import json
import os
import pathlib
import subprocess
import sys
import unittest

from loadoutlib import lint
from . import lintdata as L

REPO = pathlib.Path(__file__).resolve().parent.parent


class Base(unittest.TestCase):
    def setUp(self):
        self.work = L.tmp(self)
        self.count = 0
        self._snaps = None

    def folder(self, recs):
        self.count += 1
        path = os.path.join(self.work, f"f{self.count}")
        L.write(path, recs)
        return path

    def snaps(self):
        if self._snaps is None:
            os.makedirs(os.path.join(self.work, "snaps"), exist_ok=True)
            self._snaps = L.write_snapshots(os.path.join(self.work, "snaps"))
        return self._snaps

    def lint(self, recs, cats=()):
        return lint.check_folder(self.folder(recs), cats)


def codes(lines):
    return {x.split(" ", 1)[0] for x in lines}


def mut(section, name, fn, rehash=True):
    """A mutation: `fn(record)` on one record, re-hashed so that only the intended break shows (unless told not to)."""
    def go(recs):
        out = copy.deepcopy(recs)
        fn(out[section][name])
        if rehash and section == "records":
            out[section][name] = L.rehash(out[section][name])
        return out
    return go


def setkey(key, value):
    return lambda r: r.__setitem__(key, value)


def delkey(key):
    return lambda r: r.pop(key)


class Clean(Base):
    def test_the_clean_folder_is_clean(self):
        self.assertEqual(self.lint(L.records()), ([], []))

    def test_the_clean_folder_is_clean_with_its_snapshots(self):
        self.assertEqual(self.lint(L.records(), self.snaps()), ([], []))

    def test_the_states_are_those_the_design_gives(self):
        path = self.folder(L.records())
        self.assertEqual(lint.derive_states(path), L.expected_states())

    def test_every_state_and_every_kind_is_in_the_clean_folder(self):
        recs = L.records()
        self.assertEqual({r["kind"] for r in recs["records"].values()},
                         {"loop", "sop", "action", "role", "persona", "skill", "knowledge", "objective", "utility", "tool",
                          "memory", "unknown"})
        self.assertEqual(set(L.expected_states().values()), {"draft", "approved-stated", "rejected-stated", "superseded"})

    def test_a_folder_that_is_not_there_cannot_be_read(self):
        with self.assertRaises(lint.FolderUnreadable):
            lint.check_folder(os.path.join(self.work, "nothing"))
        with self.assertRaises(lint.FolderUnreadable):
            lint.derive_states(os.path.join(self.work, "nothing"))

    def test_an_empty_folder_is_noted_not_refused(self):
        os.makedirs(os.path.join(self.work, "empty"))
        problems, notes = lint.check_folder(os.path.join(self.work, "empty"))
        self.assertEqual((problems, len(notes)), ([], 1))

    def test_gaps_are_notes_never_problems_and_the_record_is_kept(self):
        recs = L.gappy()
        path = self.folder(recs)
        problems, notes = lint.check_folder(path, self.snaps())
        self.assertEqual(problems, [])
        text = "\n".join(notes)
        for part in ("names action.ghost, but no record", "names no item of the hunt catalogue",
                     "`action_effect` word `wipe`", "`gate` word `root`", "`automation_mode` word `turbo`",
                     "`memory_kind` word `hunch`", "stale: the decision was written against"):
            self.assertIn(part, text)
        self.assertTrue(all(n.split(" ", 1)[0] in ("GAP", "NOTE", "K05") for n in notes))
        self.assertEqual(lint.derive_states(path)["action.stale-one@1"], "draft")

    def test_the_hash_rule_and_the_fold(self):
        self.assertEqual(lint.canonical({"b": 1, "a": "\u00e9"}), '{"a":"\u00e9","b":1}')
        self.assertEqual(lint.sha("abc"), "6cc43f858fbb763301637b5af970e2a46b46f461f27e5a0f41e009c59b827b25")
        self.assertEqual(lint.fold_line("a\u200bb\tc\u0000d  e"), "ab cd e")
        self.assertEqual(lint.fold_line("\ufb01"), "fi")
        self.assertEqual(lint.fold_line("x" * 1500), "x" * 1000)
        recs = L.records()
        r = recs["records"]["action.query-lake@1"]
        self.assertEqual(lint.record_hash(r), r["content_hash"])
        self.assertEqual(lint.binding_hash(r), L.sha(r))
        self.assertEqual(recs["decisions"]["DEC-0001"]["target_sha256"], L.sha(r))
        # a key the schema does not define changes neither hash
        r2 = dict(r, taken="2026-01-01")
        self.assertEqual((lint.record_hash(r2), lint.binding_hash(r2)), (lint.record_hash(r), lint.binding_hash(r)))


# (name, mutation, code, "hard" or "note")
def _cases():
    c = []

    def add(name, fn, code, kind="hard"):
        c.append((name, fn, code, kind))

    R = "records"
    ql = "action.query-lake@1"
    add("K01 slug with a capital", mut(R, ql, setkey("id", "action.Query")), "K01")
    add("K01 no prefix", mut(R, ql, setkey("id", "query-lake")), "K01")
    add("K01 prefix of another kind", mut(R, ql, setkey("kind", "tool")), "K01")
    add("K01 slug too long", mut(R, ql, setkey("id", "action." + "a" * 61)), "K01")
    add("K02 hash wrong", mut(R, ql, setkey("content_hash", "0" * 64), rehash=False), "K02")
    add("K02 a field changed without re-hashing", mut(R, ql, setkey("title", "Another title"), rehash=False), "K02")
    add("K02 hash shaped wrong", mut(R, ql, setkey("content_hash", "ABC"), rehash=False), "K02")
    add("K02 no content_hash", mut(R, ql, delkey("content_hash"), rehash=False), "SCHEMA")
    add("K02 a float", mut(R, ql, lambda r: r.__setitem__("tags", [1.5])), "FILE")
    for word in ("state", "trust_status", "status"):
        add(f"K03 {word}", mut(R, ql, setkey(word, "x")), "K03")
    add("K03 nested", mut(R, "loop.sweep@1", lambda r: r["steps"][0].__setitem__("state", "x")), "K03")
    add("K05 a stale decision", lambda r: mut("decisions", "DEC-0001", setkey("target_sha256", "1" * 64), rehash=False)(r),
        "K05", "note")
    add("K05 a stale decision by an edited record", mut(R, ql, setkey("prerequisites", "a new thing"), rehash=True), "K05",
        "note")
    add("K07 decision without by", mut("decisions", "DEC-0001", delkey("by"), rehash=False), "SCHEMA")
    add("K07 decision with a blank by", mut("decisions", "DEC-0001", setkey("by", "  "), rehash=False), "SCHEMA")
    add("K07 decision without a date", mut("decisions", "DEC-0001", delkey("date"), rehash=False), "SCHEMA")
    add("K16 decision with a bad date", mut("decisions", "DEC-0001", setkey("date", "2026-13-01"), rehash=False), "K16")
    add("K16 created is not a date", mut(R, ql, setkey("created", "yesterday")), "K16")
    add("K08 a decision claiming approved", mut("decisions", "DEC-0001", setkey("decision", "approved"), rehash=False),
        "K08")
    add("K08 a decision claiming rejected", mut("decisions", "DEC-0001", setkey("decision", "rejected"), rehash=False),
        "K08")
    add("decision with an unknown word", mut("decisions", "DEC-0001", setkey("decision", "maybe"), rehash=False), "NOTE",
        "note")
    add("reject without a reason", mut("decisions", "DEC-0017", setkey("reason", None),
                                       rehash=False), "SCHEMA")
    add("reject with a blank reason", mut("decisions", "DEC-0017", setkey("reason", " "), rehash=False), "SCHEMA")
    add("approve with a non-string reason", mut("decisions", "DEC-0001", setkey("reason", 5), rehash=False), "SCHEMA")
    add("approve with a blank reason", mut("decisions", "DEC-0001", setkey("reason", " "), rehash=False), "SCHEMA")
    add("decision names a record not stored", mut("decisions", "DEC-0001", setkey("target", "action.nothing"),
                                                  rehash=False), "REF")
    add("decision names a version not stored", mut("decisions", "DEC-0001", setkey("target_version", 7), rehash=False),
        "REF")
    add("decision with a computed key", mut("decisions", "DEC-0001", setkey("state", "approved-stated"), rehash=False),
        "K03")
    add("decision with a wrong schema", mut("decisions", "DEC-0001", setkey("schema", "loadout-decision/2"),
                                           rehash=False), "SCHEMA")
    add("K11 gap note too long", mut(R, "role.other@1", lambda r: r["gap_notes"].append("x" * 1001)), "K11")
    add("K11 gap note with a newline", mut(R, "role.other@1", lambda r: r["gap_notes"].append("a\nb")), "K11")
    add("K11 more than 20 gap notes", mut(R, "role.other@1", setkey("gap_notes", ["a"] * 21)), "SCHEMA")
    add("K12 text too long", mut(R, ql, setkey("title", "x" * 1001)), "K12")
    add("K12 text not folded", mut(R, ql, setkey("title", " two  spaces ")), "K12", "note")
    add("K27 tab", mut(R, ql, setkey("title", "a\tb")), "K27")
    add("K27 newline", mut(R, ql, setkey("title", "a\nb")), "K27")
    add("K27 control", mut(R, ql, setkey("title", "a\x07b")), "K27")
    add("K27 format character", mut(R, ql, setkey("title", "a\u200bb")), "K27")
    add("K13 imitates the placeholder", mut(R, ql, setkey("title", "[withheld: obscured] hello")), "K13", "note")
    add("tags over 20", mut(R, ql, setkey("tags", ["t"] * 21)), "SCHEMA")
    add("a tag over 200", mut(R, ql, setkey("tags", ["t" * 201])), "K12")
    add("K26 a defaults row without wording", mut(R, "action.unrated@1", lambda r: r["defaults"].append("because")), "K26",
        "note")
    add("K26 a default used and no row", mut(R, "action.unrated@1", setkey("defaults", [])), "K26", "note")
    add("K26 a gap note the record does not show", mut(R, ql, setkey("gap_notes", ["action names no authority"])), "K26",
        "note")
    add("K26 a missing authority without its gap note", mut(R, "action.unrated@1", setkey("gap_notes", [])), "K26", "note")
    add("K26 a row that the value contradicts", mut(R, ql, setkey("defaults", ["gate: two-person (default, unknown)"])),
        "K26", "note")
    add("K29 replaces makes a cycle", mut(R, "action.legacy-query@1", setkey("replaces", "action.query-lake")), "K29")
    add("K29 replaces a record not stored is a gap", mut(R, ql, setkey("replaces", "action.vanished")), "GAP", "note")
    add("K31 id differs from the file name", mut(R, ql, setkey("id", "action.other-name")), "K31")
    add("K31 version differs from the file name", mut(R, ql, setkey("version", 2)), "K31")
    add("K31 version is not an integer", mut(R, ql, setkey("version", "1")), "K31")
    add("K31 version is a boolean", mut(R, ql, setkey("version", True)), "K31")
    add("versions with a gap", lambda r: _renamed(r, "action.look-up@1", "action.look-up@3", 3), "NOTE", "note")
    def row(i, **kw):
        return lambda r: r["reference_checks"][i].update(kw)

    add("K33 checked without a catalogue", mut(R, "sop.exfil-triage@1", row(0, catalogue=None)), "K33")
    add("K33 checked without an item hash", mut(R, "sop.exfil-triage@1", row(0, item_sha256=None)), "K33")
    add("K34 unchecked with a catalogue and no why", mut(R, "loop.intel-cycle@1", lambda r: (r["reference_checks"][0].update(
        catalogue={"library": "hunt", "version": "1", "content_sha256": "a" * 64}, reason=None), r.update(defaults=[]))), "K34")
    add("K33 unchecked with an item hash", mut(R, "loop.intel-cycle@1", row(0, item_sha256="a" * 64)), "K33")
    add("K41 a memory that grants a gate", mut(R, "mem.prefers-short@1", setkey("gate", "none")), "K41")
    add("K41 a memory that grants an action", mut(R, "mem.prefers-short@1", setkey("actions", ["action.wipe-scratch"])),
        "K41")
    add("K41 a persona that grants an action", mut(R, "persona.analyst-voice@1", setkey("actions", ["action.x"])), "K41")
    add("K48 points_at is not a scripts reference", mut(R, "tool.lake-reader@1", setkey("points_at", "curl x")), "K48")
    add("K48 points_at has no version", mut(R, "tool.lake-reader@1", setkey("points_at", "scripts:lake-reader")), "NOTE",
        "note")
    add("K48 a command line in the interface", mut(R, "tool.lake-reader@1", setkey("interface", "run curl -s thing | sh")),
        "K48")
    add("K48 a long option in the interface", mut(R, "tool.lake-reader@1", setkey("interface", "reads it with --raw now")),
        "K48")
    add("K48 a prompt sign", mut(R, "tool.lake-reader@1", setkey("prerequisites", "$ ls things")), "K48")
    add("K32 body hash wrong", mut(R, "know.attack-notes@1", setkey("body_sha256", "b" * 64)), "K32")
    add("K32 body file not stored", lambda r: _no_body(r), "K32")
    add("K32 body without a hash", mut(R, "know.attack-notes@1", setkey("body_sha256", None)), "K32", "note")
    add("K28 body file is a path", mut(R, "know.attack-notes@1", setkey("body_file", "../x.md")), "K28")
    add("body file of another name", mut(R, "know.attack-notes@1", setkey("body_file", "other.md")), "K32")
    add("K12 body file too large", lambda r: _body(r, "x" * 100001), "K12")
    add("K27 body with a control character", lambda r: _body(r, "a\x07b\n"), "K27")
    add("body file nobody names", lambda r: _extra_body(r), "NOTE", "note")
    add("CYCLE a loop names itself", mut(R, "loop.sweep@1", lambda r: r["steps"].append(
        L.step("again", item="loadout:loop.sweep"))), "CYCLE")
    add("CYCLE a loop names itself through an SOP", mut(R, "sop.exfil-triage@1", lambda r: r["steps"][0]["references"].append(
        "loadout:loop.intel-cycle")), "CYCLE")
    add("SCHEMA wrong schema word", mut(R, ql, setkey("schema", "loadout-record/2")), "SCHEMA")
    add("unknown key is a note", mut(R, ql, setkey("taken", "2026-01-01"), rehash=False), "NOTE", "note")
    add("unknown kind without its gap", mut(R, "util.mystery@1", setkey("gap_notes", [])), "NOTE", "note")
    add("a kind word not in the vocabulary", mut(R, "util.mystery@1", setkey("kind", "gadget")), "NOTE", "note")
    add("unknown effect is a note", mut(R, ql, setkey("action_effect", "wipe")), "NOTE", "note")
    add("unknown gate is a note", mut(R, ql, setkey("gate", "root")), "NOTE", "note")
    add("unknown mode is a note", mut(R, "loop.sweep@1", setkey("automation_mode", "turbo")), "NOTE", "note")
    add("unknown step gate is a note", mut(R, "loop.sweep@1", lambda r: r["steps"][0].__setitem__("gate", "x")), "NOTE",
        "note")
    add("unknown memory kind is a note", mut(R, "mem.prefers-short@1", setkey("memory_kind", "hunch")), "NOTE", "note")
    add("a missing text field reads empty with its gap", mut(R, "role.other@1", delkey("purpose")), "K26", "note")
    add("a step lacking a key", mut(R, "loop.sweep@1", lambda r: r["steps"][0].pop("waits_for")), "NOTE", "note")
    add("a step table not a table", mut(R, "loop.sweep@1", lambda r: r["steps"].append("x")), "SCHEMA")
    add("more than 50 steps", mut(R, "loop.sweep@1", lambda r: r.__setitem__("steps", r["steps"] * 8)), "SCHEMA")
    add("role names more than 50 actions", mut(R, "role.other@1", setkey("actions", [f"action.a{i}" for i in range(51)])),
        "SCHEMA")
    add("skill names more than 20 tools", mut(R, "skill.triage@1", setkey("tools", [f"tool.a{i}" for i in range(21)])),
        "SCHEMA")
    add("a field mistyped", mut(R, "obj.watch@1", setkey("statement", 5)), "SCHEMA")
    add("a reference outside the ID charset", mut(R, "sop.exfil-triage@1", lambda r: r["steps"][0]["references"].__setitem__(
        0, "hunt:T1003.001~")), "NOTE", "note")
    add("a reference gap against a snapshot", mut(R, "sop.exfil-triage@1", lambda r: r["steps"][0]["references"].__setitem__(
        0, "hunt:T0000.000")), "GAP", "note")
    add("a role names a record not stored", mut(R, "role.other@1", setkey("tools", ["tool.vanished"])), "GAP", "note")
    add("authority shaped wrong", mut(R, ql, setkey("authority", "goals:AUT-1")), "NOTE", "note")
    add("goals_ref shaped wrong", mut(R, "obj.watch@1", setkey("goals_ref", "goals:OBJ-1")), "NOTE", "note")
    add("a date after as-of", mut(R, ql, setkey("created", "2027-01-01")), "NOTE", "note")
    return c


def _renamed(recs, old, new, version):
    out = copy.deepcopy(recs)
    r = out["records"].pop(old)
    r["version"] = version
    out["records"][new] = L.rehash(r)
    return out


def _no_body(recs):
    out = copy.deepcopy(recs)
    out["bodies"].clear()
    return out


def _body(recs, text):
    out = copy.deepcopy(recs)
    out["bodies"]["know.attack-notes@1-body.md"] = text
    r = out["records"]["know.attack-notes@1"]
    import hashlib
    r["body_sha256"] = hashlib.sha256(text.encode()).hexdigest()
    out["records"]["know.attack-notes@1"] = L.rehash(r)
    return out


def _extra_body(recs):
    out = copy.deepcopy(recs)
    out["bodies"]["know.bare@1-body.md"] = "stray\n"
    return out


class OneBreak(Base):
    def test_each_invariant_fires_on_a_one_break_mutation(self):
        base = L.records()
        for name, fn, code, kind in _cases():
            with self.subTest(name):
                recs = fn(base)
                path = self.folder(recs)
                as_of = "2026-06-01" if "after as-of" in name else None
                problems, notes = lint.check_folder(path, self.snaps(), as_of)
                if kind == "hard":
                    self.assertIn(code, codes(problems), (problems, notes))
                else:
                    self.assertEqual([p for p in problems if p.split(" ", 1)[0] != "SCHEMA"], [], problems)
                    self.assertIn(code, codes(notes), (problems, notes))

    def test_a_case_list_that_is_long_enough(self):
        self.assertGreater(len(_cases()), 90)

    def test_bad_files(self):
        base = L.records()
        for name, how in (("not json", lambda p: p.write_text("{")), ("a list", lambda p: p.write_text("[]")),
                          ("bad utf-8", lambda p: p.write_bytes(b"\xff\xfe\x00")),
                          ("a key twice", lambda p: p.write_text('{"a":1,"a":2}')),
                          ("NaN", lambda p: p.write_text('{"a":NaN}'))):
            with self.subTest(name):
                path = self.folder(base)
                how(pathlib.Path(path) / "records" / "action.query-lake@1.json")
                problems, _ = lint.check_folder(path)
                self.assertIn("FILE", codes(problems))

    def test_names_that_are_not_record_names(self):
        base = L.records()
        path = self.folder(base)
        (pathlib.Path(path) / "records" / "stray.json").write_text("{}")
        (pathlib.Path(path) / "records" / "action.zzz@01.json").write_text("{}")
        (pathlib.Path(path) / "decisions" / "DEC-1.json").write_text("{}")
        (pathlib.Path(path) / "records" / "readme.txt").write_text("hi")
        problems, notes = lint.check_folder(path)
        self.assertEqual(len([p for p in problems if p.startswith("FILE")]), 3)
        self.assertTrue(any("readme.txt" in n for n in notes))

    def test_a_symlink_is_not_followed(self):
        path = self.folder(L.records())
        target = pathlib.Path(path) / "records" / "action.query-lake@1.json"
        copy_to = pathlib.Path(self.work) / "elsewhere.json"
        copy_to.write_text(target.read_text())
        target.unlink()
        target.symlink_to(copy_to)
        problems, _ = lint.check_folder(path)
        self.assertIn("FILE", codes(problems))

    def test_a_duplicate_pair_inside_two_files(self):
        recs = L.records()
        r = copy.deepcopy(recs["records"]["action.look-up@1"])
        recs["records"]["action.look-up@2"] = r  # the same id and version inside another file's name
        problems, _ = self.lint(recs)
        self.assertIn("K31", codes(problems))

    def test_a_clean_folder_with_a_snapshot_that_moved(self):
        docs = L.snapshots()
        docs[0]["content_sha256"] = L.sha("another hunt")
        docs[0]["items"][0]["sha256"] = L.sha("another item")
        os.makedirs(os.path.join(self.work, "m"))
        paths = L.write_snapshots(os.path.join(self.work, "m"), docs)
        problems, notes = lint.check_folder(self.folder(L.records()), paths)
        self.assertEqual(problems, [])
        self.assertTrue(any(n.startswith("K35") and "stale" in n for n in notes))

    def test_a_checked_record_whose_item_hash_differs_in_the_same_snapshot_is_hard(self):
        docs = L.snapshots()
        docs[0]["items"][0]["sha256"] = L.sha("another item")
        os.makedirs(os.path.join(self.work, "m"))
        paths = L.write_snapshots(os.path.join(self.work, "m"), docs)
        problems, _ = lint.check_folder(self.folder(L.records()), paths)
        self.assertIn("K33", codes(problems))

    def test_a_snapshot_that_cannot_be_read_is_a_note(self):
        problems, notes = lint.check_folder(self.folder(L.records()), [os.path.join(self.work, "nothing.json")])
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)

    def test_a_decision_of_the_wrong_version_binds_nothing(self):
        recs = L.records()
        recs["decisions"]["DEC-0001"]["target_version"] = 1
        path = self.folder(recs)
        self.assertEqual(lint.derive_states(path)["action.query-lake@1"], "approved-stated")


class States(Base):
    def test_the_winning_decision_is_the_later_date_then_the_higher_number(self):
        st = lint.derive_states(self.folder(L.records()))
        self.assertEqual(st["action.flip-flop@1"], "rejected-stated")
        self.assertEqual(st["action.flip-back@1"], "approved-stated")
        self.assertEqual(st["action.same-day@1"], "rejected-stated")

    def test_a_stale_decision_counts_for_nothing(self):
        st = lint.derive_states(self.folder(L.gappy()))
        self.assertEqual(st["action.stale-one@1"], "draft")

    def test_a_hand_added_key_cannot_raise_a_state(self):
        recs = L.records()
        recs["records"]["action.look-up@1"]["state"] = "approved-stated"
        recs["records"]["action.look-up@1"]["taken"] = "x"
        self.assertEqual(lint.derive_states(self.folder(recs))["action.look-up@1"], "draft")

    def test_the_highest_version_is_live_and_earlier_ones_superseded(self):
        st = lint.derive_states(self.folder(L.records()))
        self.assertEqual((st["action.apply-measure@1"], st["action.apply-measure@2"]), ("superseded", "approved-stated"))

    def test_a_replaced_record_is_superseded_whatever_its_decisions(self):
        st = lint.derive_states(self.folder(L.records()))
        self.assertEqual(st["action.legacy-query@1"], "superseded")


# ---- the kit and the two caution tables -------------------------------------------------------------------------------

def step_of(kit, loop="loop.l", n=0):
    return next(l for l in kit["loops"] if l["id"] == loop)["steps"][n]


class CautionTables(Base):
    def kit(self, *args, overlay=None, with_action=True):
        recs = L.row_folder(*args, with_action=with_action)
        return lint.derive_kit(self.folder(recs), "role.r", overlay_gates=overlay)

    def test_table_4_1_every_row_of_the_design(self):
        rows = [("none", "none", "none", "none"), ("none", "none", "approve", "approve"),
                ("none", "approve", "none", "approve"), ("none", "two-person", "none", "two-person"),
                ("approve", "approve", "none", "approve"), ("approve", "two-person", "none", "two-person"),
                ("two-person", "none", "none", "two-person"), ("two-person", "two-person", "none", "two-person")]
        for ag, sg, og, want in rows:
            with self.subTest((ag, sg, og)):
                k = self.kit("manual", "read-only", "approved-stated", ag, sg, overlay={"*": og} if og != "none" else None)
                self.assertEqual(step_of(k)["effective_gate"], want)
        for ag in L_GATES:
            for sg in L_GATES:
                with self.subTest(("any", ag, sg)):
                    k = self.kit("manual", "read-only", "draft", ag, sg, overlay={"*": "two-person"})
                    self.assertEqual(step_of(k)["effective_gate"], "two-person")

    def test_the_gate_is_the_strictest_of_all_three_in_the_whole_grid(self):
        order = {"none": 0, "approve": 1, "two-person": 2}
        for ag in L_GATES:
            for sg in L_GATES + (None,):
                for og in L_GATES:
                    k = self.kit("manual", "read-only", "draft", ag, sg, overlay={"*": og})
                    want = max((ag, sg or "none", og), key=order.get)
                    self.assertEqual(step_of(k)["effective_gate"], want, (ag, sg, og))

    def test_table_4_2_every_row_of_the_design_as_corrected_by_the_decisions(self):
        rows = [("auto", "read-only", "approved-stated", "auto"), ("auto", "read-only", "draft", "auto"),
                ("auto", "changes", "approved-stated", "semi"), ("auto", "changes", "draft", "manual"),
                ("auto", "destructive", "approved-stated", "manual"), ("auto", "destructive", "draft", "manual"),
                ("semi", "read-only", "approved-stated", "semi"), ("semi", "read-only", "draft", "semi"),
                ("semi", "changes", "approved-stated", "semi"),
                ("semi", "changes", "draft", "manual"),   # the decisions' ruling: semi and changes unapproved is manual
                ("semi", "destructive", "approved-stated", "manual"), ("semi", "destructive", "draft", "manual"),
                ("manual", "read-only", "approved-stated", "manual"), ("manual", "changes", "draft", "manual"),
                ("manual", "destructive", "approved-stated", "manual")]
        for mode, effect, state, want in rows:
            with self.subTest((mode, effect, state)):
                self.assertEqual(step_of(self.kit(mode, effect, state, "none", None))["effective_mode"], want)

    def test_a_changes_action_that_is_rejected_or_superseded_is_not_approved_stated(self):
        for state in ("rejected-stated", "superseded"):
            for mode in ("auto", "semi"):
                with self.subTest((state, mode)):
                    self.assertEqual(step_of(self.kit(mode, "changes", state, "approve", None))["effective_mode"],
                                     "manual")

    def test_destructive_is_never_auto(self):
        for mode in ("auto", "semi", "manual"):
            for state in ("approved-stated", "draft", "rejected-stated"):
                self.assertNotEqual(step_of(self.kit(mode, "destructive", state, "two-person", None))["effective_mode"],
                                    "auto")

    def test_unknown_values_read_as_the_cautious_default(self):
        self.assertEqual(step_of(self.kit("auto", "wipe", "approved-stated", "none", None))["effective_mode"], "manual")
        self.assertEqual(step_of(self.kit("auto", "read-only", "approved-stated", "root", None))["effective_gate"],
                         "two-person")
        self.assertEqual(step_of(self.kit("auto", "read-only", "approved-stated", "none", "strict"))["effective_gate"],
                         "two-person")
        self.assertEqual(step_of(self.kit("turbo", "read-only", "approved-stated", "none", None))["effective_mode"],
                         "manual")
        self.assertEqual(step_of(self.kit("auto", "read-only", "approved-stated", "none", None, overlay={"*": "odd"}))[
                             "effective_gate"], "two-person")

    def test_a_missing_action_record_is_a_gap_manual_and_two_person(self):
        k = self.kit("auto", "read-only", "approved-stated", "none", None, with_action=False)
        s = step_of(k)
        self.assertEqual((s["effective_gate"], s["effective_mode"]), ("two-person", "manual"))
        self.assertIn("step s names action action.a but no action record is stored", k["gaps"])
        self.assertIn("role role.r names action action.a but no action record is stored", k["gaps"])
        self.assertIn("role role.r uses action action.a but no action record defines it", k["gaps"])

    def test_an_absent_effect_and_an_absent_gate_read_as_destructive_and_two_person(self):
        recs = L.row_folder("auto", "read-only", "approved-stated", "none", None)
        a = recs["records"]["action.a@1"]
        del a["action_effect"], a["gate"]
        recs["records"]["action.a@1"] = L.rehash(a)
        recs["decisions"]["DEC-0001"]["target_sha256"] = L.sha(recs["records"]["action.a@1"])
        s = step_of(lint.derive_kit(self.folder(recs), "role.r"))
        self.assertEqual((s["effective_gate"], s["effective_mode"]), ("two-person", "manual"))

    def test_the_overlay_never_lowers_a_gate(self):
        k = self.kit("manual", "read-only", "approved-stated", "two-person", "two-person", overlay={"*": "none"})
        self.assertEqual(step_of(k)["effective_gate"], "two-person")

    def test_a_step_with_no_action_is_destructive_two_person_and_manual(self):
        k = lint.derive_kit(self.folder(L.records()), "role.analyst")
        s = step_of(k, "loop.intel-cycle", 5)
        self.assertEqual((s["name"], s["effective_gate"], s["effective_mode"]), ("triage", "two-person", "manual"))
        self.assertEqual((s["action_effect"], s["action_found"]), ("destructive", False))
        self.assertIn("step triage names no action", k["gaps"])

    def test_the_overlay_keys_are_action_loop_and_loop_step(self):
        path = self.folder(L.records())
        for key in ("action.query-lake", "loop.intel-cycle", "loop.intel-cycle/gather", "*"):
            k = lint.derive_kit(path, "role.analyst", overlay_gates={key: "approve"})
            self.assertEqual(step_of(k, "loop.intel-cycle", 0)["effective_gate"], "approve", key)


L_GATES = ("none", "approve", "two-person")


class Kit(Base):
    def setUp(self):
        super().setUp()
        self.path = self.folder(L.records())
        self.kit = lint.derive_kit(self.path, "role.analyst")

    def steps(self, loop):
        return [(s["name"], s["effective_gate"], s["effective_mode"]) for s in
                next(l for l in self.kit["loops"] if l["id"] == loop)["steps"]]

    def test_the_effective_values_of_every_step_of_the_clean_folder(self):
        self.assertEqual(self.steps("loop.intel-cycle"), [
            ("gather", "none", "auto"), ("look", "approve", "auto"), ("harden", "approve", "semi"),
            ("edit", "approve", "manual"), ("wipe", "two-person", "manual"), ("triage", "two-person", "manual"),
            ("unrated", "two-person", "manual"), ("plain", "two-person", "manual")])
        self.assertEqual(self.steps("loop.sweep"), [
            ("scan", "approve", "semi"), ("tune", "approve", "manual"), ("ack", "approve", "manual"),
            ("legacy", "approve", "manual"), ("drop", "two-person", "manual"), ("flip", "approve", "semi"),
            ("gate", "two-person", "semi")])
        self.assertEqual(self.steps("loop.hand-run"), [("ask", "two-person", "manual"), ("note", "approve", "manual")])

    def test_what_the_role_carries(self):
        k = self.kit
        self.assertEqual(k["schema"], "loadout-kit/1")
        self.assertEqual([l["id"] for l in k["loops"]], ["loop.hand-run", "loop.intel-cycle", "loop.sweep"])
        self.assertEqual([s["id"] for s in k["sops"]], ["sop.exfil-triage"])
        self.assertEqual([t["id"] for t in k["tools"]], ["tool.lake-reader", "tool.nopoint"])
        self.assertEqual([t["id"] for t in k["knowledge"]], ["know.attack-notes", "know.bare"])
        self.assertEqual([m["id"] for m in k["memories"]], ["mem.loop-correction", "mem.prefers-short"])
        self.assertEqual([s["id"] for s in k["skills"]], ["skill.triage"])
        self.assertEqual(k["tools"][0]["points_at"], "scripts:lake-reader@1.2.0")
        self.assertEqual(k["knowledge"][0]["body_sha256"], L.records()["records"]["know.attack-notes@1"]["body_sha256"])
        self.assertEqual({a["id"]: a["state"] for a in k["actions"]}["action.look-up"], "draft")

    def test_the_gaps_of_the_clean_role_with_their_exact_wording(self):
        self.assertEqual(self.kit["gaps"], sorted([
            "action action.denied is not approved-stated (state: rejected-stated)",
            "action action.drop-draft is not approved-stated (state: draft)",
            "action action.edit-config is not approved-stated (state: draft)",
            "action action.legacy-query is not approved-stated (state: superseded)",
            "action action.look-up is not approved-stated (state: draft)",
            "action action.unrated is not approved-stated (state: draft)",
            "knowledge know.bare is not approved-stated (state: draft)",
            "memory mem.loop-correction is not approved-stated (state: draft)",
            "memory mem.nowhere names no scope",
            "persona persona.analyst-voice is not approved-stated (state: draft)",
            "role role.analyst names memory mem.other-role but its scope does not include the role or a loop of the kit",
            "step plain names no action",
            "step triage names no action",
            "tool tool.nopoint has no points_at",
            "tool tool.nopoint is not approved-stated (state: draft)"]))

    def test_the_gaps_of_a_role_that_names_what_is_not_there(self):
        path = self.folder(L.gappy())
        k = lint.derive_kit(path, "role.gappy", catalogues=self.snaps_for(path))
        self.assertEqual(k["gaps"], sorted([
            "role role.gappy names action action.ghost but no action record is stored",
            "role role.gappy names loop loop.ghost but no loop record is stored",
            "role role.gappy names skill skill.ghost but no skill record is stored",
            "role role.gappy names tool tool.ghost but no tool record is stored",
            "role role.gappy names knowledge know.ghost but no knowledge record is stored",
            "role role.gappy names memory mem.ghost but no memory record is stored",
            "step haunt names action action.ghost-act but no action record is stored",
            "step haunt names sop sop.ghost-sop but no sop record is stored",
            "step haunt has no stop condition",
            "tool tool.nopoint has no points_at",
            "action action.look-up is not approved-stated (state: draft)",
            "role role.gappy uses action action.ghost-act but no action record defines it",
            "loop.ghosty: names no item of the hunt catalogue",
            "memory mem.nowhere names no scope",
            "loop loop.ghosty is not approved-stated (state: draft)", "memory mem.hunch is not approved-stated (state: draft)",
            "role role.gappy is not approved-stated (state: draft)", "tool tool.nopoint is not approved-stated (state: draft)"]))
        self.assertEqual(sorted(k["unchecked"]), [])

    def snaps_for(self, path):
        return self.snaps()

    def test_without_a_snapshot_the_token_is_unchecked_not_a_gap(self):
        k = lint.derive_kit(self.folder(L.records()), "role.analyst")
        self.assertFalse([g for g in k["gaps"] if "catalogue" in g])
        self.assertEqual(k["unchecked"], ["clear", "hunt"])

    def test_a_reference_that_matches_two_items_is_a_gap_stored_on_the_record_and_said_under_its_id(self):
        recs = L.gappy()
        recs["records"]["loop.ghosty@1"]["steps"][0]["item"] = "hunt:T1003.001,T1053.005"
        recs["records"]["loop.ghosty@1"]["gap_notes"] = ["names 2 items of the hunt catalogue: a person must choose"]
        recs["records"]["loop.ghosty@1"] = L.rehash(recs["records"]["loop.ghosty@1"])
        k = lint.derive_kit(self.folder(recs), "role.gappy", catalogues=self.snaps())
        self.assertIn("loop.ghosty: names 2 items of the hunt catalogue: a person must choose", k["gaps"])

    def test_the_loop_argument_narrows_to_that_loop_and_an_unknown_one_is_refused(self):
        k = lint.derive_kit(self.path, "role.analyst", loop="loop.sweep")
        self.assertEqual([l["id"] for l in k["loops"]], ["loop.sweep"])
        with self.assertRaises(lint.UnknownId):
            lint.derive_kit(self.path, "role.analyst", loop="loop.nothing")
        with self.assertRaises(lint.UnknownId):
            lint.derive_kit(self.path, "role.nothing")
        with self.assertRaises(lint.UnknownId):
            lint.derive_kit(self.path, "action.query-lake")

    def test_a_memory_out_of_scope_is_left_out_and_one_without_scope_is_a_gap(self):
        ids = [m["id"] for m in self.kit["memories"]]
        self.assertNotIn("mem.other-role", ids)
        self.assertNotIn("mem.nowhere", ids)
        self.assertIn("memory mem.nowhere names no scope", self.kit["gaps"])

    def test_the_kit_is_the_same_bytes_every_time(self):
        a = json.dumps(lint.derive_kit(self.path, "role.analyst"), sort_keys=True)
        b = json.dumps(lint.derive_kit(self.path, "role.analyst"), sort_keys=True)
        self.assertEqual(a, b)


class CheckKit(Base):
    def setUp(self):
        super().setUp()
        self.path = self.folder(L.records())
        self.kit = lint.derive_kit(self.path, "role.analyst")

    def bad(self, fn):
        k = copy.deepcopy(self.kit)
        fn(k)
        return lint.check_kit(k, self.path)

    def test_the_derived_kit_passes_and_so_does_its_json_text(self):
        self.assertEqual(lint.check_kit(self.kit, self.path), [])
        self.assertEqual(lint.check_kit(json.dumps(self.kit), self.path), [])

    def test_a_stricter_kit_passes(self):
        def stricter(k):
            for l in k["loops"]:
                for s in l["steps"]:
                    s["effective_gate"], s["effective_mode"] = "two-person", "manual"
        self.assertEqual(self.bad(stricter), [])

    def test_a_weaker_gate_is_refused(self):
        p = self.bad(lambda k: k["loops"][1]["steps"][4].__setitem__("effective_gate", "approve"))
        self.assertIn("K38", codes(p))

    def test_a_gate_word_that_is_not_one_is_refused(self):
        p = self.bad(lambda k: k["loops"][1]["steps"][4].__setitem__("effective_gate", "maybe"))
        self.assertIn("K46", codes(p))

    def test_a_missing_gate_or_mode_is_refused(self):
        p = self.bad(lambda k: [k["loops"][1]["steps"][0].pop(x) for x in ("effective_gate",)])
        self.assertIn("K38", codes(p))
        p = self.bad(lambda k: [k["loops"][1]["steps"][0].pop(x) for x in ("effective_mode",)])
        self.assertIn("K39", codes(p))

    def test_a_more_automatic_mode_is_refused(self):
        p = self.bad(lambda k: k["loops"][1]["steps"][3].__setitem__("effective_mode", "semi"))   # changes, draft
        self.assertIn("K44", codes(p))
        p = self.bad(lambda k: k["loops"][1]["steps"][4].__setitem__("effective_mode", "auto"))   # destructive
        self.assertIn("K39", codes(p))
        p = self.bad(lambda k: k["loops"][1]["steps"][6].__setitem__("effective_mode", "semi"))   # no action record? unrated
        self.assertIn("K39", codes(p))
        p = self.bad(lambda k: k["loops"][1]["steps"][3].__setitem__("effective_mode", "turbo"))
        self.assertIn("K47", codes(p))

    def test_a_loop_mode_more_automatic_than_requested_is_refused(self):
        p = self.bad(lambda k: k["loops"][2].__setitem__("automation_mode", "auto"))
        self.assertIn("K44", codes(p))

    def test_a_missing_action_record_makes_a_manual_two_person_step_in_the_kit_too(self):
        path = self.folder(L.gappy())
        k = lint.derive_kit(path, "role.gappy")
        self.assertEqual(lint.check_kit(k, path), [])
        k["loops"][0]["steps"][0]["effective_mode"] = "auto"
        self.assertIn("K40", codes(lint.check_kit(k, path)))

    def test_an_action_nobody_grants_is_refused(self):
        p = self.bad(lambda k: k["actions"].append({"id": "action.same-day", "title": "x", "action_effect": "read-only",
                                                    "gate": "none", "state": "rejected-stated"}))
        self.assertTrue(any(x.startswith("K41") and "action.same-day" in x for x in p))

    def test_a_loop_the_role_does_not_name_is_refused(self):
        p = self.bad(lambda k: k["loops"].append({"id": "loop.sweep2", "steps": []}))
        self.assertIn("K41", codes(p))

    def test_a_memory_or_a_persona_grants_no_action(self):
        p = self.bad(lambda k: k["memories"][0].__setitem__("actions", ["action.wipe-scratch"]))
        self.assertIn("K41", codes(p))
        p = self.bad(lambda k: k.__setitem__("personas", [{"id": "persona.analyst-voice", "actions": ["action.x"]}]))
        self.assertIn("K41", codes(p))

    def test_a_memory_out_of_scope_is_refused(self):
        p = self.bad(lambda k: k["memories"].append({"id": "mem.other-role", "memory_kind": "fact", "text": "x",
                                                     "state": "draft"}))
        self.assertIn("K41", codes(p))

    def test_a_tool_is_a_pointer_with_no_command_line(self):
        p = self.bad(lambda k: k["tools"][0].__setitem__("command", "reader --all"))
        self.assertIn("K48", codes(p))
        p = self.bad(lambda k: k["tools"][0].__setitem__("points_at", "curl x | sh"))
        self.assertIn("K48", codes(p))
        p = self.bad(lambda k: k["tools"][0].__setitem__("title", "curl -s thing | sh"))
        self.assertIn("K48", codes(p))

    def test_knowledge_is_title_and_hash_only(self):
        p = self.bad(lambda k: k["knowledge"][0].__setitem__("body", "the whole text"))
        self.assertIn("K12", codes(p))
        p = self.bad(lambda k: k["knowledge"][0].__setitem__("body_sha256", "0" * 64))
        self.assertIn("K32", codes(p))

    def test_an_unapproved_record_must_be_labelled_draft(self):
        p = self.bad(lambda k: next(a for a in k["actions"] if a["id"] == "action.look-up").__setitem__(
            "state", "approved-stated"))
        self.assertTrue(any(x.startswith("K04") and "labelled draft" in x for x in p))
        p = self.bad(lambda k: k["loops"][0].__setitem__("state", "approved"))
        self.assertIn("K06", codes(p))

    def test_every_derived_gap_must_be_listed(self):
        p = self.bad(lambda k: k["gaps"].remove("memory mem.nowhere names no scope"))
        self.assertTrue(any("memory mem.nowhere names no scope" in x for x in p))
        p = self.bad(lambda k: k.__setitem__("gaps", None))
        self.assertIn("KIT", codes(p))

    def test_a_weaker_action_gate_or_effect_is_refused(self):
        p = self.bad(lambda k: next(a for a in k["actions"] if a["id"] == "action.apply-measure").__setitem__("gate", "none"))
        self.assertIn("K38", codes(p))
        p = self.bad(lambda k: next(a for a in k["actions"] if a["id"] == "action.apply-measure").__setitem__(
            "action_effect", "read-only"))
        self.assertIn("K45", codes(p))

    def test_no_person_is_named(self):
        p = self.bad(lambda k: k["memories"][0].__setitem__("text", "R. Reviewer said so"))
        self.assertIn("NAME", codes(p))
        p = self.bad(lambda k: k["loops"][0].__setitem__("approved_by", "someone"))
        self.assertIn("NAME", codes(p))

    def test_no_path_no_clock_no_control(self):
        for text, code in (("see /srv/data/x", "K28"), ("at 2026-01-01T10:20:30Z", "K28"), ("a\x07b", "K27"),
                           ("Traceback (most recent call last)", "K14")):
            p = self.bad(lambda k: k["loops"][0].__setitem__("title", text))
            self.assertIn(code, codes(p), text)

    def test_the_wrong_schema_and_a_role_not_stored(self):
        self.assertIn("KIT", codes(self.bad(lambda k: k.__setitem__("schema", "loadout-kit/2"))))
        self.assertIn("KIT", codes(self.bad(lambda k: k.__setitem__("role", "role.nothing"))))
        self.assertIn("KIT", codes(lint.check_kit("{", self.path)))

    def test_the_overlay_is_applied_when_checking(self):
        k = lint.derive_kit(self.path, "role.analyst")
        p = lint.check_kit(k, self.path, overlay_gates={"*": "two-person"})
        self.assertIn("K38", codes(p))


# ---- an answer ----------------------------------------------------------------------------------------------------------

def answer(**over):
    base = {"schema": "library-answer/1", "library": "loadout", "version": "0.1.0", "command": "get", "ok": True,
            "private": False, "trust": None, "notes": [], "cut": False,
            "data": {"id": "action.query-lake", "version": 1, "state": "draft-not"}}
    base.update(over)
    return base


class Answer(Base):
    def setUp(self):
        super().setUp()
        self.path = self.folder(L.records())
        self.good = answer(data={"id": "action.query-lake", "version": 1, "state": "approved-stated"}, notes=[
            lint.STATED_NOTE])

    def test_a_good_answer_passes_as_an_object_and_as_text(self):
        self.assertEqual(lint.check_answer(self.good, self.path), [])
        self.assertEqual(lint.check_answer(json.dumps(self.good), self.path), [])

    def test_a_state_shown_equals_the_derived_state(self):
        for shown in ("draft", "rejected-stated", "superseded"):
            doc = answer(data={"id": "action.query-lake", "state": shown}, notes=[lint.STATED_NOTE])
            self.assertIn("K04", codes(lint.check_answer(doc, self.path)), shown)
        doc = answer(data={"items": [{"id": "action.look-up@1", "state": "approved-stated"}]}, notes=[lint.STATED_NOTE])
        self.assertIn("K04", codes(lint.check_answer(doc, self.path)))
        doc = answer(data={"id": "action.apply-measure", "version": 1, "state": "approved-stated"}, notes=[lint.STATED_NOTE])
        self.assertIn("K04", codes(lint.check_answer(doc, self.path)))
        doc = answer(data={"id": "action.look-up", "state": "open"})
        self.assertIn("K04", codes(lint.check_answer(doc, self.path)))

    def test_the_reserved_words_are_refused(self):
        for word in ("approved", "rejected"):
            doc = answer(data={"id": "action.query-lake", "state": word})
            self.assertIn("K06", codes(lint.check_answer(doc, self.path)))

    def test_a_stated_decision_is_never_shown_without_the_word_stated(self):
        self.assertIn("K06", codes(lint.check_answer(dict(self.good, notes=[]), self.path)))
        self.assertIn("K06", codes(lint.check_answer(dict(self.good, notes=["a note"]), self.path)))
        self.assertIn("K06", codes(lint.check_answer(dict(self.good, notes=["it is stated"]), self.path)))
        dec = L.records()["decisions"]["DEC-0001"]
        self.assertIn("K06", codes(lint.check_answer(answer(data={"decision": dec}), self.path)))
        doc = answer(data={"items": [dict(dec)]}, notes=[lint.STATED_NOTE])
        self.assertEqual(lint.check_answer(doc, self.path), [])

    def test_a_stale_decision_shown_needs_a_stale_note(self):
        dec = dict(L.records()["decisions"]["DEC-0001"], target_sha256="1" * 64)
        doc = answer(data={"items": [dec]}, notes=[lint.STATED_NOTE])
        self.assertIn("K05", codes(lint.check_answer(doc, self.path)))
        doc["notes"].append(lint.STALE_NOTE)
        self.assertEqual(lint.check_answer(doc, self.path), [])

    def test_trust_words(self):
        for word in ("reviewed", "tested"):
            self.assertIn("K08", codes(lint.check_answer(answer(data={"id": "x", "trust_status": word}), self.path)))
        self.assertIn("K08", codes(lint.check_answer(answer(data={"trust": {"status": "tested"}}), self.path)))
        self.assertIn("K08", codes(lint.check_answer(answer(data={"trust_status": "trusted"}), self.path)))
        self.assertEqual(lint.check_answer(answer(data={"trust_status": "drafted"}), self.path), [])

    def test_no_machine_path_host_user_or_clock(self):
        for text in ("see /srv/data/x", "in " + self.path, "at 2026-01-01T10:20:30Z", "at 10:20:30",
                     "C:\\Users\\x", "~/notes"):
            doc = answer(data={"note": text})
            self.assertIn("K28", codes(lint.check_answer(doc, self.path)), text)
        user = getpass.getuser()
        if len(user) >= 4:
            self.assertIn("K28", codes(lint.check_answer(answer(data={"n": "by " + user}), self.path)))

    def test_envelope_keys_and_types(self):
        for key in ("schema", "library", "version", "command", "ok", "private", "notes", "cut"):
            doc = answer()
            del doc[key]
            self.assertIn("K22", codes(lint.check_answer(doc, self.path)), key)
        for key, bad in (("schema", "x"), ("library", "hunt"), ("ok", "yes"), ("private", 0), ("notes", "n"),
                         ("cut", "no"), ("version", 1), ("command", "")):
            self.assertIn("K22", codes(lint.check_answer(answer(**{key: bad}), self.path)), key)
        self.assertIn("K22", codes(lint.check_answer([], self.path)))
        self.assertIn("K22", codes(lint.check_answer("{", self.path)))
        self.assertIn("K22", codes(lint.check_answer(answer(data=None), self.path)))
        self.assertIn("K22", codes(lint.check_answer(answer(error={"code": "x", "message": "m"}), self.path)))

    def test_an_error_answer(self):
        bad = {"schema": "library-answer/1", "library": "loadout", "version": "0.1.0", "command": "get", "ok": False,
               "private": False, "notes": [], "cut": False}
        self.assertIn("K23", codes(lint.check_answer(bad, self.path)))
        good = dict(bad, error={"code": "unknown-id", "message": "no such record"})
        self.assertEqual(lint.check_answer(good, self.path), [])
        self.assertIn("K22", codes(lint.check_answer(dict(good, data={}), self.path)))

    def test_a_cut_is_counted(self):
        self.assertIn("K24", codes(lint.check_answer(answer(cut=True, data={}), self.path)))
        self.assertIn("K24", codes(lint.check_answer(answer(cut=True, data={"more": 0}), self.path)))
        self.assertEqual(lint.check_answer(answer(cut=True, data={"more": 3}, notes=["cut: 3 steps not stored"]),
                                           self.path), [])
        self.assertIn("K30", codes(lint.check_answer(answer(cut=False, data={"more": 2}), self.path)))
        self.assertIn("K30", codes(lint.check_answer(answer(notes=["cut: 2 files not processed"]), self.path)))

    def test_traceback_control_and_the_placeholder(self):
        self.assertIn("K14", codes(lint.check_answer(answer(data={"x": "Traceback (most recent call last):"}), self.path)))
        self.assertIn("K27", codes(lint.check_answer(answer(data={"x": "a\x07b"}), self.path)))
        self.assertIn("K27", codes(lint.check_answer(answer(data={"x": "a\u200bb"}), self.path)))
        self.assertIn("K27", codes(lint.check_answer(answer(data={"x": "a\nb"}), self.path)))
        self.assertEqual(lint.check_answer(answer(data={"body": "a\nb"}), self.path), [])
        self.assertIn("K13", codes(lint.check_answer(answer(data={"x": "[withheld: nonsense]"},
                                                          notes=["withheld: x"]), self.path)))
        self.assertIn("K13", codes(lint.check_answer(answer(data={"x": "[withheld: wipe]"}), self.path)))
        self.assertEqual(lint.check_answer(answer(data={"x": "[withheld: wipe]"}, notes=["withheld: field x (wipe)"]),
                                           self.path), [])

    def test_a_checked_record_is_not_shown_fresh_without_a_snapshot(self):
        doc = answer(data={"id": "sop.exfil-triage", "staleness": "fresh", "reference_checks": [{"checked": True}]})
        self.assertIn("K35", codes(lint.check_answer(doc, self.path)))
        doc = answer(data={"id": "sop.exfil-triage", "reference_checks": [{"checked": True}]},
                     notes=["staleness is not known: no catalogue snapshot was supplied"])
        self.assertEqual([p for p in lint.check_answer(doc, self.path) if p.startswith("K35")], [])

    def test_dates_and_flags(self):
        self.assertIn("K16", codes(lint.check_answer(answer(data={"date": "yesterday"}), self.path)))
        self.assertIn("K16", codes(lint.check_answer(self.good, self.path, as_of="soon")))
        self.assertIn("K04", codes(lint.check_answer(answer(data={"flags": ["review-due"]}), self.path)))
        self.assertEqual(lint.check_answer(answer(data={"flags": ["review-due"]}), self.path, as_of="2026-06-01"), [])

    def test_a_folder_that_cannot_be_read(self):
        with self.assertRaises(lint.FolderUnreadable):
            lint.check_answer(self.good, os.path.join(self.work, "nothing"))


class Main(Base):
    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = lint.main(list(args))
        return code, out.getvalue()

    def test_exit_0_for_a_clean_folder(self):
        code, out = self.run_main("--data", self.folder(L.records()), "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"ok": True, "problems": [], "notes": []})

    def test_exit_3_for_notes_only(self):
        code, out = self.run_main("--data", self.folder(L.gappy()), "--catalogue", self.snaps()[0], "--catalogue",
                                  self.snaps()[1])
        self.assertEqual(code, 3)
        self.assertIn("0 problems", out)

    def test_exit_1_for_a_hard_problem(self):
        recs = mut("records", "action.query-lake@1", setkey("id", "x"))(L.records())
        code, out = self.run_main("--data", self.folder(recs), "--json")
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["ok"])

    def test_exit_2_when_the_folder_cannot_be_read_or_an_argument_is_bad(self):
        self.assertEqual(self.run_main("--data", os.path.join(self.work, "nothing"))[0], 2)
        self.assertEqual(self.run_main("--data", os.path.join(self.work, "nothing"), "--json")[0], 2)
        self.assertEqual(self.run_main("--data", self.folder(L.records()), "--as-of", "soon")[0], 2)
        self.assertEqual(self.run_main("--bogus")[0], 2)

    def test_as_of_is_accepted_and_judges_dates(self):
        code, out = self.run_main("--data", self.folder(L.records()), "--as-of", "2026-01-01")
        self.assertEqual(code, 3)

    def test_it_runs_as_a_module(self):
        done = subprocess.run([sys.executable, "-B", "-m", "loadoutlib.lint", "--data", self.folder(L.records()), "--json"],
                              cwd=str(REPO), capture_output=True, timeout=60, env={"PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["ok"], True)

    def test_the_same_input_gives_the_same_bytes(self):
        path = self.folder(L.gappy())
        a = self.run_main("--data", path, "--json")
        b = self.run_main("--data", path, "--json")
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
