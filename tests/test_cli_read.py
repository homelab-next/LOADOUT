"""The read commands over the shipped examples and a made folder: answers, sections, filters, exits, text forms, hostile arguments."""
import json
import unittest

from .records import action, put
from .support import EXAMPLES, inproc, run, run_json, tmp


class Get(unittest.TestCase):
    def test_a_record_by_id_version_and_section(self):
        code, found, _ = inproc(["get", "action.remove-access-grant"])
        self.assertEqual((code, found["ok"], found["data"]["id"], found["data"]["state"]), (0, True, "action.remove-access-grant@1", "approved-stated"))
        self.assertEqual(found["trust"]["status"], "drafted")
        self.assertEqual(found["trust"]["line"], "status: drafted; state: approved-stated")
        _, found, _ = inproc(["get", "action.remove-access-grant@1", "--section", "prerequisites"])
        self.assertEqual(found["data"]["text"], "Two people have read the case and agree the grant is not needed.")

    def test_a_superseded_version_is_served_with_a_note(self):
        _, found, _ = inproc(["get", "action.notify-owner@1"])
        self.assertEqual(found["data"]["state"], "superseded")
        self.assertTrue(any(n.startswith("superseded:") for n in found["notes"]))
        self.assertIn({"id": "action.notify-owner@2", "kind": "action", "word": "superseded-by"}, found["data"]["related"])

    def test_unknown_ids_and_sections(self):
        code, found, _ = inproc(["get", "action.nope"])
        self.assertEqual((code, found["ok"], found["error"]["code"]), (2, False, "unknown-id"))
        code, found, _ = inproc(["get", "action.remove-access-grant", "--section", "nope"])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-section"))
        code, found, _ = inproc(["get", "action.add-case-note@9"])
        self.assertEqual(code, 2)
        self.assertIn("action.add-case-note@1", found["error"]["nearest"])

    def test_a_hostile_id_is_not_echoed(self):
        for ident in ("x" * 300, "a b", "‮evil", "../../etc/passwd", "a\nb"):
            code, found, _ = inproc(["get", ident])
            self.assertEqual(code, 2)
            if len(ident) > 3:
                self.assertNotIn(ident, json.dumps(found))
            self.assertTrue(found["error"]["message"].isprintable())

    def test_a_decision(self):
        code, found, _ = inproc(["get", "DEC-0001"])
        self.assertEqual((code, found["data"]["kind"], found["data"]["standing"]), (0, "decision", "superseded"))
        _, found, _ = inproc(["get", "DEC-0020"])
        self.assertEqual(found["data"]["standing"], "counts")

    def test_the_knowledge_body_is_on_get_only(self):
        _, found, _ = inproc(["get", "know.alert-fatigue", "--section", "body"])
        self.assertIn("Sort first by what the alert says", found["data"]["text"])
        _, kit, _ = inproc(["kit", "--role", "role.triage-analyst"])
        self.assertNotIn("Sort first", json.dumps(kit))
        _, found, _ = inproc(["list", "--query", "alert"])
        self.assertNotIn("Sort first", json.dumps(found))

    def test_as_of_flags_and_the_note_without_it(self):
        _, found, _ = inproc(["get", "action.remove-access-grant"])
        self.assertTrue(any("not checked" in n for n in found["notes"]))
        _, found, _ = inproc(["get", "action.remove-access-grant", "--as-of", "2026-12-01"])
        self.assertEqual(found["data"]["flags"], ["review-due", "lapsed"])
        self.assertEqual(found["data"]["state"], "approved-stated")
        code, found, _ = inproc(["get", "action.remove-access-grant", "--as-of", "2026-13-01"])
        self.assertEqual((code, found["error"]["code"]), (2, "bad-input"))

    def test_a_private_flag_follows_the_data_folder(self):
        self.assertFalse(inproc(["get", "action.collect-evidence"])[1]["private"])
        root = put(tmp(self), action())
        self.assertTrue(inproc(["get", "action.look", "--data", root])[1]["private"])


class List(unittest.TestCase):
    def test_filters(self):
        _, found, _ = inproc(["list", "--kind", "action"])
        self.assertEqual({r["kind"] for r in found["data"]["items"]}, {"action"})
        self.assertEqual(found["data"]["total"], 9)
        _, found, _ = inproc(["list", "--status", "rejected-stated"])
        self.assertEqual(sorted(r["id"] for r in found["data"]["items"] if r["kind"] != "decision"),
                         ["action.bulk-close-tickets@1", "action.mystery-step@1"])
        _, found, _ = inproc(["list", "--status", "skeleton"])
        self.assertEqual([r["id"] for r in found["data"]["items"]], ["util.empty@1"])
        _, found, _ = inproc(["list", "--kind", "decision"])
        self.assertEqual(found["data"]["total"], 132)
        _, found, _ = inproc(["list", "--query", "weekend spring"])
        self.assertEqual([r["id"] for r in found["data"]["items"]], ["mem.weekend-rota@1"])
        self.assertEqual(found["data"]["items"][0]["matched"], ["spring", "weekend"])

    def test_a_filter_that_is_not_a_word_is_exit_2(self):
        for argv in (["list", "--kind", "gadgets"], ["list", "--status", "approved"], ["list", "--limit", "0"],
                     ["list", "--limit", "x"], ["list", "--limit", "201"], ["list", "--query", "***"]):
            code, found, _ = inproc(argv)
            self.assertEqual((code, found["error"]["code"]), (2, "bad-input"), argv)

    def test_a_limit_is_a_counted_cut(self):
        code, found, _ = inproc(["list", "--limit", "5"])
        self.assertEqual((len(found["data"]["items"]), found["data"]["more"], found["cut"]), (5, found["data"]["total"] - 5, True))

    def test_rows_hold_a_trust_word_and_a_state(self):
        _, found, _ = inproc(["list"])
        for row in found["data"]["items"]:
            self.assertIn(row["status"], ("skeleton", "drafted"))
            self.assertIn(row["state"], ("draft", "approved-stated", "rejected-stated", "superseded", None))


class Gaps(unittest.TestCase):
    def test_records_with_gaps(self):
        code, found, _ = inproc(["gaps", "--as-of", "2026-12-01"])
        self.assertEqual(code, 0)
        ids = {r["id"] for r in found["data"]["items"]}
        self.assertIn("loop.triage-cycle@1", ids)
        self.assertNotIn("action.notify-owner@1", ids)       # superseded: no gap is worth stating
        row = next(r for r in found["data"]["items"] if r["id"] == "loop.triage-cycle@1")
        self.assertIn("step use an action nobody wrote names action action.not-yet-written but no action record is stored", row["gaps"])

    def test_a_list_of_gaps_alone_is_exit_0(self):
        from .records import record
        root = put(tmp(self), record("action", "action.look", title="Look"))
        code, found, _ = inproc(["gaps", "--data", root])
        self.assertEqual((code, found["data"]["total"]), (0, 1))
        self.assertTrue(found["data"]["items"][0]["gaps"][0].startswith("action.look: "))

    def test_without_as_of_the_dates_are_not_checked(self):
        _, found, _ = inproc(["gaps"])
        self.assertTrue(any("were not checked" in n for n in found["notes"]))


class Others(unittest.TestCase):
    def test_hash(self):
        code, found, _ = inproc(["hash", "action.collect-evidence"])
        d = found["data"]
        self.assertEqual((code, d["id"], d["state"]), (0, "action.collect-evidence@1", "approved-stated"))
        record = json.loads((EXAMPLES / "records" / "action.collect-evidence@1.json").read_text())
        self.assertEqual(d["content_hash"], record["content_hash"])
        self.assertEqual(inproc(["hash", "nope.x"])[0], 2)

    def test_action_effect(self):
        d = inproc(["action_effect", "action.mystery-step"])[1]["data"]
        self.assertEqual((d["action_effect"], d["gate"]), ("destructive", "two-person"))
        d = inproc(["action_effect", "action.add-case-note"])[1]["data"]
        self.assertEqual((d["action_effect"], d["gate"], d["reversible"], d["state"]), ("changes", "none", "true", "approved-stated"))
        code, found, _ = inproc(["action_effect", "persona.calm-triager"])
        self.assertEqual((found["data"]["action_effect"], code), ("destructive", 0))
        self.assertTrue(any("has no action_effect" in n for n in found["notes"]))
        self.assertEqual(inproc(["action_effect", "DEC-0001"])[0], 2)

    def test_a_stated_state_is_never_shown_without_saying_it_is_a_claim(self):
        claim = "stated: this decision is a claim written in a file, not an authenticated record"
        for argv in (["hash", "action.collect-evidence"], ["action_effect", "action.collect-evidence"],
                     ["get", "action.collect-evidence"], ["list", "--status", "approved-stated"], ["gaps"],
                     ["kit", "--role", "role.evidence-clerk"]):
            self.assertIn(claim, " ".join(inproc(argv)[1]["notes"]) , argv)

    def test_template_reads_no_data_folder_and_each_kind_round_trips_through_add(self):
        from loadoutlib.model import KINDS
        for kind in KINDS:
            code, found, _ = inproc(["template", kind, "--data", "/nonexistent-folder"])
            self.assertEqual(code, 0, kind)
            root, files = tmp(self), tmp(self)
            path = files / "t.toml"
            path.write_text(found["data"]["text"].replace(f'{KINDS[kind]}.<slug>', f"{KINDS[kind]}.filled"), encoding="utf-8")
            code, added, _ = inproc(["add", path, "--date", "2026-01-02", "--data", root])
            self.assertEqual((code, added["data"]["stored"]), (0, 1), (kind, added))
        code, found, _ = inproc(["template", "gadget"])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-id"))

    def test_catalogue_is_a_snapshot_other_libraries_can_read(self):
        code, out, _ = run(["catalogue", "--json"])
        found = json.loads(out)
        self.assertIn(code, (0, 3))
        ids = [i["id"] for i in found["items"]]
        self.assertIn("loop.triage-cycle@1", ids)
        self.assertIn("DEC-0001", ids)
        self.assertEqual(len(ids), len(set(ids)))
        item = next(i for i in found["items"] if i["id"] == "action.remove-access-grant@1")
        self.assertEqual(item["action_effect"], "destructive")
        from loadoutlib import snapshot
        w = tmp(self)
        (w / "c.json").write_text(out)
        self.assertIn("loop.triage-cycle@1", snapshot.read(str(w / "c.json")).ids)

    def test_text_forms(self):
        for argv in (["get", "loop.triage-cycle"], ["list"], ["gaps"], ["hash", "action.look"], ["action_effect", "action.mystery-step"],
                     ["kit", "--role", "role.triage-analyst"], ["describe"], ["template", "loop"], ["catalogue"], ["scenarios"]):
            code, out, err = run(argv)
            self.assertIn(code, (0, 2, 3), (argv, err))
            self.assertNotIn("Traceback", out + err)
            self.assertTrue(out or err)

    def test_a_command_line_that_cannot_be_read(self):
        for argv in (["nothing"], ["get"], ["list", "--nope"], ["kit"], [], ["get", "--json"]):
            code, found, err = run_json(argv)
            self.assertEqual((code, found["error"]["code"]), (2, "unknown-argument"), argv)
            self.assertNotIn("Traceback", err)

    def test_the_answers_hold_no_path_host_or_clock(self):
        for argv in (["get", "loop.triage-cycle"], ["list"], ["gaps"], ["kit", "--role", "role.triage-analyst"]):
            _, out, _ = run([*argv, "--json"], cwd="/")
            self.assertNotIn(str(EXAMPLES.parent.parent.parent), out)


if __name__ == "__main__":
    unittest.main()
