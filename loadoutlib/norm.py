"""Reading one record's fields, one by one, by a closed rule each (design 2.3, 2.4, 9).

Nothing in a document is trusted: a field of the wrong type, missing, odd or too long is a gap note or a default, never a
refusal. The same reader is used for a file a person hands in (`stored=False`: the gap notes and defaults are made) and for a
file that was stored (`stored=True`: the values are read the same way, so that nothing stored can be read as more than a record
could be written as; `bad` names the fields that were not as written). Every vocabulary word that sets a caution is read in the
cautious direction: an unknown effect is `destructive`, an unknown gate is `two-person`, an unknown automation mode is `manual`.
"""

import datetime
import re

from . import text
from .model import (COMMON, COUNT_CAP, DEFAULT_ROWS, DOER_SHAPES, EFFECTS, GAP, GAP_FIELD, GATES, KINDS, MEMBERS_CAP, MEMBER_KEYS, MEMORY_KINDS, MODES,
                    ORIENT_KEYS, ORIENT_KEYS_CAP, OWN,
                    REFS_PER_STEP_CAP, RULES_CAP, RULE_KEYS, REVERSIBLE, ROLE_LIST_CAP, SKILL_LIST_CAP, STEPS_CAP, TAGS_CAP, TEXT_CAP, VERSION_MAX)

REPLACES = re.compile(r"[a-z]+\.[a-z0-9][a-z0-9-]{0,59}(@[0-9]{1,6})?")
REFERENCE = re.compile(r"[a-z][a-z0-9]{1,15}:\S+")
LISTS = {"role": (("actions", ROLE_LIST_CAP), ("loops", ROLE_LIST_CAP), ("skills", ROLE_LIST_CAP), ("tools", ROLE_LIST_CAP),
                  ("knowledge", ROLE_LIST_CAP), ("memories", ROLE_LIST_CAP)),
         "skill": (("tools", SKILL_LIST_CAP), ("knowledge", SKILL_LIST_CAP)),
         "memory": (("scope", ROLE_LIST_CAP),)}
TEXTS = {"loop": ("trigger",), "action": ("prerequisites",), "role": ("purpose",), "persona": ("text",), "skill": ("needs",),
         "knowledge": ("source",), "objective": ("statement",), "utility": ("description",), "tool": ("interface", "prerequisites"),
         "memory": ("source", "text"), "group": ("purpose",)}
NULLABLE = {"action": ("authority",), "role": ("framework_ref",), "persona": ("role",), "objective": ("goals_ref",),
            "utility": ("format", "check_routine"), "tool": ("points_at",), "knowledge": ("body_file",),
            "group": ("lead", "notes")}
# the gap note of a text that is empty, where the design names one
EMPTY_GAP = {("loop", "trigger"): "loop_trigger", ("action", "prerequisites"): "prerequisites", ("role", "purpose"): "purpose",
             ("persona", "text"): "persona_text", ("skill", "needs"): "needs", ("knowledge", "source"): "source",
             ("objective", "statement"): "statement", ("utility", "description"): "description",
             ("tool", "interface"): "interface", ("memory", "text"): "memory_text", ("group", "purpose"): "group_purpose",
             ("group", "type"): "group_type"}


def slug_of(value):
    """A slug from a text: lower case letters and digits, the rest a dash; None where nothing is left."""
    said = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]", "-", text.fold(value) if isinstance(value, str) else "")).strip("-")[:60].strip("-")
    return said or None


class Reading:
    def __init__(self, kind, row, stored=False, today=None):
        self.kind, self.row, self.stored, self.today = kind, row, stored, today
        self.gaps, self.defaults, self.cuts, self.bad = [], [], [], []
        f = {"title": self.text("title") or ""}
        f["version"] = self.version()
        f["replaces"] = self.replaces()
        f["tags"] = self.list("tags", TAGS_CAP, 200)
        f["created"] = self.created()
        f["review_date"] = self.date("review_date")
        for field in TEXTS.get(kind, ()):
            f[field] = self.text(field) or ""
        for field in NULLABLE.get(kind, ()):
            f[field] = self.text(field)
        for field, cap in LISTS.get(kind, ()):
            f[field] = self.list(field, cap)
        if kind == "loop":
            f["automation_mode"] = self.mode()
            f["steps"] = self.steps(self.row.get("steps"), "loop")
            self.loop_tables(f)
        elif kind == "sop":
            f["steps"] = self.steps(self.row.get("steps"), "sop")
        elif kind == "persona":
            if "knowledge" in self.row:               # kept only where given, so a persona without it hashes as before
                f["knowledge"] = self.list("knowledge", ROLE_LIST_CAP)
        elif kind == "group":
            f["type"] = self.group_type()
            f["members"] = self.members()
        elif kind == "action":
            f["action_effect"] = self.effect("action_effect", "action_effect")
            f["gate"] = self.word("gate", GATES, "two-person", "gate_unknown", "gate")
            f["reversible"] = self.word("reversible", REVERSIBLE, "unknown", "reversible_unknown", None)
            f["valid_until"] = self.date("valid_until")
        elif kind == "tool":
            f["action_effect"] = self.effect("action_effect", "tool_effect")
        elif kind == "memory":
            f["memory_kind"] = self.memory_kind()
            f["date"] = self.date("date")
        elif kind == "knowledge":
            f["date"] = self.date("date")
            f["body_sha256"] = self.hex("body_sha256")
        self.f = f
        self.empty_gaps()
        if not stored:
            self.unknown_keys()

    # ---- one field at a time ----------------------------------------------------------------------------------------

    def _gap(self, key, **kw):
        if not self.stored:
            self.gaps.append(GAP_FIELD[key].format(**kw))

    def text(self, field, row=None, cap=TEXT_CAP):
        """One line of a text field; None where it is absent, null, not a text, or empty after the reading."""
        row = self.row if row is None else row
        if field not in row or row[field] is None:
            return None
        value = row[field]
        if not isinstance(value, str):
            self.bad.append(field)
            self._gap("not_text", f=field)
            return None
        line, cut = text.one_line(value, cap)
        if text.hides(value):
            self._gap("invisible", f=field)
        if cut:
            self.cuts.append(f"{field} {cap}")
            self._gap("cut_text", f=field, cap=cap)
        return line or None

    def date(self, field):
        value = self.row.get(field)
        if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
            value = value.isoformat()
        if value is None:
            return None
        if isinstance(value, str) and text.is_date(value):
            return value
        self.bad.append(field)
        if not self.stored:
            self.gaps.append(GAP["date_bad"].format(f=field))
        return None

    def hex(self, field):
        value = self.row.get(field)
        return value if isinstance(value, str) and text.HEX.fullmatch(value) else None

    def created(self):
        value = self.row.get("created")
        if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
            value = value.isoformat()
        if isinstance(value, str) and text.is_date(value):
            return value
        if self.stored:
            self.bad.append("created")
            return ""
        if self.today is not None:
            self.defaults.append(DEFAULT_ROWS["created"].format(d=self.today))
        return self.today or ""

    def version(self):
        value = self.row.get("version")
        if type(value) is int and 1 <= value <= VERSION_MAX:
            return value
        if "version" in self.row and value is not None:
            self.bad.append("version")
        if not self.stored:
            self.defaults.append(DEFAULT_ROWS["version"])
        return 1

    def replaces(self):
        value = self.row.get("replaces")
        if value is None:
            return None
        said = text.one_line(value, 100)[0] if isinstance(value, str) else ""
        if REPLACES.fullmatch(said) and not text.hides(value):
            return said
        self.bad.append("replaces")
        if not self.stored:
            self.gaps.append(GAP["replaces_bad"])
        return None

    def list(self, field, cap, entry_cap=TEXT_CAP, row=None):
        row = self.row if row is None else row
        if field not in row or row[field] is None:
            return []
        value = row[field]
        if not isinstance(value, list):
            self.bad.append(field)
            self._gap("not_list", f=field)
            return []
        out, left = [], False
        for entry in value:
            if not isinstance(entry, str):
                left = True
                continue
            line, cut = text.one_line(entry, entry_cap)
            if text.hides(entry):
                self._gap("invisible", f=field)
            if cut:
                self.cuts.append(f"{field} {entry_cap}")
                self._gap("cut_text", f=field, cap=entry_cap)
            if line:
                out.append(line)
        if left:
            self.bad.append(field)
            self._gap("bad_entries", f=field)
        if len(out) > cap:
            self.cuts.append(f"{len(out) - cap} {field}")
            out = out[:cap]
        return out

    def word(self, field, vocab, default, unknown_gap, default_row):
        """A word of a closed list; absent reads as the default (with its row), an unknown word is the default with a note."""
        value = self.row.get(field)
        if value is None:
            if default_row and not self.stored:
                self.defaults.append(DEFAULT_ROWS[default_row])
            return default
        said = text.fold(value) if isinstance(value, str) else ("true" if value is True else "false" if value is False else None)
        if said in vocab:
            return said
        self.bad.append(field)
        if not self.stored:
            self.gaps.append(GAP[unknown_gap])
            if default_row:
                self.defaults.append(DEFAULT_ROWS[default_row])
        return default

    def effect(self, field, default_row):
        return self.word(field, EFFECTS, "destructive", "effect_unknown", default_row)

    def mode(self):
        return self.word("automation_mode", MODES, "manual", "mode_unknown", "automation_mode")

    def memory_kind(self):
        value = self.text("memory_kind")
        if value is None:
            if not self.stored:
                self.gaps.append(GAP["memory_kind"])
            return ""
        said = text.fold(value)
        if said in MEMORY_KINDS:
            return said
        if not self.stored:
            self.gaps.append(GAP["memory_kind_unknown"])
        return text.one_line(value, 100)[0]

    def group_type(self):
        """The type of a group: one lower case word, and an OPEN one: any word is kept, none is refused."""
        value = self.text("type", cap=60)
        return text.fold(value) if value else ""

    def members(self):
        """The members of a group: tables of a ref, a count and a why. An entry that is no table or names no ref is left out, a count
        that is no whole number of 1 or more is read as 1, each with a gap note. A ref twice is kept twice: the checker says it."""
        value = self.row.get("members")
        if value is None:
            return []
        if not isinstance(value, list):
            self.bad.append("members")
            self._gap("not_list", f="members")
            return []
        out = []
        for entry in value:
            if not isinstance(entry, dict):
                self.bad.append("members")
                self._gap_text("member_not_table")
                continue
            ref = self.text("ref", entry, 100)
            if ref is None:
                self.bad.append("members")
                self._gap_text("member_no_ref")
                continue
            count = entry.get("count")
            if count is None:
                count = 1
            elif type(count) is not int or not 1 <= count <= COUNT_CAP:
                self.bad.append("members")
                self._gap_text("member_count")
                count = 1
            if any(k not in MEMBER_KEYS for k in entry):
                self.bad.append("members")
                self._gap_text("member_key")
            out.append({"ref": ref, "count": count, "why": self.text("why", entry) or ""})
        if len(out) > MEMBERS_CAP:
            self.cuts.append(f"{len(out) - MEMBERS_CAP} members")
            out = out[:MEMBERS_CAP]
        return out

    def steps(self, value, kind):
        """The steps of a loop or an SOP: tables, each read by its own closed rule; no more than STEPS_CAP are kept."""
        if value is None:
            return []
        if not isinstance(value, list):
            self.bad.append("steps")
            self._gap("not_list", f="steps")
            return []
        out, left = [], False
        for entry in value:
            if not isinstance(entry, dict):
                left = True
                continue
            out.append(self.step(entry, len(out) + 1, kind))
        if left:
            self.bad.append("steps")
            if not self.stored:
                self.gaps.append(GAP["step_not_table"])
        if len(out) > STEPS_CAP:
            self.cuts.append(f"{len(out) - STEPS_CAP} steps")
            out = out[:STEPS_CAP]
        return out

    def step(self, entry, number, kind):
        name = self.text("name", entry)
        if name is None and kind == "loop" and isinstance(entry.get("id"), str) and text.one_line(entry["id"], 60)[0]:
            name = text.one_line(entry["id"], 60)[0]      # a step the hub knows by its id is called by it
        if name is None:
            name = f"step {number}"
            if not self.stored:
                self.gaps.append(GAP["step_no_name"])
        if kind == "sop":
            return {"name": name, "text": self.text("text", entry) or "",
                    "references": self.list("references", REFS_PER_STEP_CAP, row=entry)}
        gate = entry.get("gate")
        if gate is None:
            step_gate = None
        else:
            step_gate = text.fold(gate) if isinstance(gate, str) else None
            if step_gate not in GATES:
                step_gate = "two-person"
                self.bad.append("gate")
                if not self.stored:
                    self.gaps.append(GAP["step_gate_unknown"])
        out = {"name": name, "gate": step_gate}
        for field in ("action", "sop", "item"):
            out[field] = self.text(field, entry)
        for field in ("inputs", "outputs", "waits_for", "stop_condition"):
            out[field] = self.text(field, entry) or ""
        self.hub_keys(entry, out)
        return out

    def hub_keys(self, entry, out):
        """The keys the hub reads: each is kept only where the step has it, so a step without them is stored as it always was.
        A word that is not known is kept as written (the checker notes it); a doer shape that is not known is read as person."""
        for field, cap in (("id", 60), ("phase", 100)):
            value = self.text(field, entry, cap)
            if value is not None:
                out[field] = value
        for field, count, cap in (("hand_in", 40, 200), ("arguments", 40, 200), ("needs_back", 10, 100), ("next", 50, 60)):
            if entry.get(field) is not None:
                out[field] = self.list(field, count, cap, row=entry)
        doer = entry.get("doer")
        if doer is not None:
            if not isinstance(doer, dict):
                self.bad.append("doer")
                self._gap_text("doer_not_table")
            else:
                role, shape = self.text("role", doer, 100), self.text("shape", doer, 100)
                if role is None:
                    self._gap_text("doer_no_role")
                if shape is None or text.fold(shape) not in DOER_SHAPES:
                    self.bad.append("doer")
                    self._gap_text("doer_shape_unknown")
                out["doer"] = {"role": role, "shape": text.fold(shape) if shape and text.fold(shape) in DOER_SHAPES else "person"}
                group = self.text("group", doer, 100)        # kept only where the doer has one, so a doer without it hashes as before
                if group is not None:
                    out["doer"]["group"] = group
        files = entry.get("argument_files")
        if files is not None:
            if not isinstance(files, dict):
                self.bad.append("argument_files")
                self._gap_text("files_not_table")
            else:
                kept = {}
                for option, rule in list(files.items())[:10]:
                    if not isinstance(option, str) or not isinstance(rule, str):
                        self.bad.append("argument_files")
                        self._gap_text("files_not_table")
                        continue
                    kept[text.one_line(option, 60)[0]] = text.one_line(rule, 200)[0]
                if len(files) > 10:
                    self.bad.append("argument_files")
                    self._gap_text("files_not_table")
                out["argument_files"] = kept
        ask = entry.get("ask")
        if ask is not None:
            if not isinstance(ask, dict):
                self.bad.append("ask")
                self._gap_text("ask_not_table")
            else:
                out["ask"] = {text.one_line(str(k), 60)[0]: True for k, v in ask.items() if v is True}
                if len(out["ask"]) != len(ask):
                    self.bad.append("ask")
                    self._gap_text("ask_not_table")

    def loop_tables(self, f):
        """`orient` and `rule`, each kept only where the loop has it. A rank is kept if it is a whole number (the checker says whether
        it is a rank, and whether ask_at is the stricter); an unknown key of `orient` is kept when its value is a text, a number or
        a boolean. The name in `checked_by` is a text and nothing more: LOADOUT does not know which checks a hub has."""
        orient = self.row.get("orient")
        if orient is not None:
            if not isinstance(orient, dict):
                self.bad.append("orient")
                self._gap_text("orient_not_table")
            else:
                kept = {}
                for key, value in list(orient.items())[:ORIENT_KEYS_CAP]:
                    name = text.one_line(key, 60)[0] if isinstance(key, str) else ""
                    if isinstance(value, bool) or isinstance(value, int):
                        kept[name] = value
                    elif isinstance(value, str) and name not in ORIENT_KEYS:
                        kept[name] = text.one_line(value, 200)[0]
                    else:
                        self.bad.append("orient")
                        self._gap_text("orient_value")
                if len(orient) > ORIENT_KEYS_CAP:
                    self.bad.append("orient")
                    self._gap_text("orient_value")
                f["orient"] = kept
        rules = self.row.get("rule")
        if rules is not None:
            if not isinstance(rules, list):
                self.bad.append("rule")
                self._gap_text("rule_not_table")
            else:
                kept = []
                for entry in rules:
                    if not isinstance(entry, dict):
                        self.bad.append("rule")
                        self._gap_text("rule_not_table")
                        continue
                    one = {}
                    for key in RULE_KEYS:
                        value = entry.get(key)
                        if isinstance(value, str):
                            one[key] = text.one_line(value, TEXT_CAP if key == "text" else 60)[0]
                        elif key in entry:
                            self.bad.append("rule")
                            self._gap_text("rule_value")
                    if any(k not in RULE_KEYS for k in entry):
                        self.bad.append("rule")
                        self._gap_text("rule_value")
                    kept.append(one)
                if len(kept) > RULES_CAP:
                    self.cuts.append(f"{len(kept) - RULES_CAP} rules")
                    kept = kept[:RULES_CAP]
                f["rule"] = kept

    def _gap_text(self, key):
        if not self.stored:
            self.gaps.append(GAP[key])

    def empty_gaps(self):
        """The gap notes the design names for what is not stated (design 2.4)."""
        if self.stored:
            return
        kind, f = self.kind, self.f
        if not f["title"]:
            self.gaps.append(GAP["title"])
        for (k, field), key in EMPTY_GAP.items():
            if k == kind and not f.get(field):
                self.gaps.append(GAP[key])
        if kind == "loop" and not f["steps"]:
            self.gaps.append(GAP["loop_steps"])
        if kind == "loop":
            for step in f["steps"]:
                if not step["stop_condition"]:
                    self.gaps.append(GAP["step_stop"].format(name=step["name"]))
        if kind == "sop" and not f["steps"]:
            self.gaps.append(GAP["sop_steps"])
        if kind == "action" and not f["authority"]:
            self.gaps.append(GAP["authority"])
        if kind == "role" and not f["actions"]:
            self.gaps.append(GAP["role_actions"])
        if kind == "group" and not f["members"]:
            self.gaps.append(GAP["group_members"])
        if kind == "tool" and not f["points_at"]:
            self.gaps.append(GAP["points_at"])
        if kind == "memory" and not f["scope"]:
            self.gaps.append(GAP["scope"])

    def unknown_keys(self):
        known = set(COMMON) | set(OWN.get(self.kind, ())) | {"kind"}
        self.extra = sorted(str(k) for k in self.row if k not in known)


def references(kind, f):
    """The references of a record that are checked against a catalogue: [(entry)] in a fixed order."""
    out = []
    if kind == "loop":
        out += [step["item"] for step in f["steps"] if step["item"]]
    elif kind == "sop":
        out += [ref for step in f["steps"] for ref in step["references"]]
    elif kind == "tool" and f.get("points_at"):
        out.append(f["points_at"])
    elif kind == "objective" and f.get("goals_ref"):
        out.append(f["goals_ref"])
    elif kind == "action" and f.get("authority") and REFERENCE.fullmatch(f["authority"]):
        out.append(f["authority"])
    return out
