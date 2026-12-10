"""Personas written as markdown files with front matter, turned into hand-in files (no network, no clock).

    python3 -m loadoutlib.personas SOURCE_DIR DEST

SOURCE_DIR holds one `*.md` file to a persona. Each starts with front matter between two `---` lines, holding exactly the keys
`kind` (the word persona), `id` (a lowercase slug) and `title`, then the markdown an agent is loaded with. A file with another key,
another kind, or no front matter is refused with its name: nothing is dropped silently. DEST must be a new or empty folder. For
each persona it writes four files, which `loadout add` then stores like any other hand-in:

    persona-<id>.json        a `persona` record, persona.<id>: the title, a text (the first line of the markdown) and the role below
    role-persona-<id>.json   a `role` record, role.persona-<id>: names only the knowledge record below
    know-persona-<id>.json   a `knowledge` record, know.persona-<id>, whose body_file is the markdown
    persona-<id>.md          the markdown, byte for byte as the source holds it after its front matter

A persona record has no field for a body (its text is capped at 1000 characters), so the markdown is held as a role's knowledge
does it (see loadoutlib/nice.py): `loadout kit --role role.persona-<id> --bodies` prints it, with the persona listed in that kit.
Nothing grants anything: the role names no action, loop, tool or memory. The same input gives the same bytes.
"""

import json
import os
import re
import sys

SCHEMA = "loadout-record/1"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,59}\Z")
KEYS = ("kind", "id", "title")
TEXT_CAP = 1000


class PersonaError(Exception):
    pass


def parse(name, raw):
    """(id, title, markdown) of one source file's bytes; a file that does not fit the shape is refused, naming the file."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise PersonaError(f"{name}: not UTF-8")
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise PersonaError(f"{name}: no front matter between two --- lines")
    end = lines.index("---", 1)
    front = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(":")
        if not sep or key.strip() != key or not key or key in front:
            raise PersonaError(f"{name}: front matter line `{line}` is not a single `key: value`")
        front[key] = value.strip()
    extra = sorted(set(front) - set(KEYS))
    if extra:
        raise PersonaError(f"{name}: front matter key(s) with no place in a persona record: {', '.join(extra)}")
    for key in KEYS:
        if not front.get(key):
            raise PersonaError(f"{name}: front matter has no `{key}`")
    if front["kind"] != "persona":
        raise PersonaError(f"{name}: kind is `{front['kind']}`, not persona")
    if not SLUG.match(front["id"]):
        raise PersonaError(f"{name}: id `{front['id']}` is not a lowercase slug")
    body = "\n".join(lines[end + 1:])
    if not body.strip():
        raise PersonaError(f"{name}: no markdown after the front matter")
    return front["id"], front["title"], body


def _json(document):
    return json.dumps(document, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def handins(source):
    """{file name: bytes} for every `*.md` file of the source folder, in the order of the ids."""
    found = {}
    for name in sorted(os.listdir(source)):
        if not name.endswith(".md"):
            continue
        with open(os.path.join(source, name), "rb") as handle:
            ident, title, body = parse(name, handle.read())
        if ident in found:
            raise PersonaError(f"{name}: id `{ident}` is held by another file")
        found[ident] = (title, body)
    if not found:
        raise PersonaError("the folder holds no .md files")
    out = {}
    for ident in sorted(found):
        title, body = found[ident]
        first = body.lstrip("\n").split("\n", 1)[0].strip()
        if len(first) > TEXT_CAP:
            first = first[:TEXT_CAP - 1].rstrip() + "…"
        name = f"persona-{ident}"
        out[f"{name}.json"] = _json({
            "schema": SCHEMA, "kind": "persona", "id": f"persona.{ident}", "title": title, "text": first,
            "role": f"role.{name}", "tags": ["persona"]})
        out[f"role-{name}.json"] = _json({
            "schema": SCHEMA, "kind": "role", "id": f"role.{name}", "title": f"Persona {title}, the profile",
            "purpose": f"The profile role of the persona {title}. It names only the markdown the persona is loaded with.",
            "knowledge": [f"know.{name}"], "tags": ["persona"]})
        out[f"know-{name}.json"] = _json({
            "schema": SCHEMA, "kind": "knowledge", "id": f"know.{name}", "title": f"Persona {title}, the markdown it is loaded with",
            "body_file": f"{name}.md", "source": "a persona markdown file of the CASE workbench", "tags": ["persona"]})
        out[f"{name}.md"] = body
    return {k: (v if isinstance(v, bytes) else v.encode("utf-8")) for k, v in out.items()}


def write(source, dest):
    """Write the hand-in files into dest, a new or empty folder; returns how many personas."""
    files = handins(source)
    os.makedirs(dest, exist_ok=True)
    if os.listdir(dest):
        raise PersonaError("the folder is not empty")
    for name, data in files.items():
        with open(os.path.join(dest, name), "wb") as handle:
            handle.write(data)
    return len(files) // 4


def main(argv):
    if len(argv) != 2 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    try:
        count = write(argv[0], argv[1])
    except (PersonaError, OSError) as error:
        print(f"loadout.personas: {error}", file=sys.stderr)
        return 1
    print(f"wrote {count} personas into {argv[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
