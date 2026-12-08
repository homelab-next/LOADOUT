"""Records for tests that need a data folder of a given shape: made with the library's own reader and sealer, so a stored record is
exactly what `add` would have stored, and written straight into a folder (as a person's hand could)."""
import json
from pathlib import Path

from loadoutlib import intake, norm, store, text
from loadoutlib.canon import dumps, sha256
from loadoutlib.snapshot import Snapshots


def record(kind, ident, version=1, **fields):
    """The stored form of a record: what `add` makes of `fields` (a hand-in), with this ID and version."""
    row = {"schema": "loadout-record/1", "kind": kind, "id": ident, "version": version, **fields}
    f, _, body, _ = intake.make_record(row, Snapshots(), "2026-01-02", ".")
    return intake.seal(f, body)


def put(root, *records):
    """Write records (and decisions: tables with a `target`) into a data folder; returns the folder."""
    root = Path(root)
    for r in records:
        if r.get("schema") == "loadout-decision/1":
            name = f"decisions/{r['id']}.json"
        else:
            name = f"records/{r['id']}@{r['version']}.json"
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(dumps(r), encoding="utf-8")
    return root


def bind(r):
    """The hash a decision binds to: every key the schema defines, content_hash included."""
    return store.hashes(r["kind"], r)[1]


def decision(number, target, word="approve", date="2026-02-01", by="A. Lead", reason=None):
    return {"schema": "loadout-decision/1", "id": f"DEC-{number:04d}", "target": target["id"],
            "target_version": target["version"], "target_sha256": bind(target), "decision": word, "by": by, "date": date,
            "reason": reason if reason is not None else (None if word == "approve" else "No.")}


def action(ident="action.look", version=1, effect="read-only", gate="none", **kw):
    return record("action", ident, version, title=kw.pop("title", "An action"), action_effect=effect, gate=gate,
                  authority="role.lead", prerequisites="None.", **kw)


def loop(ident="loop.l", steps=(), mode="auto", version=1, **kw):
    return record("loop", ident, version, title="A loop", trigger="Now.", automation_mode=mode,
                  steps=[{"name": f"s{i}", "stop_condition": "Done.", **s} for i, s in enumerate(steps, 1)], **kw)


def role(ident="role.r", **lists):
    return record("role", ident, title="A role", purpose="Works.", **lists)
