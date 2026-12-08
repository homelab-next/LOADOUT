"""A seeded fuzz of hostile and merely odd input driven through add, approve, reject and kit (and the reads).

For every seed, in a temporary folder: never a traceback, never an internal fault, never exit 1 for honest or merely odd input (the
design's own refusals are not driven), every answer holds the envelope of the contract, the stored folder reads back with no note,
the states shown equal those of `tests/oracle.py` (written again from the raw files), the kit's effective gate is never weaker and
its mode never more automatic than the two tables allow, the same files in another order store the same bytes, and the same read
gives the same bytes. LOADOUT_FUZZ=N sets how many seeds (default 60), LOADOUT_FUZZ_START=K the first.
"""
import collections
import json
import os
import random
import sys
import unittest

from loadoutlib import scenarios, store
from . import oracle
from .randomrec import KIND_LIST, Generator, toml_of
from .support import CATALOGUES, inproc, release, tmp, write

SEEDS = int(os.environ.get("LOADOUT_FUZZ", "60"))
START = int(os.environ.get("LOADOUT_FUZZ_START", "0"))
SHARES = collections.Counter()
CHECKED = collections.Counter()
SNAPS = ["--catalogue", str(CATALOGUES / "hunt-example.json"), "--catalogue", str(CATALOGUES / "harden-example.json"),
         "--catalogue", str(CATALOGUES / "scripts-example.json")]


def bytes_of(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class Run:
    def __init__(self, seed):
        self.seed, self.gen = seed, Generator(seed)
        self.rng = self.gen.rng

    def go(self, argv, ok=(0, 3)):
        code, document, err = inproc(argv)
        SHARES[code] += 1
        said = f"seed {self.seed}: {' '.join(map(str, argv[:4]))}"
        assert "Traceback" not in err, f"{said}: a traceback\n{err}"
        if document.get("schema") == "library-answer/1" and not document["ok"]:
            assert document["error"]["code"] != "internal", f"{said}: internal fault\n{err}"
        found = scenarios.envelope_problems(document)
        assert not found, f"{said}: {found}"
        assert code in ok, f"{said}: exit {code} not in {ok}: {str(document)[:500]}"
        return code, document

    def make(self, files_dir, count):
        """Write `count` hand-ins of random kinds; returns [(path, kind, id as written or None)]."""
        pool = {k: [] for k in KIND_LIST}
        out = []
        for n in range(count):
            kind = self.rng.choice(KIND_LIST)
            row = self.gen.record(kind, pool)
            ident = row.get("id") if isinstance(row.get("id"), str) else None
            if ident and row.get("kind") == kind:
                pool[kind].append(ident)
            name = f"f{n:02d}"
            body = None
            if kind == "knowledge":
                write(files_dir, "body.md", self.gen.body())
            text = toml_of(row) if self.rng.random() < 0.3 else None
            path = write(files_dir, name + (".toml" if text else ".json"), text if text else row)
            out.append(path)
        if self.rng.random() < 0.85:
            for n, row in enumerate(self.gen.scaffold()):
                out.append(write(files_dir, f"s{n:02d}.json", row))
        if self.rng.random() < 0.2:
            out.append(write(files_dir, "zz-broken.json", self.rng.choice(["{nope", "[]", '{"schema": "x/1"}', b"\xff\xfe", ""])))
        return out

    def check_oracle(self, root, as_of):
        records, decisions = oracle.load(root)
        want = oracle.states(records, decisions)
        code, listed = self.go(["list", "--data", root, "--limit", "200", *(["--as-of", as_of] if as_of else [])])
        shown = {r["id"]: r["state"] for r in listed["data"]["items"] if r["kind"] != "decision"}
        for rid, state in want.items():
            if rid in shown:
                assert shown[rid] == state, f"seed {self.seed}: {rid} is shown {shown[rid]}, the oracle derives {state}"
        return records, want

    def check_kits(self, root, records, want):
        for rid, doc in records.items():
            if doc["kind"] != "role":
                continue
            as_of = self.rng.choice([None, "2026-06-01", "2020-01-01"])
            argv = ["kit", "--role", doc["id"], "--data", root, *(["--as-of", as_of] if as_of else []), *SNAPS[:2 * self.rng.randint(0, 3)]]
            code, kit = self.go(argv, ok=(0, 3))
            if kit.get("schema") != "loadout-kit/1":
                continue                       # a role that is not the live one is refused as unknown: not driven
            _, again = self.go(argv, ok=(0, 3))
            assert json.dumps(kit, sort_keys=True) == json.dumps(again, sort_keys=True), f"seed {self.seed}: not the same bytes"
            for loop in kit["loops"]:
                ldoc = oracle.live(records, loop["id"])
                assert ldoc is not None
                requested = ldoc["automation_mode"]
                for shown, step in zip(loop["steps"], ldoc["steps"]):
                    adoc = oracle.live(records, step["action"]) if isinstance(step.get("action"), str) else None
                    if adoc is not None and adoc["kind"] != "action":
                        adoc = None
                    astate = want[f"{adoc['id']}@{adoc['version']}"] if adoc else None
                    gate, mode = oracle.step_rules(requested, adoc, astate, step.get("gate"))
                    assert oracle.GATE_RANK[shown["effective_gate"]] >= oracle.GATE_RANK[gate], \
                        f"seed {self.seed}: gate {shown['effective_gate']} is weaker than {gate}"
                    assert oracle.MODE_RANK[shown["effective_mode"]] <= oracle.MODE_RANK[mode], \
                        f"seed {self.seed}: mode {shown['effective_mode']} is more automatic than {mode}"
                    CHECKED["steps"] += 1
                    assert shown["effective_mode"] != "auto" or (adoc is not None and adoc["action_effect"] == "read-only")
                    if adoc is not None and adoc["action_effect"] == "destructive":
                        assert shown["effective_mode"] == "manual"
            for key in ("loops", "sops", "actions", "skills", "tools", "knowledge", "memories", "personas"):
                for row in kit[key]:
                    assert row["label"] in ("draft", "approved-stated")
                    assert (row["label"] == "approved-stated") == (row["state"] == "approved-stated")
            for line in kit["gaps"]:
                assert line.isprintable() and len(line) <= 1000

    def reads(self, root):
        rng = self.rng
        for argv in (["gaps"], ["gaps", "--as-of", "2026-06-01"], ["catalogue"], ["list", "--query", rng.choice(["read", "a", "x1", "weekly"])],
                     ["list", "--kind", rng.choice(KIND_LIST)], ["list", "--status", rng.choice(["draft", "approved-stated", "skeleton"])],
                     ["list", "--limit", "3"]):
            if argv[0] == "catalogue":
                code, document, err = inproc(argv)
                assert "Traceback" not in err and code in (0, 3), f"seed {self.seed}: {argv} {code}"
                SHARES[code] += 1
                continue
            self.go([*argv, "--data", root, *SNAPS[:2 * rng.randint(0, 3)]])
        listed = self.go(["list", "--data", root, "--limit", "200"])[1]["data"]["items"]
        for row in rng.sample(listed, min(4, len(listed))):
            self.go(["get", row["id"], "--data", root])
            if row["kind"] != "decision":
                self.go(["hash", row["id"], "--data", root])
                self.go(["action_effect", row["id"], "--data", root])
                self.go(["get", row["id"], "--section", rng.choice(["body", "summary", "gaps", "steps"]), "--data", root], ok=(0, 2, 3))
        hostile = rng.choice(["a b", "x" * 300, "‮", "../x", "loop.", "DEC-9999", "", "action.nope"])
        self.go(["get", hostile, "--data", root], ok=(0, 2, 3))
        self.go(["kit", "--role", hostile, "--data", root], ok=(0, 2, 3))

    def run(self):
        work, files = tmp(), tmp()
        try:
            root = work / "data"
            root.mkdir()
            paths = self.make(files, self.rng.randint(3, 10))
            extra = SNAPS[:2 * self.rng.randint(0, 3)]
            code, found = self.go(["add", *paths, "--date", "2026-01-02", "--data", root, *extra], ok=(0, 2, 3, 1))
            if code == 1:        # every readable file named a record that was stored already or a cycle: a refusal of the design
                assert found["error"]["code"] == "rejected"
            # the folder reads back whole, whatever the hand-ins were
            s = store.read(str(root))
            assert s.notes == [], f"seed {self.seed}: the stored folder reads with notes: {s.notes[:3]}"
            # approve and reject the live records a person may decide on
            _, listed = self.go(["list", "--data", root, "--limit", "200"])
            targets = [r for r in listed["data"]["items"] if r["kind"] != "decision" and r["state"] in ("draft", "approved-stated", "rejected-stated")]
            targets.sort(key=lambda r: r["kind"] != "action")
            for row in self.rng.sample(targets[:6], min(len(targets), self.rng.randint(0, 5))):
                word = self.rng.choice(["approve", "reject"])
                argv = [word, row["id"], "--by", self.gen.text() if self.rng.random() < 0.5 else "A. Lead", "--date",
                        self.rng.choice(["2026-02-01", "2026-03-01", "2025-01-01"]), "--data", root]
                if word == "reject":
                    argv += ["--reason", self.gen.text() or "no"]
                code, document = self.go(argv, ok=(0, 1, 2, 3))
                if code == 1:
                    assert document["error"]["code"] == "rejected" and "superseded" in document["error"]["message"], document
                if code == 2:        # a --by or a --reason with no text, or one the command line reads as an option
                    assert document["error"]["code"] in ("bad-input", "unknown-argument"), document
            s = store.read(str(root))
            assert s.notes == [], f"seed {self.seed}: after decisions: {s.notes[:3]}"
            records, want = self.check_oracle(root, self.rng.choice([None, "2026-06-01"]))
            self.check_kits(root, records, want)
            self.reads(root)
            # the same hand-ins in the reverse order store the same bytes
            other = work / "other"
            other.mkdir()
            self.go(["add", *reversed(paths), "--date", "2026-01-02", "--data", other, *extra], ok=(0, 1, 2, 3))
            other_bytes = bytes_of(other)
            first = {k: v for k, v in bytes_of(root).items() if k.startswith("records/")}
            assert first == other_bytes, f"seed {self.seed}: the reverse order stored other bytes"
        finally:
            release(work)
            release(files)


class Fuzz(unittest.TestCase):
    def test_seeds(self):
        for seed in range(START, START + SEEDS):
            Run(seed).run()


def tearDownModule():
    if "LOADOUT_FUZZ" in os.environ:
        total = sum(SHARES.values())
        sys.stderr.write(f"\nfuzz: {SEEDS} seeds, {total} commands; exit shares: "
                         + ", ".join(f"{code}: {n * 100 / total:.1f}%" for code, n in sorted(SHARES.items()))
                         + f"; steps compared with the oracle: {CHECKED['steps']}\n")


if __name__ == "__main__":
    unittest.main()
