"""LOADOUT's records as a library-catalogue/1 snapshot, for another library to match against: one item per stored record version
(its ID is `<id>@<version>`) and per decision, with its title, its sections, its trust word and a hash of what is shown. It holds
the same lines `get` shows, so it is private as the data folder is. Nothing in it comes from the clock or the machine: the same
data folder gives the same bytes.
"""

from . import __version__, contract
from .canon import sha256
from .model import TOKEN
from .rules import read_effect


def build(library):
    """(the snapshot, whether the folder held anything odd)."""
    items = []
    for record in [*library.records(), *(library.store.decisions[d] for d in sorted(library.store.decisions))]:
        item = library.item(record)
        # an action or a tool carries its own effect, read cautiously; every other item only describes
        effect = read_effect(record.fields["action_effect"]) if item.kind in ("action", "tool") else "read-only"
        items.append({"id": item.id, "kind": item.kind, "title": item.title, "sections": list(item.sections),
                      "status": item.status, "state": item.state, "action_effect": effect, "sha256": item.sha256})
    # a group type is an open word: the catalogue lists the types it holds, and only when it holds a group
    types = sorted({r.fields["type"] for r in library.records() if r.kind == "group" and r.fields["type"]})
    found = {"schema": contract.CATALOGUE, "library": TOKEN, "version": __version__, "items": items,
             "vocab": {"group_types": types} if types else {}}
    found["content_sha256"] = sha256(found)
    return found, library.incomplete()
