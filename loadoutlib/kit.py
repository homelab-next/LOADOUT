"""The kit (design 7): everything an agent in a role carries, printed as `loadout-kit/1`, and the gaps of any record.

The kit is a DESCRIPTION. LOADOUT runs nothing: the host reads the kit, decides, and may only be stricter. A record that is not
approved-stated is served and labelled `draft`. A memory and a persona never grant an action, an authority or a gate: nothing
here reads either for a permission. Every step's effective gate and automation mode come from `loadoutlib.rules` and from nothing
else: the strictest of the action's, the step's and the overlay's. Nothing is written, run or fetched.
"""

import re

from . import __version__, answer as view, snapshot, text
from .library import Refusal
from .model import (GAP, GROUP_KIT, GROUP_MEMBER_KINDS, GROUP_NOTE, GROUP_OF_ONE, HUB_NOTE, KIT, NOTES, NOT_YET, PERSONA_KIT, TOKEN,
                    hub_refusals)
from .rules import effective_gate, effective_mode, read_effect, read_gate, read_mode

LISTS = (("actions", "action"), ("loops", "loop"), ("skills", "skill"), ("tools", "tool"), ("knowledge", "knowledge"),
         ("memories", "memory"))
STANDARD_NOTE = ("a kit is a description: LOADOUT runs nothing, the host decides and may only be stricter; a memory or a persona "
                 "never grants an action, an authority or a gate")
STATED_NOTE = NOTES["stated"]
DOER_NOTE = HUB_NOTE
NOT_CHECKED = "review dates and authority limits were not checked: no --as-of date was given"
# the stored gap notes the kit states in its own, longer words (with the ID) instead
_COMPUTED = (GAP["points_at"], GAP["scope"])
_INCOMPLETE = re.compile(r"names no item of the |names [0-9]+ items of the |but no [a-z]+ record is stored|no action record defines")


def lookup(lib, ident, kind):
    """The record an ID names (the highest version, or `<id>@<version>`), if it is a record of that kind; else None."""
    found = lib.store.find(ident)
    return found if found is not None and found.kind == kind else None


def _id(value):
    return text.safe_id(value) if isinstance(value, str) else "an entry"


def computed_gaps(lib, record):
    """[(the gap as worded, whether it leaves the record incomplete)] of one record: what the records present say, so a record
    stored later closes a gap on the next read."""
    f, kind, out = record.fields, record.kind, []
    ident = record.id
    for note in f["gap_notes"]:
        if note in _COMPUTED or (note.startswith("step ") and note.endswith(" has no stop condition")):
            continue
        out.append((f"{ident}: {note}", bool(_INCOMPLETE.search(note))))
    if kind == "loop":
        for step in f["steps"]:
            name = step["name"]
            if step["action"] and lookup(lib, step["action"], "action") is None:
                out.append((f"step {name} names action {_id(step['action'])} but no action record is stored", True))
            elif not step["action"]:
                out.append((f"step {name} names no action", False))
            if step["sop"] and lookup(lib, step["sop"], "sop") is None:
                out.append((f"step {name} names sop {_id(step['sop'])} but no sop record is stored", True))
            if not step["stop_condition"]:
                out.append((f"step {name} has no stop condition", False))
    elif kind == "role":
        for key, word in LISTS:
            for entry in f[key]:
                if lookup(lib, entry, word) is None:
                    out.append((f"role {ident} names {word} {_id(entry)} but no {word} record is stored", True))
    elif kind == "skill":
        for key, word in (("tools", "tool"), ("knowledge", "knowledge")):
            for entry in f[key]:
                if lookup(lib, entry, word) is None:
                    out.append((f"skill {ident} names {word} {_id(entry)} but no {word} record is stored", True))
    elif kind == "persona":
        if f["role"] and lookup(lib, f["role"], "role") is None:
            out.append((f"persona {ident} names role {_id(f['role'])} but no role record is stored", True))
        for entry in f.get("knowledge", ()):
            if lookup(lib, entry, "knowledge") is None:
                out.append((f"persona {ident} names knowledge {_id(entry)} but no knowledge record is stored", True))
    elif kind == "group":
        for m in f["members"]:
            held = lib.store.find(m["ref"])
            if held is None:
                out.append((f"group {ident} names member {_id(m['ref'])}: {NOT_YET}", False))
            elif held.kind not in GROUP_MEMBER_KINDS:
                out.append((f"group {ident} names member {_id(m['ref'])}, which is a {held.kind} record, not a role or a persona", False))
        if len(f["members"]) == 1 and f["members"][0]["count"] == 1:
            out.append((f"group {ident}: {GROUP_OF_ONE}", False))
    elif kind == "tool" and not f["points_at"]:
        out.append((f"tool {ident} has no points_at", False))
    elif kind == "memory" and not f["scope"]:
        out.append((f"memory {ident} names no scope", False))
    if lib.as_of is not None:
        for flag in lib.derived.flags.get(record.rid, []):
            if flag == "review-due":
                out.append((f"{ident} is due for review (review_date {f['review_date']})", False))
            else:
                out.append((f"action {ident} has a lapsed authority (valid_until {f['valid_until']})", False))
    return out


def stale_gaps(lib, record, snaps):
    """[(the note, True)] where a checked reference of the record is stale against a snapshot supplied on this read."""
    word, said = snaps.staleness(record.fields)
    return [(f"{record.id}: {said}", True)] if word == "stale" else []


def _label(lib, record):
    return "approved-stated" if lib.derived.state[record.rid] == "approved-stated" else "draft"


def _row(lib, record, shown):
    return {"id": record.id, "version": record.version, "title": shown.line(record.fields["title"], f"the title of {record.id}"),
            "state": lib.derived.state[record.rid], "label": _label(lib, record), "private": record.private}


def _not_approved(lib, record):
    state = lib.derived.state[record.rid]
    if state == "approved-stated":
        return []
    return [(f"{record.kind} {record.id} is not approved-stated (state: {state})", False)]


def hub_keys(lib, step, shown, label):
    """The keys the hub reads, as the kit shows them, for a step that has them. A doer is a request: it names a role and a shape
    and nothing else, and the role is looked up only to say whether it is stored."""
    out = {}
    for key in ("id", "phase"):
        if key in step:
            out[key] = shown.line(step[key], label, 100)
    for key in ("hand_in", "needs_back", "next"):
        if key in step:
            out[key] = shown.lines(step[key], label, 200)
    if "arguments" in step:
        out["arguments"] = [shown.argument(a, label) for a in step["arguments"]]
    if "argument_files" in step:
        out["argument_files"] = {shown.argument(o, label): shown.line(r, label, 200) for o, r in step["argument_files"].items()}
    if "ask" in step:
        out["ask"] = {shown.line(k, label, 60): True for k in sorted(step["ask"])}
    if "doer" in step:
        role = step["doer"]["role"]
        found = bool(role) and (lookup(lib, role, "role") or (lookup(lib, "role." + role, "role") if "." not in role else None)) is not None
        out["doer"] = {"role": shown.line(role or "", label, 100) or None, "shape": step["doer"]["shape"], "role_found": found}
        if "group" in step["doer"]:
            group = step["doer"]["group"]
            out["doer"]["group"] = shown.line(group, label, 100)
            out["doer"]["group_found"] = lookup(lib, group, "group") is not None
    return out


def resolve_step(lib, loop, step, shown):
    """One step of a loop as the kit shows it, with its effective gate and mode (design 3.1, 4.1, 4.2, 4.3)."""
    overlay = lib.overlay
    action = lookup(lib, step["action"], "action") if step["action"] else None
    label = f"step {step['name']} of {loop.id}"
    row = {"name": shown.line(step["name"], label, 200), "action": step["action"] and shown.line(step["action"], label),
           "sop": step["sop"] and shown.line(step["sop"], label), "item": step["item"] and shown.line(step["item"], label),
           "inputs": shown.line(step["inputs"], label), "outputs": shown.line(step["outputs"], label),
           "waits_for": shown.line(step["waits_for"], label), "stop_condition": shown.line(step["stop_condition"], label),
           "own_gate": step["gate"], "requested_mode": read_mode(loop.fields["automation_mode"])}
    row.update(hub_keys(lib, step, shown, label))
    if action is None:
        # no action record, or none named: nothing says what this step does, so it is read as destructive and two-person
        row.update({"action_effect": "destructive", "action_gate": "two-person", "action_state": None,
                    "effective_gate": effective_gate("two-person", step["gate"], overlay.gates.get(step["action"] or "")),
                    "effective_mode": "manual", "action_found": False})
        return row
    approved = lib.derived.state[action.rid] == "approved-stated"
    over_gate = overlay.gate_for(action.id)
    over_mode = overlay.mode_for(loop.id, action.id)
    effect, gate = read_effect(action.fields["action_effect"]), read_gate(action.fields["gate"])
    row.update({"action_effect": effect, "action_gate": gate, "action_state": lib.derived.state[action.rid],
                "effective_gate": effective_gate(gate, step["gate"], over_gate),
                "effective_mode": effective_mode(loop.fields["automation_mode"], effect, approved, over_mode),
                "action_found": True, "overlay": over_gate is not None or over_mode is not None})
    return row


def _in_scope(memory, role, loops):
    scope = set(memory.fields["scope"])
    return bool(scope & ({role.id, role.rid} | {x.id for x in loops} | {x.rid for x in loops}))


def build(lib, role_id, loop_id=None, snaps=None):
    """(the kit document, whether it is served incomplete)."""
    snaps = snaps or snapshot.load([])
    if not isinstance(role_id, str) or not text.TOKEN.fullmatch(role_id):
        raise Refusal("bad-input", "role must be a plain token: letters, digits and . _ : @ - (at most 100)")
    role = lookup(lib, role_id, "role") or (lookup(lib, "role." + role_id, "role") if "." not in role_id else None)
    if role is None:
        near = [i for i in lib.nearest(role_id) if i.startswith("role.")]
        raise Refusal("unknown-id", f"unknown role {text.safe_id(role_id)}"
                      + (f"; nearest valid IDs: {', '.join(near)}" if near else ""), near)
    f = role.fields
    shown = view.Shown()
    gaps = []                         # [(the gap, incomplete)]
    kit = {"schema": KIT, "library": TOKEN, "version": __version__, "role": role.id}
    gaps += computed_gaps(lib, role) + _not_approved(lib, role) + stale_gaps(lib, role, snaps)
    included = [role]

    found = {}
    for key, word in LISTS:
        found[key] = sorted({r.id: r for r in (lookup(lib, e, word) for e in f[key]) if r is not None}.values(),
                            key=lambda r: r.id)
    # a role's skills bring their tools and knowledge, shown as granted through the skill (ruling R7)
    via = {"tools": {}, "knowledge": {}}
    for skill in found["skills"]:
        for key, word in (("tools", "tool"), ("knowledge", "knowledge")):
            for entry in skill.fields[key]:
                brought = lookup(lib, entry, word)
                if brought is not None:
                    via[key].setdefault(brought.id, set()).add(skill.id)
                    found[key] = sorted({**{r.id: r for r in found[key]}, brought.id: brought}.values(), key=lambda r: r.id)
    loops = found["loops"]
    if loop_id is not None:
        wanted = lookup(lib, loop_id, "loop") if isinstance(loop_id, str) else None
        if wanted is None:
            raise Refusal("unknown-id", f"unknown loop {text.safe_id(loop_id)}")
        if wanted.id not in {x.id for x in loops}:
            raise Refusal("unknown-id", f"role {role.id} does not name loop {wanted.id}")
        loops = [wanted]
        kit["loop"] = wanted.id
    role_actions = {r.id for r in found["actions"]}
    loop_rows, sop_ids, has_doer = [], {}, False
    for loop in loops:
        row = {**_row(lib, loop, shown), "trigger": shown.line(loop.fields["trigger"], f"trigger of {loop.id}"),
               "automation_mode": read_mode(loop.fields["automation_mode"]), "steps": []}
        orient, rules = view.loop_tables(shown, loop.fields, f"tables of {loop.id}")
        if orient is not None:
            row["orient"] = orient
        if rules is not None:
            row["rules"] = rules
        for step in loop.fields["steps"]:
            resolved = resolve_step(lib, loop, step, shown)
            row["steps"].append(resolved)
            for why in hub_refusals(step):
                gaps.append((f"step {resolved['name']} of loop {loop.id}: a hub will refuse this step: {why}", False))
            if "doer" in resolved:
                has_doer = True
                if resolved["doer"]["role"] and not resolved["doer"]["role_found"]:
                    gaps.append((f"step {resolved['name']} of loop {loop.id} names doer role {resolved['doer']['role']} "
                                 "but no role record is stored", True))
            action = lookup(lib, step["action"], "action") if step["action"] else None
            if step["action"] and action is None:
                gaps.append((f"role {role.id} uses action {_id(step['action'])} but no action record defines it", True))
            elif action is not None and action.id not in role_actions:
                gaps.append((f"role {role.id} does not name action {action.id} used by step {step['name']} "
                             f"of loop {loop.id}", False))
            sop = lookup(lib, step["sop"], "sop") if step["sop"] else None
            if sop is not None:
                sop_ids[sop.id] = sop
        loop_rows.append(row)
        included.append(loop)
        gaps += computed_gaps(lib, loop) + _not_approved(lib, loop) + stale_gaps(lib, loop, snaps)
    kit["loops"] = loop_rows

    sop_rows = []
    for sop in sorted(sop_ids.values(), key=lambda r: r.id):
        sop_rows.append({**_row(lib, sop, shown), "steps": [
            {"name": shown.line(s["name"], f"step of {sop.id}", 200), "text": shown.line(s["text"], f"step of {sop.id}"),
             "references": shown.lines(s["references"], f"references of {sop.id}")} for s in sop.fields["steps"]]})
        included.append(sop)
        gaps += computed_gaps(lib, sop) + _not_approved(lib, sop) + stale_gaps(lib, sop, snaps)
    kit["sops"] = sop_rows

    kit["actions"] = [{**_row(lib, a, shown), "action_effect": read_effect(a.fields["action_effect"]),
                       "gate": read_gate(a.fields["gate"]), "reversible": a.fields["reversible"],
                       "authority": shown.line(a.fields["authority"] or "", f"authority of {a.id}")} for a in found["actions"]]
    kit["skills"] = [{**_row(lib, s, shown), "needs": shown.line(s.fields["needs"], f"needs of {s.id}"),
                      "tools": shown.lines(s.fields["tools"], f"tools of {s.id}"),
                      "knowledge": shown.lines(s.fields["knowledge"], f"knowledge of {s.id}")} for s in found["skills"]]
    kit["tools"] = [{**_row(lib, t, shown), "action_effect": read_effect(t.fields["action_effect"]),
                     "points_at": shown.line(t.fields["points_at"] or "", f"points_at of {t.id}") or None,
                     "via_skills": sorted(via["tools"].get(t.id, ()))}
                    for t in found["tools"]]
    kit["knowledge"] = [{**_row(lib, k, shown), "body_sha256": k.fields["body_sha256"],
                         "via_skills": sorted(via["knowledge"].get(k.id, ()))} for k in found["knowledge"]]
    for group in ("actions", "skills", "tools", "knowledge"):
        for record in found[group]:
            included.append(record)
            gaps += computed_gaps(lib, record) + _not_approved(lib, record) + stale_gaps(lib, record, snaps)

    named_memories = {r.id: r for r in (lookup(lib, e, "memory") for e in f["memories"]) if r is not None}
    memory_rows = []
    memories = {r.id: r for r in lib.records() if r.kind == "memory" and lib.store.live(r.id) is r}
    for ident in sorted({*named_memories, *(i for i, m in memories.items() if _in_scope(m, role, loops))}):
        record = memories.get(ident) or named_memories[ident]
        if not record.fields["scope"]:
            gaps.append((f"memory {record.id} names no scope", False))
        elif not _in_scope(record, role, loops):
            gaps.append((f"role {role.id} names memory {record.id} but its scope does not include the role or a loop of the kit",
                         False))
        else:
            memory_rows.append({**_row(lib, record, shown), "memory_kind": shown.line(record.fields["memory_kind"], "memory_kind", 100),
                                "text": shown.line(record.fields["text"], f"text of {record.id}")})
            included.append(record)
            gaps += _not_approved(lib, record) + stale_gaps(lib, record, snaps)
    kit["memories"] = memory_rows

    persona_rows = []
    for persona in sorted((r for r in lib.records() if r.kind == "persona" and lib.store.live(r.id) is r
                           and r.fields["role"] in (role.id, role.rid)), key=lambda r: r.id):
        persona_rows.append({**_row(lib, persona, shown), "text": shown.line(persona.fields["text"], f"text of {persona.id}")})
        included.append(persona)
        gaps += _not_approved(lib, persona) + stale_gaps(lib, persona, snaps)
    kit["personas"] = persona_rows

    kit["holders"] = list(lib.overlay.holders.get(role.id, [])) if lib.overlay.used else []
    kit["as_of"] = lib.as_of
    ordered, incomplete = [], False
    seen = set()
    for said, bad in gaps:
        line = shown.line(said, "a gap", 1000)
        if line not in seen:
            seen.add(line)
            ordered.append(line)
        incomplete = incomplete or bad
    kit["gaps"] = ordered
    notes = [STANDARD_NOTE] + ([DOER_NOTE] if has_doer else []) + snaps.notes + lib.folder_notes() + lib.overlay.notes + shown.notes
    if any(r["state"] == "approved-stated" for key in ("loops", "sops", "actions", "skills", "tools", "knowledge", "memories", "personas")
           for r in kit[key]) or lib.derived.state[role.rid] == "approved-stated":
        notes.append(STATED_NOTE)
    if lib.as_of is None:
        notes.append(NOT_CHECKED)
    unknown = sum(1 for r in included if snaps.staleness(r.fields)[0] == "not-known")
    if unknown:
        notes.append(f"staleness not known for {unknown} checked {'record' if unknown == 1 else 'records'}: no catalogue snapshot "
                     "was supplied for the library, so none is shown as fresh")
    kit["notes"] = list(dict.fromkeys(notes))
    kit["cut"] = any(n.startswith("cut:") for n in kit["notes"])
    if kit["cut"]:
        kit["more"] = max(1, len([n for n in kit["notes"] if n.startswith("cut:")]))
    kit["private"] = lib.private or any(r.private for r in included)
    kit["complete"] = not incomplete
    return kit, incomplete or snaps.problem or lib.incomplete() or lib.overlay.problem or kit["cut"]


def build_persona(lib, persona_id, snaps=None):
    """(the persona kit document, whether it is served incomplete): the persona, with its text, and the knowledge records it names
    (the Markdown body is on request, as in a role kit). A persona grants nothing, and nothing here reads it for a permission."""
    snaps = snaps or snapshot.load([])
    if not isinstance(persona_id, str) or not text.TOKEN.fullmatch(persona_id):
        raise Refusal("bad-input", "persona must be a plain token: letters, digits and . _ : @ - (at most 100)")
    persona = lookup(lib, persona_id, "persona") or (lookup(lib, "persona." + persona_id, "persona") if "." not in persona_id else None)
    if persona is None:
        near = [i for i in lib.nearest(persona_id) if i.startswith("persona.")]
        raise Refusal("unknown-id", f"unknown persona {text.safe_id(persona_id)}"
                      + (f"; nearest valid IDs: {', '.join(near)}" if near else ""), near)
    f = persona.fields
    shown = view.Shown()
    gaps = computed_gaps(lib, persona) + _not_approved(lib, persona) + stale_gaps(lib, persona, snaps)
    kit = {"schema": PERSONA_KIT, "library": TOKEN, "version": __version__,
           "persona": {**_row(lib, persona, shown), "text": shown.line(f["text"], f"text of {persona.id}")}}
    included = [persona]
    rows = []
    for record in sorted({r.id: r for r in (lookup(lib, e, "knowledge") for e in f.get("knowledge", ())) if r is not None}.values(),
                         key=lambda r: r.id):
        rows.append({**_row(lib, record, shown), "body_sha256": record.fields["body_sha256"]})
        included.append(record)
        gaps += computed_gaps(lib, record) + _not_approved(lib, record) + stale_gaps(lib, record, snaps)
    kit["knowledge"] = rows
    incomplete, ordered, seen = False, [], set()
    for said, bad in gaps:
        line = shown.line(said, "a gap", 1000)
        if line not in seen:
            seen.add(line)
            ordered.append(line)
        incomplete = incomplete or bad
    kit["gaps"] = ordered
    kit["as_of"] = lib.as_of
    notes = [STANDARD_NOTE] + snaps.notes + lib.folder_notes() + lib.overlay.notes + shown.notes
    if lib.derived.state[persona.rid] == "approved-stated" or any(r["state"] == "approved-stated" for r in rows):
        notes.append(STATED_NOTE)
    if lib.as_of is None:
        notes.append(NOT_CHECKED)
    kit["notes"] = list(dict.fromkeys(notes))
    kit["cut"] = any(n.startswith("cut:") for n in kit["notes"])
    kit["private"] = lib.private or any(r.private for r in included)
    kit["complete"] = not incomplete
    return kit, incomplete or snaps.problem or lib.incomplete() or lib.overlay.problem or kit["cut"]


def _member(lib, group, entry, shown, snaps):
    """(the row of one member of a group, its gaps, the records it brings): the kit of a role, the text of a persona, or what is
    wrong with the ref; each text through `shown`."""
    ref = entry["ref"]
    label = f"member of {group.id}"
    row = {"ref": shown.line(ref, label, 100), "count": entry["count"], "why": shown.line(entry["why"], label),
           "lead": ref == group.fields["lead"], "held": False, "kind": None, "note": None, "kit": None, "persona": None}
    held = lib.store.find(ref)
    if held is None:
        row["note"] = NOT_YET
        return row, [(f"member {row['ref']}: {NOT_YET}", True)], [], False
    row.update(held=True, kind=held.kind)
    if held.kind == "role":
        kit, incomplete = build(lib, held.id, None, snaps)
        row["kit"] = kit
        return row, [], [], incomplete
    if held.kind == "persona":
        row["persona"] = {**_row(lib, held, shown), "text": shown.line(held.fields["text"], f"text of {held.id}")}
        if held.fields.get("knowledge"):
            kit, incomplete = build_persona(lib, held.id, snaps)
            row["kit"] = kit
            return row, [], [], incomplete
        return row, _not_approved(lib, held) + stale_gaps(lib, held, snaps), [held], False
    row["note"] = f"a {held.kind} record, not a role or a persona"
    return row, [(f"member {row['ref']} is a {held.kind} record, not a role or a persona", True)], [], False


def build_group(lib, group_id, snaps=None):
    """(the group kit document, whether it is served incomplete): the group, and under each member's ref the kit of that member where
    LOADOUT holds it. A group is a description: it grants nothing, and nothing here reads it for a permission."""
    snaps = snaps or snapshot.load([])
    if not isinstance(group_id, str) or not text.TOKEN.fullmatch(group_id):
        raise Refusal("bad-input", "group must be a plain token: letters, digits and . _ : @ - (at most 100)")
    group = lookup(lib, group_id, "group") or (lookup(lib, "group." + group_id, "group") if "." not in group_id else None)
    if group is None:
        near = [i for i in lib.nearest(group_id) if i.startswith("group.")]
        raise Refusal("unknown-id", f"unknown group {text.safe_id(group_id)}"
                      + (f"; nearest valid IDs: {', '.join(near)}" if near else ""), near)
    f = group.fields
    shown = view.Shown()
    gaps = [(g, False) for g, _ in computed_gaps(lib, group) if GROUP_OF_ONE in g]
    gaps += _not_approved(lib, group) + stale_gaps(lib, group, snaps)
    kit = {"schema": GROUP_KIT, "library": TOKEN, "version": __version__, "group": group.id,
           "title": shown.line(f["title"], f"the title of {group.id}"), "type": shown.line(f["type"], f"type of {group.id}", 60),
           "purpose": shown.line(f["purpose"], f"purpose of {group.id}"), "lead": f["lead"] and shown.line(f["lead"], f"lead of {group.id}", 100),
           "group_notes": shown.line(f["notes"] or "", f"notes of {group.id}") or None,
           "state": lib.derived.state[group.rid], "label": _label(lib, group)}
    included, rows, member_kits = [group], [], []
    incomplete = False
    for entry in f["members"]:
        row, said, brought, bad = _member(lib, group, entry, shown, snaps)
        rows.append(row)
        gaps += said
        incomplete = incomplete or bad or any(b for _, b in said)
        included += brought
        if row["kit"] is not None:
            member_kits.append(row["kit"])
    kit["members"] = rows
    ordered, seen = [], set()
    for said, _ in gaps:
        line = shown.line(said, "a gap", 1000)
        if line not in seen:
            seen.add(line)
            ordered.append(line)
    for member_kit in member_kits:
        for said in member_kit["gaps"]:
            line = f"member {member_kit.get('role') or member_kit['persona']['id']}: {said}"
            if line not in seen:
                seen.add(line)
                ordered.append(line)
    kit["gaps"] = ordered
    kit["as_of"] = lib.as_of
    notes = [GROUP_NOTE] + snaps.notes + lib.folder_notes() + lib.overlay.notes + shown.notes
    if lib.derived.state[group.rid] == "approved-stated":
        notes.append(STATED_NOTE)
    if lib.as_of is None:
        notes.append(NOT_CHECKED)
    kit["notes"] = list(dict.fromkeys(notes))
    kit["cut"] = any(n.startswith("cut:") for n in kit["notes"])
    kit["private"] = lib.private or any(r.private for r in included) or any(k["private"] for k in member_kits)
    kit["complete"] = not incomplete and all(k["complete"] for k in member_kits)
    return kit, (not kit["complete"]) or snaps.problem or lib.incomplete() or lib.overlay.problem or kit["cut"]
