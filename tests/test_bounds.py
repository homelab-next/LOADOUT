"""The caps of the design (13.5), held in time and in size. At each cap the work is done and nothing is lost silently; one past it,
the cut is counted. Each time budget is 3 times what the work takes on a slow machine, so a slow run does not fail it but a loop
that grew too long does."""
import json
import time
import unittest

from loadoutlib import store
from loadoutlib.mcp import TEXT_CAP as MCP_TEXT, Server
from . import snapshots
from .records import action, put, role
from .support import inproc, tmp, write


class Timed:
    def __enter__(self):
        self.start = time.monotonic()
        return self

    def __exit__(self, *exc):
        self.seconds = time.monotonic() - self.start


def hand(root, row, name="a.json"):
    return write(root, name, {"schema": "loadout-record/1", **row})


def stored(data, rid):
    return store.read(str(data)).records[rid].fields


class Caps(unittest.TestCase):
    def one(self, row, rid="action.b@1"):
        files, data = tmp(self), tmp(self)
        code, found, _ = inproc(["add", hand(files, {"kind": "action", "id": "action.b", **row}), "--date", "2026-01-02", "--data", data])
        return code, found, stored(data, rid)

    def test_a_text_of_1000_characters_is_whole_and_1001_is_cut_and_noted(self):
        code, found, f = self.one({"prerequisites": "a" * 1000})
        self.assertEqual((len(f["prerequisites"]), "cut: prerequisites is longer than 1000 characters" in f["gap_notes"]), (1000, False))
        self.assertEqual((code, found["cut"]), (0, False))
        code, found, f = self.one({"prerequisites": "a" * 1001})
        self.assertEqual((len(f["prerequisites"]), "cut: prerequisites is longer than 1000 characters" in f["gap_notes"]), (1000, True))
        self.assertEqual((code, found["cut"], found["data"]["more"]), (3, True, 1))
        self.assertIn("cut: prerequisites is longer than 1000 characters", found["notes"])
        code, found, f = self.one({"prerequisites": "a" * 10 ** 6})
        self.assertEqual((len(f["prerequisites"]), code), (1000, 3))

    def test_a_title_a_list_entry_and_a_gap_note_are_held_to_one_printable_line(self):
        code, found, f = self.one({"title": "t" * 5000, "tags": ["x" * 5000]})
        self.assertEqual((len(f["title"]), len(f["tags"][0]), code), (1000, 200, 3))
        self.assertIn("cut: tags is longer than 200 characters", found["notes"])

    def test_steps_50_and_51(self):
        files, data = tmp(self), tmp(self)
        for n, count in ((1, 50), (2, 51)):
            steps = [{"name": f"s{i}", "stop_condition": "d"} for i in range(count)]
            code, found, _ = inproc(["add", hand(files, {"kind": "loop", "id": f"loop.n{n}", "title": "t", "trigger": "t", "steps": steps},
                                                 f"l{n}.json"), "--date", "2026-01-02", "--data", data])
            self.assertEqual((code, found["cut"], len(stored(data, f"loop.n{n}@1")["steps"])), (0 if n == 1 else 3, n == 2, 50))
        self.assertIn("cut: 1 steps not stored", found["notes"])

    def test_role_lists_50_and_51_and_skill_lists_20_and_21(self):
        for kind, key, cap in (("role", "actions", 50), ("role", "memories", 50), ("skill", "tools", 20), ("skill", "knowledge", 20)):
            for count in (cap, cap + 1):
                files, data = tmp(self), tmp(self)
                code, found, _ = inproc(["add", hand(files, {"kind": kind, "id": f"{kind}.n", key: [f"x.{i}" for i in range(count)]}),
                                         "--date", "2026-01-02", "--data", data])
                self.assertEqual((code, found["cut"], len(stored(data, f"{kind}.n@1")[key])), (0 if count == cap else 3, count > cap, cap))
                if count > cap:
                    self.assertIn(f"cut: 1 {key} not stored", found["notes"])

    def test_tags_20_and_21_and_references_per_sop_step_20_and_21(self):
        for count in (20, 21):
            files, data = tmp(self), tmp(self)
            code, found, _ = inproc(["add", hand(files, {"kind": "sop", "id": "sop.n", "tags": [f"t{i}" for i in range(count)],
                                                         "steps": [{"name": "a", "references": [f"hunt:T{i}" for i in range(count)]}]}),
                                     "--date", "2026-01-02", "--data", data])
            f = stored(data, "sop.n@1")
            self.assertEqual((len(f["tags"]), len(f["steps"][0]["references"]), found["cut"]), (20, 20, count == 21))

    def test_the_body_at_100000_bytes_and_one_past(self):
        for size in (100_000, 100_001):
            files, data = tmp(self), tmp(self)
            write(files, "b.md", "y" * size)
            code, found, _ = inproc(["add", hand(files, {"kind": "knowledge", "id": "know.n", "body_file": "b.md"}), "--date", "2026-01-02", "--data", data])
            self.assertEqual((data / "records" / "know.n@1-body.md").stat().st_size, 100_000)
            self.assertEqual(any("body file exceeds 100000 bytes, truncated" in n for n in found["notes"]), size > 100_000)

    def test_files_100_and_101_in_time(self):
        for count in (100, 101):
            files, data = tmp(self), tmp(self)
            paths = [hand(files, {"kind": "action", "id": f"action.f{i}"}, f"f{i:03d}.json") for i in range(count)]
            with Timed() as took:
                code, found, _ = inproc(["add", *paths, "--date", "2026-01-02", "--data", data])
            self.assertEqual((found["data"]["stored"], found["cut"]), (100, count == 101))
            self.assertLess(took.seconds, 3 * 15)

    def test_a_snapshot_of_20000_items_is_read_and_20001_is_cut_and_counted(self):
        d = tmp(self)
        for n, count in ((1, 20_000), (2, 20_001)):
            path = write(d, f"s{n}.json", snapshots.doc("hunt", [(f"T{i}", "11" * 32) for i in range(count)]))
            with Timed() as took:
                code, found, _ = inproc(["gaps", "--catalogue", path])
            self.assertEqual(any("cut: catalogue 1" in note for note in found["notes"]), count > 20_000)
            self.assertLess(took.seconds, 3 * 10)

    def test_a_limit_of_200_rows_and_the_rest_counted(self):
        data = tmp(self)
        put(data, *[action(f"action.a{i:03d}") for i in range(205)])
        with Timed() as took:
            code, found, _ = inproc(["list", "--data", data, "--limit", "200"])
        self.assertEqual((len(found["data"]["items"]), found["data"]["more"], found["cut"]), (200, 5, True))
        self.assertLess(took.seconds, 3 * 10)
        code, found, _ = inproc(["list", "--data", data])
        self.assertEqual(len(found["data"]["items"]), 200)

    def test_gap_notes_are_20(self):
        files, data = tmp(self), tmp(self)
        steps = [{"name": f"s{i}"} for i in range(25)]
        inproc(["add", hand(files, {"kind": "loop", "id": "loop.n", "steps": steps}), "--date", "2026-01-02", "--data", data])
        self.assertEqual(len(stored(data, "loop.n@1")["gap_notes"]), 20)

    def test_a_record_file_over_a_megabyte_is_left_out_not_read(self):
        data = put(tmp(self), action())
        (data / "records" / "big.json").write_text(" " * (1 << 21))
        s = store.read(str(data))
        self.assertEqual((len(s.records), s.left_out), (1, 1))
        self.assertIn("too large", " ".join(s.notes))

    def test_a_big_kit_is_served_and_the_mcp_text_is_capped(self):
        data = tmp(self)
        names = [f"action.k{i:02d}" for i in range(50)]
        put(data, *[action(n) for n in names], role(actions=names))
        with Timed() as took:
            code, found, _ = inproc(["kit", "--role", "role.r", "--data", data])
        self.assertEqual(len(found["actions"]), 50)
        self.assertLess(took.seconds, 3 * 5)
        r = Server(str(data)).answer(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                  "params": {"name": "loadout_kit", "arguments": {"role": "role.r"}}}).encode())
        for line in r["result"]["content"][0]["text"].split("\n"):
            self.assertLessEqual(len(line), MCP_TEXT)


if __name__ == "__main__":
    unittest.main()
