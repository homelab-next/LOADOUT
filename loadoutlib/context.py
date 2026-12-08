"""The private overlay (design 10): the `loadout/` folder of the private folder, read as HOSTILE data.

The private folder is `--context DIR`, else the folder FAMILY_PRIVATE_DIR names. Only its `loadout/` subfolder is read, and only:

    loadout/catalogues/<token>.json   one library's `catalogue --json` snapshot (the command line's snapshot for a library wins)
    loadout/roles.toml                `[roles]` then `"role.<slug>" = ["Name", ...]`: who holds a role (shown in a kit, nothing more)
    loadout/gates.toml                `[gates]` an action ID and a gate word; `[modes]` a loop or action ID and a mode word
    loadout/records/                  extra records and memories (the same files as the data folder's), merged as private

The overlay can only add caution (K19): a gate or a mode in it can raise the effective gate or lower the effective mode, never the
other way, and a word that is not a gate is read as two-person, one that is not a mode as manual; a private record never
replaces or supersedes a record of the data folder (an ID the data folder holds is not taken from the overlay) and has no decision,
so it is always a draft; nothing in the overlay sets a state, a trust word or a permission. An answer that read the overlay is
`private: true`. A link is never followed, a file larger than its limit is not read, a name that is not a plain token is left out,
and what is wrong is a note that names the file inside `loadout/` and never a path of the machine.
"""

import os
import re
import tomllib

from . import snapshot, text
from .files import Unreadable, read_file
from .model import NOTE_CAP
from .rules import read_gate, read_mode

TOKEN = re.compile(r"[a-z][a-z0-9]{1,15}")
FILES_CAP = 100
SMALL_BYTES = 64 * 1024
ROWS_CAP = 500
NAME_CAP = 200
KEY = re.compile(r"[a-z]+\.[a-z0-9][a-z0-9-]{0,59}")


class Overlay:
    def __init__(self):
        self.used = False          # a private folder was named and read: the answer is private
        self.notes, self.problem = [], False
        self.snapshots = []        # (token, Snapshot, the file's name) in the order of the names
        self.paths = []            # (the library's label, the file) of the same
        self.holders = {}          # role ID -> [names]
        self.gates = {}            # action ID -> a gate word (only ever raises)
        self.modes = {}            # loop or action ID -> a mode word (only ever lowers autonomy)
        self.records = None        # the folder of private records, or None

    def note(self, said):
        if len(self.notes) < NOTE_CAP:
            self.notes.append(said)
        self.problem = True

    def paths_not_in(self, snaps):
        """The overlay's snapshot files for the libraries a Snapshots (from the command line) holds none for."""
        return [path for label, path in self.paths if label not in snaps.labels]

    def add_snapshots(self, snaps):
        """Give a Snapshots the overlay's snapshots for the libraries the command line named none for (it wins)."""
        for token, one, name in self.snapshots:
            label = text.fold(one.library)
            if label in snaps.labels:
                continue
            snaps.labels.add(label)
            snaps.by_library[label] = one
            snaps.supplied = True
            if one.cut:
                snaps.notes.append(f"cut: context catalogues/{name}: {one.cut} item IDs were not read")
                snaps.problem = snaps.cut = True
            if one.skipped:
                snaps.notes.append(f"context catalogues/{name}: {one.skipped} items not usable and left out")
                snaps.problem = True

    def gate_for(self, action_id):
        """The overlay's gate for an action, or None."""
        return self.gates.get(action_id)

    def mode_for(self, *ids):
        """The strictest mode the overlay holds for any of these IDs, or None."""
        found = [self.modes[i] for i in ids if i in self.modes]
        return min(found, key=lambda m: ("manual", "semi", "auto").index(m)) if found else None


def resolve(argument, environ):
    """The private folder to read: the argument, else FAMILY_PRIVATE_DIR, else None."""
    chosen = argument if argument is not None else environ.get("FAMILY_PRIVATE_DIR")
    return chosen if isinstance(chosen, str) and chosen else None


def _name(value):
    return text.shown(value, 100)[0]


def _folder(path):
    """True when path is a real folder (a link is not followed)."""
    return os.path.isdir(path) and not os.path.islink(path)


def load(folder):
    """The Overlay of a private folder (None: none was named). Nothing is refused; what cannot be read is a note."""
    overlay = Overlay()
    if folder is None:
        return overlay
    overlay.used = True
    if not os.path.isdir(folder):
        overlay.note("context: the private folder cannot be read, so nothing from it is used")
        return overlay
    base = os.path.join(folder, "loadout")
    if not _folder(base):
        overlay.note("context: the private folder has no loadout/ folder, so nothing from it is used")
        return overlay
    _catalogues(overlay, os.path.join(base, "catalogues"))
    _table(overlay, os.path.join(base, "roles.toml"), "roles")
    _table(overlay, os.path.join(base, "gates.toml"), "gates")
    records = os.path.join(base, "records")
    if os.path.lexists(records):
        if _folder(records):
            overlay.records = records
        else:
            overlay.note("context: loadout/records is not a folder, so no private record is read")
    return overlay


def _catalogues(overlay, path):
    if not os.path.lexists(path):
        return
    if not _folder(path):
        overlay.note("context: loadout/catalogues is not a folder, so no snapshot is read")
        return
    try:
        names = sorted(os.listdir(path))
    except OSError:
        overlay.note("context: loadout/catalogues cannot be read")
        return
    if len(names) > FILES_CAP:
        overlay.note(f"cut: context: {len(names) - FILES_CAP} files of loadout/catalogues were not read")
    seen = {}
    for name in names[:FILES_CAP]:
        token = name[:-5] if name.endswith(".json") else None
        shown = _name(name)
        if token is None or not TOKEN.fullmatch(token):
            overlay.note(f"context: loadout/catalogues/{shown} is not <token>.json, so it is left out")
            continue
        try:
            one = snapshot.read(os.path.join(path, name))
        except Unreadable as bad:
            overlay.note(f"context: loadout/catalogues/{shown} {bad}")
            continue
        if text.fold(one.library) != token:
            overlay.note(f"context: loadout/catalogues/{shown} is a snapshot of another library than its name says, so it is "
                         "not used")
            continue
        seen[token] = (one, name)
    overlay.snapshots = [(token, one, _name(name)) for token, (one, name) in sorted(seen.items())]
    overlay.paths = [(text.fold(one.library), os.path.join(path, name)) for token, (one, name) in sorted(seen.items())]




def _table(overlay, path, which):
    name = os.path.basename(path)
    if not os.path.lexists(path):
        return
    try:
        document = tomllib.loads(read_file(path, SMALL_BYTES).decode("utf-8"))
    except (Unreadable, UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError):
        overlay.note(f"context: loadout/{name} cannot be read as TOML, so nothing from it is used")
        return
    tables = [("roles", document.get("roles"))] if which == "roles" else [("gates", document.get("gates")),
                                                                         ("modes", document.get("modes"))]
    for label, table in tables:
        if table is None:
            continue
        if not isinstance(table, dict):
            overlay.note(f"context: loadout/{name} holds no [{label}] table, so no {label} are used")
            continue
        if len(table) > ROWS_CAP:
            overlay.note(f"cut: context: {len(table) - ROWS_CAP} rows of loadout/{name} were not read")
        for key, value in list(table.items())[:ROWS_CAP]:
            if not KEY.fullmatch(key):
                overlay.note(f"context: loadout/{name} [{label}] holds a name that is not a record id, so it is left out")
                continue
            if label == "roles":
                names = [text.one_line(x, NAME_CAP)[0] for x in value if isinstance(x, str)] if isinstance(value, list) else []
                overlay.holders[key] = sorted({n for n in names if n})
            elif label == "gates":
                overlay.gates[key] = read_gate(text.fold(value) if isinstance(value, str) else None)
            else:
                overlay.modes[key] = read_mode(text.fold(value) if isinstance(value, str) else None)
