"""A clean data folder built by hand from the design, for the checker's tests. It calls no loadoutlib module: the hash rule
(family ruling 1) and the folding are stated again here, so it and the checker are two readings of the design.

    records()          -> a dict {"records": {"<id>@<n>": record}, "bodies": {name: text}, "decisions": {DEC id: record}}
                          that lints clean and holds every kind, every state and every row of both caution tables
    gappy()            -> the same plus records that make every gap of the kit and every unknown word
    write(folder, r)   -> stores it as the design's paths say
    tmp(test)          -> a new temporary folder, removed after the test: the ONLY way tests make one
    snapshots()        -> two library-catalogue/1 documents (hunt, clear)

Every name and address here is invented."""
import copy
import hashlib
import json
import os

from . import support


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha(value):
    return hashlib.sha256(canon(value).encode("utf-8")).hexdigest()


def tmp(test):
    """A temporary folder (a string): the suite's one helper, tests.support.tmp, which removes it by its exact path."""
    return str(support.tmp(test))


COMMON = ("schema", "id", "kind", "title", "version", "replaces", "tags", "defaults", "gap_notes", "created",
          "content_hash")
PREFIX = {"loop": "loop", "sop": "sop", "action": "action", "role": "role", "persona": "persona", "skill": "skill",
          "knowledge": "know", "objective": "obj", "utility": "util", "tool": "tool", "memory": "mem"}


def rec(kind, slug, fields, version=1, title=None, replaces=None, tags=(), defaults=(), gaps=(), created="2026-01-05",
        **more):
    """One record, hash computed by the one rule: every key of the record but content_hash."""
    prefix = PREFIX.get(kind, "util")
    r = {"schema": "loadout-record/1", "id": f"{prefix}.{slug}", "kind": kind,
         "title": title if title is not None else f"The {slug} record", "version": version, "replaces": replaces,
         "tags": list(tags), "defaults": list(defaults), "gap_notes": list(gaps), "created": created}
    r.update(fields)
    r.update(more)
    r["content_hash"] = sha(r)
    return r


def refrow(ref, checked=False, catalogue=None, item=None, reason=None):
    """One row of reference_checks (ruling R2 of the reconciliation)."""
    return {"ref": ref, "checked": checked, "catalogue": catalogue, "item_sha256": item, "reason": reason}


def rehash(r):
    r = copy.deepcopy(r)
    r.pop("content_hash", None)
    r["content_hash"] = sha(r)
    return r


def step(name, action=None, sop=None, item=None, gate=None, stop="Stop when the outcome is written down."):
    return {"name": name, "action": action, "sop": sop, "item": item, "inputs": "what the step is given",
            "outputs": "what the step hands on", "waits_for": "the step before it", "stop_condition": stop, "gate": gate}


def act(slug, effect, gate, version=1, **kw):
    fields = {"action_effect": effect, "reversible": kw.pop("reversible", "true"), "gate": gate,
              "authority": kw.pop("authority", "goals:AUT-0001"), "prerequisites": "the plan is read"}
    return rec("action", slug, fields, version=version, **kw)


def dec(n, record, word, date="2026-03-01", by="R. Reviewer", reason=None, version=None):
    return {"schema": "loadout-decision/1", "id": f"DEC-{n:04d}", "target": record["id"],
            "target_version": record["version"] if version is None else version, "target_sha256": sha(record),
            "decision": word, "by": by, "date": date, "reason": reason}


def key(r):
    return f"{r['id']}@{r['version']}"


SNAP_HUNT_CONTENT = sha("snapshot of hunt")
SNAP_CLEAR_CONTENT = sha("snapshot of clear")


def snapshots():
    def doc(lib, content, ids):
        return {"schema": "library-catalogue/1", "library": lib, "version": "0.1.0", "content_sha256": content,
                "vocab": {}, "items": [{"id": i, "kind": "x", "title": i, "sections": [], "status": None,
                                        "sha256": sha(f"item {lib} {i}")} for i in ids]}
    return [doc("hunt", SNAP_HUNT_CONTENT, ["T1003.001", "T1053.005"]), doc("clear", SNAP_CLEAR_CONTENT, ["PROC-0001"])]


def _body():
    return "# Notes on one technique\n\nA line about how it is seen.\n"


def records():
    R, D = {}, []

    def add(r):
        R[key(r)] = r
        return r

    # ---- actions: every effect and gate; every state
    q_old = add(act("legacy-query", "changes", "approve", title="The old query"))
    q = add(act("query-lake", "read-only", "none", replaces="action.legacy-query", tags=["read"]))
    look = add(act("look-up", "read-only", "none"))
    am1 = add(act("apply-measure", "changes", "approve", version=1))
    am2 = add(act("apply-measure", "changes", "approve", version=2, replaces="action.apply-measure",
                  authority="the approving lead"))
    edit = add(act("edit-config", "changes", "approve"))
    denied = add(act("denied", "changes", "approve"))
    wipe = add(act("wipe-scratch", "destructive", "two-person", reversible="false"))
    drop = add(act("drop-draft", "destructive", "two-person"))
    flop = add(act("flip-flop", "changes", "approve"))
    flip = add(act("flip-back", "changes", "approve"))
    same = add(act("same-day", "read-only", "none"))
    gate_ap = add(act("gate-approve", "read-only", "approve"))
    unrated = add(rec("action", "unrated", {"reversible": "unknown", "authority": None, "prerequisites": ""},
                      defaults=["action_effect: destructive (default, unknown)", "gate: two-person (default, unknown)"],
                      gaps=["action names no authority", "action states no prerequisites"]))
    # ---- SOPs
    sop = add(rec("sop", "exfil-triage", {"steps": [
        {"name": "look", "text": "Read the plan named here.", "references": ["hunt:T1003.001"]},
        {"name": "answer", "text": "Read the procedure named here.", "references": ["clear:PROC-0001"]}]},
        defaults=["references: not checked (no catalogue for clear)"]))
    sop2 = add(rec("sop", "spare", {"steps": [{"name": "one", "text": "Do nothing yet.", "references": []}]}))
    # ---- loops
    cycle = add(rec("loop", "intel-cycle", {
        "trigger": "A new report arrives.", "automation_mode": "auto", "steps": [
            step("gather", action="action.query-lake", item="hunt:T1003.001"),
            step("look", action="action.look-up", gate="approve"),
            step("harden", action="action.apply-measure", gate="none"),
            step("edit", action="action.edit-config", gate="none"),
            step("wipe", action="action.wipe-scratch"),
            step("triage", sop="sop.exfil-triage", item="clear:PROC-0001"),
            step("unrated", action="action.unrated"),
            step("plain")]},
        reference_checks=[refrow("hunt:T1003.001", reason="no catalogue for hunt"),
                          refrow("clear:PROC-0001", reason="no catalogue for clear")],
        defaults=["references: not checked (no catalogue for hunt)", "references: not checked (no catalogue for clear)"]))
    sweep = add(rec("loop", "sweep", {"trigger": "The week turns.", "automation_mode": "semi", "steps": [
        step("scan", action="action.query-lake", gate="approve"),
        step("tune", action="action.edit-config"),
        step("ack", action="action.denied"),
        step("legacy", action="action.legacy-query"),
        step("drop", action="action.drop-draft"),
        step("flip", action="action.flip-back"),
        step("gate", action="action.gate-approve", gate="two-person")]}))
    hand = add(rec("loop", "hand-run", {"trigger": "A person asks.", "automation_mode": "manual", "steps": [
        step("ask", action="action.query-lake", gate="two-person"), step("note", action="action.denied")]}))
    # ---- the rest of the kinds
    tool1 = add(rec("tool", "lake-reader", {"interface": "reads a table by name and returns rows",
                                            "action_effect": "read-only", "prerequisites": "a table name",
                                            "points_at": "scripts:lake-reader@1.2.0"}))
    tool2 = add(rec("tool", "nopoint", {"interface": "an idea of a tool", "action_effect": "changes",
                                        "prerequisites": "none yet", "points_at": None},
                    gaps=["tool has no points_at"]))
    know = add(rec("knowledge", "attack-notes", {"body_file": "know.attack-notes@1-body.md",
                                                 "body_sha256": hashlib.sha256(_body().encode()).hexdigest(),
                                                 "source": "invented", "date": "2026-01-04"}))
    know2 = add(rec("knowledge", "bare", {"body_file": None, "body_sha256": None, "source": "invented", "date": None}))
    skill = add(rec("skill", "triage", {"needs": "a table and a plan", "tools": ["tool.lake-reader"],
                                        "knowledge": ["know.attack-notes"]}))
    mem1 = add(rec("memory", "prefers-short", {"memory_kind": "preference", "scope": ["role.analyst"],
                                               "source": "a past run", "date": "2026-01-03",
                                               "text": "Answers are kept short."}))
    mem2 = add(rec("memory", "loop-correction", {"memory_kind": "correction", "scope": ["loop.intel-cycle"],
                                                 "source": "a past run", "date": None,
                                                 "text": "The gather step reads one table only."}))
    mem3 = add(rec("memory", "nowhere", {"memory_kind": "pointer", "scope": [], "source": "a past run", "date": None,
                                         "text": "A pointer to nothing."}, gaps=["memory names no scope"]))
    mem4 = add(rec("memory", "other-role", {"memory_kind": "fact", "scope": ["role.other"], "source": "a past run",
                                            "date": None, "text": "A fact for another role."}))
    add(rec("persona", "analyst-voice", {"text": "Speaks plainly and states what is not known.", "role": "role.analyst"}))
    add(rec("objective", "watch", {"statement": "Know what the lake holds.", "goals_ref": "goals:OBJ-0001"}))
    add(rec("utility", "table-format", {"description": "A table with one row per finding.", "format": "table",
                                        "check_routine": "Count the rows against the findings."}))
    mystery = rec("utility", "mystery", {}, gaps=["kind not in the known list, kept as unknown"])
    mystery["kind"] = "unknown"
    mystery["content_hash"] = sha({k: v for k, v in mystery.items() if k != "content_hash"})
    add(mystery)
    # ---- roles
    analyst = add(rec("role", "analyst", {
        "purpose": "Reads reports and decides what to hunt.",
        "actions": ["action.query-lake", "action.look-up", "action.apply-measure", "action.gate-approve",
                    "action.edit-config", "action.wipe-scratch", "action.unrated", "action.denied", "action.legacy-query",
                    "action.drop-draft", "action.flip-back"],
        "loops": ["loop.intel-cycle", "loop.sweep", "loop.hand-run"], "skills": ["skill.triage"],
        "tools": ["tool.lake-reader", "tool.nopoint"], "knowledge": ["know.attack-notes", "know.bare"],
        "memories": ["mem.prefers-short", "mem.loop-correction", "mem.nowhere", "mem.other-role"],
        "framework_ref": None}))
    other = add(rec("role", "other", {"purpose": "Another work role.", "actions": [], "loops": [], "skills": [],
                                      "tools": [], "knowledge": [], "memories": [], "framework_ref": "frameworks:WR-0001"},
                    gaps=["role names no actions"]))
    # the references a stored record keeps by their checked form
    sop_checked = copy.deepcopy(sop)
    sop_checked["steps"] = [sop["steps"][0]]
    sop_checked["defaults"] = []
    sop_checked["reference_checks"] = [refrow("hunt:T1003.001", True, {"library": "hunt", "version": "0.1.0",
                                                                       "content_sha256": SNAP_HUNT_CONTENT},
                                              sha("item hunt T1003.001"))]
    R[key(sop)] = rehash(sop_checked)
    sop = R[key(sop)]
    # ---- decisions
    n = 0

    def decide(r, word, date="2026-03-01", **kw):
        nonlocal n
        n += 1
        D.append(dec(n, R[key(r)] if key(r) in R else r, word, date, **kw))

    for r in (q, am2, wipe, cycle, sop, tool1, analyst, flip, sweep, hand, mem1, know, skill, gate_ap, am1, q_old):
        decide(r, "approve")
    decide(denied, "reject", reason="The change is not wanted.")
    decide(flop, "approve")
    decide(flop, "reject", date="2026-03-02", reason="Changed our minds.")
    decide(flip, "reject", date="2026-02-01", reason="Not yet.")
    decide(same, "approve", date="2026-03-05")
    decide(same, "reject", date="2026-03-05", reason="The same day, said last.")
    _ = (look, edit, drop, unrated, sop2, tool2, know2, mem2, mem3, mem4, other)
    return {"records": R, "bodies": {"know.attack-notes@1-body.md": _body()}, "decisions": {d["id"]: d for d in D}}


def expected_states():
    """The states the design gives for the clean folder, written out by hand."""
    return {
        "action.legacy-query@1": "superseded", "action.query-lake@1": "approved-stated", "action.look-up@1": "draft",
        "action.apply-measure@1": "superseded", "action.apply-measure@2": "approved-stated",
        "action.edit-config@1": "draft", "action.denied@1": "rejected-stated", "action.wipe-scratch@1": "approved-stated",
        "action.drop-draft@1": "draft", "action.flip-flop@1": "rejected-stated", "action.flip-back@1": "approved-stated",
        "action.same-day@1": "rejected-stated", "action.gate-approve@1": "approved-stated", "action.unrated@1": "draft",
        "sop.exfil-triage@1": "approved-stated", "sop.spare@1": "draft", "loop.intel-cycle@1": "approved-stated",
        "loop.sweep@1": "approved-stated", "loop.hand-run@1": "approved-stated", "tool.lake-reader@1": "approved-stated",
        "tool.nopoint@1": "draft", "know.attack-notes@1": "approved-stated", "know.bare@1": "draft",
        "skill.triage@1": "approved-stated", "mem.prefers-short@1": "approved-stated", "mem.loop-correction@1": "draft",
        "mem.nowhere@1": "draft", "mem.other-role@1": "draft", "persona.analyst-voice@1": "draft",
        "obj.watch@1": "draft", "util.table-format@1": "draft", "util.mystery@1": "draft",
        "role.analyst@1": "approved-stated", "role.other@1": "draft"}


def write(folder, recs):
    os.makedirs(os.path.join(folder, "records"), exist_ok=True)
    os.makedirs(os.path.join(folder, "decisions"), exist_ok=True)
    for name, r in recs["records"].items():
        with open(os.path.join(folder, "records", name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(r, fh, indent=1, sort_keys=True, ensure_ascii=False)
    for name, text in recs["bodies"].items():
        with open(os.path.join(folder, "records", name), "w", encoding="utf-8") as fh:
            fh.write(text)
    for did, d in recs["decisions"].items():
        with open(os.path.join(folder, "decisions", did + ".json"), "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1, sort_keys=True, ensure_ascii=False)


def write_snapshots(folder_or_dir, docs=None):
    paths = []
    for i, d in enumerate(docs or snapshots()):
        p = os.path.join(folder_or_dir, f"snap{i}.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(d, fh, sort_keys=True)
        paths.append(p)
    return paths


def mutated(recs, section, name, change):
    """A deep copy with `change(record)` applied to one record or decision; the record is re-hashed unless told not to."""
    out = copy.deepcopy(recs)
    change(out[section][name])
    return out


def gappy():
    """The clean folder plus records that make every gap of the kit, an unknown word of each vocabulary, a stale decision."""
    out = copy.deepcopy(records())
    R, D = out["records"], out["decisions"]

    def add(r):
        R[key(r)] = r
        return r

    add(rec("loop", "ghosty", {"trigger": "A ghost knocks.", "automation_mode": "auto", "steps": [
        step("haunt", action="action.ghost-act", sop="sop.ghost-sop", item="hunt:T9999", stop="")]},
        reference_checks=[refrow("hunt:T9999", reason="no catalogue for hunt")],
        defaults=["references: not checked (no catalogue for hunt)"]))
    add(rec("role", "gappy", {
        "purpose": "A role that names what is not there.", "actions": ["action.ghost", "action.look-up"],
        "loops": ["loop.ghosty", "loop.ghost"], "skills": ["skill.ghost"], "tools": ["tool.ghost", "tool.nopoint"],
        "knowledge": ["know.ghost"], "memories": ["mem.ghost", "mem.nowhere"], "framework_ref": None}))
    add(act("weird", "wipe", "root", reversible="maybe"))
    add(rec("loop", "weird", {"trigger": "A strange word.", "automation_mode": "turbo", "steps": [
        step("odd", action="action.weird", gate="strict"), step("fine", action="action.query-lake")]}))
    add(rec("memory", "hunch", {"memory_kind": "hunch", "scope": ["role.gappy"], "source": "a feeling", "date": None,
                                "text": "A feeling."}))
    stale = add(act("stale-one", "changes", "approve", title="Before"))
    D["DEC-0099"] = dec(99, stale, "approve")
    R[key(stale)] = rehash(dict(stale, title="After"))
    return out


# ---- one-row folders for the two caution tables -------------------------------------------------------------------------

def row_folder(loop_mode, effect, state, action_gate, step_gate, with_action=True):
    """A role with one loop with one step over one action: every column of the two tables set by hand."""
    R, D = {}, []
    a = act("a", effect, action_gate)
    if with_action:
        R[key(a)] = a
        if state == "approved-stated":
            D.append(dec(1, a, "approve"))
        elif state == "rejected-stated":
            D.append(dec(1, a, "reject", reason="No."))
        elif state == "superseded":
            b = act("b", effect, action_gate, replaces="action.a")
            R[key(b)] = b
    lp = rec("loop", "l", {"trigger": "t", "automation_mode": loop_mode, "steps": [
        step("s", action="action.a", gate=step_gate)]})
    R[key(lp)] = lp
    ro = rec("role", "r", {"purpose": "p", "actions": ["action.a"], "loops": ["loop.l"], "skills": [], "tools": [],
                           "knowledge": [], "memories": [], "framework_ref": None})
    R[key(ro)] = ro
    return {"records": R, "bodies": {}, "decisions": {d["id"]: d for d in D}}
