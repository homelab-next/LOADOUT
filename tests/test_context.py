"""The private overlay (design 10): only loadout/ is read, only to add caution; an answer that used it is private."""
import json
import os
import unittest
from unittest import mock

from .records import action, decision, loop, put, record, role
from .support import CATALOGUES, inproc, run, tmp, write


def overlay(test, files):
    root = tmp(test)
    for name, body in files.items():
        write(root / "loadout", name, body)
    return root


def base(test):
    a, c = action("action.a", effect="changes", gate="none"), action("action.c")
    return put(tmp(test), a, c, loop("loop.l", [{"action": "action.a"}, {"action": "action.c"}], mode="auto"),
               role(actions=["action.a"], loops=["loop.l"]), decision(1, a))


class Overlay(unittest.TestCase):
    def kit(self, data, context=None, **env):
        argv = ["kit", "--role", "role.r", "--data", data] + (["--context", context] if context else [])
        with mock.patch.dict(os.environ, env):
            return inproc(argv)

    def test_nothing_is_read_without_a_private_folder_and_the_answer_is_public_for_the_examples(self):
        self.assertFalse(inproc(["get", "action.collect-evidence"])[1]["private"])

    def test_an_answer_that_read_the_overlay_is_private_and_the_environment_names_it_too(self):
        ctx = overlay(self, {"roles.toml": '[roles]\n"role.r" = ["Alex Example"]\n'})
        self.assertTrue(inproc(["get", "action.collect-evidence", "--context", ctx])[1]["private"])
        with mock.patch.dict(os.environ, {"FAMILY_PRIVATE_DIR": str(ctx)}):
            self.assertTrue(inproc(["get", "action.collect-evidence"])[1]["private"])
            self.assertEqual(inproc(["kit", "--role", "role.triage-analyst"])[1]["private"], True)

    def test_the_argument_wins_over_the_environment(self):
        good = overlay(self, {"roles.toml": '[roles]\n"role.r" = ["Alex Example"]\n'})
        other = overlay(self, {"roles.toml": '[roles]\n"role.r" = ["Someone Else"]\n'})
        _, found, _ = self.kit(base(self), str(good), FAMILY_PRIVATE_DIR=str(other))
        self.assertEqual(found["holders"], ["Alex Example"])

    def test_who_holds_a_role_is_shown_in_a_private_kit_only_and_grants_nothing(self):
        ctx = overlay(self, {"roles.toml": '[roles]\n"role.r" = ["Alex Example", "Sam Example", 5]\n'})
        data = base(self)
        _, with_ctx, _ = self.kit(data, str(ctx))
        _, without, _ = self.kit(data)
        self.assertEqual((with_ctx["holders"], without["holders"]), (["Alex Example", "Sam Example"], []))
        strip = lambda k: {x: y for x, y in k.items() if x not in ("holders", "private", "notes")}
        self.assertEqual(strip(with_ctx), strip(without))

    def test_a_gate_in_the_overlay_can_only_raise(self):
        data = base(self)
        ctx = overlay(self, {"gates.toml": '[gates]\n"action.a" = "two-person"\n"action.c" = "none"\n'})
        _, found, _ = self.kit(data, str(ctx))
        s = {x["name"]: x for x in found["loops"][0]["steps"]}
        self.assertEqual((s["s1"]["effective_gate"], s["s1"]["overlay"]), ("two-person", True))
        self.assertEqual(s["s2"]["effective_gate"], "none")
        ctx = overlay(self, {"gates.toml": '[gates]\n"action.a" = "approve"\n'})
        s = {x["name"]: x for x in self.kit(data, str(ctx))[1]["loops"][0]["steps"]}
        self.assertEqual(s["s1"]["effective_gate"], "approve")

    def test_an_overlay_gate_that_is_not_a_gate_is_read_as_two_person(self):
        for bad in ('"lax"', "5", "[1]", '""'):
            ctx = overlay(self, {"gates.toml": f'[gates]\n"action.c" = {bad}\n'})
            s = {x["name"]: x for x in self.kit(base(self), str(ctx))[1]["loops"][0]["steps"]}
            self.assertEqual(s["s2"]["effective_gate"], "two-person", bad)

    def test_a_mode_in_the_overlay_can_only_lower_autonomy(self):
        data = base(self)
        ctx = overlay(self, {"gates.toml": '[modes]\n"loop.l" = "manual"\n'})
        modes = [x["effective_mode"] for x in self.kit(data, str(ctx))[1]["loops"][0]["steps"]]
        self.assertEqual(modes, ["manual", "manual"])
        ctx = overlay(self, {"gates.toml": '[modes]\n"action.c" = "semi"\n"loop.l" = "auto"\n'})
        modes = [x["effective_mode"] for x in self.kit(data, str(ctx))[1]["loops"][0]["steps"]]
        self.assertEqual(modes, ["semi", "semi"])
        ctx = overlay(self, {"gates.toml": '[modes]\n"loop.l" = "turbo"\n'})
        self.assertEqual([x["effective_mode"] for x in self.kit(data, str(ctx))[1]["loops"][0]["steps"]], ["manual", "manual"])

    def test_private_records_are_merged_as_private_drafts(self):
        data = base(self)
        extra = record("memory", "mem.private", memory_kind="fact", scope=["role.r"], text="Local fact.")
        ctx = overlay(self, {"records/mem.private@1.json": extra})
        code, found, _ = self.kit(data, str(ctx))
        self.assertEqual([m["id"] for m in found["memories"]], ["mem.private"])
        self.assertEqual((found["memories"][0]["private"], found["memories"][0]["label"]), (True, "draft"))
        self.assertTrue(found["private"])
        _, got, _ = inproc(["get", "mem.private", "--context", ctx, "--data", data])
        self.assertTrue(got["private"])
        self.assertTrue(any("always a draft" in n for n in got["notes"]))
        _, without, _ = self.kit(data)
        self.assertEqual(without["memories"], [])

    def test_a_private_record_never_replaces_or_supersedes_a_record_of_the_data_folder(self):
        data = base(self)
        weaker = action("action.a", 2, effect="read-only", gate="none")
        weaker2 = action("action.c", 1, effect="read-only", gate="none", title="Replaced")
        ctx = overlay(self, {"records/action.a@2.json": weaker, "records/action.c@1.json": weaker2})
        code, found, _ = self.kit(data, str(ctx))
        s = {x["name"]: x for x in found["loops"][0]["steps"]}
        self.assertEqual(s["s1"]["action_state"], "approved-stated")
        _, got, _ = inproc(["get", "action.a", "--context", ctx, "--data", data])
        self.assertEqual(got["data"]["id"], "action.a@1")
        self.assertEqual(sum("the private record is not used" in n for n in got["notes"]), 2)

    def test_a_private_record_that_names_a_replaces_supersedes_nothing(self):
        data = base(self)
        sneaky = record("action", "action.z", title="Z", replaces="action.a@1")
        ctx = overlay(self, {"records/action.z@1.json": sneaky})
        _, got, _ = inproc(["get", "action.a", "--context", ctx, "--data", data])
        self.assertEqual(got["data"]["state"], "approved-stated")

    def test_a_decision_is_not_written_for_a_private_record(self):
        data = base(self)
        ctx = overlay(self, {"records/mem.p@1.json": record("memory", "mem.p", text="x")})
        code, found, _ = inproc(["approve", "mem.p", "--by", "A", "--date", "2026-02-01", "--data", data, "--context", ctx])
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))

    def test_the_overlays_catalogues_are_snapshots_and_the_command_line_wins(self):
        sop = record("sop", "sop.s", title="S", steps=[{"name": "a", "text": "t", "references": ["hunt:T1055"]}])
        sop["reference_checks"] = [{"ref": "hunt:T1055", "checked": True, "item_sha256": "0" * 64, "reason": None,
                                    "catalogue": {"library": "hunt", "version": "0.1.0", "content_sha256": "1" * 64}}]
        from loadoutlib.intake import seal
        seal(sop, None)
        data = put(tmp(self), sop)
        ctx = tmp(self)
        (ctx / "loadout" / "catalogues").mkdir(parents=True)
        (ctx / "loadout" / "catalogues" / "hunt.json").write_bytes((CATALOGUES / "hunt-example.json").read_bytes())
        code, found, _ = inproc(["get", "sop.s", "--data", data, "--context", ctx])
        self.assertEqual((code, found["data"]["staleness"]), (3, "stale"))
        from loadoutlib import canon
        mine = {"schema": "library-catalogue/1", "library": "hunt", "version": "0.2.0", "vocab": {},
                "items": [{"id": "T1055", "sha256": "0" * 64}]}
        mine["content_sha256"] = canon.sha256(mine)
        path = write(tmp(self), "mine.json", mine)
        code, found, _ = inproc(["get", "sop.s", "--data", data, "--context", ctx, "--catalogue", path])
        self.assertEqual((code, found["data"]["staleness"]), (0, "fresh"))

    def test_only_the_loadout_folder_is_read(self):
        ctx = tmp(self)
        write(ctx / "asq", "deciders.toml", 'deciders = ["x"]')
        write(ctx / "records", "mem.x@1.json", record("memory", "mem.x", text="x"))
        code, found, _ = inproc(["list", "--context", ctx])
        self.assertEqual(code, 3)
        self.assertTrue(any("has no loadout/ folder" in n for n in found["notes"]))
        self.assertNotIn("mem.x@1", json.dumps(found))

    def test_hostile_overlay_files_are_notes_not_faults(self):
        ctx = overlay(self, {"roles.toml": "not = [toml", "gates.toml": '[gates]\n"Bad Name" = "none"\n"action.x" = "approve"\n',
                             "catalogues/Bad.json": "{}", "catalogues/hunt.json": "nope"})
        code, found, err = inproc(["list", "--context", ctx])
        self.assertEqual(code, 3)
        self.assertNotIn("Traceback", err)
        for want in ("loadout/roles.toml cannot be read as TOML", "is not a record id", "is not <token>.json", "catalogues/hunt.json"):
            self.assertTrue(any(want in n for n in found["notes"]), want)

    def test_a_link_is_never_followed(self):
        ctx = tmp(self)
        real = tmp(self)
        (real / "x").mkdir()
        (ctx / "loadout").symlink_to(real)
        code, found, _ = inproc(["list", "--context", ctx])
        self.assertTrue(any("has no loadout/ folder" in n for n in found["notes"]))
        ctx2 = tmp(self)
        (ctx2 / "loadout").mkdir()
        (ctx2 / "loadout" / "records").symlink_to(real)
        _, found, _ = inproc(["list", "--context", ctx2])
        self.assertTrue(any("loadout/records is not a folder" in n for n in found["notes"]))

    def test_a_missing_private_folder_is_a_note_and_exit_3(self):
        code, found, _ = inproc(["list", "--context", "/nonexistent-folder-for-a-test"])
        self.assertEqual(code, 3)
        self.assertTrue(found["private"])

    def test_the_overlay_never_sets_a_state(self):
        ctx = overlay(self, {"roles.toml": '[roles]\n"role.r" = []\n', "state.toml": 'state = "approved-stated"'})
        _, found, _ = inproc(["list", "--context", ctx, "--data", base(self)])
        self.assertNotIn("approved-stated", [r["state"] for r in found["data"]["items"] if r["id"].startswith("loop.")])

    def test_add_with_a_context_does_not_write_into_it(self):
        ctx = overlay(self, {"roles.toml": '[roles]\n"role.r" = []\n'})
        before = sorted(str(p) for p in ctx.rglob("*"))
        data, files = tmp(self), tmp(self)
        path = write(files, "a.json", {"schema": "loadout-record/1", "kind": "action", "id": "action.q"})
        inproc(["add", path, "--date", "2026-01-02", "--data", data, "--context", ctx])
        inproc(["approve", "action.q", "--by", "A", "--date", "2026-01-03", "--data", data, "--context", ctx])
        inproc(["kit", "--role", "role.r", "--data", data, "--context", ctx])
        self.assertEqual(before, sorted(str(p) for p in ctx.rglob("*")))


if __name__ == "__main__":
    unittest.main()
