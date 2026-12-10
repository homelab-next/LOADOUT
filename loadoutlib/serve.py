"""The answers (design 8): get, list, gaps, hash, action_effect and kit, over a data folder of stored records. The command line and
the MCP server both answer with these, so a question gets one answer wherever it is asked. Nothing is written, run or fetched;
state, trust and staleness are derived here on every call from the records present.
"""

from . import answer as view, contract, kit as kits, snapshot, store, text
from .canon import sha256
from .library import Library, Refusal
from .model import KINDS, NOTES, ROWS_CAP, STATES, TRUST_WORDS
from .rules import read_effect, read_gate

QUERY_CAP = 200
QUERY_WORDS = 10
NO_DATES = "review dates and authority limits were not checked: no --as-of date was given"
KIND_WORDS = (*KINDS, "unknown", "decision")


def _token(value, name):
    if not isinstance(value, str) or not text.TOKEN.fullmatch(value):
        raise Refusal("bad-input", f"{name} must be a plain token: letters, digits and . _ : @ - (at most 100)")
    return value


def _limit(value):
    if value is None:
        return ROWS_CAP
    if type(value) is not int or not 1 <= value <= ROWS_CAP:
        raise Refusal("bad-input", f"limit must be a whole number from 1 to {ROWS_CAP}")
    return value


def _query(value):
    import re
    if not isinstance(value, str) or not value.strip() or len(value) > QUERY_CAP:
        raise Refusal("bad-input", f"query must be a text of 1 to {QUERY_CAP} characters")
    words = re.findall(r"[a-z0-9]+", text.fold(value))
    if not words:
        raise Refusal("bad-input", "query holds no letter or digit")
    return sorted(set(words))[:QUERY_WORDS]


def check_date(value, name="as-of"):
    """None, or a real calendar date YYYY-MM-DD; else a Refusal."""
    if value is not None and not text.is_date(value):
        raise Refusal("bad-input", f"{name} must be a real calendar date written YYYY-MM-DD")
    return value


def _notes(library, extra=()):
    return library.folder_notes() + library.overlay.notes + list(extra)


def _dates(library):
    return [] if library.as_of is not None else [NO_DATES]


def _unknown(library, ident):
    near = library.nearest(ident)
    word = "ID" if len(near) == 1 else "IDs"
    return Refusal("unknown-id", f"unknown ID {text.safe_id(ident)}" + (f"; nearest valid {word}: {', '.join(near)}" if near else ""),
                   near)


def find(library, ident):
    """The record or decision an ID names, or a Refusal."""
    ident = _token(ident, "id")
    if text.DEC_ID.fullmatch(ident):
        found = library.store.decisions.get(ident)
    else:
        found = library.store.find(ident)
    if found is None:
        if any(d == ident or d.startswith(ident + "@") for d in library.store.duplicates):
            raise Refusal("rejected", f"{ident} is in more than one file, so none is served until a person removes one",
                          notes=library.folder_notes())
        raise _unknown(library, ident)
    return found


def get(library, ident, section=None, snaps=None):
    """(the answer, whether it is served incomplete)."""
    snaps = snaps or snapshot.load([])
    found = find(library, ident)
    item = library.item(found)
    if section is not None:
        if not isinstance(section, str) or section not in view.SECTIONS[item.kind]:
            raise Refusal("unknown-section", f"unknown section for {text.safe_id(ident)}; the sections of a {item.kind} are: "
                          f"{', '.join(view.SECTIONS[item.kind])}", view.SECTIONS[item.kind])
        body = item.texts.get(section, "")
        missing = [] if section in item.texts else [section]
    else:
        body = "\n\n".join(f"{view.TITLES[name]}\n" + "\n".join(f"  {line}" for line in item.sections[name])
                           for name in item.sections)
        missing = []
    derived, extra, stale, related, staleness = library.derived, [], False, [], "not-applicable"
    if item.kind == "decision":
        target = library.store.records.get(f"{found.fields['target']}@{found.fields['target_version']}")
        if target is not None:
            related.append({"id": target.rid, "kind": target.kind, "word": derived.state[target.rid]})
        if found.fields["decision"] in ("approve", "reject"):
            extra.append(NOTES["stated"])
        if item.standing == "stale":
            extra.append(NOTES["stale"])
            stale = True
    else:
        for d in derived.decisions_of.get(found.rid, []):
            related.append({"id": d, "kind": "decision", "word": derived.standing[d]})
        for r in derived.replaced_by.get(found.rid, []):
            related.append({"id": r, "kind": library.store.records[r].kind, "word": "superseded-by"})
        if derived.stale_decisions(found.rid):
            extra.append(NOTES["stale"])
            stale = True
        if item.state in ("approved-stated", "rejected-stated"):
            extra.append(NOTES["stated"])
        if item.state == "superseded":
            extra.append(f"superseded: {', '.join(derived.replaced_by[found.rid])} supersedes this record; "
                         "its decisions count for nothing")
        word, said = snaps.staleness(found.fields)
        staleness = word
        if said:
            extra.append(said)
        stale = stale or word == "stale"
        extra += _dates(library)
        if library.as_of is not None:
            for flag in derived.flags.get(found.rid, []):
                extra.append(f"{flag}: {found.id} is {flag}")
        if found.private:
            extra.append("private: this record comes from the private folder and is always a draft")
    data = {"id": item.id, "kind": item.kind, "title": item.title, "section": section, "text": body, "missing": missing,
            "state": item.state, "standing": item.standing, "sections": list(item.sections), "related": related,
            "staleness": staleness, "sha256": item.sha256, "record": item.fields,
            "flags": [] if item.kind == "decision" else derived.flags.get(found.rid, [])}
    notes = _notes(library, snaps.notes + list(dict.fromkeys(extra)) + item.notes)
    return contract.answer("get", data, trust=contract.trust(item.status, None, item.line), notes=notes,
                           private=library.private or getattr(found, "private", False)), \
        stale or snaps.problem or library.incomplete() or library.overlay.problem


def _same(value, wanted):
    return isinstance(value, str) and text.fold(value) == text.fold(wanted)


def list_(library, kind=None, status=None, query=None, limit=None, snaps=None):
    snaps = snaps or snapshot.load([])
    kind = None if kind is None else _token(kind, "kind")
    if kind is not None and text.fold(kind) not in KIND_WORDS:
        raise Refusal("bad-input", f"kind must be one of: {', '.join(KIND_WORDS)}", KIND_WORDS)
    if status is not None and (not isinstance(status, str) or status not in (*STATES, *TRUST_WORDS)):
        raise Refusal("bad-input", f"status must be one of: {', '.join((*STATES, *TRUST_WORDS))}", (*STATES, *TRUST_WORDS))
    words = None if query is None else _query(query)
    limit = _limit(limit)
    rows = []
    pool = [*library.records(), *(library.store.decisions[d] for d in sorted(library.store.decisions))]
    for record in pool:
        item = library.item(record)
        if kind is not None and text.fold(kind) != item.kind:
            continue
        if status is not None and status not in (item.state, item.status):
            continue
        matched = None
        if words is not None:
            f = record.fields
            hay = text.fold(" ".join([item.id, item.kind, f.get("title", ""), *(
                str(v) for k, v in f.items() if isinstance(v, str) and k not in ("content_hash", "schema")),
                *(x for v in f.values() if isinstance(v, list) for x in v if isinstance(x, str))]))
            matched = [w for w in words if w in hay]
            if len(matched) != len(words):
                continue
        rows.append((item, matched))
    shown = []
    for item, matched in rows[:limit]:
        row = {"id": item.id, "kind": item.kind, "title": item.title, "status": item.status, "state": item.state}
        if item.kind != "decision":
            row["version"] = item.record.version
            row["flags"] = library.derived.flags.get(item.record.rid, [])
        else:
            row["standing"] = item.standing
        if matched is not None:
            row["matched"] = matched
        shown.append(row)
    more = len(rows) - len(shown)
    notes = _notes(library, snaps.notes + [n for item, _ in rows[:limit] for n in item.notes])
    stale, unknown = False, 0
    for item, _ in rows[:limit]:
        if item.kind == "decision":
            continue
        word, said = snaps.staleness(item.record.fields)
        if word == "stale":
            notes.append(f"{item.id}: {said}")
            stale = True
        unknown += word == "not-known"
    if unknown:
        notes.append(f"staleness not known for {unknown} checked {'record' if unknown == 1 else 'records'}: no catalogue "
                     "snapshot was supplied for the library, so none is shown as fresh")
    if any(row["state"] in ("approved-stated", "rejected-stated") or row.get("standing") == "counts" for row in shown):
        notes.append(NOTES["stated"])
    notes += _dates(library)
    data = {"total": len(rows), "items": shown, "more": more}
    return contract.answer("list", data, notes=list(dict.fromkeys(notes)), cut=more > 0, private=library.private), \
        stale or snaps.problem or library.incomplete() or library.overlay.problem


def gaps(library, limit=None, snaps=None):
    """The records that have a gap: what was missing or defaulted when it was written, what it names that is not stored, a
    reference that is stale, a review that is due, an authority that lapsed (design Q3: both)."""
    snaps = snaps or snapshot.load([])
    limit = _limit(limit)
    found, stale, notes = [], False, []
    for record in library.records():
        if library.derived.superseded(record.rid):
            continue
        item = library.item(record)
        shown = view.Shown()
        said = kits.computed_gaps(library, record) + kits.stale_gaps(library, record, snaps)
        lines = list(dict.fromkeys(shown.line(g, "a gap") for g, _ in said))
        if any(g.startswith(f"{record.id}: stale") for g, _ in said):
            stale = True
        if lines:
            found.append({"id": item.id, "kind": item.kind, "title": item.title, "state": item.state, "gaps": lines,
                          "flags": library.derived.flags.get(record.rid, [])})
            notes += shown.notes
    shown_rows = found[:limit]
    more = len(found) - len(shown_rows)
    for row in shown_rows:
        notes += library.item(library.store.records[row["id"]]).notes
    data = {"total": len(found), "items": shown_rows, "more": more}
    if any(row["state"] in ("approved-stated", "rejected-stated") for row in shown_rows):
        notes.append(NOTES["stated"])
    notes += _dates(library)
    return contract.answer("gaps", data, notes=_notes(library, snaps.notes + list(dict.fromkeys(notes))), cut=more > 0,
                           private=library.private), \
        stale or snaps.problem or library.incomplete() or library.overlay.problem


def hash_(library, ident, snaps=None):
    found = find(library, ident)
    if isinstance(found, store.Decision):
        data = {"id": found.id, "kind": "decision", "version": None, "content_hash": None,
                "sha256": sha256(found.fields), "state": None}
    else:
        data = {"id": found.rid, "kind": found.kind, "version": found.version, "content_hash": found.sha,
                "sha256": found.bind, "state": library.derived.state[found.rid]}
    notes = [NOTES["stated"]] if data["state"] in ("approved-stated", "rejected-stated") else []
    return contract.answer("hash", data, notes=_notes(library, notes), private=library.private), \
        library.incomplete() or library.overlay.problem


def action_effect(library, ident, snaps=None):
    """The effect of a record after the caution rules: an unknown effect is destructive; a record that has no effect at all is
    read as destructive too, with a note (design Q9 asks for read-only: the cautious reading is built)."""
    found = find(library, ident)
    if isinstance(found, store.Decision):
        raise Refusal("unknown-id", f"{found.id} is a decision, not a record with an effect")
    f, notes = found.fields, []
    if "action_effect" in f:
        effect = read_effect(f["action_effect"])
        gate = read_gate(f["gate"]) if "gate" in f else None
    else:
        effect, gate = "destructive", None
        notes.append(f"{found.id} is a {found.kind} and has no action_effect: it is read as destructive")
    data = {"id": found.rid, "action_effect": effect, "reversible": f.get("reversible"), "gate": gate,
            "state": library.derived.state[found.rid]}
    if data["state"] in ("approved-stated", "rejected-stated"):
        notes.append(NOTES["stated"])
    return contract.answer("action_effect", data, notes=_notes(library, notes), private=library.private), \
        library.incomplete() or library.overlay.problem


def run(lib, command, snaps=None, **arguments):
    """(the answer, the exit code) of a command over a library; a Refusal becomes a failure answer."""
    try:
        if command == "get":
            document, incomplete = get(lib, arguments.get("id"), arguments.get("section"), snaps)
        elif command == "list":
            document, incomplete = list_(lib, arguments.get("kind"), arguments.get("status"), arguments.get("query"),
                                         arguments.get("limit"), snaps)
        elif command == "gaps":
            document, incomplete = gaps(lib, arguments.get("limit"), snaps)
        elif command == "hash":
            document, incomplete = hash_(lib, arguments.get("id"), snaps)
        elif command == "action_effect":
            document, incomplete = action_effect(lib, arguments.get("id"), snaps)
        elif command == "kit":
            given = [k for k in ("role", "group", "persona") if arguments.get(k) is not None]
            if len(given) > 1:
                raise Refusal("bad-input", "a kit is of a role (with an optional loop), of a group or of a persona, only one")
            if arguments.get("group") is not None:
                if arguments.get("loop") is not None:
                    raise Refusal("bad-input", "a kit is of a role (with an optional loop) or of a group, not both")
                document, incomplete = kits.build_group(lib, arguments["group"], snaps)
            elif arguments.get("persona") is not None:
                if arguments.get("loop") is not None:
                    raise Refusal("bad-input", "a loop belongs to a role's kit, not a persona's")
                document, incomplete = kits.build_persona(lib, arguments["persona"], snaps)
            elif arguments.get("role") is None:
                raise Refusal("bad-input", "a kit needs a role, a group or a persona")
            else:
                document, incomplete = kits.build(lib, arguments.get("role"), arguments.get("loop"), snaps)
            return document, contract.exit_of(document, incomplete) if "ok" in document else (3 if incomplete else 0)
        else:
            raise ValueError(command)
    except Refusal as refusal:
        document, incomplete = contract.failure(command, refusal.code, str(refusal), nearest=refusal.nearest,
                                                notes=refusal.notes, private=lib.private), False
    return document, contract.exit_of(document, incomplete)
