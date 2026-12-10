"""The 14 personas of the CASE workbench: the importer that writes them from markdown files with front matter, the shipped records it
makes (a persona and a knowledge record each, no role), and `loadout kit --persona`, which prints the markdown a persona is loaded with. The source files are copied under tests/fixtures/personas
(from the CASE sample context), so no test reads CASE."""
import json
import shutil
import subprocess
import sys
import unittest

from loadoutlib import personas, store
from .support import EXAMPLES, REPO, inproc, run, tmp

SOURCE = REPO / "tests" / "fixtures" / "personas"
IDS = ["adversary", "analyst", "assistant", "composer", "evaluator", "loop-builder", "orchestrator", "osint-analyst", "planner",
       "proposer", "publisher", "reflector", "researcher", "reviewer"]


def source_body(ident):
    raw = (SOURCE / f"{ident}.md").read_bytes()
    return raw.split(b"\n---\n", 1)[1]


class Importer(unittest.TestCase):
    def test_fourteen_sources_with_only_the_keys_kind_id_and_title(self):
        files = sorted(p for p in SOURCE.glob("*.md"))
        self.assertEqual([p.stem for p in files], IDS)
        for p in files:
            front = p.read_bytes().split(b"\n---\n", 1)[0].decode().split("\n")
            self.assertEqual([line.split(":")[0] for line in front[1:]], ["kind", "id", "title"])

    def test_the_same_input_gives_the_same_bytes_and_the_markdown_is_the_source_after_its_front_matter(self):
        a, b = tmp(self), tmp(self)
        self.assertEqual(personas.write(SOURCE, a / "x"), 14)
        personas.write(SOURCE, b / "x")
        names = sorted(p.name for p in (a / "x").iterdir())
        self.assertEqual((len(names), names), (42, sorted(p.name for p in (b / "x").iterdir())))
        for name in names:
            self.assertEqual((a / "x" / name).read_bytes(), (b / "x" / name).read_bytes())
        for ident in IDS:
            self.assertEqual((a / "x" / f"persona-{ident}.md").read_bytes(), source_body(ident))

    def test_the_command_writes_and_refuses_a_folder_that_is_not_empty(self):
        out = tmp(self)
        env = {"PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1"}
        cmd = [sys.executable, "-m", "loadoutlib.personas", str(SOURCE), str(out / "n")]
        done = subprocess.run(cmd, capture_output=True, text=True, env=env)
        self.assertEqual((done.returncode, done.stdout.strip().split(" into")[0]), (0, "wrote 14 personas"))
        self.assertEqual(subprocess.run(cmd, capture_output=True, text=True, env=env).returncode, 1)

    def test_a_file_that_does_not_fit_is_refused_naming_it_and_nothing_is_dropped_silently(self):
        src = tmp(self)
        good = (SOURCE / "analyst.md").read_bytes()
        for what, data in (("no front matter", b"You are x.\n"), ("another key", good.replace(b"title:", b"grants: x\ntitle:", 1)),
                           ("another kind", good.replace(b"kind: persona", b"kind: role")),
                           ("no markdown", b"---\nkind: persona\nid: x\ntitle: X\n---\n\n")):
            (src / "x.md").write_bytes(data)
            with self.subTest(what), self.assertRaises(personas.PersonaError) as caught:
                personas.handins(src)
            self.assertIn("x.md", str(caught.exception))
        (src / "x.md").write_bytes(good.replace(b"title:", b"grants: x\ntitle:", 1))
        with self.assertRaises(personas.PersonaError) as caught:
            personas.handins(src)
        self.assertIn("grants", str(caught.exception))


class Shipped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = store.read(str(EXAMPLES))

    def test_the_shipped_records_are_the_importer_s_hand_ins_stored_and_nothing_else(self):
        for ident in IDS:
            shipped = EXAMPLES / "records" / f"know.persona-{ident}@1-body.md"
            self.assertEqual(shipped.read_bytes(), source_body(ident), ident)
        rec = self.store.records
        self.assertEqual(sorted(r.id for r in rec.values() if r.id.startswith("persona.") and r.id != "persona.calm-triager"),
                         sorted("persona." + i for i in IDS))
        self.assertEqual(sorted(r.id for r in rec.values() if r.id.startswith("know.persona-")),
                         sorted("know.persona-" + i for i in IDS))
        self.assertEqual([r.id for r in rec.values() if r.id.startswith("role.persona-")], [])    # no role is made for a persona

    def test_a_persona_names_its_knowledge_and_grants_nothing(self):
        for ident in IDS:
            fields = self.store.live(f"persona.{ident}").fields
            self.assertEqual((fields["knowledge"], fields["role"]), ([f"know.persona-{ident}"], None))
        out = tmp(self)
        personas.write(SOURCE, out / "x")
        for p in (out / "x").glob("persona-*.json"):
            self.assertFalse({"gate", "actions", "authority", "tools", "loops"} & set(json.loads(p.read_text(encoding="utf-8"))), p.name)

    def test_a_persona_without_knowledge_reads_hashes_and_prints_as_before(self):
        fields = self.store.live("persona.calm-triager").fields
        self.assertNotIn("knowledge", fields)
        shipped = json.loads((EXAMPLES / "records" / "persona.calm-triager@1.json").read_text(encoding="utf-8"))
        self.assertNotIn("knowledge", shipped)
        self.assertEqual(shipped["content_hash"], "c2c1093dd3398e2b37b66e466b94b792e74d7d4b7c066b3b8b4334597d64a4a5")
        _, got, _ = inproc(["get", "persona.calm-triager"])
        self.assertNotIn("equipment", json.dumps(got))

    def test_the_persona_kit_lists_the_persona_and_prints_the_markdown_on_request(self):
        code, kit, _ = inproc(["kit", "--persona", "persona.analyst"])
        self.assertEqual(kit["schema"], "loadout-persona-kit/1")
        self.assertEqual(kit["persona"]["id"], "persona.analyst")
        self.assertEqual([k["id"] for k in kit["knowledge"]], ["know.persona-analyst"])
        self.assertNotIn("body", kit["knowledge"][0])
        _, kit, _ = inproc(["kit", "--persona", "persona.analyst", "--bodies"])
        self.assertEqual("\n".join(kit["knowledge"][0]["body"]) + "\n", source_body("analyst").decode("utf-8"))
        out = run(["kit", "--persona", "persona.analyst", "--bodies"])[1]
        self.assertIn("  | You are the analyst.", out)

    def test_role_group_and_persona_are_mutually_exclusive(self):
        for argv in (["--role", "role.triage-analyst", "--persona", "persona.analyst"],
                     ["--group", "group.incident-desk", "--persona", "persona.analyst"]):
            code, _, err = run(["kit", *argv])
            self.assertEqual(code, 2, err)

    def test_a_persona_that_names_no_knowledge_has_an_empty_kit_and_an_unknown_persona_is_refused(self):
        code, kit, _ = inproc(["kit", "--persona", "persona.calm-triager"])
        self.assertEqual((kit["knowledge"], kit["persona"]["id"]), ([], "persona.calm-triager"))
        code, found, _ = inproc(["kit", "--persona", "persona.nobody"])
        self.assertEqual((code, found["ok"]), (2, False))

    def test_a_group_naming_a_persona_shows_its_kit_and_with_bodies_its_markdown(self):
        data = tmp(self)
        shutil.copytree(EXAMPLES, data / "d")
        group = data / "group.json"
        group.write_text(json.dumps({"schema": "loadout-record/1", "kind": "group", "id": "group.pair", "title": "Pair", "type": "team",
                                     "purpose": "p", "members": [{"ref": "persona.analyst", "count": 1, "why": "writes findings"},
                                                                 {"ref": "persona.calm-triager", "count": 1, "why": "triage"}]}),
                         encoding="utf-8")
        code, out, err = run(["add", str(group), "--data", data / "d", "--date", "2026-12-09"])
        self.assertEqual(code, 0, out + err)
        _, found, _ = inproc(["kit", "--group", "group.pair", "--data", str(data / "d")])
        first, second = found["members"]
        self.assertEqual((first["ref"], first["held"], first["note"]), ("persona.analyst", True, None))
        self.assertEqual(first["kit"]["schema"], "loadout-persona-kit/1")
        self.assertIn("You are the analyst", first["persona"]["text"])
        self.assertIsNone(second["kit"])                       # a persona without knowledge shows as before
        _, found, _ = inproc(["kit", "--group", "group.pair", "--bodies", "--data", str(data / "d")])
        self.assertEqual("\n".join(found["members"][0]["kit"]["knowledge"][0]["body"]) + "\n", source_body("analyst").decode("utf-8"))

    def test_a_group_with_bodies_prints_the_markdown_of_every_member_that_has_some(self):
        _, found, _ = inproc(["kit", "--group", "group.incident-desk"])
        member = {m["ref"]: m for m in found["members"]}["role.nice-og-wrl-013"]
        self.assertNotIn("body", member["kit"]["knowledge"][0])
        _, found, _ = inproc(["kit", "--group", "group.incident-desk", "--bodies"])
        member = {m["ref"]: m for m in found["members"]}["role.nice-og-wrl-013"]
        self.assertTrue(member["kit"]["knowledge"][0]["body"][0].startswith("You work in the NICE Framework"))

    def test_a_persona_holding_a_grant_key_is_refused_by_k41_and_knowledge_is_not_one(self):
        data = tmp(self)
        shutil.copytree(EXAMPLES, data / "d")
        code, found, _ = inproc(["check", "--data", str(data / "d")])
        self.assertEqual(found["data"]["problems"], 0)         # knowledge on a persona is no grant
        path = data / "d" / "records" / "persona.analyst@1.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["gate"] = "none"
        path.write_text(json.dumps(record), encoding="utf-8")
        run_code, out, _ = run(["check", "--data", data / "d", "--json"])
        self.assertNotEqual(run_code, 0)
        self.assertIn("K41", out)
        self.assertIn("a persona holds `gate`", out)


if __name__ == "__main__":
    unittest.main()
