"""One record as it may be shown: every text from a record is read as one printable line, with limits, and then screened
(design 9). The sections of an item, its title, its status line and its safe form are made here; nothing else reads a
record's text for showing.
"""

import re

from . import text
from .model import LIST_CAP, TEXT_CAP

OPTION = re.compile(r"--[a-z][a-z0-9-]{0,58}")
TITLES = {"summary": "Summary", "trigger": "Trigger", "steps": "Steps", "gaps": "Gaps and defaults", "prerequisites": "Prerequisites",
          "purpose": "Purpose", "equipment": "What the role carries", "text": "Text", "needs": "Needs", "source": "Source",
          "body": "Body", "statement": "Statement", "description": "Description", "interface": "Interface", "scope": "Scope",
          "reason": "Reason", "references": "References", "members": "Members"}
_BASE = ("summary",)
SECTIONS = {
    "loop": ("summary", "trigger", "steps", "references", "gaps"),
    "sop": ("summary", "steps", "references", "gaps"),
    "action": ("summary", "prerequisites", "references", "gaps"),
    "role": ("summary", "purpose", "equipment", "gaps"),
    "persona": ("summary", "text", "equipment", "gaps"),
    "skill": ("summary", "needs", "equipment", "gaps"),
    "knowledge": ("summary", "source", "body", "gaps"),
    "objective": ("summary", "statement", "references", "gaps"),
    "utility": ("summary", "description", "gaps"),
    "tool": ("summary", "interface", "prerequisites", "references", "gaps"),
    "memory": ("summary", "text", "scope", "gaps"),
    "group": ("summary", "purpose", "members", "gaps"),
    "unknown": ("summary", "gaps"),
    "decision": ("summary", "reason"),
}
ALL_SECTIONS = tuple(sorted({s for names in SECTIONS.values() for s in names}))


class Shown:
    """Reads texts as lines and keeps the notes that say what was cut. A note is said once."""

    def __init__(self):
        self.notes = []

    def note(self, said):
        if said not in self.notes:
            self.notes.append(said)

    def line(self, value, label, cap=TEXT_CAP):
        line, cut, withheld = text.shown_class(value, cap)
        if cut:
            self.note(f"cut: {label} is longer than {cap} characters")
        if withheld:
            self.note(f"withheld: {label} ({withheld})")
        return line

    def argument(self, value, label):
        """A fixed argument of a step: a bare long option (`--period`) is shown as it is, since by itself it names no command and the
        checker refuses an argument with a path or a shell character; every other text is read as any text is."""
        if isinstance(value, str) and OPTION.fullmatch(value):
            return value
        return self.line(value, label, 200)

    def lines(self, values, label, cap=TEXT_CAP):
        """The entries of a list, each one line; no more than LIST_CAP of them."""
        if len(values) > LIST_CAP:
            self.note(f"cut: {label} has {len(values)} entries; {LIST_CAP} are shown")
        return [self.line(value, label, cap) for value in values[:LIST_CAP]]

    def value(self, value, label):
        """A field's value in a form that holds only lines, whole numbers, booleans and nothing."""
        if isinstance(value, str):
            return self.line(value, label)
        if isinstance(value, list):
            if len(value) > LIST_CAP:
                self.note(f"cut: {label} has {len(value)} entries; {LIST_CAP} are shown")
            return [self.value(inner, label) for inner in value[:LIST_CAP]]
        if isinstance(value, dict):
            return {self.line(key, label, 100): self.value(inner, label) for key, inner in sorted(value.items())}
        return value


def rule_status(checked_by):
    """What a loop's rule says about its checking. A rule checked by nothing is advisory; a name is the loop file's word, which LOADOUT
    cannot vouch for. LOADOUT never calls a rule enforced."""
    if checked_by == "nothing":
        return "advisory: checked by nothing"
    return f"checked by {checked_by}, as the loop states (LOADOUT does not know that check)"


def loop_tables(shown, f, label):
    """(orient, rules) of a loop as lines, numbers and booleans; None where the loop has none."""
    orient = rules = None
    if "orient" in f:
        orient = {shown.line(k, label, 60): (v if isinstance(v, (bool, int)) else shown.line(v, label, 200))
                  for k, v in sorted(f["orient"].items())}
    if "rule" in f:
        rules = []
        for rule in f["rule"]:
            checked = shown.line(rule.get("checked_by", ""), label, 60)
            rules.append({"text": shown.line(rule.get("text", ""), label), "checked_by": checked, "status": rule_status(checked)})
    return orient, rules


def title(record, shown):
    f = record.fields
    return shown.line(f["title"], f"the title of {record.id}") or "(no title)"


def decision_title(decision, shown):
    f = decision.fields
    return f"{f['decision'] or 'an unknown decision'} of {shown.line(f['target'], 'target', 100)}@{f['target_version']}"


def step_lines(shown, ident, steps, kind):
    out = []
    for number, step in enumerate(steps, 1):
        label = f"step {number} of {ident}"
        out.append(f"{number}. {shown.line(step['name'], label, 200)}")
        if kind == "sop":
            if step["text"]:
                out.append("   text: " + shown.line(step["text"], label))
            for ref in step["references"]:
                out.append("   reference: " + shown.line(ref, label))
            continue
        for key in ("action", "sop", "item"):
            if step[key]:
                out.append(f"   {key}: " + shown.line(step[key], label))
        if step["gate"]:
            out.append(f"   gate: {step['gate']}")
        out += hub_lines(shown, step, label)
        for key in ("inputs", "outputs", "waits_for", "stop_condition"):
            if step[key]:
                out.append(f"   {key}: " + shown.line(step[key], label))
    return out


def hub_lines(shown, step, label):
    """The keys the hub reads, for a step that has them: one line each, in the order the hub documents them."""
    out = []
    for key in ("id", "phase"):
        if key in step:
            out.append(f"   {key}: " + shown.line(step[key], label))
    for key in ("hand_in", "needs_back", "next"):
        if key in step:
            out.append(f"   {key}: " + ", ".join(shown.line(x, label, 200) for x in step[key]))
    if "arguments" in step:
        out.append("   arguments: " + ", ".join(shown.argument(x, label) for x in step["arguments"]))
    if "argument_files" in step:
        out.append("   argument_files: " + ", ".join(f"{shown.argument(o, label)} <- {shown.line(r, label, 200)}"
                                                     for o, r in step["argument_files"].items()))
    if "doer" in step:
        doer = step["doer"]
        out.append(f"   doer: {shown.line(doer['role'] or '', label, 100)} ({doer['shape']}), a request to whoever runs the loop")
        if "group" in doer:
            out.append(f"   doer group: {shown.line(doer['group'], label, 100)}")
    if "ask" in step:
        out.append("   ask: " + ", ".join(shown.line(k, label, 60) for k in sorted(step["ask"])))
    return out


def reference_lines(shown, ident, checks):
    out = []
    for row in checks:
        said = shown.line(row["ref"], f"reference of {ident}", 200)
        if row["checked"]:
            c = row["catalogue"]
            out.append(f"{said} checked against: {shown.line(c['library'], f'catalogue of {ident}', 100)} "
                       f"{shown.line(c['version'], f'catalogue of {ident}', 100)}; catalogue_sha256: {c['content_sha256']}; "
                       f"item_sha256: {row['item_sha256']}")
        elif row["reason"]:
            out.append(f"{said} not checked: {shown.line(row['reason'], f'references of {ident}')}")
    return out


def body_lines(shown, record):
    """The lines of a knowledge record's body: each one screened; nothing at all where the file does not match its hash."""
    if record.body is None:
        return []
    digest, said = record.body
    if said is None:
        shown.note(f"withheld: body of {record.id} (the file does not match its body_sha256)")
        return []
    out = []
    for raw in said.split("\n"):
        line, cut, withheld = text.shown_class(raw, 2000)
        if cut:
            shown.note(f"cut: a line of the body of {record.id} is longer than 2000 characters")
        if withheld:
            shown.note(f"withheld: body of {record.id} ({withheld})")
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def sections(record, derived, shown):
    """{section name: the lines of it} for the sections the record has something under, in the order of SECTIONS."""
    f, ident, kind = record.fields, record.id, record.kind
    out = {}

    def say(name, key, value, cap=TEXT_CAP):
        out.setdefault(name, []).append(f"{key}: {shown.line(value, f'{key} of {ident}', cap)}")

    say("summary", "kind", kind)
    say("summary", "version", str(record.version))
    say("summary", "state", derived.state[record.rid])
    say("summary", "created", f["created"])
    for key in ("replaces", "review_date"):
        if f[key]:
            say("summary", key, f[key])
    if f["tags"]:
        say("summary", "tags", ", ".join(shown.lines(f["tags"], f"tags of {ident}", 200)))
    for flag in derived.flags.get(record.rid, []):
        say("summary", "flag", flag)
    if record.private:
        say("summary", "private", "yes")
    if kind == "loop":
        say("summary", "automation_mode", f["automation_mode"])
        orient, rules = loop_tables(shown, f, f"tables of {ident}")
        if orient is not None:
            say("summary", "orient", ", ".join(f"{k} {v}" for k, v in orient.items()) or "no ranks stated")
        for rule in rules or ():
            say("summary", "rule", f"{rule['text']} ({rule['status']})")
    elif kind == "action":
        for key in ("action_effect", "reversible", "gate"):
            say("summary", key, f[key])
        say("summary", "authority", f["authority"] or "")
        if f["valid_until"]:
            say("summary", "valid_until", f["valid_until"])
    elif kind == "tool":
        say("summary", "action_effect", f["action_effect"])
        say("summary", "points_at", f["points_at"] or "")
    elif kind == "memory":
        say("summary", "memory_kind", f["memory_kind"])
        say("summary", "source", f["source"])
        say("summary", "date", f["date"] or "")
    elif kind == "knowledge":
        say("summary", "body_sha256", f["body_sha256"] or "")
        say("summary", "date", f["date"] or "")
    elif kind == "persona":
        say("summary", "role", f["role"] or "")
    elif kind == "objective":
        say("summary", "goals_ref", f["goals_ref"] or "")
    elif kind == "utility":
        say("summary", "format", f["format"] or "")
    elif kind == "role":
        say("summary", "framework_ref", f["framework_ref"] or "")
    elif kind == "group":
        say("summary", "type", f["type"])
        say("summary", "lead", f["lead"] or "")
        if f["notes"]:
            say("summary", "notes", f["notes"])
    for name, key in (("trigger", "trigger"), ("prerequisites", "prerequisites"), ("purpose", "purpose"), ("text", "text"),
                      ("needs", "needs"), ("source", "source"), ("statement", "statement"), ("description", "description"),
                      ("interface", "interface")):
        if f.get(key) and name in SECTIONS[kind] and not (kind == "memory" and key == "source"):
            out[name] = [shown.line(f[key], f"{key} of {ident}")]
    if kind in ("loop", "sop") and f["steps"]:
        out["steps"] = step_lines(shown, ident, f["steps"], kind)
    if kind in ("role", "skill", "persona"):
        lists = {"role": ("actions", "loops", "skills", "tools", "knowledge", "memories"), "skill": ("tools", "knowledge"),
                 "persona": ("knowledge",)}[kind]
        for key in lists:
            for item in shown.lines(f.get(key, []), f"{key} of {ident}"):
                out.setdefault("equipment", []).append(f"{key}: {item}")
    if kind == "group" and f["members"]:
        out["members"] = [f"{shown.line(m['ref'], f'members of {ident}', 100)}  x{m['count']}"
                          + (": " + shown.line(m["why"], f"members of {ident}") if m["why"] else "") for m in f["members"]]
    if kind == "memory" and f["scope"]:
        out["scope"] = shown.lines(f["scope"], f"scope of {ident}")
    if kind == "knowledge":
        body = body_lines(shown, record)
        if body:
            out["body"] = body
    refs = reference_lines(shown, ident, f["reference_checks"])
    if refs:
        out["references"] = refs
    for key, name in (("gap_notes", "gap"), ("defaults", "default")):
        for item in shown.lines(f[key], f"{key} of {ident}"):
            out.setdefault("gaps", []).append(f"{name}: {item}")
    return {name: out[name] for name in SECTIONS[kind] if name in out}


def decision_sections(decision, derived, shown):
    f = decision.fields
    out = {"summary": []}
    for key in ("target", "target_version", "decision", "by", "date"):
        out["summary"].append(f"{key}: {shown.line(str(f[key]), f'{key} of {decision.id}', 200)}")
    out["summary"].append(f"standing: {derived.standing[decision.id]}")
    if f["reason"]:
        out["reason"] = [shown.line(f["reason"], f"reason of {decision.id}")]
    return out


def safe_record(record, shown):
    """The record as a form that holds only lines, numbers and booleans."""
    given = dict(record.fields)
    if record.kind == "loop":
        # a bare long option of a step's `arguments` is not withheld as a command (see Shown.argument)
        given["steps"] = [{k: v for k, v in step.items() if k not in ("arguments", "argument_files")} for step in given["steps"]]
    fields = {key: shown.value(value, f"{key} of {record.id}") for key, value in sorted(given.items())}
    if record.kind == "loop":
        for step, safe in zip(record.fields["steps"], fields["steps"]):
            if "arguments" in step:
                safe["arguments"] = [shown.argument(a, f"arguments of {record.id}") for a in step["arguments"]]
            if "argument_files" in step:
                safe["argument_files"] = {shown.argument(o, f"argument_files of {record.id}"): shown.line(r, f"argument_files of {record.id}", 200)
                                          for o, r in sorted(step["argument_files"].items())}
    fields["id"] = record.id
    return fields


def status_line(status, state=None, standing=None):
    if state is not None:
        return f"status: {status}; state: {state}"
    return f"status: {status}; standing: {standing}"
