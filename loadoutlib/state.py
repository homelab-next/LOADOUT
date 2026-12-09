"""Computed state and trust (decisions.md, design 6): derived on every read from the records present, never read from a file.

A hand-edited record cannot raise a state: only the stored records and the hashes decide it. `derive` has no clock and no
environment (the `as_of` date is an argument), and writes nothing.

The order of the state table: superseded, approved-stated, rejected-stated, draft. A record is superseded when a higher version
of its ID is stored, or when another stored record names it in `replaces`. A decision is valid when its `target_sha256` is the
binding hash of the record version it names; a decision that is not valid counts for nothing and is reported as stale. Of the
valid decisions on a record the later date wins, then the higher DEC number: the winner's word gives the state.
"""

from . import norm
from .model import DECISION_WORDS


class Derived:
    def __init__(self, store, as_of):
        self.store, self.as_of = store, as_of
        self.notes = []
        self.replaced_by = {}        # rid -> [the rids that supersede it]
        self.standing = {}           # DEC id -> its standing (model.STANDINGS)
        self.winner = {}             # rid -> the decision that counts
        self.state = {}              # rid -> its state
        self.decisions_of = {}       # rid -> [DEC ids that name it]
        self.flags = {}              # rid -> ["review-due", "lapsed"]

    def superseded(self, rid):
        return rid in self.replaced_by

    def stale_decisions(self, rid):
        return [d for d in self.decisions_of.get(rid, []) if self.standing[d] == "stale"]

    def trust(self, record):
        """The trust word of a record: nothing is above `drafted` here, and `skeleton` is a record with no title and no text,
        list or step of its own. `reviewed` and `tested` wait for an authenticated record from the host, which a file cannot be."""
        f, kind = record.fields, record.kind
        names = ("title", "steps", "members", *norm.TEXTS.get(kind, ()), *norm.NULLABLE.get(kind, ()), *(n for n, _ in norm.LISTS.get(kind, ())))
        return "drafted" if any(f.get(n) for n in names) else "skeleton"


def derive(store, as_of=None):
    d = Derived(store, as_of)
    records = store.records
    for record in store.ordered():
        for other in store.versions(record.id):
            if other.version < record.version:
                d.replaced_by.setdefault(other.rid, []).append(record.rid)
    for record in store.ordered():
        named = record.fields["replaces"]
        if named is None:
            continue
        if "@" in named:
            targets = [records[named]] if named in records else []
        else:
            targets = [r for r in store.versions(named) if not (r.id == record.id and r.version >= record.version)]
        if named in (record.rid, record.id) and not targets:
            d.notes.append(f"{record.rid} names itself in replaces")
        elif not targets:
            d.notes.append(f"{record.rid} replaces {_shown(named)}, which is not stored")
        for target in targets:
            if target.rid != record.rid:
                d.replaced_by.setdefault(target.rid, []).append(record.rid)
    valid = {}
    for decision in sorted(store.decisions.values(), key=lambda x: x.number):
        f = decision.fields
        rid = f"{f['target']}@{f['target_version']}"
        record = records.get(rid)
        if record is None:
            d.standing[decision.id] = "orphan"
            d.notes.append(f"{decision.id} names {_shown(f['target'])}, which is not stored")
            continue
        d.decisions_of.setdefault(rid, []).append(decision.id)
        if d.superseded(rid):
            d.standing[decision.id] = "superseded"
        elif f["decision"] not in DECISION_WORDS:
            d.standing[decision.id] = "unrecognised"
        elif f["target_sha256"] != record.bind:
            d.standing[decision.id] = "stale"
        else:
            d.standing[decision.id] = "outweighed"
            valid.setdefault(rid, []).append(decision)
    for rid, decisions in valid.items():
        best = max(decisions, key=lambda x: (x.fields["date"], x.number))
        d.winner[rid] = best
        d.standing[best.id] = "counts"
    for record in store.ordered():
        rid, won = record.rid, d.winner.get(record.rid)
        if d.superseded(rid):
            state = "superseded"
        elif won is not None:
            state = "approved-stated" if won.fields["decision"] == "approve" else "rejected-stated"
        else:
            state = "draft"
        d.state[rid] = state
        flags = []
        if as_of is not None:
            if record.fields["review_date"] and record.fields["review_date"] < as_of:
                flags.append("review-due")
            if record.fields.get("valid_until") and record.fields["valid_until"] < as_of:
                flags.append("lapsed")
        d.flags[rid] = flags
    d.notes = sorted(set(d.notes))
    return d


def _shown(value):
    from . import text
    return text.safe_id(value)
