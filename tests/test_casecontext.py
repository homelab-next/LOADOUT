"""The rest of CASE's agent context (rules, skills, procedures, a standard, profiles): the importer, the shipped drafts it makes, and
the refusals. The source files are copied under tests/fixtures/case-context, so no test reads CASE."""
import json
import subprocess
import sys
import unittest

from loadoutlib import casecontext, store
from .support import EXAMPLES, REPO, inproc, tmp

SOURCE = REPO / "tests" / "fixtures" / "case-context"
SKILLS = ["ask-the-person", "building-loops", "find-the-device", "sat-ach", "writing-guide"]
PROFILES = ["device-check", "improve", "investigation", "loop-builder", "triage", "unknown-device"]


def after_front(path):
    return path.read_bytes().split(b"\n---\n", 1)[1]


class Importer(unittest.TestCase):
    def test_the_same_input_gives_the_same_bytes_and_29_files(self):
        a, b = tmp(self), tmp(self)
        self.assertEqual(casecontext.write(SOURCE, a / "x"), 29)
        casecontext.write(SOURCE, b / "x")
        names = sorted(p.name for p in (a / "x").iterdir())
        self.assertEqual(names, sorted(p.name for p in (b / "x").iterdir()))
        for name in names:
            self.assertEqual((a / "x" / name).read_bytes(), (b / "x" / name).read_bytes())

    def test_a_body_is_the_source_after_its_front_matter_and_a_standard_is_the_whole_file(self):
        out = tmp(self)
        casecontext.write(SOURCE, out / "x")
        for s in SKILLS:
            self.assertEqual((out / "x" / f"skill-{s}.md").read_bytes(), after_front(SOURCE / "skills" / f"{s}.md"))
        for p in ("assemble", "research"):
            ident = {"assemble": "assemble-sop", "research": "research-sop"}[p]
            self.assertEqual((out / "x" / f"procedure-{ident}.md").read_bytes(), after_front(SOURCE / "procedures" / f"{p}.md"))
        self.assertEqual((out / "x" / "rules-base-rules.md").read_bytes(), after_front(SOURCE / "rules.md"))
        self.assertEqual((out / "x" / "standard-icd203.yaml").read_bytes(), (SOURCE / "standards" / "icd203.yaml").read_bytes())

    def test_the_command_writes_and_refuses_a_folder_that_is_not_empty(self):
        out = tmp(self)
        env = {"PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1"}
        cmd = [sys.executable, "-m", "loadoutlib.casecontext", str(SOURCE), str(out / "n")]
        done = subprocess.run(cmd, capture_output=True, text=True, env=env)
        self.assertEqual((done.returncode, done.stdout.startswith("wrote 29 files")), (0, True))
        self.assertEqual(subprocess.run(cmd, capture_output=True, text=True, env=env).returncode, 1)

    def test_what_does_not_fit_is_refused_naming_the_file_and_the_key(self):
        cases = {
            "skills/x.md": [("another key", b"---\nkind: skill\nid: x\ntitle: X\ngate: none\n---\nText\n", "gate"),
                            ("another kind", b"---\nkind: persona\nid: x\ntitle: X\n---\nText\n", "persona"),
                            ("no front matter", b"Text\n", "front matter")],
            "p-profile.yaml": [("another key", b"kind: profile\nid: x\ntitle: X\nrules: r\nactions: [a]\nstages:\n  s:\n    agent: a\n    persona: p\n    goal: g\n", "actions"),
                               ("a stage key", b"kind: profile\nid: x\ntitle: X\nrules: r\nstages:\n  s:\n    agent: a\n    persona: p\n    goal: g\n    gate: auto\n", "gate"),
                               ("no stages", b"kind: profile\nid: x\ntitle: X\nrules: r\n", "stages")]}
        for rel, tries in cases.items():
            for what, data, word in tries:
                src = tmp(self)
                path = src / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                with self.subTest(f"{rel} {what}"), self.assertRaises(casecontext.ContextError) as caught:
                    casecontext.handins(src)
                self.assertIn(path.name, str(caught.exception))
                self.assertIn(word, str(caught.exception))

    def test_every_source_file_has_only_the_known_keys(self):
        for p in list((SOURCE / "skills").glob("*.md")) + list((SOURCE / "procedures").glob("*.md")) + [SOURCE / "rules.md"]:
            front = p.read_bytes().split(b"\n---\n", 1)[0].decode().split("\n")
            self.assertEqual([line.split(":")[0] for line in front[1:]], ["kind", "id", "title"], p.name)


class Shipped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = store.read(str(EXAMPLES))

    def test_the_shipped_records_are_drafts_and_the_profiles_are_groups_that_grant_nothing(self):
        live = self.store.live
        ids = ["group.profile-" + p for p in PROFILES] + ["skill." + s for s in SKILLS] + ["know.skill-" + s for s in SKILLS] + [
            "know.procedure-assemble-sop", "know.procedure-research-sop", "know.rules-base-rules", "know.standard-icd203"]
        self.assertEqual(len(ids), 20)
        for ident in ids:
            self.assertIsNotNone(live(ident), ident)
        for ident in ids:
            code, got, _ = inproc(["get", ident])
            self.assertIn(code, (0, 3), ident)
            self.assertIn("draft", json.dumps(got), ident)
        for p in PROFILES:
            fields = live(f"group.profile-{p}").fields
            self.assertEqual(fields["type"], "profile")
            raw = json.loads((EXAMPLES / "records" / f"group.profile-{p}@1.json").read_text(encoding="utf-8"))
            self.assertFalse({"gate", "actions", "authority", "tools", "loops"} & set(raw))
            self.assertTrue(all(m["ref"].startswith("persona.") for m in fields["members"]))

    def test_the_shipped_bodies_are_the_sources(self):
        for s in SKILLS:
            self.assertEqual((EXAMPLES / "records" / f"know.skill-{s}@1-body.md").read_bytes(), after_front(SOURCE / "skills" / f"{s}.md"))
        self.assertEqual((EXAMPLES / "records" / "know.rules-base-rules@1-body.md").read_bytes(), after_front(SOURCE / "rules.md"))

    def test_a_profile_group_kit_shows_its_personas_and_a_skill_names_its_knowledge(self):
        code, kit, _ = inproc(["kit", "--group", "group.profile-device-check"])
        refs = [m["ref"] for m in kit["members"]]
        self.assertEqual(refs, ["persona.orchestrator", "persona.planner", "persona.researcher", "persona.analyst", "persona.publisher",
                                "persona.assistant"])
        self.assertEqual(self.store.live("skill.find-the-device").fields["knowledge"], ["know.skill-find-the-device"])
