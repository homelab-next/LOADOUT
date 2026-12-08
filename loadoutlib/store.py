"""The store: records and decisions read from a data folder (design 1.1, 1.13, 1.16).

Nothing computed is stored and nothing in a file is trusted: a record is read field by field from a closed list, each field
with its type (`norm.Reading`); a field that is missing or of the wrong type is read as its default and counted; a key that is
not in the list (a `state`, say) is reported and ignored. A file that cannot be read as a record, and every file of an ID and
version that two files hold, is left out and counted. A folder is read, never changed; no note holds a path, only a name inside
the data folder.

Two hashes, as the family rules state them: a record's `sha` is the SHA-256 of the canonical JSON of every key its schema defines
except `content_hash`, and `bind` (what a decision binds to) is the same with `content_hash` included.
"""

import hashlib
import json
import os
import re

from . import norm, text
from .canon import sha256
from .model import (COMMON, DECISION, DECISION_KEYS, DECISION_WORDS, FILE_BYTES, FILES_CAP, GAP_NOTES_CAP, KINDS, OWN, RECORD,
                    UNKNOWN)

NAME = re.compile(r"(?P<id>[a-z]+\.[a-z0-9][a-z0-9-]{0,59})@(?P<v>[0-9]{1,6})\.json")
UNKNOWN_SHOWN = 5


class DataFolderError(Exception):
    """The data folder itself cannot be read."""


class _Bad(Exception):
    """A file that cannot be read as a record; the message is the reason that is said."""


def _no_constant(name):
    raise _Bad("not JSON")


def _pairs(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise _Bad("a key appears twice")
    return found


def prefix_of(kind):
    return KINDS.get(kind, UNKNOWN)


def keys_of(kind):
    return list(COMMON) + list(OWN.get(kind, ()))


def hashes(kind, document):
    """(sha, bind) of a document: the hash without `content_hash` and the hash with it, over the keys its schema defines."""
    known = keys_of(kind)
    body = {key: document[key] for key in known if key in document}
    return sha256({k: v for k, v in body.items() if k != "content_hash"}), sha256(body)


def body_name(rid):
    return f"{rid}-body.md"


def _checks(value):
    """(rows, good): the reference_checks of a record, read by a closed rule; a claim of a check with nothing to show fails."""
    if value is None:
        return [], True
    if not isinstance(value, list) or len(value) > 1000:
        return [], False
    rows = []
    for row in value:
        if not (isinstance(row, dict) and isinstance(row.get("ref"), str) and isinstance(row.get("checked"), bool)):
            return [], False
        held, item, reason = row.get("catalogue"), row.get("item_sha256"), row.get("reason")
        if held is not None:
            ok = (isinstance(held, dict) and isinstance(held.get("library"), str) and isinstance(held.get("version"), str)
                  and isinstance(held.get("content_sha256"), str) and text.HEX.fullmatch(held["content_sha256"]))
            if not ok:
                return [], False
            held = {"library": held["library"], "version": held["version"], "content_sha256": held["content_sha256"]}
        if not ((item is None or (isinstance(item, str) and text.HEX.fullmatch(item)))
                and (reason is None or isinstance(reason, str))):
            return [], False
        if row["checked"] and (held is None or item is None):
            return [], False
        rows.append({"ref": row["ref"], "checked": row["checked"], "catalogue": held, "item_sha256": item, "reason": reason})
    return rows, True


class Record:
    """One stored record: the fields it is read as (never `state`, never anything unknown) and its hashes."""

    def __init__(self, kind, ident, version, fields, sha, bind, file, private=False, body=None):
        self.kind, self.id, self.version, self.fields, self.sha, self.bind, self.file = kind, ident, version, fields, sha, bind, file
        self.private, self.body = private, body       # body: None, or (hash of the stored file, the bytes' text)

    @property
    def rid(self):
        return f"{self.id}@{self.version}"


class Decision:
    def __init__(self, ident, fields, file):
        self.id, self.fields, self.file = ident, fields, file

    @property
    def number(self):
        return int(self.id[4:])


class Store:
    def __init__(self):
        self.records = {}           # rid -> Record
        self.decisions = {}         # DEC id -> Decision
        self.notes = []
        self.left_out = 0
        self.duplicates = set()     # rids that two files hold
        self.decision_number = 0

    def versions(self, ident):
        return sorted((r for r in self.records.values() if r.id == ident), key=lambda r: r.version)

    def ids(self):
        return sorted({r.id for r in self.records.values()})

    def live(self, ident):
        """The highest version of an ID, or None."""
        found = self.versions(ident)
        return found[-1] if found else None

    def find(self, given):
        """The record a given ID names: `<id>@<version>` exactly, or `<id>` the highest version; None where there is none."""
        if not isinstance(given, str):
            return None
        if "@" in given:
            return self.records.get(given)
        return self.live(given)

    def ordered(self):
        return sorted(self.records.values(), key=lambda r: (r.id, r.version))

    def _left_out(self, name, why, count=1):
        self.notes.append(f"left out: {name}: {why}")
        self.left_out += count


def _name(name):
    return text.shown(name, 100)[0]


def load(path):
    """The parsed document of a file, or _Bad."""
    try:
        if os.path.getsize(path) > FILE_BYTES:
            raise _Bad("too large")
        with open(path, "rb") as handle:
            raw = handle.read(FILE_BYTES + 1)
    except OSError:
        raise _Bad("not readable") from None
    if len(raw) > FILE_BYTES:
        raise _Bad("too large")
    try:
        said = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise _Bad("not UTF-8") from None
    try:
        document = json.loads(said, object_pairs_hook=_pairs, parse_constant=_no_constant)
    except _Bad:
        raise
    except (ValueError, RecursionError):
        raise _Bad("not JSON") from None
    if not isinstance(document, dict):
        raise _Bad("not an object")
    return document


def _kind_of(document):
    kind = document.get("kind")
    return kind if isinstance(kind, str) and kind in KINDS else UNKNOWN


def _identify(document):
    """(kind, id, version, sha, bind) of a document, or _Bad."""
    if document.get("schema") != RECORD:
        raise _Bad(f"its schema is not {RECORD}")
    kind = _kind_of(document)
    ident, version = document.get("id"), document.get("version")
    if not isinstance(ident, str) or not text.record_pattern(prefix_of(kind)).fullmatch(ident):
        raise _Bad("its id is not an id of its kind")
    if type(version) is not int or not 1 <= version <= 999_999:
        raise _Bad("its version is not a whole number")
    try:
        sha, bind = hashes(kind, document)
    except (ValueError, RecursionError):
        raise _Bad("it cannot be hashed") from None
    return kind, ident, version, sha, bind


def _fields(store, kind, rid, document, folder_name):
    reading = norm.Reading(kind, document, stored=True)
    f = dict(reading.f)
    f.update({"schema": RECORD, "id": document["id"], "kind": kind})
    for key in ("gap_notes", "defaults"):
        value = document.get(key)
        if value is None:
            f[key] = []
        elif isinstance(value, list) and all(isinstance(x, str) for x in value):
            f[key] = [text.one_line(x)[0] for x in value][:GAP_NOTES_CAP if key == "gap_notes" else 100]
        else:
            f[key] = []
            store.notes.append(f"bad value: {key} of {rid}, read as its default")
    checks, good = _checks(document.get("reference_checks"))
    f["reference_checks"] = checks
    if not good:
        store.notes.append(f"bad value: reference_checks of {rid}, read as its default")
    f["content_hash"] = document.get("content_hash") if isinstance(document.get("content_hash"), str) else ""
    if kind == "knowledge":
        name = document.get("body_file")
        f["body_file"] = name if isinstance(name, str) and name == body_name(rid) else None
    for field in sorted(set(reading.bad)):
        store.notes.append(f"bad value: {field} of {rid}, read as its default")
    extra = sorted(key for key in document if key not in keys_of(kind))
    if extra:
        names = ", ".join(_name(key)[:40] for key in extra[:UNKNOWN_SHOWN])
        if len(extra) > UNKNOWN_SHOWN:
            names += f" and {len(extra) - UNKNOWN_SHOWN} more"
        store.notes.append(f"{len(extra)} unknown {'key' if len(extra) == 1 else 'keys'} in {rid} ignored: {names}")
    return f


def _body(path, rid, fields, store):
    """(the stored body's hash and text) for a knowledge record, or None; a note where it does not match its hash."""
    if fields["kind"] != "knowledge" or not fields.get("body_file"):
        return None
    full = os.path.join(path, body_name(rid))
    try:
        if os.path.islink(full) or not os.path.isfile(full) or os.path.getsize(full) > 200_000:
            raise OSError
        with open(full, "rb") as handle:
            raw = handle.read()
    except OSError:
        store.notes.append(f"body: the body file of {rid} cannot be read")
        return ("", "")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != fields.get("body_sha256"):
        store.notes.append(f"body: the body file of {rid} does not match its body_sha256")
        return (digest, None)
    return (digest, raw.decode("utf-8", "replace"))


def read_records(store, path, private=False, known=None):
    """Read the record files of one folder into the store. `known`: IDs the store already holds, which a private folder never
    adds to (a private record cannot replace or supersede a public one)."""
    if not os.path.lexists(path):
        return
    if not os.path.isdir(path) or os.path.islink(path):
        store._left_out("records", "not a folder")
        return
    try:
        entries = sorted(os.scandir(path), key=lambda e: e.name)
    except OSError:
        store._left_out("records", "not readable")
        return
    found = {}
    for number, entry in enumerate(entries):
        if number >= FILES_CAP:
            store.notes.append(f"cut: {len(entries) - FILES_CAP} files not read in records")
            store.left_out += len(entries) - FILES_CAP
            break
        label = f"records/{_name(entry.name)}"
        if entry.name.endswith("-body.md") or entry.name.startswith(".part-"):
            continue
        if not entry.is_file(follow_symlinks=False):
            store._left_out(label, "not a regular file")
            continue
        if not entry.name.endswith(".json"):
            store._left_out(label, "not a .json file")
            continue
        try:
            document = load(entry.path)
            kind, ident, version, sha, bind = _identify(document)
        except _Bad as bad:
            store._left_out(label, str(bad))
            continue
        found.setdefault((ident, version), []).append((entry.name, document, kind, sha, bind))
    for (ident, version), files in sorted(found.items()):
        rid = f"{ident}@{version}"
        if len(files) > 1:
            store.notes.append(f"duplicate id: {rid} appears in {'two' if len(files) == 2 else len(files)} files")
            store.left_out += len(files)
            store.duplicates.add(rid)
            continue
        name, document, kind, sha, bind = files[0]
        if private and known is not None and ident in known:
            store.notes.append(f"context: {rid} is an id the data folder holds, so the private record is not used")
            continue
        if rid in store.records:
            store.notes.append(f"duplicate id: {rid} appears in the data folder and the private folder")
            store.duplicates.add(rid)
            store.left_out += 1
            continue
        if name != f"{rid}.json":
            store.notes.append(f"file name differs from its id: {rid} in records/{_name(name)}")
        fields = _fields(store, kind, rid, document, name)
        if private:
            fields["replaces"] = None        # a private record supersedes nothing
        if fields["content_hash"] != sha:
            store.notes.append(f"hash: the content_hash of {rid} does not recompute")
        body = _body(path, rid, fields, store)
        store.records[rid] = Record(kind, ident, version, fields, sha, bind, f"records/{name}", private, body)


def _decision_fields(document):
    """The fields of a decision as read, or _Bad."""
    if document.get("schema") != DECISION:
        raise _Bad(f"its schema is not {DECISION}")
    ident = document.get("id")
    if not isinstance(ident, str) or not text.DEC_ID.fullmatch(ident):
        raise _Bad("its id is not a DEC id")
    target = document.get("target")
    version = document.get("target_version")
    digest = document.get("target_sha256")
    if not (isinstance(target, str) and norm.REPLACES.fullmatch(target) and "@" not in target):
        raise _Bad("its target is not a record id")
    if type(version) is not int or version < 1:
        raise _Bad("its target_version is not a whole number")
    if not (isinstance(digest, str) and text.HEX.fullmatch(digest)):
        raise _Bad("its target_sha256 is not a sha256")
    word = document.get("decision")
    by, date, reason = document.get("by"), document.get("date"), document.get("reason")
    fields = {"schema": DECISION, "id": ident, "target": target, "target_version": version, "target_sha256": digest,
              "decision": word if isinstance(word, str) and word in DECISION_WORDS else "",
              "by": text.one_line(by)[0] if isinstance(by, str) else "",
              "date": date if text.is_date(date) else "",
              "reason": text.one_line(reason)[0] if isinstance(reason, str) else None}
    return ident, fields


def read_decisions(store, path):
    if not os.path.lexists(path):
        return
    if not os.path.isdir(path) or os.path.islink(path):
        store._left_out("decisions", "not a folder")
        return
    try:
        entries = sorted(os.scandir(path), key=lambda e: e.name)
    except OSError:
        store._left_out("decisions", "not readable")
        return
    found = {}
    for number, entry in enumerate(entries):
        if number >= FILES_CAP:
            store.notes.append(f"cut: {len(entries) - FILES_CAP} files not read in decisions")
            store.left_out += len(entries) - FILES_CAP
            break
        label = f"decisions/{_name(entry.name)}"
        stem = re.fullmatch(r"DEC-([0-9]+)(?:\..*)?", entry.name)
        if stem:
            store.decision_number = max(store.decision_number, int(stem.group(1)))
        if entry.name.startswith(".part-"):
            continue
        if not entry.is_file(follow_symlinks=False):
            store._left_out(label, "not a regular file")
            continue
        if not entry.name.endswith(".json"):
            store._left_out(label, "not a .json file")
            continue
        try:
            document = load(entry.path)
            ident, fields = _decision_fields(document)
        except _Bad as bad:
            store._left_out(label, str(bad))
            continue
        store.decision_number = max(store.decision_number, int(ident[4:]))
        found.setdefault(ident, []).append((entry.name, fields))
    for ident in sorted(found, key=lambda i: (int(i[4:]), i)):
        files = found[ident]
        if len(files) > 1:
            store.notes.append(f"duplicate id: {ident} appears in {'two' if len(files) == 2 else len(files)} files")
            store.left_out += len(files)
            continue
        name, fields = files[0]
        if name != f"{ident}.json":
            store.notes.append(f"file name differs from its id: {ident} in decisions/{_name(name)}")
        store.decisions[ident] = Decision(ident, fields, f"decisions/{name}")


def read(root, overlay_records=None):
    """The Store of a data folder (and, as private records, of the overlay's `records/` folder). DataFolderError where the
    folder itself cannot be read."""
    if not os.path.isdir(root):
        raise DataFolderError("the data folder cannot be read")
    store = Store()
    read_records(store, os.path.join(root, "records"))
    read_decisions(store, os.path.join(root, "decisions"))
    if overlay_records is not None:
        read_records(store, overlay_records, private=True, known={r.id for r in store.records.values()})
    return store
