"""Intake (design 2): `loadout add FILE...` reads TOML or JSON files a person filled from a template, as HOSTILE input, and stores
them as `loadout-record/1` records (and a `loadout-decision/1` file as a stated decision, when it names a stored record and its
hash).

Nothing in a file is trusted. Each field is read by its own closed rule (`norm.Reading`): a field of the wrong type, missing, odd or
too long is a gap note or a default (design 2.4), never a refusal and never a traceback. A file is left out only when it cannot be
read at all (too large, a link, not a regular file, not there) or is one of the three unreadable cases of design 2.3: not valid
TOML or JSON, not a table, a `schema` that is not one of ours. Each such file is named with its reason. A record whose ID and
version are already stored, or that a file earlier in the same call holds, is not stored (a record is written once); one whose
`replaces` would make a cycle is not stored either. The readable files are stored, the rest named, exit 3; exit 2 when no file was
readable; exit 1 when readable files were all refused. Records are written once, whole, never over another (loadoutlib.write); the
folder as it would be goes through `checkhook.check_before_write` once, before anything is written.

The library reads the files it is given and writes its own records under the data folder, and nothing else.
"""

import hashlib
import json
import os
import re
import tomllib
import unicodedata

from . import contract, norm, store as store_module, text, write
from .canon import dumps, sha256
from .files import Unreadable, read_file
from .model import (BODY_BYTES, COMMON, DECISION, DECISION_WORDS, FILES_CAP, GAP, GAP_FIELD, GAP_NOTES_CAP, INTAKE_FILES_CAP, KINDS, NOTE_CAP,
                    OWN, RECORD, REF_DEFAULT, REF_GAP, REF_REASON, ROWS_CAP, UNKNOWN)
from .snapshot import matches, split_reference

UNKNOWN_SHOWN = 5
BODY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


def _pairs(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("a key twice")
    return found


def _no_constant(name):
    raise ValueError("a constant")


def parse(raw):
    """The table of a file, or Unreadable (the three unreadable cases of design 2.3). JSON or TOML."""
    try:
        said = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Unreadable("is not valid TOML or JSON") from None
    document = None
    try:
        document = json.loads(said, object_pairs_hook=_pairs, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        try:
            document = tomllib.loads(said)
        except (ValueError, RecursionError, OverflowError):
            raise Unreadable("is not valid TOML or JSON") from None
    if not isinstance(document, dict):
        raise Unreadable("is not a table")
    schema = document.get("schema")
    if "schema" in document and not (isinstance(schema, str) and schema in (RECORD, DECISION)):
        raise Unreadable(f"does not say schema = \"{RECORD}\" or \"{DECISION}\"")
    return document


def _name(path):
    base = os.path.basename(os.fspath(path).rstrip("/")) or "?"
    return text.shown_class(base, 100)


def _name_key(path):
    return os.path.basename(os.fspath(path).rstrip("/"))


def _more(notes):
    if len(notes) <= NOTE_CAP:
        return notes
    return notes[:NOTE_CAP] + [f"and {len(notes) - NOTE_CAP} more notes"]


def _refuse(command, code, message, library, problems=(), nearest=()):
    document = contract.failure(command, code, message, problems=list(problems)[:20], nearest=nearest, private=library.private)
    return document, contract.exit_of(document)


# ---- the body of a knowledge record -------------------------------------------------------------------------------------------

def read_body(directory, name, gaps, notes, label):
    """(the cleaned body bytes or None): the Markdown file beside the hand-in, read as hostile text, no more than BODY_BYTES."""
    if not isinstance(name, str) or not BODY_NAME.fullmatch(name):
        gaps.append(GAP["body_name"])
        return None
    try:
        raw = read_file(os.path.join(directory, name), BODY_BYTES * 4)
    except Unreadable:
        gaps.append(GAP["body_missing"])
        return None
    if len(raw) > BODY_BYTES:
        raw = raw[:BODY_BYTES]
        gaps.append(GAP["body_cut"])
        notes.append(f"{label}: {GAP['body_cut']}")
    said = raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    kept = []
    for c in said:
        if c == "\n":
            kept.append(c)
        elif c == "\t":
            kept.append(" ")
        elif unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co"):
            continue
        else:
            kept.append(c)
    cleaned = "".join(kept)
    if cleaned != said.replace("\t", " "):
        gaps.append(GAP["body_chars"])
    return cleaned.encode("utf-8")


# ---- the check of the references against the snapshots --------------------------------------------------------------------------

def check_references(kind, fields, snaps):
    """(the rows of reference_checks, the gap notes, the defaults rows): one row per reference (design 2.7)."""
    rows, gaps, defaults = [], [], []
    for entry in norm.references(kind, fields):
        row = {"ref": entry, "checked": False, "catalogue": None, "item_sha256": None, "reason": None}
        rows.append(row)
        token, _ = split_reference(entry)
        if token is None or not text.TOKEN.fullmatch(token):
            defaults.append(REF_DEFAULT["no_reference"])
            row["reason"] = REF_REASON["no_reference"]
            continue
        label = text.safe_id(token)
        snap = snaps.get(token)
        if snap is None:
            defaults.append(REF_DEFAULT["no_snapshot"].format(t=label))
            row["reason"] = REF_REASON["no_snapshot"].format(t=label)
            continue
        ids = matches(snap, entry)
        if len(ids) == 1:
            row.update(checked=True, item_sha256=snap.ids[ids[0]],
                       catalogue={"library": snap.library, "version": snap.version, "content_sha256": snap.content_sha256})
        elif not ids:
            gaps.append(REF_GAP["none"].format(t=label))
            row["reason"] = gaps[-1]
        else:
            gaps.append(REF_GAP["many"].format(t=label, n=len(ids)))
            row["reason"] = gaps[-1]
        if kind == "tool" and token == "scripts" and "@" not in entry:
            gaps.append(GAP["points_at_version"])
    if kind == "tool" and fields.get("points_at"):
        token, rest = split_reference(fields["points_at"])
        if token == "scripts" and "@" not in (rest or ""):
            gaps.append(GAP["points_at_version"])
    return rows, list(dict.fromkeys(gaps)), list(dict.fromkeys(defaults))


# ---- one document read as a record ---------------------------------------------------------------------------------------------

def _digest_of(row):
    try:
        return hashlib.sha256(repr(sorted((str(k), repr(v)) for k, v in row.items())).encode("utf-8", "replace")).hexdigest()
    except RecursionError:
        return hashlib.sha256(b"unreadable").hexdigest()


def kind_of(row):
    """(the kind a document is read as, the gap notes about it). An unknown word is kept as `unknown`, with a note."""
    given = row.get("kind")
    ident = row.get("id") if isinstance(row.get("id"), str) else None
    if isinstance(given, str) and text.fold(given) in KINDS:
        return text.fold(given), []
    if given is None and ident and ident.split(".", 1)[0] in KINDS.values():
        return next(k for k, p in KINDS.items() if p == ident.split(".", 1)[0]), []
    return UNKNOWN, [GAP["kind_missing"] if given is None else GAP["kind_unknown"]]


def id_of(row, kind, title):
    """(the ID a document is read as, the gap notes about it): its own when it is `<prefix>.<slug>` for its kind, else one made
    from what it says, else from a hash of it (the same document is always the same ID)."""
    prefix = KINDS.get(kind, UNKNOWN)
    ident = row.get("id") if isinstance(row.get("id"), str) else None
    if ident is not None and text.record_pattern(prefix).fullmatch(ident) and not text.hides(ident):
        return ident, []
    rest = ident.split(".", 1)[1] if ident and "." in ident else ident
    slug = (norm.slug_of(rest) if rest else None) or norm.slug_of(title)
    made = f"{prefix}.{slug}" if slug else f"{prefix}.unnamed-{_digest_of(row)[:12]}"
    return made, [(GAP["id_missing"] if ident is None else GAP["id_bad"]).format(x=made)]


def make_record(row, snaps, date, directory):
    """(the record as it is stored, the notes for the answer, the body bytes or None, the cuts): one document."""
    kind, kind_gaps = kind_of(row)
    reading = norm.Reading(kind, row, today=date)
    ident, id_gaps = id_of(row, kind, reading.f["title"])
    f = dict(reading.f)
    notes, body = [], None
    reading.gaps = kind_gaps + id_gaps + reading.gaps
    if kind == "knowledge":
        name = row.get("body_file")
        f["body_file"], f["body_sha256"] = None, None
        if name is not None:
            body = read_body(directory, name, reading.gaps, notes, ident)
    rows, ref_gaps, ref_defaults = check_references(kind, f, snaps)
    every = list(dict.fromkeys(reading.gaps + ref_gaps))
    kept, dropped = every[:GAP_NOTES_CAP], max(0, len(every) - GAP_NOTES_CAP)
    cuts = []
    for item in reading.cuts:
        m = re.fullmatch(r"([0-9]+) (\w+)", item)
        t = re.fullmatch(r"(\w+) ([0-9]+)", item)
        if m:
            cuts.append(f"cut: {m.group(1)} {m.group(2)} not stored")
        elif t:
            cuts.append(GAP_FIELD["cut_text"].format(f=t.group(1), cap=t.group(2)))
    cuts = list(dict.fromkeys(cuts))
    if dropped:
        cuts.append(f"cut: {dropped} gap notes not stored")
    f.update({"schema": RECORD, "id": ident, "kind": kind, "gap_notes": kept,
              "defaults": list(dict.fromkeys(reading.defaults + ref_defaults))[:100], "reference_checks": rows})
    f = {key: value for key, value in f.items() if key in COMMON or key in OWN[kind]}
    extra = reading.extra
    if extra:
        names = ", ".join(text.shown(k, 40)[0] for k in extra[:UNKNOWN_SHOWN])
        if len(extra) > UNKNOWN_SHOWN:
            names += f" and {len(extra) - UNKNOWN_SHOWN} more"
        notes.append(f"{len(extra)} unknown {'key' if len(extra) == 1 else 'keys'} in {ident} ignored: {names}")
    return f, notes, body, cuts


def seal(f, body):
    """Fill in the body's name and hash, then the content hash (the SHA-256 of every key but content_hash)."""
    if body is not None:
        f["body_file"] = store_module.body_name(f"{f['id']}@{f['version']}")
        f["body_sha256"] = hashlib.sha256(body).hexdigest()
    f["content_hash"] = sha256({k: v for k, v in f.items() if k != "content_hash"})
    return f


def _would_cycle(rid, named, staged, library):
    """Whether a new record `rid` that says it replaces `named` would make a cycle of replaces with what is stored or staged."""
    records = {**{r.rid: r.fields["replaces"] for r in library.store.records.values()}, **staged}
    ident, version = rid.rsplit("@", 1)

    def targets(owner, value):
        if value is None:
            return []
        if "@" in value:
            return [value]
        oid, over = owner.rsplit("@", 1)
        return [r for r in records if r.rsplit("@", 1)[0] == value and not (oid == value and int(r.rsplit("@", 1)[1]) >= int(over))]

    seen, queue = set(), targets(rid, named)
    while queue and len(seen) < 5000:
        current = queue.pop()
        if current == rid:
            return True
        if current in seen:
            continue
        seen.add(current)
        if current in records:
            queue += targets(current, records[current])
    return False


def _decision_from(row, library, staged, number):
    """(the decision fields, None) of a decision file, or (None, the reason it is left out)."""
    target, version, digest = row.get("target"), row.get("target_version"), row.get("target_sha256")
    word, by, date, reason = row.get("decision"), row.get("by"), row.get("date"), row.get("reason")
    if not (isinstance(target, str) and norm.REPLACES.fullmatch(target) and "@" not in target):
        return None, "names no record"
    if type(version) is not int or version < 1:
        return None, "names no record version"
    rid = f"{target}@{version}"
    held = library.store.records.get(rid)
    bind = held.bind if held is not None else staged.get(rid)
    if bind is None:
        return None, "names a record that is not stored"
    if digest != bind:
        return None, "was written against a different version of the record"
    if not (isinstance(word, str) and text.fold(word) in DECISION_WORDS):
        return None, "does not say approve or reject"
    if not (isinstance(by, str) and text.one_line(by)[0]):
        return None, "names no one in by"
    if not text.is_date(date):
        return None, "has no date YYYY-MM-DD"
    why = text.one_line(reason)[0] if isinstance(reason, str) else ""
    if text.fold(word) == "reject" and not why:
        return None, "rejects with no reason"
    return {"schema": DECISION, "id": f"DEC-{number:04d}", "target": target, "target_version": version, "target_sha256": digest,
            "decision": text.fold(word), "by": text.one_line(by)[0], "date": date, "reason": why or None}, None


def run_add(library, root, files, date, snaps):
    """(the answer, the exit code). root is the data folder to write to, or None: then nothing is written."""
    if not text.is_date(date):
        return _refuse("add", "bad-input", "date must be a real calendar date written YYYY-MM-DD", library)
    if not files:
        return _refuse("add", "bad-input", "no file was given: name at least one file to read", library)
    ordered = sorted(files, key=lambda path: (_name_key(path), os.fspath(path)))
    left = max(0, len(ordered) - INTAKE_FILES_CAP)
    ordered = ordered[:INTAKE_FILES_CAP]
    notes, rows, plan, bodies, decisions = list(snaps.notes), [], [], {}, []
    staged_replaces, staged_bind, cut = {}, {}, bool(snaps.cut)
    taken = {r.rid for r in library.store.records.values()}
    refused = 0
    for position, path in enumerate(ordered, 1):
        name, _, withheld = _name(path)
        if withheld:
            notes.append(f"withheld: the name of file {position} ({withheld})")
        label = f"file {position} ({name})"
        row = {"n": position, "file": name, "result": None, "id": None, "kind": None, "version": None, "reason": None}
        rows.append(row)
        try:
            document = parse(read_file(path))
        except Unreadable as bad:
            row.update(result="unreadable", reason=str(bad))
            notes.append(f"{label}: {bad}")
            continue
        if document.get("schema") == DECISION:
            decisions.append((row, label, document))
            continue
        f, more_notes, body, cuts = make_record(document, snaps, date, os.path.dirname(os.path.abspath(os.fspath(path))))
        notes += [f"{label}: {n}" for n in more_notes]
        notes += cuts
        row["cuts"] = cuts
        cut = cut or bool(cuts)
        f = seal(f, body)
        rid = f"{f['id']}@{f['version']}"
        row.update(id=rid, kind=f["kind"], version=f["version"])
        if rid in taken:
            row.update(result="duplicate", reason="is already stored: a record is written once, and a change is a new version")
            notes.append(f"{label}: {rid} {row['reason']}")
            refused += 1
            continue
        if f["replaces"] is not None and _would_cycle(rid, f["replaces"], staged_replaces, library):
            row.update(result="refused", reason="names a record in its replaces that would make a cycle")
            notes.append(f"{label}: {rid} {row['reason']}")
            refused += 1
            continue
        taken.add(rid)
        staged_replaces[rid] = f["replaces"]
        _, bind = store_module.hashes(f["kind"], f)
        staged_bind[rid] = bind
        plan.append((row, f, body))
        row["result"] = "would-store" if root is None else "stored"
        row["gaps"] = len(f["gap_notes"])
    number = library.store.decision_number
    kept_decisions = []
    for row, label, document in decisions:
        number += 1
        fields, why = _decision_from(document, library, staged_bind, number)
        if fields is None:
            number -= 1
            row.update(result="unreadable", reason=f"is a decision that {why}")
            notes.append(f"{label}: {row['reason']}")
            continue
        row.update(result="would-store" if root is None else "stored", id=fields["id"], kind="decision")
        kept_decisions.append((row, fields))
    readable = [r for r in rows if r["result"] != "unreadable"]
    unreadable = len(rows) - len(readable)
    if rows and not readable:
        problems = _more([f"file {r['n']} ({r['file']}): {r['reason']}" for r in rows])
        document = contract.failure("add", "bad-input", "no file could be read as a record", problems=problems,
                                    private=library.private, notes=[n for n in notes if n.startswith("withheld:")])
        return document, contract.exit_of(document)
    if not plan and not kept_decisions and refused:
        problems = _more([f"file {r['n']} ({r['file']}): {r['id']} {r['reason']}" for r in rows if r["result"] in ("duplicate", "refused")])
        document = contract.failure("add", "rejected", "nothing was stored: every readable file names a record that is stored "
                                    "already or that cannot be stored", problems=problems, private=library.private)
        return document, contract.exit_of(document)
    if root is not None and (plan or kept_decisions):
        planned = []
        for _, f, body in plan:
            rid = f"{f['id']}@{f['version']}"
            if body is not None:
                planned.append(("records", store_module.body_name(rid), body.decode("utf-8")))
            planned.append(("records", f"{rid}.json", dumps(f)))
        planned += [("decisions", f"{d['id']}.json", dumps(d)) for _, d in kept_decisions]
        try:
            write.guard(root, planned)
        except write.Refused as refusal:
            return _refuse("add", "rejected", "the checker refuses what would be stored, so nothing was stored", library,
                           refusal.problems)
        failed = _write(root, plan, kept_decisions)
        if failed:
            return _refuse("add", "rejected", failed, library)
    if left:
        notes.append(f"cut: {left} files not processed")
        cut = True
    if root is None:
        notes.append("nothing was stored: no --data folder was given; this is what would be stored")
    stored = len(plan) + len(kept_decisions)
    data = {"written": root is not None, "stored": stored, "refused": refused, "unreadable": unreadable, "total": len(rows),
            "files": rows[:ROWS_CAP], "more": left}
    data["text"] = "\n".join(f"{r['n']}  {r['result']}  {r['id'] or '-'}  {r['file']}" for r in rows[:ROWS_CAP])
    document = contract.answer("add", data, notes=_more(notes), cut=cut, private=library.private)
    incomplete = bool(unreadable) or bool(refused) or cut or snaps.problem or library.incomplete()
    return document, contract.exit_of(document, incomplete)


def _write(root, plan, decisions):
    """None when everything was written, else the reason it was not. A record is written once: a name found taken since the
    folder was read is not overwritten."""
    try:
        records = write.folder(root, "records")
        folder = write.folder(root, "decisions") if decisions else None
        for _, f, body in plan:
            rid = f"{f['id']}@{f['version']}"
            if body is not None:
                write.once(records, store_module.body_name(rid), body.decode("utf-8"))
            write.once(records, f"{rid}.json", dumps(f))
        for _, d in decisions:
            write.once(folder, f"{d['id']}.json", dumps(d))
    except write.FolderError as error:
        return str(error)
    except FileExistsError:
        return "a record of that name was stored by someone else while this ran; nothing was overwritten"
    except OSError:
        return "a record could not be written to the data folder"
    return None
