"""An independent re-derivation of the state of every stored record, and of the effective gate and mode of every step of every loop,
from the raw files alone and the rule tables as the design prints them. It imports nothing of the package: the hash, the order of
the state table and the two caution tables are written again here."""
import hashlib
import json
from pathlib import Path

COMMON = ("schema", "id", "kind", "title", "version", "replaces", "tags", "defaults", "gap_notes", "created", "review_date",
          "reference_checks", "content_hash")
OWN = {"loop": ("trigger", "automation_mode", "steps"), "sop": ("steps",),
       "action": ("action_effect", "reversible", "gate", "authority", "prerequisites", "valid_until"),
       "role": ("purpose", "actions", "loops", "skills", "tools", "knowledge", "memories", "framework_ref"),
       "persona": ("text", "role"), "skill": ("needs", "tools", "knowledge"),
       "knowledge": ("body_file", "body_sha256", "source", "date"), "objective": ("statement", "goals_ref"),
       "utility": ("description", "format", "check_routine"), "tool": ("interface", "action_effect", "prerequisites", "points_at"),
       "memory": ("memory_kind", "scope", "source", "date", "text"),
       "group": ("purpose", "type", "members", "lead", "notes"), "unknown": ()}
GATE_RANK = {"none": 0, "approve": 1, "two-person": 2}
MODE_RANK = {"manual": 0, "semi": 1, "auto": 2}


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def load(root):
    records, decisions = {}, {}
    for path in sorted(Path(root, "records").glob("*.json")) if Path(root, "records").is_dir() else []:
        doc = json.loads(path.read_text(encoding="utf-8"))
        records[f"{doc['id']}@{doc['version']}"] = doc
    for path in sorted(Path(root, "decisions").glob("*.json")) if Path(root, "decisions").is_dir() else []:
        doc = json.loads(path.read_text(encoding="utf-8"))
        decisions[doc["id"]] = doc
    return records, decisions


def states(records, decisions):
    """{rid: state} by the table of design 6.1."""
    superseded = set()
    for rid, doc in records.items():
        for other, odoc in records.items():
            if odoc["id"] == doc["id"] and odoc["version"] < doc["version"]:
                superseded.add(other)
        named = doc.get("replaces")
        if isinstance(named, str):
            if "@" in named:
                if named in records and named != rid:
                    superseded.add(named)
            else:
                for other, odoc in records.items():
                    if odoc["id"] == named and not (odoc["id"] == doc["id"] and odoc["version"] >= doc["version"]):
                        superseded.add(other)
    best = {}
    for did, d in decisions.items():
        rid = f"{d['target']}@{d['target_version']}"
        doc = records.get(rid)
        if doc is None or rid in superseded or d["decision"] not in ("approve", "reject"):
            continue
        known = COMMON + OWN[doc["kind"]]
        if d["target_sha256"] != sha({k: doc[k] for k in known if k in doc}):
            continue
        key = (d["date"], int(did[4:]))
        if rid not in best or key > best[rid][0]:
            best[rid] = (key, d["decision"])
    out = {}
    for rid in records:
        out[rid] = "superseded" if rid in superseded else (
            {"approve": "approved-stated", "reject": "rejected-stated"}[best[rid][1]] if rid in best else "draft")
    return out


def live(records, ident):
    found = [doc for doc in records.values() if doc["id"] == ident]
    return max(found, key=lambda d: d["version"]) if found else None


def step_rules(loop_mode, action, action_state, step_gate, overlay_gate=None):
    """(effective gate, effective mode) by the tables of design 4.1 and 4.2 as corrected in docs/decisions.md. `action` is the
    stored action record or None."""
    if action is None:
        effect, gate = "destructive", "two-person"
    else:
        effect = action["action_effect"] if action["action_effect"] in ("read-only", "changes", "destructive") else "destructive"
        gate = action["gate"] if action["gate"] in GATE_RANK else "two-person"
    gates = [gate] + [g for g in (step_gate, overlay_gate) if g is not None]
    top = max((g if g in GATE_RANK else "two-person" for g in gates), key=GATE_RANK.get)
    mode = loop_mode if loop_mode in MODE_RANK else "manual"
    approved = action is not None and action_state == "approved-stated"
    if mode == "manual":
        result = "manual"
    elif effect == "read-only":
        result = mode
    elif effect == "changes":
        result = "semi" if approved else "manual"
    else:
        result = "manual"
    if MODE_RANK[result] > MODE_RANK[mode]:
        result = mode
    return top, result
