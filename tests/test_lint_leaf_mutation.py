"""Every leaf of every record and decision of the clean folder, changed, mistyped and deleted one at a time, must be refused or
noted by the checker, or sit on the short allow-list below with its reason.

Pass one changes the stored file as it is: the hash rule (family ruling 1) catches a change of any defined key. Pass two
re-hashes the mutated record and re-binds the decisions to it, so only the checker's field rules can see the change."""
import copy
import json
import os
import unittest

from loadoutlib import lint
from . import lintdata as L


def leaves(value, path=()):
    """Every path to a leaf: a scalar, an empty container, or any entry (a key or a list item) that can be deleted."""
    if isinstance(value, dict) and value:
        for k in sorted(value):
            yield from leaves(value[k], path + (k,))
    elif isinstance(value, list) and value:
        for i in range(len(value)):
            yield from leaves(value[i], path + (i,))
    else:
        yield path


def get(rec, path):
    for p in path:
        rec = rec[p]
    return rec


def new_value(old):
    if isinstance(old, bool):
        return not old
    if isinstance(old, int):
        return old + 1
    if isinstance(old, str):
        return old + "~"
    if old is None:
        return "x"
    return ["x"] if isinstance(old, dict) else {"x": 1}


def wrong_type(old):
    if isinstance(old, bool):
        return "true"
    if isinstance(old, str):
        return 7
    if isinstance(old, int):
        return "1"
    if old is None:
        return 5
    return "x"


def apply(rec, path, how):
    parent = get(rec, path[:-1])
    last = path[-1]
    if how == "delete":
        del parent[last]
        return
    old = parent[last]
    parent[last] = new_value(old) if how == "change" else wrong_type(old)


def pat_of(path):
    return ".".join("*" if isinstance(p, int) else p for p in path)


# Pass one: the allow-list. A decision's `by` and `reason` are free text of a person that no hash covers.
def allowed_raw(section, path, how, rec):
    pat = pat_of(path)
    if section == "decisions" and pat in ("by", "reason") and how == "change":
        return "a person's name or free reason: no other record says what it was"
    return None


# Pass two (re-hashed): a changed value that stays a valid value of its field, a free text, a list entry whose removal leaves
# a valid list, or an optional key whose absence reads as its default (family ruling 5 and 6).
FREE_TEXT = {"title", "trigger", "purpose", "text", "needs", "source", "statement", "description", "interface",
             "prerequisites", "inputs", "outputs", "waits_for", "stop_condition", "name", "format", "check_routine",
             "steps.*.name", "steps.*.text", "steps.*.inputs", "steps.*.outputs", "steps.*.waits_for",
             "steps.*.stop_condition", "tags.*", "gap_notes.*", "defaults.*", "framework_ref", "reference_checks.*.reason"}
OPTIONAL_KEYS = {"tags", "defaults", "gap_notes", "replaces", "reversible", "authority", "framework_ref", "format",
                 "check_routine", "date", "body_file", "body_sha256", "goals_ref", "role", "tools", "knowledge", "skills",
                 "loops", "memories", "actions", "scope", "reference_checks", "review_date", "points_at"}


def allowed_rehashed(section, path, how, rec):
    pat = pat_of(path)
    if section == "decisions":
        return allowed_raw(section, path, how, rec)
    if how == "change" and pat in FREE_TEXT:
        return "free text a person typed: no other record repeats it, and a changed text is still a text"
    if how == "change" and pat in ("steps.*.references.*", "steps.*.action", "steps.*.sop", "steps.*.item", "actions.*",
                                   "loops.*", "skills.*", "tools.*", "knowledge.*", "memories.*", "scope.*",
                                   "role", "replaces", "tools.*"):
        return "a name of a record that is not stored is a gap note, which the lint reports as a note"
    if how == "change" and pat == "authority" and not str(rec.get("authority")).startswith("goals:"):
        return "a role name typed as free text in the authority field"
    if how == "delete" and pat == "prerequisites" and rec.get("prerequisites") == "":
        return "an empty text and an absent one are read alike, with the same gap note"
    if how == "delete" and pat in OPTIONAL_KEYS | {p + ".*" for p in OPTIONAL_KEYS}:
        return "an optional key or list entry: its absence reads as its default"
    if how == "delete" and pat.startswith("steps.*.") and pat.count(".") == 2:
        return "a step key whose absence the checker notes"
    return None


class LeafMutation(unittest.TestCase):
    def setUp(self):
        self.work = L.tmp(self)
        self.folder = os.path.join(self.work, "f")
        self.recs = L.records()
        L.write(self.folder, self.recs)
        self.snaps = L.write_snapshots(self.work)
        self.assertEqual(lint.check_folder(self.folder, self.snaps), ([], []))

    def path_of(self, section, name):
        return os.path.join(self.folder, section, name + ".json")

    def put(self, section, name, doc):
        with open(self.path_of(section, name), "w", encoding="utf-8") as fh:
            json.dump(doc, fh, sort_keys=True)

    def run_pass(self, rehash):
        missed, tried, used = [], 0, {}
        allow = allowed_rehashed if rehash else allowed_raw
        for section in ("records", "decisions"):
            for name, rec in self.recs[section].items():
                for path in leaves(rec):
                    if rehash and section == "records" and path == ("content_hash",):
                        continue    # a re-hash would mend it; pass one covers it
                    for how in ("change", "type", "delete"):
                        mutant = copy.deepcopy(rec)
                        try:
                            apply(mutant, path, how)
                        except (KeyError, IndexError, TypeError):
                            continue
                        if rehash and section == "records":
                            mutant = L.rehash(mutant)
                            for did, d in self.recs["decisions"].items():
                                if d["target"] == rec["id"] and d["target_version"] == rec["version"]:
                                    self.put("decisions", did, dict(d, target_sha256=L.sha(mutant)))
                        self.put(section, name, mutant)
                        got = lint.check_folder(self.folder, self.snaps)
                        tried += 1
                        if got == ([], []):
                            why = allow(section, path, how, rec)
                            if why:
                                used[why] = used.get(why, 0) + 1
                            else:
                                missed.append((section, name, ".".join(map(str, path)), how))
                self.put(section, name, rec)
                for did, d in self.recs["decisions"].items():
                    self.put("decisions", did, d)
        return missed, tried, used

    def test_every_leaf_is_covered_in_the_stored_file_as_it_is(self):
        missed, tried, used = self.run_pass(False)
        self.assertGreater(tried, 1500)
        self.assertEqual(missed, [])
        self.assertLessEqual(len(used), 1, "the allow-list is short")

    def test_every_leaf_is_covered_by_the_field_rules_alone(self):
        missed, tried, used = self.run_pass(True)
        self.assertGreater(tried, 1500)
        self.maxDiff = None
        self.assertEqual(sorted({(m[0].split('.')[0], m[2], m[3]) for m in missed}), [])
        self.assertLessEqual(len(used), 6, "the allow-list is short")

    def test_the_allow_list_entry_of_pass_one_really_is_undetectable(self):
        d = self.recs["decisions"]["DEC-0017"]
        for field in ("by", "reason"):
            self.put("decisions", "DEC-0017", dict(d, **{field: d[field] + "~"}))
            self.assertEqual(lint.check_folder(self.folder, self.snaps), ([], []), field)

    def test_a_mistyped_or_deleted_leaf_is_never_silent_where_the_design_gives_a_type(self):
        # the kind-specific fields that the design types and requires: a mistyped value is a hard problem
        for name, field, bad in (("loop.sweep@1", "trigger", 5), ("loop.sweep@1", "steps", "x"),
                                 ("sop.spare@1", "steps", {}), ("action.look-up@1", "gate", 5),
                                 ("role.other@1", "actions", "x"), ("skill.triage@1", "tools", "x"),
                                 ("know.attack-notes@1", "date", 5), ("obj.watch@1", "statement", 5),
                                 ("util.table-format@1", "description", 5), ("tool.lake-reader@1", "interface", 5),
                                 ("mem.prefers-short@1", "scope", "x"), ("persona.analyst-voice@1", "text", 5)):
            with self.subTest((name, field)):
                r = copy.deepcopy(self.recs["records"][name])
                r[field] = bad
                self.put("records", name, L.rehash(r))
                problems, _ = lint.check_folder(self.folder, self.snaps)
                self.assertIn("SCHEMA", {p.split(" ", 1)[0] for p in problems})
                self.put("records", name, self.recs["records"][name])


if __name__ == "__main__":
    unittest.main()
