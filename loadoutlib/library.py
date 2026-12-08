"""The library over a data folder: the store, what is derived from it, and each record as it is shown. Nothing is written."""

import difflib

from . import answer as view, context, state, store, text
from .canon import sha256
from .model import NOTE_CAP


class Refusal(Exception):
    """What a question is answered with when it cannot be answered: a code of the contract and what would be right."""

    def __init__(self, code, message, nearest=(), notes=()):
        super().__init__(message)
        self.code, self.nearest, self.notes = code, list(nearest), list(notes)


class Item:
    """A record or a decision as it is shown: its words, its sections as lines, its safe form and the notes of its cuts."""

    def __init__(self, library, record):
        derived = library.derived
        shown = view.Shown()
        self.record = record
        if isinstance(record, store.Decision):
            self.id = record.id
            self.kind = "decision"
            self.title = view.decision_title(record, shown)
            self.status, self.state = "drafted", None
            self.standing = derived.standing[record.id]
            self.sections = view.decision_sections(record, derived, shown)
            self.fields = {k: shown.value(v, f"{k} of {record.id}") for k, v in sorted(record.fields.items())}
            self.line = view.status_line(self.status, standing=self.standing)
            self.sha256 = sha256({"id": record.id, "kind": "decision", "fields": record.fields, "standing": self.standing})
        else:
            self.id, self.kind = record.rid, record.kind
            self.title = view.title(record, shown)
            self.status = derived.trust(record)
            self.state, self.standing = derived.state[record.rid], None
            self.sections = view.sections(record, derived, shown)
            self.fields = view.safe_record(record, shown)
            self.line = view.status_line(self.status, state=self.state)
            self.sha256 = sha256({"id": self.id, "kind": self.kind, "title": self.title, "sections": self.sections,
                                  "status": self.status, "state": self.state})
        self.texts = {name: "\n".join(lines) for name, lines in self.sections.items()}
        self.notes = shown.notes


class Library:
    def __init__(self, folder, private, as_of=None, overlay=None):
        self.overlay = overlay if overlay is not None else context.Overlay()
        self.store = store.read(folder, self.overlay.records)
        self.as_of = as_of
        self.derived = state.derive(self.store, as_of)
        self.private = private or self.overlay.used
        self._items = {}

    def item(self, record):
        key = getattr(record, "rid", None) or record.id
        if key not in self._items:
            self._items[key] = Item(self, record)
        return self._items[key]

    def records(self):
        return self.store.ordered()

    def folder_notes(self):
        """What is odd about the folder, shown up to NOTE_CAP; the rest is counted."""
        notes = self.store.notes + self.derived.notes
        if len(notes) <= NOTE_CAP:
            return notes
        return notes[:NOTE_CAP] + [f"and {len(notes) - NOTE_CAP} more notes about the data folder"]

    def incomplete(self):
        return bool(self.store.notes or self.derived.notes)

    def nearest(self, given):
        pool = self.store.ids() + [r.rid for r in self.store.records.values()] + sorted(self.store.decisions)
        return difflib.get_close_matches(given, pool, n=3, cutoff=0.5)
