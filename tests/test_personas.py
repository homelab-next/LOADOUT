"""The 14 personas of the CASE workbench: the importer that writes them from markdown files with front matter, the shipped records it
makes, and the kit that prints the markdown a persona is loaded with. The source files are copied under tests/fixtures/personas
(from the CASE sample context), so no test reads CASE."""
import json
import subprocess
import sys
import unittest

from loadoutlib import personas, store
from .support import EXAMPLES, REPO, inproc, tmp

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
        self.assertEqual((len(names), names), (56, sorted(p.name for p in (b / "x").iterdir())))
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
        for kind, prefix in (("persona", "persona."), ("role", "role.persona-"), ("knowledge", "know.persona-")):
            self.assertEqual(sorted(r.id for r in rec.values() if r.id.startswith(prefix) and r.id != "persona.calm-triager"),
                             sorted(prefix + i for i in IDS))
            self.assertTrue(all(r.kind == kind for r in rec.values() if r.id.startswith(prefix) and r.id != "persona.calm-triager"))

    def test_a_persona_grants_nothing_and_none_of_the_fourteen_hits_k41(self):
        for ident in IDS:
            fields = self.store.live(f"persona.{ident}").fields
            self.assertEqual(fields["role"], f"role.persona-{ident}")
            role = self.store.live(f"role.persona-{ident}").fields
            self.assertEqual((role["actions"], role["loops"], role["tools"], role["memories"], role["skills"]), ([], [], [], [], []))
            self.assertEqual(role["knowledge"], [f"know.persona-{ident}"])
        out = tmp(self)
        personas.write(SOURCE, out / "x")
        for p in (out / "x").glob("*.json"):
            self.assertFalse({"gate", "actions", "authority", "tools", "loops"} & set(json.loads(p.read_text(encoding="utf-8")))
                             - ({"actions", "tools", "loops"} if p.name.startswith("role-") else set()), p.name)

    def test_the_kit_of_the_profile_role_lists_the_persona_and_prints_the_markdown_on_request(self):
        _, kit, _ = inproc(["kit", "--role", "role.persona-analyst"])
        self.assertEqual([k["id"] for k in kit["knowledge"]], ["know.persona-analyst"])
        self.assertEqual([p["id"] for p in kit["personas"]], ["persona.analyst"])
        self.assertNotIn("body", kit["knowledge"][0])
        _, kit, _ = inproc(["kit", "--role", "role.persona-analyst", "--bodies"])
        self.assertEqual("\n".join(kit["knowledge"][0]["body"]) + "\n", source_body("analyst").decode("utf-8"))

    def test_a_group_naming_a_persona_resolves(self):
        from .support import run
        data = tmp(self)
        code, _, err = run(["add", str(EXAMPLES.parent.parent / "data" / "inbox" / "persona-calm-triager.toml"), "--data", data])
        group = data / "group.json"
        group.write_text(json.dumps({"schema": "loadout-record/1", "kind": "group", "id": "group.pair", "title": "Pair", "type": "team",
                                     "purpose": "p", "members": [{"ref": "persona.analyst", "count": 1, "why": "writes findings"}]}),
                         encoding="utf-8")
        shown = tmp(self)
        # a group stored beside the shipped records: copy them
        import shutil
        shutil.copytree(EXAMPLES, shown / "d")
        code, out, err = run(["add", str(group), "--data", shown / "d", "--date", "2026-12-09"])
        self.assertEqual(code, 0, out + err)
        code, found, _ = inproc(["kit", "--group", "group.pair", "--data", str(shown / "d")])
        member = found["members"][0]
        self.assertEqual((member["ref"], member["held"], member["note"]), ("persona.analyst", True, None))
        self.assertIn("You are the analyst", member["persona"]["text"])


if __name__ == "__main__":
    unittest.main()
