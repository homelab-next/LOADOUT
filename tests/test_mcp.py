"""The read-only MCP server: six tools, none writes, none takes a person's name; bad input never crashes it."""
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from loadoutlib import mcp
from .records import action, put, record
from .support import REPO, tmp, write


def call(server, name, arguments=None, number=1):
    reply = server.answer(json.dumps({"jsonrpc": "2.0", "id": number, "method": "tools/call",
                                      "params": {"name": name, "arguments": arguments or {}}}).encode())
    return reply["result"] if "result" in reply else reply


class Tools(unittest.TestCase):
    def test_the_six_tools_are_read_only_and_closed(self):
        names = {t["name"] for t in mcp.TOOL_LIST}
        self.assertEqual(names, {"loadout_describe", "loadout_get", "loadout_list", "loadout_find", "loadout_gaps", "loadout_kit"})
        for t in mcp.TOOL_LIST:
            self.assertEqual(t["annotations"], {"readOnlyHint": True, "openWorldHint": False})
            self.assertIs(t["inputSchema"]["additionalProperties"], False)

    def test_no_tool_records_anything_or_takes_a_name_or_a_folder(self):
        banned = {"by", "name", "person", "reason", "decision", "data", "context", "folder", "path", "date", "approve", "reject"}
        for t in mcp.TOOL_LIST:
            self.assertFalse(banned & set(t["inputSchema"]["properties"]), t["name"])
            self.assertFalse({"add", "approve", "reject", "write"} & set(t["name"].split("_")))

    def test_each_tool_answers(self):
        server = mcp.Server()
        for name, args, expect in (("loadout_describe", {}, "library-describe/1"),
                                   ("loadout_get", {"id": "loop.triage-cycle"}, "library-answer/1"),
                                   ("loadout_list", {"kind": "action", "status": "approved-stated"}, "library-answer/1"),
                                   ("loadout_find", {"query": "queue"}, "library-answer/1"),
                                   ("loadout_gaps", {"as_of": "2026-12-01"}, "library-answer/1"),
                                   ("loadout_kit", {"role": "role.evidence-clerk"}, "loadout-kit/1")):
            r = call(server, name, args)
            self.assertIs(r["isError"], False, name)
            self.assertEqual(r["structuredContent"]["schema"], expect)
            self.assertTrue(r["content"][0]["text"])

    def test_the_kit_through_mcp_is_the_kit_of_the_command(self):
        from .support import inproc
        a = call(mcp.Server(), "loadout_kit", {"role": "role.triage-analyst", "as_of": "2026-12-01"})["structuredContent"]
        b = inproc(["kit", "--role", "role.triage-analyst", "--as-of", "2026-12-01"])[1]
        self.assertEqual(a, b)

    def test_a_refusal_is_an_error_result_not_a_crash(self):
        server = mcp.Server()
        for name, args in (("loadout_get", {"id": "nope.x"}), ("loadout_get", {}), ("loadout_kit", {"role": "role.nope"}),
                           ("loadout_list", {"limit": 0}), ("loadout_list", {"limit": "5"}), ("loadout_gaps", {"as_of": "x"}),
                           ("loadout_get", {"id": "a", "extra": 1}), ("loadout_find", {"query": 5}), ("loadout_get", {"id": ""}),
                           ("loadout_get", {"id": "x" * 500})):
            r = call(server, name, args)
            self.assertIs(r["isError"], True, (name, args))
            self.assertFalse(r["structuredContent"]["ok"])

    def test_protocol_errors(self):
        server = mcp.Server()
        for line in (b"not json", b"[]", b'{"jsonrpc": "1.0"}', b'{"jsonrpc":"2.0","id":1,"method":"nope"}',
                     b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"nope"}}',
                     b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":[]}', b"\xff\xfe"):
            reply = server.answer(line)
            self.assertIn("error", reply, line)
        self.assertIsNone(server.answer(b'{"jsonrpc":"2.0","method":"notifications/initialized"}'))

    def test_the_rate_limit(self):
        now = [0.0]
        server = mcp.Server(clock=lambda: now[0])
        for _ in range(mcp.RATE):
            self.assertIs(call(server, "loadout_describe")["isError"], False)
        self.assertEqual(call(server, "loadout_describe")["structuredContent"]["error"]["code"], "rate-limited")
        now[0] = 61.0
        self.assertIs(call(server, "loadout_describe")["isError"], False)

    def test_text_is_capped_and_printable(self):
        server = mcp.Server()
        text = call(server, "loadout_get", {"id": "know.alert-fatigue"})["content"][0]["text"]
        self.assertLessEqual(len(text), mcp.TEXT_CAP * 200)
        self.assertEqual(mcp.clean("a\x00b‮c" * 3, 5), "a b c")

    def test_the_folder_comes_from_the_environment_and_the_server_never_writes(self):
        ctx, data = tmp(self), tmp(self)
        write(ctx / "loadout", "roles.toml", '[roles]\n"role.r" = ["Alex Example"]\n')
        put(data, record("role", "role.r", title="R", purpose="p"), action())
        before = sorted(str(p) for p in [*ctx.rglob("*"), *data.rglob("*")])
        with mock.patch.dict(os.environ, {"FAMILY_PRIVATE_DIR": str(ctx)}):
            server = mcp.Server(str(data))
            r = call(server, "loadout_kit", {"role": "role.r"})
            self.assertEqual(r["structuredContent"]["holders"], ["Alex Example"])
            self.assertIs(r["structuredContent"]["private"], True)
            call(server, "loadout_list")
        self.assertEqual(before, sorted(str(p) for p in [*ctx.rglob("*"), *data.rglob("*")]))

    def test_a_record_written_by_another_process_shows_at_once(self):
        data = tmp(self)
        server = mcp.Server(str(data))
        self.assertEqual(call(server, "loadout_list")["structuredContent"]["data"]["total"], 0)
        put(data, action())
        self.assertEqual(call(server, "loadout_list")["structuredContent"]["data"]["total"], 1)

    def test_a_fresh_process_speaks_only_the_protocol_on_stdout(self):
        sent = "".join(json.dumps(m) + "\n" for m in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "loadout_get", "arguments": {"id": "action.nope"}}}))
        done = subprocess.run([sys.executable, "-B", "-m", "loadoutlib.mcp"], input=(sent + "x\n\n").encode(), capture_output=True,
                              timeout=60, cwd=REPO, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO)})
        self.assertEqual(done.returncode, 0)
        lines = done.stdout.decode().splitlines()
        self.assertEqual(len(lines), 4)
        for line in lines:
            self.assertEqual(json.loads(line)["jsonrpc"], "2.0")

    def test_a_message_over_the_cap_is_refused_without_a_crash(self):
        big = io.BytesIO(b"x" * (mcp.MESSAGE_CAP + 10) + b"\n" + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode() + b"\n")
        out = io.BytesIO()
        mcp.serve_loop(mcp.Server(), big, out)
        replies = [json.loads(l) for l in out.getvalue().splitlines()]
        self.assertEqual(replies[0]["error"]["code"], mcp.INVALID_REQUEST)
        self.assertIn("tools", replies[1]["result"])


if __name__ == "__main__":
    unittest.main()
