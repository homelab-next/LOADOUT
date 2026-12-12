"""The 42 NICE work roles: the pinned NIST file, the generator that writes them from that file alone, the shipped records it makes,
the group example that now resolves one of them, and the kit that prints the markdown a role is loaded with."""
import hashlib
import json
import unittest
from pathlib import Path

from loadoutlib import nice, state, store
from .test_personas import IDS as PERSONA_IDS
from .support import EXAMPLES, REPO, inproc, run, tmp

DATA = REPO / "loadoutlib" / "data" / "reference" / "nice"
SHA256 = "3ad1d9d7e0d6b32895cb569f86c3bc05af2937a68e96eab4d1c9b3d9fa6e575e"
NOT_MINE = ("role.nice-", "know.nice-", "know.persona-") + tuple(f"persona.{i}" for i in PERSONA_IDS)
EXISTING_RECORDS = 53          # what `loadout list` held before the NICE roles were added


class Source(unittest.TestCase):
    def test_the_nist_file_is_the_one_pinned_byte_for_byte(self):
        self.assertEqual(hashlib.sha256((DATA / "v2-2-0_nf_components.json").read_bytes()).hexdigest(), SHA256)
        self.assertIn(SHA256, (DATA / "README.md").read_text(encoding="utf-8"))

    def test_five_categories_and_forty_two_work_roles_of_version_2_2_0(self):
        raw = nice.load()
        version, roles = nice.roles(raw)
        self.assertEqual(version, "2.2.0")
        self.assertEqual(sum(e["element_type"] == "category" for e in raw["elements"]), 5)
        self.assertEqual(len(roles), 42)
        self.assertEqual(len({r["id"] for r in roles}), 42)
        self.assertTrue(all(r["task"] and r["knowledge"] and r["skill"] for r in roles))

    def test_the_readme_says_where_it_came_from_and_that_it_is_a_us_government_work(self):
        text = (DATA / "README.md").read_text(encoding="utf-8")
        for word in ("csrc.nist.gov/csrc/media/Projects/cprt/documents/nice/v2-2-0_nf_components.json", "2026-11-28", "2.2.0",
                     "work of the United States Government", "nist.gov/oism/copyrights", "5 categories, 42 work roles"):
            self.assertIn(word, text)


class Generator(unittest.TestCase):
    def test_the_same_input_gives_the_same_bytes_and_three_files_to_a_role(self):
        a, b = tmp(self), tmp(self)
        self.assertEqual(nice.write(a / "x"), 42)
        nice.write(b / "x")
        names = sorted(p.name for p in (a / "x").iterdir())
        self.assertEqual(len(names), 126)
        self.assertEqual(names, sorted(p.name for p in (b / "x").iterdir()))
        for name in names:
            self.assertEqual((a / "x" / name).read_bytes(), (b / "x" / name).read_bytes())

    def test_the_command_writes_the_files_and_refuses_a_folder_that_is_not_empty(self):
        out = tmp(self)
        import subprocess
        import sys
        env = {"PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1"}
        done = subprocess.run([sys.executable, "-m", "loadoutlib.nice", str(out / "n")], capture_output=True, text=True, env=env)
        self.assertEqual((done.returncode, done.stdout.strip().split(" into")[0]), (0, "wrote 42 roles"))
        again = subprocess.run([sys.executable, "-m", "loadoutlib.nice", str(out / "n")], capture_output=True, text=True, env=env)
        self.assertEqual(again.returncode, 1)

    def test_a_role_is_a_role_record_and_a_knowledge_record_that_holds_its_markdown(self):
        out = tmp(self)
        nice.write(out / "x")
        role = json.loads((out / "x" / "role-nice-og-wrl-013.json").read_text(encoding="utf-8"))
        self.assertEqual((role["kind"], role["id"], role["title"]), ("role", "role.nice-og-wrl-013", "Systems Authorization"))
        self.assertTrue(role["purpose"].startswith("Responsible for operating an information system"))
        self.assertEqual(role["knowledge"], ["know.nice-og-wrl-013"])
        for key in ("actions", "loops", "tools", "memories", "skills"):
            self.assertNotIn(key, role)             # a work role grants nothing
        know = json.loads((out / "x" / "know-nice-og-wrl-013.json").read_text(encoding="utf-8"))
        self.assertEqual((know["kind"], know["id"], know["body_file"]), ("knowledge", "know.nice-og-wrl-013", "nice-og-wrl-013.md"))
        body = (out / "x" / "nice-og-wrl-013.md").read_text(encoding="utf-8")
        self.assertTrue(body.startswith("You work in the NICE Framework v2.2.0 role OG-WRL-013, Systems Authorization. Responsible"))
        self.assertIn("\nTasks of the role:\n- T0495: Manage Accreditation Packages", body)
        self.assertIn("\nKnowledge the role draws on:\n- K0644: ", body)
        self.assertIn("\nSkills the role uses:\n- S", body)
        self.assertTrue(body.endswith("\n") and not body.endswith("\n\n"))

    def test_a_file_that_is_not_a_components_file_is_refused(self):
        out = tmp(self)
        (out / "bad.json").write_text('{"documents": []}', encoding="utf-8")
        with self.assertRaises(nice.NiceError):
            nice.load(out / "bad.json")


class Shipped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = store.read(str(EXAMPLES))

    def test_the_shipped_records_are_the_generator_s_hand_ins_stored_and_nothing_else(self):
        out = tmp(self)
        nice.write(out / "x")
        for name in sorted(p.name for p in (out / "x").glob("*.md")):
            shipped = EXAMPLES / "records" / ("know." + name[:-3] + "@1-body.md")
            self.assertEqual(shipped.read_bytes(), (out / "x" / name).read_bytes(), name)
        roles = [r for r in self.store.records.values() if r.id.startswith("role.nice-")]
        knows = [r for r in self.store.records.values() if r.id.startswith("know.nice-")]
        self.assertEqual((len(roles), len(knows)), (42, 42))
        self.assertTrue(all(r.fields["knowledge"] == ["know." + r.id[5:]] for r in roles))

    def test_the_list_gained_the_nice_and_persona_records_and_nothing_else(self):
        _, found, _ = inproc(["list", "--limit", "200"])
        self.assertEqual(found["data"]["total"], EXISTING_RECORDS + 84 + 28 + 112 + 20)  # +20: the rest of CASE's context
        # the 112 owner decisions (DEC-0021 to DEC-0132) are listed too; a page holds 200, so the rest is `more`
        self.assertEqual(found["data"]["more"], EXISTING_RECORDS + 84 + 28 + 112 + 20 - 200)
        _, found, _ = inproc(["list", "--kind", "decision"])
        self.assertEqual(found["data"]["total"], 20 + 112)

    def test_the_group_example_now_resolves_the_work_role_it_named(self):
        _, found, _ = inproc(["kit", "--group", "group.incident-desk"])
        member = {m["ref"]: m for m in found["members"]}["role.nice-og-wrl-013"]
        self.assertTrue(member["held"])
        self.assertIsNone(member["note"])
        self.assertEqual(member["kit"]["role"], "role.nice-og-wrl-013")
        self.assertFalse(any("not yet in this loadout" in g for g in found["gaps"]))

    def test_the_kit_of_a_work_role_names_its_markdown_and_prints_it_on_request(self):
        _, kit, _ = inproc(["kit", "--role", "role.nice-og-wrl-013"])
        self.assertEqual([k["id"] for k in kit["knowledge"]], ["know.nice-og-wrl-013"])
        self.assertNotIn("body", kit["knowledge"][0])
        self.assertEqual((kit["actions"], kit["loops"], kit["tools"]), ([], [], []))
        _, kit, _ = inproc(["kit", "--role", "role.nice-og-wrl-013", "--bodies"])
        body = kit["knowledge"][0]["body"]
        self.assertTrue(body[0].startswith("You work in the NICE Framework v2.2.0 role OG-WRL-013, Systems Authorization."))
        self.assertIn("- T0495: Manage Accreditation Packages (e.g., ISO/IEC 15026-2)", body)
        code, out, _ = run(["kit", "--role", "role.nice-og-wrl-013", "--bodies"])
        lines = out.splitlines()
        self.assertEqual(lines[0], "kit for role.nice-og-wrl-013")
        self.assertIn("knowledge know.nice-og-wrl-013  approved-stated", lines)
        self.assertIn("  | You work in the NICE Framework v2.2.0 role OG-WRL-013, Systems Authorization. Responsible for operating", out)

    def test_a_kit_without_the_flag_is_as_it_was(self):
        code, out, _ = run(["kit", "--role", "role.nice-og-wrl-013"])
        self.assertNotIn("  | ", out)

    def test_the_bodies_flag_of_a_role_that_holds_other_knowledge_prints_that_body(self):
        _, kit, _ = inproc(["kit", "--role", "role.triage-analyst", "--bodies"])
        row = [k for k in kit["knowledge"] if k["id"] == "know.alert-fatigue"][0]
        self.assertEqual(row["body"][0], "# Alert fatigue")

    def test_the_work_roles_pass_the_checker_and_are_approved_stated_by_the_owner_as_imported(self):
        derived = state.derive(self.store, "2026-12-01")
        mine = [r for r in self.store.records.values() if r.id.startswith(NOT_MINE)]
        self.assertEqual({derived.state[r.rid] for r in mine}, {"approved-stated"})
        code, found, _ = inproc(["check"])
        self.assertEqual(found["data"]["problems"], 0)


if __name__ == "__main__":
    unittest.main()
