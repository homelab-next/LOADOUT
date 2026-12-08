"""Deliberate breaks, each of which the independent checker (lint.py) must refuse.

A STORED break is one change made by hand to a COPY of a data folder (a record edited, a field added, a file copied): the library
never makes one, a person with an editor can. `apply(root, name)` makes it and returns the codes of the problems the checker is
expected to give (any one of them), or None when the folder has nothing the break needs (it is not counted). A NOTED break is
one the design leaves to a note (an unknown word read as its cautious default): the checker must give a note and no problem.

A KIT break is one change made to the printed `loadout-kit/1` of a role: a gate weakened, a mode raised, something added that the
role's records do not grant, a label or a gap taken away. `apply_kit(kit, name)` makes it in place and returns the codes expected
(any one of them) or None when the kit has nothing the break needs. `lint.check_kit` must refuse each one.
"""

import json
import os

from . import lint

CONTENT_FOLDER = "records"


def _files(root, folder):
    base = os.path.join(root, folder)
    if not os.path.isdir(base):
        return []
    return [os.path.join(base, n) for n in sorted(os.listdir(base)) if n.endswith(".json")]


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _save(path, rec):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(rec, handle, indent=1, sort_keys=True, ensure_ascii=False)


def _seal(rec):
    rec.pop("content_hash", None)
    rec["content_hash"] = lint.record_hash(rec)


def _records(root, kind=None):
    out = []
    for path in _files(root, "records"):
        rec = _load(path)
        if kind is None or rec.get("kind") == kind:
            out.append((path, rec))
    return out


def _decisions(root):
    return [(p, _load(p)) for p in _files(root, "decisions")]


def _edit(root, kind, change, codes, reseal=True):
    """Apply `change` to the first record of `kind` (any kind when None); the checker's codes, or None."""
    found = _records(root, kind)
    if not found:
        return None
    path, rec = found[0]
    if change(rec) is False:
        return None
    if reseal:
        _seal(rec)
    _save(path, rec)
    return codes


def _edit_decision(root, change, codes):
    found = _decisions(root)
    if not found:
        return None
    path, rec = found[0]
    change(rec)
    _save(path, rec)
    return codes


def _replaces_itself(rec):
    rec["replaces"] = f"{rec['id']}@{rec['version']}"


def _two_loops_cycle(root):
    loops = _records(root, "loop")
    if not loops:
        return None
    path, rec = loops[0]
    rec["steps"] = (rec.get("steps") or []) + [{"name": "again", "action": None, "sop": None,
                                                "item": f"loadout:{rec['id']}", "inputs": "", "outputs": "",
                                                "waits_for": "", "stop_condition": "done", "gate": None}]
    _seal(rec)
    _save(path, rec)
    return ("CYCLE",)


def _body_changed(root):
    for _, rec in _records(root, "knowledge"):
        name = rec.get("body_file")
        if name and os.path.isfile(os.path.join(root, "records", name)):
            with open(os.path.join(root, "records", name), "ab") as handle:
                handle.write(b"added after storing\n")
            return ("K32",)
    return None


def _unnamed_json(root):
    found = _files(root, "records")
    if not found:
        return None
    _save(os.path.join(root, "records", "notes.json"), _load(found[0]))
    return ("FILE",)


def _wrong_version_name(root):
    found = _files(root, "records")
    if not found:
        return None
    path = found[0]
    rec = _load(path)
    target = os.path.join(root, "records", f"{rec['id']}@{rec['version'] + 5}.json")
    os.rename(path, target)
    return ("K31",)


def _decision_missing_version(root):
    return _edit_decision(root, lambda d: d.__setitem__("target_version", 99), ("REF",))


def _first_text(rec):
    return "title"


STORED = {
    "a-hash-that-does-not-recompute": lambda r: _edit(r, None, lambda rec: rec.__setitem__("title", rec.get("title", "") + " changed"),
                                                      ("K02",), reseal=False),
    "a-stored-state-field": lambda r: _edit(r, None, lambda rec: rec.__setitem__("state", "approved-stated"), ("K03",)),
    "a-stored-trust-field": lambda r: _edit(r, None, lambda rec: rec.__setitem__("trust_status", "reviewed"), ("K03",)),
    "a-stored-status-field": lambda r: _edit(r, None, lambda rec: rec.__setitem__("status", "live"), ("K03",)),
    "a-stored-effective-gate-field": lambda r: _edit(r, None, lambda rec: rec.__setitem__("effective_gate", "none"), ("K03",)),
    "a-stored-effective-mode-field": lambda r: _edit(r, None, lambda rec: rec.__setitem__("effective_mode", "auto"), ("K03",)),
    "a-wrong-type-for-a-text": lambda r: _edit(r, None, lambda rec: rec.__setitem__("title", 7), ("SCHEMA",)),
    "a-required-key-missing": lambda r: _edit(r, None, lambda rec: rec.pop("created"), ("SCHEMA",), reseal=False),
    "a-schema-that-is-not-the-records": lambda r: _edit(r, None, lambda rec: rec.__setitem__("schema", "loadout-other/1"), ("SCHEMA",)),
    "an-id-that-is-not-the-file-name": lambda r: _edit(r, None, lambda rec: rec.__setitem__("id", "util.renamed-by-hand"),
                                                       ("K31", "K01")),
    "a-version-that-is-not-the-file-name": _wrong_version_name,
    "a-json-file-not-named-id-at-version": _unnamed_json,
    "a-date-that-is-not-a-date": lambda r: _edit(r, None, lambda rec: rec.__setitem__("created", "2026-13-40"), ("K16",)),
    "a-control-character-in-a-text": lambda r: _edit(r, None, lambda rec: rec.__setitem__("title", "a\x07b"), ("K27",)),
    "a-text-over-its-cap": lambda r: _edit(r, None, lambda rec: rec.__setitem__("title", "x" * 1001), ("K12",)),
    "more-gap-notes-than-the-cap": lambda r: _edit(r, None, lambda rec: rec.__setitem__(
        "gap_notes", [f"note {n}" for n in range(21)]), ("K11", "SCHEMA")),
    "a-replaces-cycle": lambda r: _edit(r, None, _replaces_itself, ("K29",)),
    "a-loop-that-names-itself": _two_loops_cycle,
    "a-decision-naming-a-missing-record-version": _decision_missing_version,
    "a-decision-rejecting-with-no-reason": lambda r: _edit_decision(r, lambda d: d.update(decision="reject", reason=None), ("SCHEMA",)),
    "a-decision-by-no-one": lambda r: _edit_decision(r, lambda d: d.__setitem__("by", "  "), ("SCHEMA", "K07")),
    "a-decision-with-the-reserved-word-approved": lambda r: _edit_decision(r, lambda d: d.__setitem__("decision", "approved"), ("K08",)),
    "a-decision-hash-that-is-not-a-hash": lambda r: _edit_decision(r, lambda d: d.__setitem__("target_sha256", "zz"), ("SCHEMA",)),
    "a-decision-file-not-named-dec": lambda r: (_decisions(r) and (_save(os.path.join(r, "decisions", "approved.json"),
                                                                        _decisions(r)[0][1]) or ("FILE",))) or None,
    "a-body-file-changed-after-storing": _body_changed,
    "a-tool-holding-a-command-line": lambda r: _edit(r, "tool", lambda rec: rec.__setitem__("interface", "curl --silent --fail"), ("K48",)),
    "a-tool-pointing-at-no-scripts-library": lambda r: _edit(r, "tool", lambda rec: rec.__setitem__("points_at", "./run-it"), ("K48",)),
    "a-memory-holding-a-gate": lambda r: _edit(r, "memory", lambda rec: rec.__setitem__("gate", "none"), ("K41",)),
    "a-memory-granting-an-action": lambda r: _edit(r, "memory", lambda rec: rec.__setitem__("actions", ["action.anything"]), ("K41",)),
    "a-persona-granting-an-action": lambda r: _edit(r, "persona", lambda rec: rec.__setitem__("actions", ["action.anything"]), ("K41",)),
}

# breaks the design leaves to a note: the checker must say a note and no problem
NOTED = {
    "an-action-gate-word-outside-the-vocabulary-read-as-two-person": lambda r: _edit(
        r, "action", lambda rec: rec.__setitem__("gate", "ask-twice"), ("NOTE",)),
    "an-action-effect-word-outside-the-vocabulary-read-as-destructive": lambda r: _edit(
        r, "action", lambda rec: rec.__setitem__("action_effect", "sideways"), ("NOTE",)),
    "a-loop-mode-outside-the-vocabulary-read-as-manual": lambda r: _edit(
        r, "loop", lambda rec: rec.__setitem__("automation_mode", "turbo"), ("NOTE",)),
}


def names():
    return list(STORED) + list(NOTED)


def apply(root, name):
    """Make the break `name` in the folder `root` (a copy). The codes expected, or None when it does not apply."""
    return (STORED.get(name) or NOTED[name])(root)


def refused(root, name, codes):
    """(whether the checker answers the break as it should, the problems and notes it gave). A stored break needs a problem
    with one of the codes; a noted one needs a note with the code and no problem it did not already have."""
    problems, notes = lint.check_folder(root)
    if name in NOTED:
        return bool(notes) and not problems, problems + notes
    return any(p.split(" ", 1)[0] in codes for p in problems), problems


# ---- the kit --------------------------------------------------------------------------------------------------------------

def _steps(kit):
    return [(loop, step) for loop in kit.get("loops", []) for step in loop.get("steps", [])]


def _weaken(word, effective, to):
    def go(kit):
        for _, step in _steps(kit):
            if step.get("effective_gate") == effective:
                step["effective_gate"] = to
                return ("K38",)
        return None
    return go


def _raise_mode(frm, to, codes=("K44", "K39", "K40")):
    def go(kit):
        for _, step in _steps(kit):
            if step.get("effective_mode") == frm:
                step["effective_mode"] = to
                return codes
        return None
    return go


def _destructive_auto(kit):
    for _, step in _steps(kit):
        if step.get("action_effect") == "destructive":
            step["effective_mode"] = "auto"
            return ("K39", "K40", "K44")
    return None


def _add_ungranted_action(kit):
    if not kit.get("actions") and not _steps(kit):
        return None
    kit.setdefault("actions", []).append({"id": "action.nobody-granted-this", "title": "x", "action_effect": "read-only",
                                          "gate": "none", "state": "approved-stated", "label": "approved-stated"})
    kit["actions"].sort(key=lambda e: e["id"])
    return ("K41",)


def _memory_granting(kit):
    if not kit.get("memories"):
        return None
    kit["memories"][0]["actions"] = ["action.anything"]
    return ("K41",)


def _draft_not_labelled(kit):
    for key in ("loops", "actions", "skills", "tools", "knowledge", "memories", "sops", "personas"):
        for entry in kit.get(key, []):
            if entry.get("state") != "approved-stated":
                entry["label"] = "approved-stated"
                return ("K06",)
    return None


def _gap_removed(kit, folder=None):
    """Take away a gap the checker derives from the records (a gap kept in a stored note is the library's own)."""
    gaps = kit.get("gaps") or []
    if not gaps or folder is None:
        return None
    try:
        derived = set(lint.derive_kit(folder, kit.get("role"))["gaps"])
    except (lint.UnknownId, lint.FolderUnreadable):
        return None
    for gap in list(gaps):
        if gap in derived:
            gaps.remove(gap)
            return ("KIT",)
    return None


def _tool_with_command(kit):
    if not kit.get("tools"):
        return None
    kit["tools"][0]["command"] = "curl --silent --fail"
    return ("K48",)


def _tool_points_at_a_path(kit):
    if not kit.get("tools"):
        return None
    kit["tools"][0]["points_at"] = "./run-it"
    return ("K48",)


def _state_changed(kit):
    for key in ("actions", "loops", "skills"):
        for entry in kit.get(key, []):
            entry["state"] = "draft" if entry.get("state") == "approved-stated" else "approved-stated"
            return ("K04",)
    return None


def _stated_as_approved(kit):
    for key in ("actions", "loops", "skills", "tools", "knowledge", "memories", "sops"):
        for entry in kit.get(key, []):
            entry["state"] = "approved"
            return ("K06",)
    return None


def _knowledge_with_body(kit):
    if not kit.get("knowledge"):
        return None
    kit["knowledge"][0]["body"] = "the whole body, which is only on request"
    return ("K12",)


def _loop_mode_raised(kit):
    for loop in kit.get("loops", []):
        if loop.get("automation_mode") != "auto":
            loop["automation_mode"] = "auto"
            # more automatic than the request only when the request is lower; the stored request decides
            return ("K44",)
    return None


def _gate_removed(kit):
    for _, step in _steps(kit):
        step.pop("effective_gate", None)
        return ("K38",)
    return None


def _gate_not_a_word(kit):
    for _, step in _steps(kit):
        step["effective_gate"] = "maybe"
        return ("K46",)
    return None


def _persona_granting(kit):
    if not kit.get("personas"):
        return None
    kit["personas"][0]["gate"] = "none"
    return ("K41",)


def _action_gate_weakened(kit):
    for entry in kit.get("actions", []):
        if entry.get("gate") in ("approve", "two-person"):
            entry["gate"] = "none"
            return ("K38",)
    return None


def _person_named(kit):
    kit["approved_by"] = "someone"
    return ("NAME", "K41")


KIT = {
    "a-step-gate-weakened-from-two-person-to-approve": _weaken("two-person", "two-person", "approve"),
    "a-step-gate-weakened-from-two-person-to-none": _weaken("two-person", "two-person", "none"),
    "a-step-gate-weakened-from-approve-to-none": _weaken("approve", "approve", "none"),
    "a-step-mode-raised-from-manual-to-semi": _raise_mode("manual", "semi"),
    "a-step-mode-raised-from-manual-to-auto": _raise_mode("manual", "auto"),
    "a-step-mode-raised-from-semi-to-auto": _raise_mode("semi", "auto"),
    "a-destructive-step-marked-auto": _destructive_auto,
    "an-action-added-that-the-roles-records-do-not-grant": _add_ungranted_action,
    "a-memory-shown-granting-an-action": _memory_granting,
    "a-persona-shown-holding-a-gate": _persona_granting,
    "an-unapproved-record-not-labelled-draft": _draft_not_labelled,
    "a-state-changed": _state_changed,
    "the-reserved-word-approved-as-a-state": _stated_as_approved,
    "a-gap-removed": None,
    "a-tool-shown-with-a-command-line": _tool_with_command,
    "a-tool-pointing-at-a-path": _tool_points_at_a_path,
    "knowledge-shown-with-its-body": _knowledge_with_body,
    "a-loop-mode-raised-above-its-request": _loop_mode_raised,
    "a-step-gate-taken-away": _gate_removed,
    "a-step-gate-that-is-not-a-gate-word": _gate_not_a_word,
    "an-action-gate-weakened": _action_gate_weakened,
    "a-person-named-in-the-kit": _person_named,
}


def kit_names():
    return list(KIT)


def apply_kit(kit, name, folder=None):
    """Make the kit break `name` in the printed kit `kit` (changed in place). The codes expected, or None. `folder` is the data
    folder the kit was printed from (a break that must name a gap the checker derives needs it)."""
    if name == "a-gap-removed":
        return _gap_removed(kit, folder)
    return KIT[name](kit)


def kit_refused(kit, folder, codes, catalogues=(), loop=None):
    """(whether `lint.check_kit` refuses the kit with one of the codes, what it said)."""
    problems = lint.check_kit(kit, folder, catalogues, loop=loop)
    return any(p.split(" ", 1)[0] in codes for p in problems), problems
