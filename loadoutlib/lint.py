"""The independent checker of a LOADOUT data folder.

Written from the design (docs/design.md with its family rulings, docs/decisions.md and the outline) alone. It imports the
standard library only and shares no code with the library it checks: the canonical JSON, the hashes, the one-line reading of
text, the IDs, the derived states and the caution tables are all stated again here.

    check_folder(path, catalogues=(), as_of=None) -> (problems, notes)
    derive_states(path)                          -> {"<id>@<version>": state}
    derive_kit(path, role, loop=None, catalogues=(), overlay_gates=None) -> dict
    check_answer(document, path, as_of=None, catalogues=()) -> problems
    check_kit(document, path, catalogues=(), overlay_gates=None, loop=None) -> problems
    python3 -m loadoutlib.lint --data DIR [--catalogue FILE]... [--as-of D] [--json]

A problem is a break of something the design or a family ruling says plainly. A note is a point the design leaves open, an
odd thing that is not forbidden, a gap (a reference to a record that is not stored: family ruling 4) or a stale reference:
nothing a person must fix. Each line starts with the invariant it concerns (`K05`) or with `FILE`, `SCHEMA`, `REF`, `GAP`,
`NOTE`. Exit: 0 clean, 1 a problem, 3 only notes, 2 the folder cannot be read or an argument is bad.
"""
import argparse
import datetime
import getpass
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata

# ---- the design's words, stated again -------------------------------------------------------------------------------

PREFIX = {"loop": "loop", "sop": "sop", "action": "action", "role": "role", "persona": "persona", "skill": "skill",
          "knowledge": "know", "objective": "obj", "utility": "util", "tool": "tool", "memory": "mem", "group": "group"}
KIND_OF_PREFIX = {v: k for k, v in PREFIX.items()}
KINDS = tuple(PREFIX)
STATES = ("draft", "approved-stated", "rejected-stated", "superseded")
GATES = ("none", "approve", "two-person")
GATE_RANK = {"none": 0, "approve": 1, "two-person": 2}
MODES = ("manual", "semi", "auto")
MODE_RANK = {"manual": 0, "semi": 1, "auto": 2}
EFFECTS = ("read-only", "changes", "destructive")
EFFECT_RANK = {"read-only": 0, "changes": 1, "destructive": 2}
REVERSIBLE = ("true", "false", "unknown")
MEMORY_KINDS = ("fact", "preference", "correction", "pointer")
DECISION_WORDS = ("approve", "reject")
TRUST_WORDS = ("skeleton", "drafted", "reviewed", "tested")
DANGER_CLASSES = ("fetch-and-run", "obscured", "instruction", "weakens-defence", "grants-access", "wipe",
                  "command-shape")
COMPUTED_KEYS = ("state", "trust_status", "status", "effective_gate", "effective_mode")
TEXT_CAP = 1000
TAG_CAP = 200
TAGS_MAX = 20
GAP_CAP = 20
BODY_BYTES = 100000
FILE_BYTES = 1 << 20
SNAPSHOT_ITEMS_CAP = 20000
STATED_NOTE = "stated: this decision is a claim written in a file, not an authenticated record"
STALE_NOTE = "stale: the decision was written against a different version of the record"

SLUG = r"[a-z0-9][a-z0-9-]{0,59}"
ID_RE = re.compile(r"(loop|sop|action|role|persona|skill|know|obj|util|tool|mem|group|unknown)\.(" + SLUG + r")\Z")
REC_FILE = re.compile(r"((?:loop|sop|action|role|persona|skill|know|obj|util|tool|mem|group|unknown)\." + SLUG +
                      r")@(0|[1-9][0-9]*)\.json\Z")
BODY_FILE = re.compile(r"((?:loop|sop|action|role|persona|skill|know|obj|util|tool|mem|group|unknown)\." + SLUG +
                       r")@(0|[1-9][0-9]*)-body\.md\Z")
DEC_FILE = re.compile(r"DEC-(\d{4})\.json\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
TOKEN = re.compile(r"[a-z][a-z0-9]{1,15}\Z")
ITEM_PIECES = re.compile(r"[^A-Za-z0-9._:@-]+")
SAFE_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]*\Z")

COMMON = ("schema", "id", "kind", "title", "version", "replaces", "tags", "defaults", "gap_notes", "created",
          "review_date", "reference_checks", "content_hash")
REFKEYS = ()
KIND_FIELDS = {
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
}
MEMBER_KEYS = ("ref", "count", "why")
GROUP_MEMBER_KINDS = ("role", "persona")
COUNT_CAP = 1_000_000
NOT_YET = "not yet in this loadout"
GROUP_OF_ONE = "a group of one member may be a profile rather than a group"
TYPE_WORD = re.compile(r"[a-z0-9][a-z0-9._-]{0,59}\Z")
LOOP_STEP = ("name", "action", "sop", "item", "inputs", "outputs", "waits_for", "stop_condition", "gate")
HUB_STEP = ("id", "phase", "hand_in", "arguments", "argument_files", "doer", "needs_back", "ask", "next")
PHASE_TOKENS = ("hunt", "clear", "harden", "assess", "s2t", "learn", "asq", "goals", "loadout", "detect", "publish", "plans",
                "dissect", "eval", "path", "case", "hub", "notes")
DOER_SHAPES = ("person", "single-agent", "curated-swarm", "graph")
# copied from RUNNER_OWNED of the hub's reader (HUB hublib/loop.py): the options its runner supplies itself; a test compares them
RUNNER_OWNED = ("--case", "--made-at", "--out", "--context", "--json", "--ask", "--help", "-h")
ARG_OPTION = re.compile(r"--[A-Za-z0-9][A-Za-z0-9-]{0,39}")
REFUSED = "; a hub will refuse to run a loop holding it"
NEEDS_BACK = ("outcomes", "ledger", "decisions")
RECORD_KINDS = ("outcomes", "issues", "decisions", "proposals", "notices", "ledgers")
HAND_IN_SLOT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,99}\Z")
ARG_METACHARS = frozenset(";|&$`<>(){}[]*?!\\\"'")
STEP_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,59}\Z")
SOP_STEP = ("name", "text", "references")
DECISION_KEYS = ("schema", "id", "target", "target_version", "target_sha256", "decision", "by", "date", "reason")

# the gap notes the design names for an absent or empty field (design 2.4)
ABSENT_GAP = {
    ("*", "title"): "title not stated",
    ("loop", "trigger"): "loop states no trigger",
    ("loop", "steps"): "loop has no steps",
    ("sop", "steps"): "sop has no steps",
    ("action", "authority"): "action names no authority",
    ("action", "prerequisites"): "action states no prerequisites",
    ("role", "purpose"): "role states no purpose",
    ("role", "actions"): "role names no actions",
    ("persona", "text"): "persona states no text",
    ("group", "purpose"): "group states no purpose",
    ("group", "type"): "group states no type",
    ("group", "members"): "group has no members",
    ("skill", "needs"): "skill states no needs",
    ("knowledge", "source"): "knowledge names no source",
    ("objective", "statement"): "objective states no statement",
    ("utility", "description"): "utility states no description",
    ("tool", "interface"): "tool states no interface",
    ("tool", "points_at"): "tool has no points_at",
    ("memory", "memory_kind"): "memory states no kind",
    ("memory", "scope"): "memory names no scope",
    ("memory", "text"): "memory states no text",
}
UNKNOWN_KIND_GAP = "kind not in the known list, kept as unknown"
# the defaults rows the design names, with the value each says was applied
DEFAULT_ROW = {
    ("loop", "automation_mode"): ("automation_mode: manual (default)", "manual"),
    ("action", "action_effect"): ("action_effect: destructive (default, unknown)", "destructive"),
    ("action", "gate"): ("gate: two-person (default, unknown)", "two-person"),
    ("action", "reversible"): ("reversible: unknown (default)", "unknown"),
    ("tool", "action_effect"): ("action_effect: destructive (default, unknown)", "destructive"),
    ("*", "version"): ("version: 1 (default)", 1),
}
CREATED_ROW = re.compile(r"created: (\d{4}-\d{2}-\d{2}) \(default, the date of the add\)\Z")
REFERENCES_ROW = re.compile(r"references: not checked \((no catalogue for [a-z][a-z0-9]*|an entry is not of the form "
                            r"<token>:<id>)\)\Z")
REF_GAP = re.compile(r"names (no item|\d+ items) of the [a-z][a-z0-9]* catalogue(: a person must choose)?\Z")
GRANT_KEYS = ("gate", "authority", "action", "actions", "grants", "grant", "allows", "permits", "permission",
              "permissions", "approves", "approval")
PERSON_KEYS = ("by", "approved_by", "rejected_by", "decided_by", "person", "holder", "owner", "author")


class FolderUnreadable(Exception):
    """The data folder itself cannot be read (exit 2)."""


class UnknownId(Exception):
    """A role (or a loop of a role) the kit was asked for is not stored (exit 2 of `loadout kit`)."""


# ---- canonical JSON, hashes, the one-line reading -------------------------------------------------------------------

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def fold_line(text, cap=TEXT_CAP):
    """Family ruling 2: NFKC; format characters out; white space (tab and newline included) folded to one space; other
    control characters and lone surrogates out; stripped; cut at the cap."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")
    t = " ".join(t.split())
    t = "".join(c for c in t if unicodedata.category(c) not in ("Cc", "Cs"))
    t = " ".join(t.split())
    return t[:cap]


def _hidden(text, allow_newline=False):
    for c in text:
        if allow_newline and c == "\n":
            continue
        if unicodedata.category(c) in ("Cc", "Cf", "Cs"):
            return True
    return False


def _isint(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _isstr(x):
    return isinstance(x, str)


def _list(x):
    return x if isinstance(x, list) else []


def _dict(x):
    return x if isinstance(x, dict) else {}


def _date(x):
    if not (_isstr(x) and DATE.match(x)):
        return False
    try:
        datetime.date.fromisoformat(x)
    except ValueError:
        return False
    return True


def _empty(v):
    return v is None or (_isstr(v) and not v.strip()) or (isinstance(v, list) and not v)


def is_date(x):
    """Whether x is a real YYYY-MM-DD date."""
    return _date(x)


def _short(x, n=40):
    return fold_line(str(x))[:n]


def defined_keys(kind):
    return COMMON + KIND_FIELDS.get(kind, ()) + REFKEYS


def record_hash(rec):
    """Family ruling 1: every key the schema defines EXCEPT content_hash."""
    keys = defined_keys(rec.get("kind") if _isstr(rec.get("kind")) else "")
    return sha({k: v for k, v in rec.items() if k in keys and k != "content_hash"})


def binding_hash(rec):
    """What a decision binds to: every key the schema defines, content_hash included."""
    keys = defined_keys(rec.get("kind") if _isstr(rec.get("kind")) else "")
    return sha({k: v for k, v in rec.items() if k in keys})


def _safe(fn, *a):
    try:
        return fn(*a)
    except (ValueError, TypeError, RecursionError):
        return None


# ---- reading the folder ---------------------------------------------------------------------------------------------

class _Report:
    def __init__(self):
        self.problems = set()
        self.notes = set()

    def hard(self, code, where, message):
        self.problems.add(f"{code} {where}: {message}")

    def soft(self, where, message, code="NOTE"):
        self.notes.add(f"{code} {where}: {message}")


def _no_float(text):
    raise ValueError("a floating-point number (design: no float)")


def _no_constant(text):
    raise ValueError("NaN or Infinity (not JSON)")


def _pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("a key twice: " + _short(key))
        seen[key] = value
    return seen


def _load_json(raw):
    text = raw.decode("utf-8")
    if text.startswith("﻿"):
        text = text[1:]
    return json.loads(text, object_pairs_hook=_pairs, parse_float=_no_float, parse_constant=_no_constant)


class _Folder:
    """The records and decisions of a data folder, read as data. `recs` maps (id, version) to (file, record); `decs` maps a
    DEC id to (file, record). The key of a record is the one its file name gives."""

    def __init__(self, path, rep=None, view=None):
        self.path = path
        self.view = view          # None, or {"records/<name>": text, "decisions/<name>": text}: the folder as it would be
        self.rep = rep or _Report()
        self.recs = {}
        self.decs = {}
        self.bodies = {}
        try:
            if view is None and not os.path.isdir(path):
                raise FolderUnreadable("not a folder")
            if view is None:
                os.listdir(path)
        except OSError as e:
            raise FolderUnreadable(e.__class__.__name__)
        found = False
        for sub in ("records", "decisions"):
            if view is not None:
                names = sorted(n.split("/", 1)[1] for n in view if n.startswith(sub + "/") and "/" not in n[len(sub) + 1:])
                if not names:
                    continue
                found = True
                for name in names:
                    (self._record if sub == "records" else self._decision)(os.path.join(path, sub), sub, name)
                continue
            base = os.path.join(path, sub)
            if os.path.islink(base) or (os.path.exists(base) and not os.path.isdir(base)):
                self.rep.hard("FILE", sub, "not a folder")
                continue
            if not os.path.isdir(base):
                continue
            found = True
            try:
                names = sorted(os.listdir(base))
            except OSError:
                raise FolderUnreadable(sub)
            for name in names:
                (self._record if sub == "records" else self._decision)(base, sub, name)
        if not found:
            self.rep.soft(".", "no records or decisions folder is there")
        seen = {}
        for (rid, ver), (file, rec) in sorted(self.recs.items()):
            pair = (rec.get("id"), rec.get("version")) if _isstr(rec.get("id")) and _isint(rec.get("version")) else None
            if pair is not None:
                if pair in seen:
                    self.rep.hard("K31", file, f"duplicate: {pair[0]}@{pair[1]} is also in {seen[pair]}")
                seen.setdefault(pair, file)

    def _read(self, base, sub, name):
        file = f"{sub}/{name}"
        full = os.path.join(base, name)
        if self.view is not None:
            raw = self.view[file].encode("utf-8")
            if not raw.strip():
                self.rep.hard("FILE", file, "unreadable: an empty or unreadable file")
                return None
            try:
                rec = _load_json(raw)
            except (OSError, ValueError, RecursionError) as e:
                self.rep.hard("FILE", file, "unreadable: " + fold_line(e.__class__.__name__ + " " + str(e))[:120])
                return None
            if not isinstance(rec, dict):
                self.rep.hard("FILE", file, "not a JSON object")
                return None
            return file, rec
        if os.path.islink(full) or not os.path.isfile(full):
            self.rep.hard("FILE", file, "not a regular file")
            return None
        try:
            if os.path.getsize(full) > FILE_BYTES:
                self.rep.hard("FILE", file, "larger than 1 MiB")
                return None
            with open(full, "rb") as fh:
                raw = fh.read()
            rec = _load_json(raw)
        except (OSError, ValueError, RecursionError) as e:
            self.rep.hard("FILE", file, "unreadable: " + fold_line(e.__class__.__name__ + " " + str(e))[:120])
            return None
        if not isinstance(rec, dict):
            self.rep.hard("FILE", file, "not a JSON object")
            return None
        return file, rec

    def _record(self, base, sub, name):
        if BODY_FILE.match(name):
            self.bodies[name] = os.path.join(base, name)
            return
        if not name.endswith(".json"):
            self.rep.soft(f"{sub}/{name}", "a file that is not a record name of this folder, not read")
            return
        m = REC_FILE.match(name)
        if not m:
            self.rep.hard("FILE", f"{sub}/{name}", "a .json file that is not named <id>@<version>.json")
            return
        got = self._read(base, sub, name)
        if got is None:
            return
        file, rec = got
        rid, ver = m.group(1), int(m.group(2))
        if ver < 1:
            self.rep.hard("K31", file, "version 0: versions are 1, 2, ...")
        self.recs[(rid, ver)] = (file, rec)

    def _decision(self, base, sub, name):
        if not name.endswith(".json"):
            self.rep.soft(f"{sub}/{name}", "a file that is not a decision name of this folder, not read")
            return
        if not DEC_FILE.match(name):
            self.rep.hard("FILE", f"{sub}/{name}", "a .json file that is not named DEC-NNNN.json")
            return
        got = self._read(base, sub, name)
        if got is not None:
            self.decs[name[:-5]] = got

    # -- lookups
    def versions(self, rid):
        return sorted(v for (i, v) in self.recs if i == rid)

    def live(self, rid):
        """(version, record) of the highest stored version, or None."""
        vs = self.versions(rid)
        return (vs[-1], self.recs[(rid, vs[-1])][1]) if vs else None

    def ids(self):
        return sorted({i for (i, _) in self.recs})


# ---- derived states ---------------------------------------------------------------------------------------------------

def _number(did):
    m = re.search(r"(\d+)\Z", did)
    return int(m.group(1)) if m else -1


REPLACES_RE = re.compile(r"((?:loop|sop|action|role|persona|skill|know|obj|util|tool|mem|group|unknown)\." + SLUG +
                         r")(?:@([1-9][0-9]*))?\Z")


def _replace_targets(fold, key, text):
    """The stored (id, version) keys the record `key` names in `replaces` (ruling R4 of the reconciliation): `<id>@<n>` names
    that version, `<id>` every stored version of that ID except this record and the later ones of its own ID."""
    m = REPLACES_RE.match(text) if _isstr(text) else None
    if not m:
        return []
    rid, ver = m.group(1), m.group(2)
    if ver is not None:
        return [(rid, int(ver))] if (rid, int(ver)) in fold.recs else []
    return [(rid, v) for v in fold.versions(rid) if not (rid == key[0] and v >= key[1])]


def _replaced_keys(fold):
    """The (id, version) keys another record's `replaces` names."""
    out = set()
    for key, (_, rec) in fold.recs.items():
        for target in _replace_targets(fold, key, rec.get("replaces")):
            if target != key:
                out.add(target)
    return out


def _valid_decisions(fold, key):
    """The DEC ids with a decision word bound to this exact record version and its current hash."""
    rid, ver = key
    rec = fold.recs[key][1]
    h = _safe(binding_hash, rec)
    out = []
    for did, (_, d) in fold.decs.items():
        if (d.get("target") == rid and _isint(d.get("target_version")) and d.get("target_version") == ver
                and d.get("decision") in DECISION_WORDS and h is not None and d.get("target_sha256") == h):
            out.append(did)
    return out


def _dec_key(fold, did):
    d = fold.decs[did][1]
    return (d.get("date") if _date(d.get("date")) else "", _number(did))


def _state_of(fold, key, replaced):
    rid, ver = key
    if ver < max(fold.versions(rid)) or key in replaced:
        return "superseded"
    valid = _valid_decisions(fold, key)
    if not valid:
        return "draft"
    win = max(valid, key=lambda d: _dec_key(fold, d))
    return "approved-stated" if fold.decs[win][1]["decision"] == "approve" else "rejected-stated"


def _states(fold):
    replaced = _replaced_keys(fold)
    return {key: _state_of(fold, key, replaced) for key in sorted(fold.recs)}


def derive_states(path):
    """{"<id>@<version>": state} for every stored record version, from the records alone. A folder that cannot be read
    raises FolderUnreadable."""
    return {f"{i}@{v}": s for (i, v), s in _states(_Folder(path)).items()}


# ---- the checks over records ----------------------------------------------------------------------------------------

def _walk(value, path=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, value


def _keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from _keys(v)


def _generic(rep, file, rec, tags_cap=True):
    for key in _keys(rec):
        if key in COMPUTED_KEYS:
            rep.hard("K03", file, f"holds a computed field `{key}`")
    for path, value in _walk(rec):
        if _isstr(value):
            code = "K11" if path.startswith("gap_notes") else "K27"
            if _hidden(value):
                rep.hard(code, file, f"{path} holds a tab, a newline, a control or a format character")
            elif fold_line(value, 10 ** 9) != value:
                rep.soft(file, f"{path} is not one folded line (family ruling 2)", "K12")
            cap = TAG_CAP if path.startswith("tags[") else TEXT_CAP
            if len(value) > cap:
                rep.hard("K11" if path.startswith("gap_notes") else "K12", file,
                         f"{path} is longer than {cap} characters")
            if "[withheld:" in value.lower():
                rep.soft(file, f"{path} imitates the placeholder: it will be withheld as obscured (ruling 3)", "K13")
        elif isinstance(value, float):
            rep.hard("K02", file, f"{path} is a floating-point number")


def _ok_strn(x):
    return x is None or _isstr(x)


def _ok_liststr(cap):
    return lambda x: isinstance(x, list) and len(x) <= cap and all(_isstr(i) for i in x)


def _ok_hex(x):
    return _isstr(x) and bool(HEX64.match(x))


def _ok_hexn(x):
    return x is None or _ok_hex(x)


def _ok_datn(x):
    return x is None or _date(x)


def _ok_catalogue(x):
    return x is None or (isinstance(x, dict) and set(x) == {"library", "version", "content_sha256"}
                         and _isstr(x["library"]) and _isstr(x["version"]) and _ok_hex(x["content_sha256"]))


def _ok_checks(x):
    """`reference_checks`: a list of rows {ref, checked, catalogue, item_sha256, reason} (ruling R2 of the reconciliation)."""
    return isinstance(x, list) and len(x) <= 1000 and all(
        isinstance(r, dict) and set(r) == {"ref", "checked", "catalogue", "item_sha256", "reason"} and _isstr(r["ref"])
        and isinstance(r["checked"], bool) and _ok_catalogue(r["catalogue"]) and _ok_hexn(r["item_sha256"])
        and _ok_strn(r["reason"]) for r in x)


def _ok_reversible(x):
    return _isstr(x)


def _ok_count(x):
    return type(x) is int and 1 <= x <= COUNT_CAP


def _ok_members(x):
    return isinstance(x, list) and len(x) <= 50 and all(
        isinstance(m, dict) and _isstr(m.get("ref")) and bool(m["ref"].strip()) and ("count" not in m or _ok_count(m["count"]))
        and ("why" not in m or _isstr(m["why"])) for m in x)


def _ok_steps(x):
    return isinstance(x, list) and len(x) <= 50 and all(isinstance(s, dict) for s in x)


KIND_SPEC = {
    "loop": {"trigger": _isstr, "automation_mode": _isstr, "steps": _ok_steps, "orient": lambda x: isinstance(x, dict),
             "rule": lambda x: isinstance(x, list) and len(x) <= 50 and all(isinstance(r, dict) for r in x)},
    "sop": {"steps": _ok_steps},
    "action": {"action_effect": _isstr, "reversible": _ok_reversible, "gate": _isstr, "authority": _ok_strn,
               "prerequisites": _isstr},
    "role": {"purpose": _isstr, "actions": _ok_liststr(50), "loops": _ok_liststr(50), "skills": _ok_liststr(50),
             "tools": _ok_liststr(50), "knowledge": _ok_liststr(50), "memories": _ok_liststr(50),
             "framework_ref": _ok_strn},
    "persona": {"text": _isstr, "role": _ok_strn, "knowledge": _ok_liststr(50)},
    "group": {"purpose": _isstr, "type": _isstr, "members": _ok_members, "lead": _ok_strn, "notes": _ok_strn},
    "skill": {"needs": _isstr, "tools": _ok_liststr(20), "knowledge": _ok_liststr(20)},
    "knowledge": {"body_file": _ok_strn, "body_sha256": _ok_hexn, "source": _isstr, "date": _ok_datn},
    "objective": {"statement": _isstr, "goals_ref": _ok_strn},
    "utility": {"description": _isstr, "format": _ok_strn, "check_routine": _ok_strn},
    "tool": {"interface": _isstr, "action_effect": _isstr, "prerequisites": _isstr, "points_at": _ok_strn},
    "memory": {"memory_kind": _isstr, "scope": _ok_liststr(50), "source": _isstr, "date": _ok_datn, "text": _isstr},
}
COMMON_SPEC = {"schema": _isstr, "id": _isstr, "kind": _isstr,
               "title": _isstr, "version": lambda x: _isint(x), "replaces": _ok_strn,
               "tags": _ok_liststr(TAGS_MAX), "defaults": _ok_liststr(10 ** 6), "gap_notes": _ok_liststr(GAP_CAP),
               "created": _date, "content_hash": _ok_hex,
               "review_date": _ok_datn, "reference_checks": lambda x: _ok_checks(x)}
REQUIRED_COMMON = ("schema", "id", "kind", "version", "created", "content_hash")


def _vocab_note(rep, file, field, value, words, reading):
    if _isstr(value) and value not in words:
        rep.soft(file, f"`{field}` word `{_short(value)}` is not in the vocabulary, read as {reading}", "NOTE")


def _split_ref(text):
    """`<token>:<id>` -> (token, id) or None."""
    if not _isstr(text) or ":" not in text:
        return None
    tok, rest = text.split(":", 1)
    if not TOKEN.match(tok) or not rest:
        return None
    return tok, rest


def _refs_of(kind, rec):
    """Every `<token>:<id>` reference of a record, as raw strings."""
    out = []
    if kind == "loop":
        for s in _list(rec.get("steps")):
            if isinstance(s, dict) and _isstr(s.get("item")):
                out.append(s["item"])
    elif kind == "sop":
        for s in _list(rec.get("steps")):
            if isinstance(s, dict):
                out += [r for r in _list(s.get("references")) if _isstr(r)]
    elif kind == "action" and _split_ref(rec.get("authority")):
        out.append(rec["authority"])
    elif kind == "objective" and _isstr(rec.get("goals_ref")):
        out.append(rec["goals_ref"])
    elif kind == "tool" and _isstr(rec.get("points_at")) and rec["points_at"].startswith("scripts:"):
        out.append(rec["points_at"].split("@", 1)[0])
    return out


def item_pieces(text):
    """Design 2.7's `piece`: split at every character that is not A-Z a-z 0-9 . _ : @ -, strip one trailing dot."""
    out = []
    for piece in ITEM_PIECES.split(text):
        if piece.endswith("."):
            piece = piece[:-1]
        if piece:
            out.append(piece)
    return out


def _matches(snap, rest):
    return sorted({p for p in item_pieces(rest) if p in snap["items"]})


# a narrow heuristic for a command line in a tool record: a shell program followed by an argument at the start of the text
# or after a shell separator; a long option; a prompt sign; a pipe into a shell; a command substitution; backticks.
_SHELL = r"(?:sudo|curl|wget|bash|sh|zsh|python3?|powershell|pwsh|ssh|nc|rm|chmod|chown|pip3?|npm|git|docker|kubectl)"
COMMAND_SHAPES = (
    re.compile(r"(?:^|[;&|(`]\s*|\$\(\s*)" + _SHELL + r"\s+[-./~\w$]"),
    re.compile(r"(?:^|\s)--[a-z][a-z0-9-]{1,}(?:[=\s]|$)"),
    re.compile(r"^\s*[$#>]\s+\S"),
    re.compile(r"\|\s*(?:sh|bash|zsh)\b"),
    re.compile(r"\$\(|`[^`]+`|&&|\|\|"),
)


def looks_like_command(text):
    return any(p.search(text) for p in COMMAND_SHAPES)


def _check_common(rep, file, rec, key):
    rid, ver = key
    for k in REQUIRED_COMMON:
        if k not in rec:
            rep.hard("SCHEMA", file, f"missing key `{k}`")
    for k, ok in COMMON_SPEC.items():
        if k in rec and not ok(rec[k]):
            code = {"id": "K01", "content_hash": "K02", "version": "K31", "created": "K16"}.get(k, "SCHEMA")
            rep.hard(code, file, f"`{k}` has the wrong type or shape")
    if rec.get("schema") != "loadout-record/1":
        rep.hard("SCHEMA", file, "schema is not loadout-record/1")
    kind = rec.get("kind")
    m = ID_RE.match(rec["id"]) if _isstr(rec.get("id")) else None
    if _isstr(rec.get("id")):
        if rec["id"] != rid:
            rep.hard("K31", file, "id does not match the file name")
        if not m:
            rep.hard("K01", file, "id is not <prefix>.<slug> with a prefix of the design and a slug of the design")
        elif _isstr(kind) and kind in PREFIX and PREFIX[kind] != m.group(1):
            rep.hard("K01", file, f"id prefix `{m.group(1)}.` does not match kind `{kind}`")
    if _isint(rec.get("version")) and rec["version"] != ver:
        rep.hard("K31", file, "version does not match the file name")
    if _isstr(kind) and kind not in PREFIX:
        if kind == "unknown":
            if UNKNOWN_KIND_GAP not in _list(rec.get("gap_notes")):
                rep.soft(file, f"kind is unknown without the gap note `{UNKNOWN_KIND_GAP}`", "NOTE")
        else:
            rep.soft(file, f"kind `{_short(kind)}` is not in the vocabulary (the design keeps it as `unknown`)", "NOTE")
    if (_isstr(rec.get("kind")) and rec.get("kind") in PREFIX) or rec.get("kind") == "unknown":
        pass
    for k in rec:
        if k not in defined_keys(kind if _isstr(kind) and kind in PREFIX else "") and k not in COMPUTED_KEYS:
            rep.soft(file, f"unknown key `{_short(k)}` (it changes neither hash)", "NOTE")
    # hash (K02, K32)
    if _ok_hex(rec.get("content_hash")):
        h = _safe(record_hash, rec)
        if h is not None and h != rec["content_hash"]:
            rep.hard("K02", file, "content_hash does not recompute from the stored fields (family ruling 1)")
    # gap notes and defaults (K26, ruling 6)
    gaps = [g for g in _list(rec.get("gap_notes")) if _isstr(g)]
    full = len(gaps) >= GAP_CAP
    kk = kind if _isstr(kind) and kind in PREFIX else None

    def expect_gap(text, condition):
        if condition and text not in gaps and not full:
            rep.soft(file, f"expected the gap note: {text}", "K26")
        if not condition and text in gaps:
            rep.soft(file, f"gap note says something the record does not show: {text}", "K26")

    expect_gap(ABSENT_GAP[("*", "title")], _empty(rec.get("title")))
    if kk:
        for (kd, field), text in ABSENT_GAP.items():
            if kd == kk:
                expect_gap(text, _empty(rec.get(field)))
        for field, ok in KIND_SPEC[kk].items():
            if field not in rec and (kk, field) not in ABSENT_GAP and (kk, field) not in DEFAULT_ROW \
                    and field not in ("reversible", "format", "check_routine", "framework_ref", "goals_ref",
                                      "body_file", "body_sha256", "date", "role", "authority", "tools",
                                      "knowledge", "skills", "loops", "memories", "actions", "scope", "orient", "rule", "lead", "notes"):
                if not any(field in g for g in gaps):
                    rep.soft(file, f"missing key `{field}` and no gap note names it", "K26")
    defaults = [d for d in _list(rec.get("defaults")) if _isstr(d)]
    for row in defaults:
        known = [(k, v) for k, v in DEFAULT_ROW.items() if v[0] == row]
        made = CREATED_ROW.match(row)
        if known:
            belongs = [(k, v) for k, v in known if k[0] in ("*", kk)]
            if not belongs:
                rep.soft(file, f"defaults row `{row}` does not belong to this kind", "K26")
            else:
                (kd, field), (_, val) = belongs[0]
                if field in rec and rec[field] != val:
                    rep.soft(file, f"defaults row `{row}` but the record holds another value", "K26")
        elif made:
            if rec.get("created") != made.group(1):
                rep.soft(file, f"defaults row `{row}` but the record holds another value", "K26")
        elif not REFERENCES_ROW.match(row):
            rep.soft(file, "a defaults row in a wording the design does not give", "K26")
    if kk:
        for (kd, field), (row, val) in DEFAULT_ROW.items():
            if kd in ("*", kk) and field not in rec and row not in defaults:
                rep.soft(file, f"`{field}` is absent and the defaults row `{row}` is not there", "K26")


def _check_steps(rep, file, rec, kind):
    steps = rec.get("steps")
    if not isinstance(steps, list):
        return
    names = []
    for n, s in enumerate(steps, 1):
        if not isinstance(s, dict):
            continue
        where = f"{file} step {n}"
        spec = LOOP_STEP if kind == "loop" else SOP_STEP
        for f in spec:
            if f not in s:
                rep.soft(where, f"missing key `{f}`", "NOTE")
        for f in s:
            if f not in spec and not (kind == "loop" and f in HUB_STEP):
                rep.soft(where, f"unknown key `{_short(f)}`", "NOTE")
        for f in ("name", "inputs", "outputs", "waits_for", "stop_condition", "text"):
            if f in s and not _isstr(s[f]):
                rep.hard("SCHEMA", where, f"`{f}` is not a text")
        if kind == "loop":
            for f in ("action", "sop", "item", "gate"):
                if f in s and not _ok_strn(s[f]):
                    rep.hard("SCHEMA", where, f"`{f}` is not a text or null")
            if _isstr(s.get("action")) and not re.match(r"action\.", s["action"]):
                rep.soft(where, "`action` is not an action ID", "NOTE")
            if _isstr(s.get("sop")) and not re.match(r"sop\.", s["sop"]):
                rep.soft(where, "`sop` is not an SOP ID", "NOTE")
            if _isstr(s.get("item")) and not _split_ref(s["item"]):
                rep.soft(where, "`item` is not a <token>:<id> reference", "NOTE")
            if s.get("gate") is not None:
                _vocab_note(rep, where, "gate", s["gate"], GATES, "two-person")
            _check_hub_keys(rep, where, s)
        else:
            refs = s.get("references")
            if "references" in s and not (isinstance(refs, list) and len(refs) <= 20 and all(_isstr(r) for r in refs)):
                rep.hard("SCHEMA", where, "`references` is not a list of at most 20 texts")
            for r in _list(refs):
                if _isstr(r) and not _split_ref(r):
                    rep.soft(where, "a reference that is not <token>:<id>", "NOTE")
        if _isstr(s.get("name")):
            if not s["name"].strip():
                rep.soft(where, "a step with no name", "NOTE")
            names.append(s["name"])
    if len(set(names)) != len(names):
        rep.soft(file, "two steps of one record share a name (a step gap names its step by name)", "NOTE")


def _hub_list(rep, where, s, key, cap):
    """The entries of a list key of a step, or None where the key is absent or is not a list of at most `cap` texts."""
    if key not in s:
        return None
    value = s[key]
    if not (isinstance(value, list) and len(value) <= cap and all(_isstr(x) for x in value)):
        rep.hard("SCHEMA", where, f"`{key}` is not a list of at most {cap} texts")
        return None
    return value


def _known_hand_in(rule):
    if rule in ("own-latest", "ledger:latest", "ledger:blank", "catalogues:*"):
        return True
    head, _, tail = rule.partition(":")
    if head in ("latest", "earlier"):
        return tail in PHASE_TOKENS
    if head in ("inputs", "catalogues"):
        return bool(HAND_IN_SLOT.match(tail)) and ".." not in tail
    return head == "records" and tail in RECORD_KINDS


def _looks_like_a_path_or_a_command(arg):
    return ("/" in arg or "\\" in arg or arg.startswith("~") or ".." in arg or bool(re.match(r"[A-Za-z]:", arg))
            or any(c in ARG_METACHARS for c in arg) or any(ord(c) < 32 for c in arg))


def _check_argument_files(rep, where, s):
    """`argument_files`: a table of option name -> one hand_in rule; an option is `--` and a plain token."""
    if "argument_files" not in s:
        return
    files = s["argument_files"]
    if not (isinstance(files, dict) and len(files) <= 10 and all(_isstr(k) and _isstr(v) for k, v in files.items())):
        rep.hard("SCHEMA", where, "`argument_files` is not a table of at most 10 options, each with one rule text")
        return
    fixed = {a.split("=")[0] for a in s.get("arguments", ()) if isinstance(s.get("arguments"), list) and _isstr(a)}
    for option, rule in files.items():
        if not ARG_OPTION.fullmatch(option):
            rep.hard("ARGS", where, "an `argument_files` option is not `--` and a plain token of letters, digits and `-`")
            continue
        if option in RUNNER_OWNED:
            rep.soft(where, f"`argument_files` option `{option}` is one the runner supplies itself" + REFUSED, "NOTE")
        elif option in fixed:
            rep.soft(where, f"`argument_files` option `{option}` is also in `arguments`" + REFUSED, "NOTE")
        if not _known_hand_in(rule):
            rep.soft(where, f"`argument_files` rule `{_short(rule)}` of `{option}` is of no known form" + REFUSED, "NOTE")
        elif rule.startswith("records:") or rule in ("catalogues:*", "ledger:blank"):
            rep.soft(where, f"`argument_files` rule `{_short(rule)}` of `{option}` cannot name one file" + REFUSED, "NOTE")


def _check_hub_keys(rep, where, s):
    """The keys the family's hub reads in a loop step (docs/notes.md, "Loop steps the hub reads"). A word that is not known is a
    note, read cautiously; a wrong type, and an argument that looks like a path or a command, are problems."""
    for key in ("id", "phase"):
        if key in s and not _isstr(s[key]):
            rep.hard("SCHEMA", where, f"`{key}` is not a text")
    if _isstr(s.get("id")) and not STEP_ID.match(s["id"]):
        rep.soft(where, f"`id` `{_short(s['id'])}` is not one plain token of at most 60 characters", "NOTE")
    if _isstr(s.get("phase")) and s["phase"] not in PHASE_TOKENS:
        rep.soft(where, f"`phase` `{_short(s['phase'])}` is not a known module token" + REFUSED, "NOTE")
    for rule in _hub_list(rep, where, s, "hand_in", 40) or ():
        if not _known_hand_in(rule):
            rep.soft(where, f"`hand_in` rule `{_short(rule)}` is of no known form" + REFUSED, "NOTE")
    for word in _hub_list(rep, where, s, "needs_back", 10) or ():
        if word not in NEEDS_BACK:
            rep.soft(where, f"`needs_back` word `{_short(word)}` is not in the vocabulary, read as it is written" + REFUSED, "NOTE")
    for arg in _hub_list(rep, where, s, "arguments", 40) or ():
        if _looks_like_a_path_or_a_command(arg):
            rep.hard("ARGS", where, "an `arguments` entry looks like a path or holds a shell character: a loop file never names "
                     "a command or a path")
        elif arg.split("=")[0] in RUNNER_OWNED:
            rep.soft(where, f"`arguments` entry `{_short(arg)}` is one the runner supplies itself" + REFUSED, "NOTE")
    _check_argument_files(rep, where, s)
    _hub_list(rep, where, s, "next", 50)
    if "doer" in s:
        doer = s["doer"]
        if not (isinstance(doer, dict) and _isstr(doer.get("role")) and _isstr(doer.get("shape"))
                and set(doer) <= {"role", "shape", "group"} and ("group" not in doer or _isstr(doer["group"]))):
            rep.hard("SCHEMA", where, "`doer` is not a table of a role and a shape, and perhaps a group, all texts")
        else:
            if doer["shape"] not in DOER_SHAPES:
                rep.soft(where, f"`doer.shape` word `{_short(doer['shape'])}` is not in the vocabulary, read as person" + REFUSED, "NOTE")
            if "group" in doer and doer["shape"] in ("person", "single-agent"):
                rep.soft(where, "a group on a step done by one doer", "NOTE")
    if "ask" in s:
        ask = s["ask"]
        if not (isinstance(ask, dict) and all(_isstr(k) and v is True for k, v in ask.items())):
            rep.hard("SCHEMA", where, "`ask` is not a table of tokens set to true")
        else:
            for token in sorted(ask):
                if not (token == "path" and s.get("phase") == "plans"):
                    rep.soft(where, f"`ask` names `{_short(token)}`: only plans may ask path" + REFUSED, "NOTE")


CHECK_TOKEN = re.compile(r"[a-z0-9][a-z0-9._-]{0,59}\Z")


def _check_loop_tables(rep, file, rec):
    """`[orient]` and `[[rule]]` of a loop (docs/notes.md, "Loop tables the hub reads"): a rank is a whole number of 1 or more and
    ask_at (the stricter) is not above tell_at; a rule has a text and a `checked_by`, a token or the word `nothing`. The name of a
    check is not judged: LOADOUT does not know which checks a hub has."""
    orient = rec.get("orient")
    if isinstance(orient, dict):
        for key in ("ask_at", "tell_at"):
            if key in orient and not (_isint(orient[key]) and orient[key] >= 1):
                rep.hard("SCHEMA", file, f"`orient.{key}` is not a whole number of 1 or more (a rank; 1 is the most important)")
        ask, tell = orient.get("ask_at"), orient.get("tell_at")
        if _isint(ask) and _isint(tell) and ask > tell:
            rep.hard("SCHEMA", file, "`orient.ask_at` is above `orient.tell_at`: asked is the stricter, so ask_at must not be "
                     "greater than tell_at")
        for key in orient:
            if key not in ("ask_at", "tell_at"):
                rep.soft(file, f"unknown key `{_short(key)}` in `orient`", "NOTE")
    rules = rec.get("rule")
    for n, rule in enumerate(rules if isinstance(rules, list) else (), 1):
        if not isinstance(rule, dict):
            continue
        where = f"{file} rule {n}"
        if not (_isstr(rule.get("text")) and rule["text"].strip()):
            rep.hard("SCHEMA", where, "a rule has no `text` (one line of words)")
        if not (_isstr(rule.get("checked_by")) and CHECK_TOKEN.match(rule["checked_by"])):
            rep.hard("SCHEMA", where, "a rule has no `checked_by`: a token naming what checks it, or the word `nothing`")
        for key in rule:
            if key not in ("text", "checked_by"):
                rep.soft(where, f"unknown key `{_short(key)}`", "NOTE")


def _check_hub_links(fold, rep, file, rec, live_ids):
    """What a step's keys name in the loop and in the folder: `next` names steps of this loop, a doer role is a stored role."""
    steps = [s for s in _list(rec.get("steps")) if isinstance(s, dict)]
    ids = [s["id"] if _isstr(s.get("id")) else s.get("name") for s in steps]
    ids = [i for i in ids if _isstr(i)]
    for dup in sorted({i for i in ids if ids.count(i) > 1 and any(_isstr(s.get("id")) and s["id"] == i for s in steps)}):
        rep.soft(file, f"two steps of one loop share the id `{_short(dup)}`", "NOTE")
    for s in steps:
        nxt = s.get("next")
        for target in nxt if isinstance(nxt, list) else ():
            if _isstr(target) and target not in ids:
                rep.soft(file, f"`next` names `{_short(target)}`, which is no step of the loop" + REFUSED, "NOTE")
        doer = s.get("doer")
        role = doer.get("role") if isinstance(doer, dict) else None
        if _isstr(role) and doer_role_id(fold, role) is None:
            rep.soft(file, f"names role {_short(role)} as doer, but no record of that ID is stored", "GAP")
        group = doer.get("group") if isinstance(doer, dict) else None
        if _isstr(group) and group.strip():
            hit = fold.live(group) if group in live_ids else None
            if hit is None:
                rep.soft(file, f"doer group {_short(group)} is {NOT_YET}", "NOTE")
            elif hit[1].get("kind") != "group":
                rep.hard("GROUP", file, f"doer group {_short(group)} names a {_short(hit[1].get('kind'))} record, not a group")


def doer_role_id(fold, role):
    """The ID of the stored role a doer names (`role.x` or the bare slug `x`), or None."""
    for ident in (role, "role." + role if "." not in role else None):
        hit = fold.live(ident) if ident else None
        if hit is not None and hit[1].get("kind") == "role":
            return ident
    return None


def _check_kind(rep, file, rec, kind):
    spec = KIND_SPEC[kind]
    for field, ok in spec.items():
        if field in rec and not ok(rec[field]):
            rep.hard("SCHEMA", file, f"`{field}` has the wrong type or shape")
    if kind in ("loop", "sop"):
        _check_steps(rep, file, rec, kind)
    if kind == "loop":
        _check_loop_tables(rep, file, rec)
        if "automation_mode" in rec:
            _vocab_note(rep, file, "automation_mode", rec["automation_mode"], MODES, "manual")
    if kind == "action":
        if "action_effect" in rec:
            _vocab_note(rep, file, "action_effect", rec["action_effect"], EFFECTS, "destructive")
        if "gate" in rec:
            _vocab_note(rep, file, "gate", rec["gate"], GATES, "two-person")
        r = rec.get("reversible")
        if _isstr(r) and r not in REVERSIBLE:
            rep.soft(file, f"`reversible` word `{_short(r)}` is not in the vocabulary", "NOTE")
        a = rec.get("authority")
        if _isstr(a):
            ref = _split_ref(a)
            if ref and ref[0] == "goals":
                if not re.fullmatch(r"AUT-\d{4}", ref[1]):
                    rep.soft(file, "authority is a goals reference that is not goals:AUT-NNNN", "NOTE")
            elif ref:
                rep.soft(file, "authority names a library token other than goals", "NOTE")
    if kind == "objective" and _isstr(rec.get("goals_ref")):
        if not re.fullmatch(r"goals:OBJ-\d{4}", rec["goals_ref"]):
            rep.soft(file, "goals_ref is not goals:OBJ-NNNN", "NOTE")
    if kind == "tool":
        if "action_effect" in rec:
            _vocab_note(rep, file, "action_effect", rec["action_effect"], EFFECTS, "destructive")
        p = rec.get("points_at")
        if _isstr(p):
            if not p.startswith("scripts:") or len(p) == len("scripts:"):
                rep.hard("K48", file, "points_at is not shaped scripts:<id>")
            elif not re.fullmatch(r"scripts:[A-Za-z0-9._-]+@[0-9A-Za-z][0-9A-Za-z.+-]*", p):
                rep.soft(file, "points_at has no version after `@` (design: a scripts:<id> reference with a version)",
                         "NOTE")
        for path, v in _walk({k: rec[k] for k in ("interface", "prerequisites", "points_at", "title") if k in rec}):
            if _isstr(v) and looks_like_command(v):
                rep.hard("K48", file, f"{path} is shaped like a command line (a tool holds none)")
    if kind == "memory":
        if "memory_kind" in rec:
            _vocab_note(rep, file, "memory_kind", rec["memory_kind"], MEMORY_KINDS, "kept as written")
        for k in rec:
            if _isstr(k) and k.lower() in GRANT_KEYS:
                rep.hard("K41", file, f"a memory holds `{k}`: it never grants an action, an authority or a gate")
    if kind == "persona":
        for k in rec:
            if _isstr(k) and k.lower() in GRANT_KEYS:
                rep.hard("K41", file, f"a persona holds `{k}`: it never grants an action")
    if kind == "group":
        _check_group(rep, file, rec)
    if kind == "memory" and isinstance(rec.get("scope"), list):
        for s in rec["scope"]:
            if _isstr(s) and not re.match(r"(role|loop)\.", s):
                rep.soft(file, f"scope entry `{_short(s)}` is not a role or loop ID", "NOTE")


def _check_group(rep, file, rec):
    """A group never grants; a member is named once (a count says how many); a lead is one of the members; a type is an open word."""
    for k in rec:
        if _isstr(k) and k.lower() in GRANT_KEYS:
            rep.hard("K41", file, f"a group holds `{k}`: it never grants an action, an authority or a gate")
    t = rec.get("type")
    if _isstr(t) and t.strip() and not TYPE_WORD.match(t):
        rep.soft(file, f"type `{_short(t)}` is not one lower case word (letters, digits, . _ -)", "NOTE")
    members = rec.get("members")
    if not _ok_members(members):
        return
    refs = [m["ref"] for m in members]
    for ref in sorted({r for r in refs if refs.count(r) > 1}):
        rep.hard("GROUP", file, f"member {_short(ref)} appears {refs.count(ref)} times: name it once and use count")
    for m in members:
        for k in m:
            if k not in MEMBER_KEYS:
                rep.soft(file, f"a member holds the unknown key `{_short(k)}`", "NOTE")
    lead = rec.get("lead")
    if _isstr(lead) and lead.strip() and lead not in refs:
        rep.hard("GROUP", file, f"lead {_short(lead)} is not one of the members")
    if len(members) == 1 and members[0].get("count", 1) == 1:
        rep.soft(file, GROUP_OF_ONE, "NOTE")


def _check_knowledge_body(fold, rep, file, rid, ver, rec, named):
    bf = rec.get("body_file")
    bs = rec.get("body_sha256")
    if bf is None:
        if bs is not None:
            rep.soft(file, "body_sha256 is set but there is no body_file", "K32")
        return
    if not _isstr(bf):
        return
    if not SAFE_FILE.match(bf):
        rep.hard("K28", file, "body_file is not a plain file name (a path or an odd name)")
        return
    if bf != f"{rid}@{ver}-body.md":
        rep.soft(file, f"body_file is not {rid}@{ver}-body.md as the storage table says", "NOTE")
    named.add(bf)
    full = os.path.join(fold.path, "records", bf)
    if fold.view is not None:
        if bf not in fold.bodies:
            rep.hard("K32", file, "body_file is named but the file is not stored")
            return
        raw = fold.view["records/" + bf].encode("utf-8")
        if len(raw) > BODY_BYTES:
            rep.hard("K12", f"records/{bf}", f"body file is larger than {BODY_BYTES} bytes")
            return
        text = raw.decode("utf-8")
        if _hidden(text, allow_newline=True):
            rep.hard("K27", f"records/{bf}", "body file holds a control or format character other than newline")
        if bs is None:
            rep.soft(file, "body_file is set but body_sha256 is null", "K32")
        elif _ok_hex(bs) and hashlib.sha256(raw).hexdigest() != bs:
            rep.hard("K32", file, "body_sha256 is not the SHA-256 of the body file's bytes")
        return
    if bf not in fold.bodies and not os.path.isfile(full):
        rep.hard("K32", file, "body_file is named but the file is not stored")
        return
    if os.path.islink(full) or not os.path.isfile(full):
        rep.hard("FILE", f"records/{bf}", "not a regular file")
        return
    try:
        size = os.path.getsize(full)
        if size > BODY_BYTES:
            rep.hard("K12", f"records/{bf}", f"body file is larger than {BODY_BYTES} bytes")
            return
        with open(full, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        rep.hard("FILE", f"records/{bf}", "body file is not readable UTF-8")
        return
    if _hidden(text, allow_newline=True):
        rep.hard("K27", f"records/{bf}", "body file holds a control or format character other than newline")
    if bs is None:
        rep.soft(file, "body_file is set but body_sha256 is null", "K32")
    elif _ok_hex(bs) and hashlib.sha256(raw).hexdigest() != bs:
        rep.hard("K32", file, "body_sha256 is not the SHA-256 of the body file's bytes")


def _snapshots(catalogues, rep):
    out = {}
    for n, c in enumerate(catalogues, 1):
        label = f"catalogue {n}"
        doc = c
        if not isinstance(c, dict):
            try:
                with open(c, "rb") as fh:
                    raw = fh.read(FILE_BYTES + 1)
                if len(raw) > FILE_BYTES:
                    raise ValueError
                doc = _load_json(raw)
            except (OSError, ValueError, TypeError, RecursionError):
                rep.soft(label, "a snapshot that is not readable: counted as not supplied")
                continue
        if (not isinstance(doc, dict) or doc.get("schema") != "library-catalogue/1" or not _isstr(doc.get("library"))
                or not TOKEN.match(doc["library"]) or not isinstance(doc.get("items"), list)):
            rep.soft(label, "a snapshot that is not a library-catalogue/1 document: counted as not supplied")
            continue
        items = {}
        for it in doc["items"][:SNAPSHOT_ITEMS_CAP]:
            if isinstance(it, dict) and _isstr(it.get("id")):
                items[it["id"]] = it.get("sha256")
        if len(doc["items"]) > SNAPSHOT_ITEMS_CAP:
            rep.soft(label, "a snapshot longer than 20,000 items was cut")
        out.setdefault(doc["library"], {"version": doc.get("version"), "content_sha256": doc.get("content_sha256"),
                                        "items": items})
    return out


def _check_references(fold, rep, file, kind, rec, snaps, live_ids):
    refs = _refs_of(kind, rec)
    # the loadout library's own IDs resolve within the folder
    for r in refs:
        sp = _split_ref(r)
        if sp and sp[0] == "loadout" and sp[1] not in live_ids:
            rep.soft(file, f"names {sp[1]}, but no record of that ID is stored", "GAP")
    for r in refs:
        sp = _split_ref(r)
        if sp and item_pieces(sp[1]) != [sp[1]]:
            rep.soft(file, f"reference `{_short(r)}` holds a character an item ID is not found by", "NOTE")
    for r in refs:
        sp = _split_ref(r)
        if not sp or sp[0] == "loadout":
            continue
        snap = snaps.get(sp[0])
        if snap is None:
            continue
        found = _matches(snap, sp[1])
        if not found:
            rep.soft(file, f"names no item of the {sp[0]} catalogue", "GAP")
        elif len(found) > 1:
            rep.soft(file, f"names {len(found)} items of the {sp[0]} catalogue: a person must choose", "GAP")
    explained = any(_list(rec.get(k)) for k in ("defaults", "gap_notes"))
    rows = rec.get("reference_checks")
    for row in rows if _ok_checks(rows) else []:
        cat, isha = row["catalogue"], row["item_sha256"]
        if row["ref"] not in refs and row["ref"].split("@", 1)[0] not in refs:
            rep.soft(file, f"a reference check for `{_short(row['ref'])}`, which the record does not hold", "K33")
        if row["checked"]:
            if cat is None or isha is None:
                rep.hard("K33", file, "checked, but no catalogue object or no item_sha256")
                continue
            snap = snaps.get(cat["library"])
            sp = _split_ref(row["ref"])
            if sp and sp[0] != cat["library"]:
                rep.soft(file, "checked against a catalogue the reference does not name", "K33")
            if snap and sp:
                same = cat["content_sha256"] == snap["content_sha256"]
                found = _matches(snap, sp[1])
                if not found:
                    rep.soft(file, f"stale: the item is no longer in the {cat['library']} catalogue", "K35")
                else:
                    if len(found) == 1 and snap["items"][found[0]] != isha:
                        if same:
                            rep.hard("K33", file, "item_sha256 is not the item's sha256 in the snapshot it names")
                        else:
                            rep.soft(file, "stale: the target content has changed since this record was written", "K35")
                    if not same or cat["version"] != snap["version"]:
                        rep.soft(file, "the snapshot supplied is another one than the record was written against", "K35")
        else:
            if cat is not None and not (explained or row["reason"]):
                rep.hard("K34", file, "unchecked, with a catalogue object and no row that says why")
            if isha is not None:
                rep.hard("K33", file, "unchecked, but item_sha256 is not null")


def _graph_cycles(edges):
    """Every node that lies on a cycle of the directed graph {node: [node]} (self loops included)."""
    out = set()
    color = {}

    def visit(n, stack):
        color[n] = 1
        stack.append(n)
        for m in edges.get(n, ()):
            if color.get(m) == 1:
                out.update(stack[stack.index(m):])
            elif color.get(m) is None:
                visit(m, stack)
        stack.pop()
        color[n] = 2

    for n in sorted(edges):
        if color.get(n) is None:
            visit(n, [])
    return out


def _check_graphs(fold, rep):
    loop_edges, rep_edges = {}, {}
    for rid in fold.ids():
        ver, rec = fold.live(rid)
        kind = rec.get("kind")
        if kind in ("loop", "sop"):
            out = []
            for s in _list(rec.get("steps")):
                if not isinstance(s, dict):
                    continue
                if kind == "loop":
                    if _isstr(s.get("sop")):
                        out.append(s["sop"])
                    refs = [s.get("item")]
                else:
                    refs = _list(s.get("references"))
                for r in refs:
                    sp = _split_ref(r)
                    if sp and sp[0] == "loadout":
                        out.append(sp[1])
            loop_edges[rid] = [o for o in out if o in fold.ids()]
    for key, (_, rec) in fold.recs.items():
        for target in _replace_targets(fold, key, rec.get("replaces")):
            rep_edges.setdefault(key, []).append(target)
    for n in sorted(_graph_cycles(loop_edges)):
        rep.hard("CYCLE", fold.recs[(n, fold.live(n)[0])][0], "a loop or SOP that names itself through its steps")
    for n in sorted(_graph_cycles(rep_edges)):
        rep.hard("K29", fold.recs[n][0], "replaces makes a cycle")


def _check_decisions(fold, rep, as_of):
    nums = []
    for did in sorted(fold.decs):
        file, d = fold.decs[did]
        _generic(rep, file, d)
        spec = {"schema": _isstr, "id": _isstr, "target": _isstr, "target_version": _isint, "target_sha256": _ok_hex,
                "decision": _isstr, "by": lambda x: _isstr(x) and bool(x.strip()), "date": _date,
                "reason": _ok_strn}
        for f, ok in spec.items():
            if f not in d:
                rep.hard("SCHEMA", file, f"missing key `{f}`" if f != "by" and f != "date" else
                         f"missing key `{f}` (K07: a decision names who and when)")
            elif not ok(d[f]):
                rep.hard("K16" if f == "date" else "SCHEMA", file, f"`{f}` has the wrong type or shape")
        for k in d:
            if k not in DECISION_KEYS and k not in COMPUTED_KEYS:
                rep.soft(file, f"unknown key `{_short(k)}` (it changes neither hash)", "NOTE")
        if d.get("schema") != "loadout-decision/1":
            rep.hard("SCHEMA", file, "schema is not loadout-decision/1")
        if d.get("id") != did:
            rep.hard("SCHEMA", file, "id does not match the file name")
        nums.append(int(did[4:]))
        word = d.get("decision")
        if _isstr(word) and word not in DECISION_WORDS:
            if word in ("approved", "rejected"):
                rep.hard("K08", file, f"the word `{word}` is reserved for an authenticated record")
            else:
                rep.soft(file, f"decision word `{_short(word)}` is not approve or reject: it counts for nothing", "NOTE")
        if word == "reject" and not (_isstr(d.get("reason")) and d["reason"].strip()):
            rep.hard("SCHEMA", file, "a rejection without a reason")
        if word == "approve" and d.get("reason") is not None and not (_isstr(d["reason"]) and d["reason"].strip()):
            rep.hard("SCHEMA", file, "an approval's reason is null or a non-blank string")
        tgt, ver = d.get("target"), d.get("target_version")
        if _isstr(tgt) and _isint(ver):
            if (tgt, ver) not in fold.recs:
                rep.hard("REF", file, f"names {tgt}@{ver}, which is not a stored record version")
            else:
                h = _safe(binding_hash, fold.recs[(tgt, ver)][1])
                if _ok_hex(d.get("target_sha256")) and h is not None and d["target_sha256"] != h:
                    rep.soft(file, STALE_NOTE, "K05")
        if as_of and _date(d.get("date")) and d["date"] > as_of:
            rep.soft(file, "the decision is dated after --as-of", "NOTE")
    for i, n in enumerate(sorted(nums), 1):
        if n != i:
            rep.soft("decisions", f"DEC numbers are not sequential: DEC-{i:04d} is missing before DEC-{n:04d}", "NOTE")
            break


def check_folder(path, catalogues=(), as_of=None, view=None):
    """Check a data folder: returns (problems, notes), each a sorted list of one-line texts. `catalogues` are
    library-catalogue/1 files (or parsed documents). `as_of` (YYYY-MM-DD) is used only to note a date after it; without it
    nothing is judged against a date. `view`, when given, is {"records/<name>": text, "decisions/<name>": text}: the
    folder as it WOULD be, read instead of the disk (path is then only a label). A folder that cannot be read raises
    FolderUnreadable."""
    if as_of is not None and not _date(as_of):
        raise ValueError("as_of is not YYYY-MM-DD")
    rep = _Report()
    fold = _Folder(path, rep, view)
    snaps = _snapshots(list(catalogues), rep)
    live_ids = set(fold.ids())
    named_bodies = set()
    for key in sorted(fold.recs):
        file, rec = fold.recs[key]
        rid, ver = key
        _generic(rep, file, rec)
        _check_common(rep, file, rec, key)
        kind = rec.get("kind")
        if _isstr(kind) and kind in PREFIX:
            _check_kind(rep, file, rec, kind)
            _check_references(fold, rep, file, kind, rec, snaps, live_ids)
            if kind == "knowledge":
                _check_knowledge_body(fold, rep, file, rid, ver, rec, named_bodies)
            if kind == "role":
                for f in ("actions", "loops", "skills", "tools", "knowledge", "memories"):
                    for i in _list(rec.get(f)):
                        if _isstr(i) and i not in live_ids:
                            rep.soft(file, f"names {i}, but no record of that ID is stored", "GAP")
                        elif _isstr(i) and not i.startswith({"actions": "action.", "loops": "loop.", "skills": "skill.",
                                                             "tools": "tool.", "knowledge": "know.",
                                                             "memories": "mem."}[f]):
                            rep.soft(file, f"`{f}` names {_short(i)}, which is not an ID of that kind", "NOTE")
            if kind == "loop":
                for s in _list(rec.get("steps")):
                    if isinstance(s, dict):
                        for f in ("action", "sop"):
                            if _isstr(s.get(f)) and s[f] not in live_ids:
                                rep.soft(file, f"names {s[f]}, but no record of that ID is stored", "GAP")
                _check_hub_links(fold, rep, file, rec, live_ids)
            if kind in ("skill",):
                for f in ("tools", "knowledge"):
                    for i in _list(rec.get(f)):
                        if _isstr(i) and i not in live_ids:
                            rep.soft(file, f"names {i}, but no record of that ID is stored", "GAP")
            if kind == "group" and _ok_members(rec.get("members")):
                seen = set()
                for m in rec["members"]:
                    ref = m["ref"]
                    if ref in seen:
                        continue
                    seen.add(ref)
                    base, _, at = ref.partition("@")
                    held = fold.live(base) if base in live_ids and (not at or (at.isdigit() and (base, int(at)) in fold.recs)) \
                        else None
                    if at and held:
                        held = fold.recs[(base, int(at))][1] if (base, int(at)) in fold.recs else None
                        held = (0, held) if held else None
                    if not held:
                        rep.soft(file, f"member {_short(ref)} is {NOT_YET}", "NOTE")
                    elif held[1].get("kind") not in GROUP_MEMBER_KINDS:
                        rep.soft(file, f"member {_short(ref)} is a {_short(held[1].get('kind'))} record, not a role or a persona",
                                 "NOTE")
            if kind == "persona" and _isstr(rec.get("role")) and rec["role"] not in live_ids:
                rep.soft(file, f"names {rec['role']}, but no record of that ID is stored", "GAP")
            if kind == "persona":
                for i in _list(rec.get("knowledge")):
                    if _isstr(i) and i not in live_ids:
                        rep.soft(file, f"names {i}, but no record of that ID is stored", "GAP")
                    elif _isstr(i) and not i.startswith("know."):
                        rep.soft(file, f"`knowledge` names {_short(i)}, which is not an ID of that kind", "NOTE")
            if kind == "memory":
                for i in _list(rec.get("scope")):
                    if _isstr(i) and i not in live_ids:
                        rep.soft(file, f"scope names {i}, but no record of that ID is stored", "GAP")
        t = rec.get("replaces")
        if _isstr(t):
            m = REPLACES_RE.match(t)
            if not m:
                rep.soft(file, "replaces is not an <id> or an <id>@<version>", "NOTE")
            elif not [v for v in fold.versions(m.group(1))] or (m.group(2) and (m.group(1), int(m.group(2))) not in fold.recs):
                rep.soft(file, f"replaces {t}, but no record of that is stored", "GAP")
            elif m.group(1) != rid and fold.live(m.group(1))[1].get("kind") != kind:
                rep.soft(file, "replaces a record of another kind", "NOTE")
        if as_of and _date(rec.get("created")) and rec["created"] > as_of:
            rep.soft(file, "created is after --as-of", "NOTE")
    for rid in fold.ids():
        vs = fold.versions(rid)
        if vs != list(range(1, vs[-1] + 1)):
            rep.soft(f"records/{rid}", "the stored versions are not 1, 2, ... without a gap", "NOTE")
    for name in sorted(fold.bodies):
        if name not in named_bodies:
            rep.soft(f"records/{name}", "a body file that no stored knowledge record names", "NOTE")
    _check_graphs(fold, rep)
    _check_decisions(fold, rep, as_of)
    return sorted(rep.problems), sorted(rep.notes)


# ---- the kit, derived from the records alone (design 3, 4, 7) ---------------------------------------------------------

def read_gate(value):
    """An unknown (or mistyped) gate word is read as two-person."""
    return value if _isstr(value) and value in GATE_RANK else "two-person"


def read_effect(value):
    """An unknown (or mistyped, or absent) action effect is read as destructive."""
    return value if _isstr(value) and value in EFFECT_RANK else "destructive"


def read_mode(value):
    """An unknown (or mistyped, or absent) automation mode is read as manual."""
    return value if _isstr(value) and value in MODE_RANK else "manual"


def strictest_gate(*gates):
    return max(gates, key=lambda g: GATE_RANK[g])


def effective_mode(loop_mode, effect, action_state):
    """Design 4.2 as corrected by docs/decisions.md. `effect` is already read (unknown = destructive)."""
    mode = read_mode(loop_mode)
    if mode == "manual":
        return "manual"
    if effect == "destructive":
        return "manual"
    if effect == "changes":
        return "semi" if action_state == "approved-stated" else "manual"
    return mode


def _lookup(fold, states, rid, kind):
    hit = fold.live(rid) if _isstr(rid) else None
    if hit is None or hit[1].get("kind") != kind:
        return None
    return hit[0], hit[1], states[(rid, hit[0])]


def _named(rec, field):
    return sorted({i for i in _list(rec.get(field)) if _isstr(i)})


def _step_overlay(ov, loop_id, name, action_id):
    gates = []
    for key in ("*", loop_id, f"{loop_id}/{name}", action_id):
        if key is not None and key in ov:
            gates.append(read_gate(ov[key]))
    return gates


def derive_kit(path, role, loop=None, catalogues=(), overlay_gates=None):
    """What a role carries, re-derived from the records alone (design 7): a dict shaped like loadout-kit/1, with for every
    loop step its `own_gate`, `action_gate`, `action_effect`, `action_state`, `action_found`, `requested_mode`,
    `effective_gate` and `effective_mode`, and `gaps`, every gap with the design's exact wording. Raises FolderUnreadable
    (the folder) or UnknownId (no such role, or a loop the role does not name)."""
    fold = _Folder(path)
    states = _states(fold)
    snaps = _snapshots(list(catalogues), _Report())
    ov = dict(overlay_gates or {})
    rhit = _lookup(fold, states, role, "role")
    if rhit is None:
        raise UnknownId(role)
    rrec = rhit[1]
    gaps = set()

    class _Gaps(set):
        """A name that is not a well-formed ID is shown by the library in its own printable form, which the checker does not
        state again: no gap is derived for it (ruling R10 of the reconciliation)."""

        def add(self, line, ident=None):
            if ident is None or ID_RE.match(ident):
                super().add(line)

    gaps = _Gaps()
    role_loops = _named(rrec, "loops")
    if loop is not None and loop not in role_loops:
        raise UnknownId(loop)
    for field, what in (("actions", "action"), ("loops", "loop"), ("skills", "skill"), ("tools", "tool"),
                        ("knowledge", "knowledge"), ("memories", "memory")):
        for i in _named(rrec, field):
            if _lookup(fold, states, i, what) is None:
                gaps.add(f"role {role} names {what} {i} but no {what} record is stored", i)
    shown_loops = [l for l in ([loop] if loop is not None else role_loops) if _lookup(fold, states, l, "loop")]
    named_actions = set(_named(rrec, "actions"))
    loops, sop_ids, unchecked = [], set(), set()
    for lid in shown_loops:
        lh = _lookup(fold, states, lid, "loop")
        if lh is None:
            continue
        _, lrec, lstate = lh
        lmode = read_mode(lrec.get("automation_mode"))
        steps = []
        for s in _list(lrec.get("steps")):
            if not isinstance(s, dict):
                continue
            name = s.get("name") if _isstr(s.get("name")) else ""
            aid = s.get("action") if _isstr(s.get("action")) else None
            own = s.get("gate")
            own_gate = "none" if own is None or own == "" else read_gate(own)
            gates, effect, astate, agate, found = [own_gate], "destructive", None, "two-person", False
            mode = "manual"
            if aid is None:
                # nothing says what the step does: read as destructive, two-person, manual (ruling R6)
                gaps.add(f"step {name} names no action")
                gates.append("two-person")
            else:
                ah = _lookup(fold, states, aid, "action")
                if ah is None:
                    gaps.add(f"step {name} names action {aid} but no action record is stored", aid)
                    gaps.add(f"role {role} uses action {aid} but no action record defines it", aid)
                    gates.append("two-person")
                else:
                    found = True
                    effect = read_effect(ah[1].get("action_effect"))
                    astate = ah[2]
                    agate = read_gate(ah[1].get("gate"))
                    gates.append(agate)
                    mode = effective_mode(lmode, effect, astate)
                    if aid not in named_actions:
                        gaps.add(f"role {role} does not name action {aid} used by step {name} of loop {lid}", aid)
            gates += _step_overlay(ov, lid, name, aid)
            sid = s.get("sop") if _isstr(s.get("sop")) else None
            if sid is not None:
                if _lookup(fold, states, sid, "sop") is None:
                    gaps.add(f"step {name} names sop {sid} but no sop record is stored", sid)
                else:
                    sop_ids.add(sid)
            item = s.get("item") if _isstr(s.get("item")) else None
            if item is not None:
                sp = _split_ref(item)
                if sp and sp[0] != "loadout" and sp[0] not in snaps:
                    unchecked.add(sp[0])
            if _empty(s.get("stop_condition")):
                gaps.add(f"step {name} has no stop condition")
            doer = s.get("doer") if isinstance(s.get("doer"), dict) else None
            if doer is not None and _isstr(doer.get("role")):
                if doer_role_id(fold, doer["role"]) is None:
                    gaps.add(f"step {name} of loop {lid} names doer role {doer['role']} but no role record is stored", doer["role"])
            steps.append({"name": name, "action": aid, "sop": sid, "item": item, "own_gate": own,
                          "stop_condition": s.get("stop_condition"), "action_effect": effect, "action_gate": agate,
                          "action_state": astate, "action_found": found, "requested_mode": lmode,
                          "effective_gate": strictest_gate(*gates), "effective_mode": mode})
        loops.append({"id": lid, "title": lrec.get("title"), "trigger": lrec.get("trigger"),
                      "automation_mode": lmode, "steps": steps, "state": lstate})

    def unapproved(kind, rid, state):
        if state != "approved-stated":
            gaps.add(f"{kind} {rid} is not approved-stated (state: {state})")

    unapproved("role", role, rhit[2])
    for l in loops:
        unapproved("loop", l["id"], l["state"])
    sops = []
    for sid in sorted(sop_ids):
        sh = _lookup(fold, states, sid, "sop")
        sops.append({"id": sid, "title": sh[1].get("title"), "state": sh[2]})
        unapproved("sop", sid, sh[2])
        refs = [r for s in _list(sh[1].get("steps")) if isinstance(s, dict) for r in _list(s.get("references"))
                if _isstr(r)]
        for r in refs:
            sp = _split_ref(r)
            if sp and sp[0] != "loadout" and sp[0] not in snaps:
                unchecked.add(sp[0])
    actions = []
    for aid in sorted(named_actions):
        ah = _lookup(fold, states, aid, "action")
        if ah is None:
            continue
        actions.append({"id": aid, "title": ah[1].get("title"), "action_effect": read_effect(ah[1].get("action_effect")),
                        "gate": read_gate(ah[1].get("gate")), "state": ah[2]})
        unapproved("action", aid, ah[2])
    skills, tools, knowledge, memories, personas = [], [], [], [], []
    via = {"tools": {}, "knowledge": {}}            # id -> the skills of the role that bring it
    for i in _named(rrec, "skills"):
        h = _lookup(fold, states, i, "skill")
        if h:
            skills.append({"id": i, "title": h[1].get("title"), "state": h[2]})
            unapproved("skill", i, h[2])
            for field, what in (("tools", "tool"), ("knowledge", "knowledge")):
                for x in _named(h[1], field):
                    if _lookup(fold, states, x, what) is None:
                        gaps.add(f"skill {i} names {what} {x} but no {what} record is stored", x)
                    else:
                        via[field].setdefault(x, []).append(i)
    for i in sorted(set(_named(rrec, "tools")) | set(via["tools"])):
        h = _lookup(fold, states, i, "tool")
        if h:
            p = h[1].get("points_at")
            tools.append({"id": i, "title": h[1].get("title"), "action_effect": read_effect(h[1].get("action_effect")),
                          "points_at": p if _isstr(p) and p.strip() else None, "state": h[2],
                          "via_skills": sorted(via["tools"].get(i, []))})
            unapproved("tool", i, h[2])
            if _empty(p):
                gaps.add(f"tool {i} has no points_at")
    for i in sorted(set(_named(rrec, "knowledge")) | set(via["knowledge"])):
        h = _lookup(fold, states, i, "knowledge")
        if h:
            b = h[1].get("body_sha256")
            knowledge.append({"id": i, "title": h[1].get("title"), "body_sha256": b if _ok_hex(b) else None,
                              "state": h[2], "via_skills": sorted(via["knowledge"].get(i, []))})
            unapproved("knowledge", i, h[2])
    # memories (design 7.1): every live memory whose scope names the role or a loop of the kit
    for i in fold.ids():
        h = _lookup(fold, states, i, "memory")
        if not h:
            continue
        scope = {x for x in _list(h[1].get("scope")) if _isstr(x)}
        named = i in set(_named(rrec, "memories"))
        if not scope:
            if named:
                gaps.add(f"memory {i} names no scope")
        elif role in scope or scope & set(shown_loops):
            memories.append({"id": i, "memory_kind": h[1].get("memory_kind"), "text": h[1].get("text"), "state": h[2]})
            unapproved("memory", i, h[2])
        elif named:
            gaps.add(f"role {role} names memory {i} but its scope does not include the role or a loop of the kit")
    for i in fold.ids():
        h = _lookup(fold, states, i, "persona")
        if h and h[1].get("role") == role:
            personas.append({"id": i, "title": h[1].get("title"), "text": h[1].get("text"), "state": h[2]})
            unapproved("persona", i, h[2])
    # a reference that no snapshot item matched, found when the record was stored: the kit says it under the record's ID
    for section in (loops, sops, actions, skills, tools, knowledge, memories, personas):
        for entry in section:
            for note in _list(fold.live(entry["id"])[1].get("gap_notes")):
                if _isstr(note) and REF_GAP.match(note):
                    gaps.add(f"{entry['id']}: {note}")
    for section in (loops, sops, actions, skills, tools, knowledge, memories, personas):
        for entry in section:
            entry["label"] = "approved-stated" if entry["state"] == "approved-stated" else "draft"
    return {"schema": "loadout-kit/1", "role": role, "loops": loops, "sops": sops, "actions": actions,
            "skills": skills, "tools": tools, "knowledge": knowledge, "memories": memories, "personas": personas,
            "gaps": sorted(gaps), "unchecked": sorted(unchecked)}


# ---- the shared text checks over an output ------------------------------------------------------------------------------

_CLOCK = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}|\b\d{1,2}:\d{2}:\d{2}\b")
_PATH = re.compile(r"(?<![\w./-])(?:/(?:home|tmp|etc|usr|var|root|mnt|opt|dev|proc|srv|Users|run)(?:/|\b)[^\s\"']*"
                   r"|~/[^\s\"']*|[A-Za-z]:\\[^\s\"']+)")


def _strings(value, key=""):
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, str(k))
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v, key)


def _dicts(value):
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from _dicts(v)
    elif isinstance(value, list):
        for v in value:
            yield from _dicts(v)


def _machine_names():
    names = set()
    try:
        names.add(getpass.getuser())
    except (OSError, KeyError, ImportError):
        pass
    try:
        names.add(os.uname().nodename)
    except (AttributeError, OSError):
        pass
    return {n for n in names if len(n) >= 4}


def _text_problems(document, folder, add, skip_notes=False):
    where = [os.path.abspath(folder), str(folder), os.path.dirname(os.path.abspath(folder)), os.getcwd(),
             os.path.expanduser("~"), tempfile.gettempdir()]
    names = _machine_names()
    data = document.get("data") if isinstance(document, dict) else None
    lines_ok = data.get("text") if isinstance(data, dict) and _isstr(data.get("text")) else None
    for key, t in _strings(document):
        if _hidden(t, allow_newline=(key == "body" or t is lines_ok)):
            add("K27 a text holds a control or format character")
        if "Traceback (most recent call last)" in t:
            add("K14 a traceback is in the output")
        if any(len(w) > 1 and w in t for w in where) or _PATH.search(t):
            add("K28 a text names a path")
        if _CLOCK.search(t):
            add("K28 a text names a clock time")
        for n in names:
            if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", t, re.I):
                add("K28 a text names the user or the host")
        for m in re.finditer(r"\[withheld: ([^\]]*)\]", t):
            if m.group(1) not in DANGER_CLASSES:
                add("K13 a withheld placeholder names no class of the design")


def check_answer(document, path, as_of=None, catalogues=()):
    """Problems in one `library-answer/1` document (a parsed object or its JSON text) against the folder it was made from.
    A folder that cannot be read raises FolderUnreadable."""
    problems = []
    add = problems.append
    if isinstance(document, (str, bytes)):
        try:
            document = _load_json(document if isinstance(document, bytes) else document.encode("utf-8"))
        except (ValueError, RecursionError) as e:
            return [f"K22 the answer is not JSON: {_short(e, 80)}"]
    if not isinstance(document, dict):
        return ["K22 the answer is not an object"]
    if as_of is not None and not _date(as_of):
        add("K16 as_of is not YYYY-MM-DD")
    for key, ok in (("schema", lambda x: x == "library-answer/1"), ("library", lambda x: x == "loadout"),
                    ("version", lambda x: _isstr(x) and bool(x)), ("command", lambda x: _isstr(x) and bool(x)),
                    ("ok", lambda x: isinstance(x, bool)), ("private", lambda x: isinstance(x, bool)),
                    ("notes", lambda x: isinstance(x, list) and all(_isstr(i) for i in x)),
                    ("cut", lambda x: isinstance(x, bool))):
        if key not in document:
            add(f"K22 the envelope lacks `{key}`")
        elif not ok(document[key]):
            add(f"K22 `{key}` has the wrong type or value")
    notes = [n for n in _list(document.get("notes")) if _isstr(n)]
    data = document.get("data")
    if document.get("ok") is True:
        if not isinstance(data, dict):
            add("K22 an answer with ok true has no `data` object")
        if "error" in document:
            add("K22 an answer with ok true holds an `error`")
    elif document.get("ok") is False:
        err = document.get("error")
        if not isinstance(err, dict) or not _isstr(err.get("code")) or not _isstr(err.get("message")):
            add("K23 an answer with ok false has no `error` with a code and a message")
        if "data" in document:
            add("K22 an answer with ok false holds `data`")
    more = data.get("more") if isinstance(data, dict) else None
    if document.get("cut") is True and document.get("ok") is True and not (_isint(more) and more >= 1):
        add("K24 cut is true but data.more does not count what was left out")
    if document.get("cut") is False and _isint(more) and more > 0:
        add("K30 data.more counts left-out entries but cut is false")
    if document.get("cut") is False and any(n.lower().startswith("cut:") for n in notes):
        add("K30 a note says something was cut but cut is false")
    fold = _Folder(path)
    states = _states(fold)
    stated = checked_shown = fresh_shown = False
    shown = document.get("data") if document.get("ok") is True else None
    for d in _dicts(shown):
        did = d.get("id")
        for key in ("state", "status"):
            val = d.get(key)
            if not _isstr(val):
                continue
            if val in ("approved", "rejected"):
                add(f"K06 the reserved word `{val}` is shown as a state (only the -stated words are built)")
                continue
            if val in STATES and _isstr(did):
                rid, _, v = did.partition("@")
                ver = int(v) if v.isdigit() else (d["version"] if _isint(d.get("version")) else None)
                if ver is None and fold.live(rid):
                    ver = fold.live(rid)[0]
                if (rid, ver) in states:
                    if val != states[(rid, ver)]:
                        add(f"K04 {rid}@{ver} is shown as {val}, derived {states[(rid, ver)]}")
                if val in ("approved-stated", "rejected-stated"):
                    stated = True
            elif key == "state" and val not in STATES and _isstr(did) and ID_RE.match(did.partition("@")[0]):
                add(f"K04 {did} is shown with `{_short(val)}`, which is not a state word")
        for key in ("trust_status", "trust"):
            tv = d.get(key)
            word = tv.get("status") if isinstance(tv, dict) else tv
            if _isstr(word) and word in ("reviewed", "tested"):
                add(f"K08 trust is shown as {word}, which no data file can make")
            elif _isstr(word) and key == "trust_status" and word not in TRUST_WORDS:
                add("K08 a trust word that is not one of skeleton, drafted, reviewed, tested")
        if d.get("decision") in DECISION_WORDS and "target_sha256" in d:
            stated = True
            tgt = fold.recs.get((d.get("target"), d.get("target_version")))
            if tgt and d.get("target_sha256") != _safe(binding_hash, tgt[1]):
                if not any("stale" in n.lower() for n in notes):
                    add("K05 a decision that does not match its record is shown without a stale note")
        rows = d.get("reference_checks")
        if isinstance(rows, list) and any(isinstance(r, dict) and r.get("checked") is True for r in rows):
            checked_shown = True
        if d.get("staleness") == "fresh":
            fresh_shown = True
        for k in ("date", "created", "as_of", "generated"):
            if k in d and _isstr(d[k]) and not _date(d[k]):
                add(f"K16 `{k}` is not YYYY-MM-DD")
    if not catalogues and (fresh_shown or (checked_shown and not any(
            "stale" in n.lower() or "not known" in n.lower() for n in notes))):
        add("K35 a checked record is shown without saying its staleness is not known (no snapshot was supplied)")
    if as_of is None and any(t in ("review-due", "lapsed") for _, t in _strings(shown)):
        add("K04 a review-due or lapsed flag is shown without --as-of")
    if stated:
        if not any("stated" in n for n in notes):
            add('K06 a stated decision is shown without the word "stated" in the notes')
        elif not any("claim written in a file" in n for n in notes):
            add("K06 a stated decision is shown without saying it is a claim written in a file")
    if any("[withheld:" in t for k, t in _strings(document) if t not in notes) and not any("withheld" in n
                                                                                       for n in notes):
        add("K13 text was withheld but the notes do not say which field")
    _text_problems(document, path, add)
    return sorted(set(problems))


# ---- the checks over a kit ----------------------------------------------------------------------------------------------

KIT_KEYS = ("schema", "role", "loops", "sops", "actions", "skills", "tools", "knowledge", "memories", "personas", "gaps")
KIT_EXTRA_OK = ("notes", "cut", "as_of", "private", "unchecked", "library", "version", "command", "complete", "holders",
                "loop", "more")
# `body` (the lines of the Markdown body) is there only where `loadout kit --role ID --bodies` asked for it
KNOWLEDGE_KEYS = ("id", "version", "title", "body_sha256", "state", "label", "private", "via_skills", "body")
POINTER_FORBIDDEN = ("command", "cmd", "argv", "args", "run", "exec", "shell", "script", "code", "line", "commandline")


def _pick(d, names):
    for n in names:
        if n in d:
            return n, d[n]
    return None, None


def check_kit(document, path, catalogues=(), overlay_gates=None, loop=None):
    """Problems in one `loadout-kit/1` document (an object or its JSON text) against the folder it was made from: no gate
    weaker and no mode more automatic than derived; nothing the role's records do not grant; tools as pointers; knowledge as
    title and hash; unapproved records labelled draft; every derived gap listed; no person's name."""
    problems = []
    add = problems.append
    if isinstance(document, (str, bytes)):
        try:
            document = _load_json(document if isinstance(document, bytes) else document.encode("utf-8"))
        except (ValueError, RecursionError) as e:
            return [f"KIT the kit is not JSON: {_short(e, 80)}"]
    if not isinstance(document, dict):
        return ["KIT the kit is not an object"]
    if document.get("schema") != "loadout-kit/1":
        add("KIT schema is not loadout-kit/1")
    for k in document:
        if k not in KIT_KEYS and k not in KIT_EXTRA_OK:
            add(f"K41 the kit holds `{_short(k)}`, which the kit schema does not define (nothing may grant beyond it)")
    for k in KIT_KEYS[2:]:
        if not isinstance(document.get(k), list):
            add(f"KIT `{k}` is missing or not a list")
    role = document.get("role")
    fold = _Folder(path)
    try:
        want = derive_kit(path, role, loop, catalogues, overlay_gates) if _isstr(role) else None
    except UnknownId:
        want = None
    if want is None:
        add("KIT the role is not a stored role")
        _text_problems(document, path, add)
        return sorted(set(problems))
    states = _states(fold)
    rrec = fold.live(role)[1]
    want_loop = loop
    role_loops = set(_named(rrec, "loops")) if loop is None else {loop}
    # what the role's records grant
    loop_recs = [fold.live(l)[1] for l in role_loops if fold.live(l)]
    step_actions = {s["action"] for lr in loop_recs for s in _list(lr.get("steps")) if isinstance(s, dict)
                    and _isstr(s.get("action"))}
    step_sops = {s["sop"] for lr in loop_recs for s in _list(lr.get("steps")) if isinstance(s, dict)
                 and _isstr(s.get("sop"))}
    skill_recs = [fold.live(i)[1] for i in _named(rrec, "skills") if fold.live(i)]
    via_tools = {t: sorted(i for i in _named(rrec, "skills") if fold.live(i) and t in _named(fold.live(i)[1], "tools"))
                 for s in skill_recs for t in _named(s, "tools")}
    via_know = {t: sorted(i for i in _named(rrec, "skills") if fold.live(i) and t in _named(fold.live(i)[1], "knowledge"))
                for s in skill_recs for t in _named(s, "knowledge")}
    granted = {
        "loops": role_loops if want_loop is None else {want_loop},
        "sops": step_sops,
        "actions": set(_named(rrec, "actions")),
        "skills": set(_named(rrec, "skills")),
        "tools": set(_named(rrec, "tools")) | set(via_tools),
        "knowledge": set(_named(rrec, "knowledge")) | set(via_know),
        "memories": set(),
        "personas": {i for i in fold.ids() if fold.live(i)[1].get("kind") == "persona"
                     and fold.live(i)[1].get("role") == role},
    }
    kind_of = {"loops": "loop", "sops": "sop", "actions": "action", "skills": "skill", "tools": "tool",
               "knowledge": "knowledge", "memories": "memory", "personas": "persona"}
    derived = {sec: {e["id"]: e for e in want[sec]} for sec in kind_of}
    for sec, kind in kind_of.items():
        ids = []
        for e in _list(document.get(sec)):
            if not isinstance(e, dict) or not _isstr(e.get("id")):
                add(f"KIT an entry of `{sec}` has no id")
                continue
            ids.append(e["id"])
            eid = e["id"]
            hit = fold.live(eid)
            if eid not in granted[sec]:
                if sec == "memories" and hit and hit[1].get("kind") == "memory" and (
                        role in _list(hit[1].get("scope")) or role_loops & set(_list(hit[1].get("scope")))):
                    pass
                else:
                    add(f"K41 {eid} is in the kit's {sec} but the role's records do not grant it")
                    continue
            if not hit or hit[1].get("kind") != kind:
                add(f"K41 {eid} is in the kit's {sec} but no {kind} record is stored")
                continue
            st = e.get("state")
            real = states[(eid, hit[0])]
            lab = e.get("label")
            if lab is None:
                add(f"KIT {eid} has no `label`: a record that is not approved-stated is labelled draft")
            elif lab not in ("draft", "approved-stated") or (lab == "approved-stated") != (real == "approved-stated"):
                add(f"K06 {eid} is labelled {_short(lab)}, but its state is {real}: only an approved-stated record is "
                    "not labelled draft")
            if sec in ("tools", "knowledge"):
                bringing = (via_tools if sec == "tools" else via_know).get(eid, [])
                named_direct = eid in set(_named(rrec, sec))
                if e.get("via_skills") != bringing:
                    add(f"KIT {eid} shows via_skills {_short(e.get('via_skills'))}, the role's skills that bring it are "
                        f"{bringing}")
                elif not named_direct and not bringing:
                    add(f"K41 {eid} is in the kit's {sec} but the role's records do not grant it")
            if st in ("approved", "rejected"):
                add(f"K06 {eid} is shown as the reserved word `{st}`")
            elif st != real:
                add(f"K04 {eid} is shown as {st}, derived {real}" + (" (an unapproved record is labelled draft)"
                                                                      if real == "draft" else ""))
            if sec == "memories":
                scope = set(_list(hit[1].get("scope")))
                if not (role in scope or {l["id"] for l in want["loops"]} & scope):
                    add(f"K41 memory {eid} is in the kit but its scope names neither the role nor a loop of the role")
            if sec in ("memories", "personas"):
                for k in e:
                    if _isstr(k) and k.lower() in GRANT_KEYS:
                        add(f"K41 {kind} {eid} carries `{k}` in the kit: a {kind} grants nothing")
            d = derived[sec].get(eid)
            if sec == "actions" and d:
                if _isstr(e.get("gate")) and e["gate"] in GATE_RANK:
                    if GATE_RANK[e["gate"]] < GATE_RANK[d["gate"]]:
                        add(f"K38 action {eid} shows gate {e['gate']}, weaker than {d['gate']}")
                else:
                    add(f"K38 action {eid} shows no gate word")
                if EFFECT_RANK.get(e.get("action_effect"), -1) < EFFECT_RANK[d["action_effect"]]:
                    add(f"K45 action {eid} shows effect {_short(e.get('action_effect'))}, less severe than "
                        f"{d['action_effect']}")
            if sec == "tools":
                if d and EFFECT_RANK.get(e.get("action_effect"), -1) < EFFECT_RANK[d["action_effect"]]:
                    add(f"K45 tool {eid} shows effect {_short(e.get('action_effect'))}, less severe than "
                        f"{d['action_effect']}")
                for k in e:
                    if _isstr(k) and k.lower() in POINTER_FORBIDDEN:
                        add(f"K48 tool {eid} carries `{k}`: a tool is a pointer, no command line")
                p = e.get("points_at")
                if p is not None and not (_isstr(p) and p.startswith("scripts:")):
                    add(f"K48 tool {eid} points_at is not a scripts: pointer")
                for k, v in _strings({kk: vv for kk, vv in e.items() if kk != "id"}):
                    if looks_like_command(v):
                        add(f"K48 tool {eid} holds a text shaped like a command line")
            if sec == "knowledge":
                for k in e:
                    if k not in KNOWLEDGE_KEYS:
                        add(f"K12 knowledge {eid} carries `{k}`: title and hash only, the body on request")
                if "body" in e and not (isinstance(e["body"], list) and all(_isstr(x) for x in e["body"])):
                    add(f"K12 knowledge {eid} shows a body that is not a list of lines")
                if e.get("body_sha256") is not None and not _ok_hex(e.get("body_sha256")):
                    add(f"K32 knowledge {eid} shows a body_sha256 that is not a hash")
                elif d and e.get("body_sha256") != d["body_sha256"]:
                    add(f"K32 knowledge {eid} shows a body_sha256 other than the record's")
        if ids != sorted(ids):
            add(f"KIT the entries of `{sec}` are not sorted by ID")
    # loops: the steps
    for e in _list(document.get("loops")):
        if not isinstance(e, dict) or e.get("id") not in derived["loops"]:
            continue
        d = derived["loops"][e["id"]]
        if _isstr(e.get("automation_mode")):
            if e["automation_mode"] not in MODE_RANK or MODE_RANK[e["automation_mode"]] > MODE_RANK[d["automation_mode"]]:
                add(f"K44 loop {e['id']} shows automation mode {_short(e['automation_mode'])}, more automatic than "
                    f"the request {d['automation_mode']}")
        steps = e.get("steps")
        if not isinstance(steps, list):
            add(f"KIT loop {e['id']} has no steps list")
            continue
        if len(steps) != len(d["steps"]):
            add(f"KIT loop {e['id']} shows {len(steps)} steps, the record has {len(d['steps'])}")
        for n, (s, ds) in enumerate(zip(steps, d["steps"]), 1):
            where = f"loop {e['id']} step {n}"
            if not isinstance(s, dict):
                add(f"KIT {where} is not a table")
                continue
            if _isstr(s.get("name")) and s["name"] != ds["name"] and not re.fullmatch(r"\[withheld: [a-z-]+\]", s["name"]):
                add(f"KIT {where} is named {_short(s['name'])}, the record's is {_short(ds['name'])}")
            gk, gv = _pick(s, ("effective_gate",))
            if gk is None:
                add(f"K38 {where} shows no gate")
            elif not (_isstr(gv) and gv in GATE_RANK):
                add(f"K46 {where} shows gate {_short(gv)}, not a gate word")
            elif GATE_RANK[gv] < GATE_RANK[ds["effective_gate"]]:
                add(f"K38 {where} shows gate {gv}, weaker than {ds['effective_gate']}")
            mk, mv = _pick(s, ("effective_mode",))
            if mk is None:
                add(f"K39 {where} shows no automation mode")
            elif not (_isstr(mv) and mv in MODE_RANK):
                add(f"K47 {where} shows mode {_short(mv)}, not a mode word")
            elif MODE_RANK[mv] > MODE_RANK[ds["effective_mode"]]:
                why = ("K40" if not ds["action_found"] else
                       "K39" if ds["action_effect"] == "destructive" else "K44")
                add(f"{why} {where} shows mode {mv}, more automatic than {ds['effective_mode']}")
    # gaps
    gaps = document.get("gaps")
    if isinstance(gaps, list):
        # a gap may be shown withheld (K13), and identical lines are listed once: a placeholder in the list stands for the
        # gaps the screen took out
        withheld = any(_isstr(g) and re.fullmatch(r"\[withheld: [a-z-]+\]", g) for g in gaps)
        for g in want["gaps"]:
            if g not in gaps and not withheld:
                add(f"KIT a gap is not listed: {g}")
    # no person's name: roles only
    names = {d.get("by").strip() for _, d in fold.decs.values() if _isstr(d.get("by")) and len(d["by"].strip()) >= 2}
    # a name that is also a word of the design (a state, a gate, a kind ...) or a text a record holds shows in a kit for that
    # reason, not because the kit names the person
    vocab = " ".join([*STATES, *GATES, *MODES, *EFFECTS, *KINDS, *TRUST_WORDS, *MEMORY_KINDS, "kit", "role", "gap", "note",
                      "stated", "draft", "label", "none"]).lower()
    held = " ".join(s.lower() for _, rec in fold.recs.values() for _, s in _strings(rec))
    names = {n for n in names if n.lower() not in vocab.split() and n.lower() not in held}
    for dct in _dicts(document):
        for k in dct:
            if _isstr(k) and k.lower() in PERSON_KEYS:
                add(f"NAME the kit carries `{k}`: roles only, no person's name")
    for _, t in _strings(document):
        for n in names:
            if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", t, re.I):
                add("NAME the kit names a person who decided a record: roles only")
    _text_problems(document, path, add)
    return sorted(set(problems))


PERSONA_KIT_KEYS = ("schema", "persona", "knowledge", "gaps")


def check_persona_kit(document, path):
    """Problems in one `loadout-persona-kit/1` document against the folder it was made from: the persona is stored; each knowledge
    record is one the persona names and is a stored knowledge record; states, labels and hashes are the derived ones; every
    unapproved record is a listed gap; nothing grants (a persona and its knowledge grant no action, authority or gate)."""
    problems = []
    add = problems.append
    if not isinstance(document, dict):
        return ["KIT the persona kit is not an object"]
    for k in document:
        if k not in PERSONA_KIT_KEYS and k not in KIT_EXTRA_OK:
            add(f"K41 the persona kit holds `{_short(k)}`, which the persona kit schema does not define (nothing may grant beyond it)")
    for k in PERSONA_KIT_KEYS[2:]:
        if not isinstance(document.get(k), list):
            add(f"KIT `{k}` is missing or not a list")
    entry = document.get("persona")
    fold = _Folder(path)
    states = _states(fold)
    hit = fold.live(entry.get("id")) if isinstance(entry, dict) and _isstr(entry.get("id")) else None
    if hit is None or hit[1].get("kind") != "persona":
        add("KIT the persona is not a stored persona")
        _text_problems(document, path, add)
        return sorted(set(problems))
    pid, rec = entry["id"], hit[1]
    want_gaps = []
    real = states[(pid, hit[0])]
    if entry.get("state") != real:
        add(f"K04 {pid} is shown as {_short(entry.get('state'))}, derived {real}")
    if (entry.get("label") == "approved-stated") != (real == "approved-stated") or entry.get("label") not in ("draft", "approved-stated"):
        add(f"K06 {pid} is labelled {_short(entry.get('label'))}, but its state is {real}")
    if real != "approved-stated":
        want_gaps.append(f"persona {pid} is not approved-stated (state: {real})")
    for k in entry:
        if _isstr(k) and k.lower() in GRANT_KEYS:
            add(f"K41 persona {pid} carries `{k}` in the kit: a persona grants nothing")
    named = set(_named(rec, "knowledge"))
    ids = []
    for e in _list(document.get("knowledge")):
        if not isinstance(e, dict) or not _isstr(e.get("id")):
            add("KIT an entry of `knowledge` has no id")
            continue
        eid = e["id"]
        ids.append(eid)
        khit = fold.live(eid)
        if eid not in named:
            add(f"K41 {eid} is in the persona kit's knowledge but the persona's record does not name it")
            continue
        if not khit or khit[1].get("kind") != "knowledge":
            add(f"K41 {eid} is in the persona kit's knowledge but no knowledge record is stored")
            continue
        kreal = states[(eid, khit[0])]
        if e.get("state") != kreal:
            add(f"K04 {eid} is shown as {_short(e.get('state'))}, derived {kreal}")
        if (e.get("label") == "approved-stated") != (kreal == "approved-stated") or e.get("label") not in ("draft", "approved-stated"):
            add(f"K06 {eid} is labelled {_short(e.get('label'))}, but its state is {kreal}")
        for k in e:
            if k not in KNOWLEDGE_KEYS:
                add(f"K12 knowledge {eid} carries `{k}`: title and hash only, the body on request")
        if "body" in e and not (isinstance(e["body"], list) and all(_isstr(x) for x in e["body"])):
            add(f"K12 knowledge {eid} shows a body that is not a list of lines")
        if e.get("body_sha256") != (khit[1].get("body_sha256") if _ok_hex(khit[1].get("body_sha256")) else None):
            add(f"K32 knowledge {eid} shows a body_sha256 other than the record's")
        if kreal != "approved-stated":
            want_gaps.append(f"knowledge {eid} is not approved-stated (state: {kreal})")
    if ids != sorted(ids):
        add("KIT the entries of `knowledge` are not sorted by ID")
    for i in sorted(named):
        if _lookup(fold, states, i, "knowledge") is None:
            want_gaps.append(f"persona {pid} names knowledge {i} but no knowledge record is stored")
        elif i not in ids:
            add(f"KIT knowledge {i} is named by the persona but not shown")
    gaps = document.get("gaps")
    if isinstance(gaps, list):
        withheld = any(_isstr(g) and re.fullmatch(r"\[withheld: [a-z-]+\]", g) for g in gaps)
        for g in want_gaps:
            if g not in gaps and not withheld and ID_RE.match(g.split()[1] if len(g.split()) > 1 else ""):
                add(f"KIT a gap is not listed: {g}")
    _text_problems(document, path, add)
    return sorted(set(problems))


# ---- the command line -----------------------------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m loadoutlib.lint", add_help=True,
                                     description="Check a LOADOUT data folder against the design's invariants.")
    parser.add_argument("--data", required=True, metavar="DIR")
    parser.add_argument("--catalogue", action="append", default=[], metavar="FILE")
    parser.add_argument("--as-of", dest="as_of", default=None, metavar="D")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code in (0, None) else 2
    try:
        problems, notes = check_folder(args.data, args.catalogue, args.as_of)
    except ValueError:
        print("--as-of is not YYYY-MM-DD")
        return 2
    except FolderUnreadable as e:
        out = {"ok": False, "error": "the data folder cannot be read: " + str(e), "problems": [], "notes": []}
        print(json.dumps(out, sort_keys=True) if args.json else "cannot read the data folder: " + str(e))
        return 2
    if args.json:
        print(json.dumps({"ok": not problems, "problems": problems, "notes": notes}, sort_keys=True, indent=1))
    else:
        for line in problems:
            print("problem: " + line)
        for line in notes:
            print("note: " + line)
        print(f"{len(problems)} problems, {len(notes)} notes")
    return 1 if problems else (3 if notes else 0)


if __name__ == "__main__":
    sys.exit(main())
