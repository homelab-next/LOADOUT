"""The constants of the design: tokens, words, caps, the twelve kinds and what each stores."""
import re

TOKEN = "loadout"
CONTRACT = 1

# the family tokens; a reference that names another is kept as written, never refused
LIBRARIES = ("hunt", "clear", "harden", "assess", "strat2task", "path", "case", "learn", "asq", "loadout", "goals",
             "plans", "publish", "detect", "dissect", "scripts")

GATES = ("none", "approve", "two-person")          # in the order of strictness
EFFECTS = ("read-only", "changes", "destructive")
REVERSIBLE = ("true", "false", "unknown")
MODES = ("manual", "semi", "auto")                  # in the order of autonomy
MEMORY_KINDS = ("fact", "preference", "correction", "pointer")
STATES = ("superseded", "approved-stated", "rejected-stated", "draft")
STANDINGS = ("counts", "outweighed", "stale", "superseded", "orphan", "unrecognised")
DECISION_WORDS = ("approve", "reject")
TRUST_WORDS = ("skeleton", "drafted", "reviewed", "tested")
FLAGS = ("review-due", "lapsed")

TEXT_CAP = 1000
LIST_CAP = 100
ROLE_LIST_CAP = 50
SKILL_LIST_CAP = 20
STEPS_CAP = 50
REFS_PER_STEP_CAP = 20
TAGS_CAP = 20
MEMBERS_CAP = 50
COUNT_CAP = 1_000_000
GAP_NOTES_CAP = 20
BODY_BYTES = 100_000
ROWS_CAP = 200
NOTE_CAP = 20
FILE_BYTES = 1 << 20
SNAPSHOT_BYTES = 16 << 20
SNAPSHOT_IDS_CAP = 20_000
FILES_CAP = 10_000
INTAKE_FILES_CAP = 100
VERSION_MAX = 999_999

NOTES = {
    "stated": "stated: this decision is a claim written in a file, not an authenticated record",
    "stale": "stale: the decision was written against a different version of the record",
}

# kind -> (ID prefix, schema-specific keys in the order the template shows them)
KINDS = {
    "loop": "loop", "sop": "sop", "action": "action", "role": "role", "persona": "persona", "skill": "skill",
    "knowledge": "know", "objective": "obj", "utility": "util", "tool": "tool", "memory": "mem", "group": "group",
}
UNKNOWN = "unknown"
RECORD = "loadout-record/1"
DECISION = "loadout-decision/1"
KIT = "loadout-kit/1"
GROUP_KIT = "loadout-group-kit/1"
PERSONA_KIT = "loadout-persona-kit/1"

COMMON = ("schema", "id", "kind", "title", "version", "replaces", "tags", "defaults", "gap_notes", "created", "review_date",
          "reference_checks", "content_hash")
# the keys each kind defines beyond the common ones
OWN = {
    "loop": ("trigger", "automation_mode", "steps", "orient", "rule"),
    "sop": ("steps",),
    "action": ("action_effect", "reversible", "gate", "authority", "prerequisites", "valid_until"),
    "role": ("purpose", "actions", "loops", "skills", "tools", "knowledge", "memories", "framework_ref"),
    "persona": ("text", "role", "knowledge"),
    "skill": ("needs", "tools", "knowledge"),
    "knowledge": ("body_file", "body_sha256", "source", "date"),
    "objective": ("statement", "goals_ref"),
    "utility": ("description", "format", "check_routine"),
    "tool": ("interface", "action_effect", "prerequisites", "points_at"),
    "memory": ("memory_kind", "scope", "source", "date", "text"),
    "group": ("purpose", "type", "members", "lead", "notes"),
    "unknown": (),
}
DECISION_KEYS = ("schema", "id", "target", "target_version", "target_sha256", "decision", "by", "date", "reason")
STEP_KEYS = ("name", "action", "sop", "item", "inputs", "outputs", "waits_for", "stop_condition", "gate")
# the step keys the family's hub reads; a step holds one only when it was given one, so a loop without them hashes as before
HUB_STEP_KEYS = ("id", "phase", "hand_in", "arguments", "argument_files", "doer", "needs_back", "ask", "next")
# the two tables of a loop record that the hub reads beside the steps; a loop holds one only when it was given one, so a loop
# without them hashes as before
LOOP_TABLE_KEYS = ("orient", "rule")
ORIENT_KEYS = ("ask_at", "tell_at")
RULE_KEYS = ("text", "checked_by")
ORIENT_KEYS_CAP = 10
RULES_CAP = 50
PHASES = ("hunt", "clear", "harden", "assess", "s2t", "learn", "asq", "goals", "loadout", "detect", "publish", "plans", "dissect",
          "eval", "path", "case", "hub", "notes")
# PHASES is a copy of the module tokens of the hub's registry (HUB hublib/data/registry.toml, the source, in its order); a test
# compares the two where the hub is beside this repository, so a copy that drifts is found
# the keys of one member of a group, and the words a group is described with: a type is an OPEN word, so these are only examples
MEMBER_KEYS = ("ref", "count", "why")
GROUP_TYPE_EXAMPLES = ("team", "swarm", "graph", "cell", "rotation")
GROUP_MEMBER_KINDS = ("role", "persona")
NOT_YET = "not yet in this loadout"
GROUP_OF_ONE = "a group of one member may be a profile rather than a group"
GROUP_NOTE = ("a group names who works together: it grants no action, no authority and no gate, LOADOUT starts nothing, and a person "
              "or a hub decides who does what")
DOER_SHAPES = ("person", "single-agent", "curated-swarm", "graph")
# the options the hub's runner supplies itself: copied from RUNNER_OWNED of HUB hublib/loop.py (compared by a test where HUB is beside)
RUNNER_OWNED = ("--case", "--made-at", "--out", "--context", "--json", "--ask", "--help", "-h")
RECORD_KINDS = ("outcomes", "issues", "decisions", "proposals", "notices", "ledgers")
REFUSE = "a hub will refuse to run a loop holding it"
NEEDS_BACK = ("outcomes", "ledger", "decisions")
HAND_IN_FORMS = ("own-latest", "latest:<token>", "inputs:<name>", "catalogues:<token>", "catalogues:*", "records:<kind>",
                 "ledger:latest", "ledger:blank", "earlier:<token>")


def _slot(text):
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,99}", text)) and ".." not in text


def known_hand_in(rule):
    """Whether a hand_in rule is of a form the hub reads."""
    if rule in ("own-latest", "ledger:latest", "ledger:blank", "catalogues:*"):
        return True
    head, _, tail = rule.partition(":")
    if head in ("latest", "earlier"):
        return tail in PHASES
    if head in ("inputs", "catalogues"):
        return _slot(tail)
    return head == "records" and tail in RECORD_KINDS


def one_file_rule(rule):
    """Whether a known rule can resolve to one file: records, all catalogues and a blank ledger cannot."""
    return not (rule.startswith("records:") or rule in ("catalogues:*", "ledger:blank"))


def hub_refusals(step):
    """Why a hub would refuse a stored step, as short phrases; LOADOUT keeps such a step and a hub will not run a loop holding it.
    (A `next` that names no step and a doer shape not known are noted elsewhere; a shape is read as person when it is kept.)"""
    why = []
    phase = step.get("phase")
    if isinstance(phase, str) and phase not in PHASES:
        why.append(f"phase '{phase}' is no module of the registry")
    for rule in step.get("hand_in") or ():
        if not known_hand_in(rule):
            why.append(f"hand_in rule '{rule}' is of no known form")
    for word in step.get("needs_back") or ():
        if word not in NEEDS_BACK:
            why.append(f"needs_back word '{word}' is not known")
    for token in sorted(step.get("ask") or ()):
        if token != "path":
            why.append(f"ask '{token}' is not 'path'")
        elif phase != "plans":
            why.append("ask 'path' is only for a plans step")
    fixed = {a.split("=")[0] for a in step.get("arguments") or ()}
    for arg in step.get("arguments") or ():
        if arg.split("=")[0] in RUNNER_OWNED:
            why.append(f"argument '{arg}' is one the runner supplies itself")
    for option, rule in (step.get("argument_files") or {}).items():
        if option in RUNNER_OWNED:
            why.append(f"argument_files option '{option}' is one the runner supplies itself")
        elif option in fixed:
            why.append(f"argument_files option '{option}' is also in arguments")
        if not known_hand_in(rule):
            why.append(f"argument_files rule '{rule}' is of no known form")
        elif not one_file_rule(rule):
            why.append(f"argument_files rule '{rule}' cannot name one file")
    return why


HUB_NOTE = ("a doer shape is a request to whoever runs the loop: LOADOUT starts nothing, and a doer role never grants an action, "
            "an authority or a gate")
SOP_STEP_KEYS = ("name", "text", "references")

# what the one-line reading and the checks say; one wording each, so a reader sees the same words
GAP = {
    "kind_unknown": "kind not in the known list, kept as unknown",
    "kind_missing": "kind not stated, kept as unknown",
    "title": "title not stated",
    "loop_trigger": "loop states no trigger",
    "loop_steps": "loop has no steps",
    "sop_steps": "sop has no steps",
    "authority": "action names no authority",
    "prerequisites": "action states no prerequisites",
    "purpose": "role states no purpose",
    "role_actions": "role names no actions",
    "persona_text": "persona states no text",
    "group_purpose": "group states no purpose",
    "group_type": "group states no type",
    "group_members": "group has no members",
    "member_not_table": "an entry of members is not a table and was left out",
    "member_no_ref": "a member names no ref (a text), left out",
    "member_count": "a member count is not a whole number of 1 or more, read as 1",
    "member_key": "a member holds a key that is not ref, count or why: left out",
    "needs": "skill states no needs",
    "source": "knowledge names no source",
    "statement": "objective states no statement",
    "description": "utility states no description",
    "interface": "tool states no interface",
    "points_at": "tool has no points_at",
    "points_at_version": "tool points_at names no version",
    "memory_kind": "memory states no kind",
    "memory_kind_unknown": "memory_kind not in the known list, kept as written",
    "scope": "memory names no scope",
    "memory_text": "memory states no text",
    "id_bad": "id not of the form <prefix>.<slug> for its kind, read as {x}",
    "id_missing": "id not stated, read as {x}",
    "effect_unknown": "action_effect not in the known list, read as destructive",
    "gate_unknown": "gate not in the known list, read as two-person",
    "mode_unknown": "automation_mode not in the known list, read as manual",
    "step_gate_unknown": "a step gate not in the known list, read as two-person",
    "reversible_unknown": "reversible not in the known list, read as unknown",
    "step_stop": "step {name} has no stop condition",
    "step_no_name": "a step has no name",
    "doer_shape_unknown": "a doer shape not in the known list, read as person (a hub will refuse to run a loop holding the shape as given)",
    "doer_not_table": "a step doer is not a table of a role and a shape, left out",
    "doer_no_role": "a step doer names no role",
    "files_not_table": "a step argument_files is not a table of at most 10 options, each with one rule text, the other entries left out",
    "orient_not_table": "a loop orient is not a table, left out",
    "orient_value": "a loop orient holds a value that is no whole number (a rank), a text or a boolean, or more than 10 keys: left out",
    "rule_not_table": "an entry of a loop rule is not a table and was left out",
    "rule_value": "a loop rule holds a key that is not text or checked_by, or a value that is not a text: left out",
    "rules_cut": "a loop holds more than 50 rules; the rest were left out",
    "ask_not_table": "a step ask is not a table of tokens set to true, left out",
    "step_not_table": "an entry of steps is not a table and was left out",
    "body_missing": "body file cannot be read, so no body is stored",
    "body_name": "body_file is not a plain file name beside the record, so no body is stored",
    "body_cut": "body file exceeds 100000 bytes, truncated",
    "body_chars": "body file: control or format characters were removed",
    "replaces_bad": "replaces does not name a record of the form <id> or <id>@<version>, read as none",
    "date_bad": "{f} is not a date YYYY-MM-DD, read as none",
}
GAP_FIELD = {
    "not_text": "wrong type: {f} is not a text, read as missing",
    "not_list": "wrong type: {f} is not a list, read as empty",
    "invisible": "{f}: invisible or control characters were removed",
    "cut_text": "cut: {f} is longer than {cap} characters",
    "bad_entries": "{f}: entries that are not texts were left out",
    "not_table": "wrong type: {f} is not a table, read as missing",
}
DEFAULT_ROWS = {
    "automation_mode": "automation_mode: manual (default)",
    "action_effect": "action_effect: destructive (default, unknown)",
    "gate": "gate: two-person (default, unknown)",
    "version": "version: 1 (default)",
    "created": "created: {d} (default, the date of the add)",
    "tool_effect": "action_effect: destructive (default, unknown)",
    "reversible": "reversible: unknown (default)",
}
REF_GAP = {
    "none": "names no item of the {t} catalogue",
    "many": "names {n} items of the {t} catalogue: a person must choose",
}
REF_DEFAULT = {
    "no_snapshot": "references: not checked (no catalogue for {t})",
    "no_reference": "references: not checked (an entry is not of the form <token>:<id>)",
}
REF_REASON = {
    "no_snapshot": "no catalogue for {t}",
    "no_reference": "an entry is not of the form <token>:<id>",
}
CHECK_FIELD = {"loop": "item", "tool": "points_at"}
