"""The NICE work roles as hand-in files, written from the NICE components file alone (no network, no clock).

    python3 -m loadoutlib.nice DEST [--file COMPONENTS.json]

DEST must be a new or empty folder. For each of the work roles of the NIST NICE Framework it writes three files, which `loadout add`
then stores like any other hand-in:

    role-nice-<cat>-wrl-<nnn>.json   a `role` record: id role.nice-<cat>-wrl-<nnn>, the NICE title, the NICE description as its purpose,
                                     the framework reference, and the one knowledge record below
    know-nice-<cat>-wrl-<nnn>.json   a `knowledge` record that holds the markdown a profile is loaded with
    nice-<cat>-wrl-<nnn>.md          that markdown: the role's description, tasks, knowledge and skills, one statement to a line

The role grants nothing: it names no action, loop, tool or memory, so no authority and no gate comes with it. The same input gives
the same bytes. The components file is `loadoutlib/data/reference/nice/v2-2-0_nf_components.json` (a work of the United States
Government); a newer release is read by naming its file with --file.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NICE_FILE = os.path.join(HERE, "data", "reference", "nice", "v2-2-0_nf_components.json")
SCHEMA = "loadout-record/1"
SOURCE = "NIST NICE Framework (NIST SP 800-181 Rev. 1) components, a work of the United States Government"
STATEMENTS = (("task", "Tasks of the role"), ("knowledge", "Knowledge the role draws on"), ("skill", "Skills the role uses"))


class NiceError(Exception):
    pass


def load(path=NICE_FILE):
    """The parsed components file; a file of another shape is refused."""
    with open(path, "rb") as handle:
        raw = json.loads(handle.read().decode("utf-8"))
    if (not isinstance(raw, dict) or not isinstance(raw.get("documents"), list) or not raw["documents"]
            or not isinstance(raw.get("elements"), list) or not isinstance(raw.get("relationships"), list)):
        raise NiceError("the NICE components file has no documents, elements or relationships")
    if not isinstance(raw["documents"][0], dict) or not isinstance(raw["documents"][0].get("version"), str):
        raise NiceError("the NICE components file names no version")
    return raw


def roles(raw):
    """(the version, the work roles sorted by id): each a dict of id, title, text, category and the three statement lists."""
    elements = {e["element_identifier"]: e for e in raw["elements"]}
    out = {}
    for r in raw["relationships"]:
        out.setdefault(r["source_element_identifier"], []).append(r["dest_element_identifier"])

    def linked(source, kind):
        found = {d: elements[d] for d in out.get(source, ()) if d in elements and elements[d]["element_type"] == kind}
        return [(i, found[i]["text"]) for i in sorted(found)]

    category_of = {}
    for e in raw["elements"]:
        if e["element_type"] == "category":
            for d in out.get(e["element_identifier"], ()):
                category_of[d] = e["element_identifier"]
    found = []
    for e in sorted((e for e in raw["elements"] if e["element_type"] == "work_role"), key=lambda e: e["element_identifier"]):
        ident = e["element_identifier"]
        found.append({"id": ident, "title": e["title"], "text": e["text"],
                      "category": category_of.get(ident, ident.split("-")[0]),
                      **{kind: linked(ident, kind) for kind, _ in STATEMENTS}})
    return raw["documents"][0]["version"], found


def slug(role):
    return f"nice-{role['id'].lower()}"


def markdown(role, version):
    """The markdown of a role: what CASE writes as a skill file, without the front matter (the record holds id and title)."""
    lines = [f"You work in the NICE Framework v{version} role {role['id']}, {role['title']}. {role['text']}"]
    for kind, heading in STATEMENTS:
        if role[kind]:
            lines += ["", f"{heading}:"] + [f"- {i}: {t}" for i, t in role[kind]]
    return "\n".join(lines) + "\n"


def _json(document):
    return json.dumps(document, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def handins(raw):
    """{file name: text} for every work role of the components file."""
    version, found = roles(raw)
    out = {}
    for role in found:
        name = slug(role)
        label = f"{role['title']} (NICE {role['id']})"
        out[f"role-{name}.json"] = _json({
            "schema": SCHEMA, "kind": "role", "id": f"role.{name}", "title": role["title"], "purpose": role["text"],
            "framework_ref": f"NICE {version} {role['id']}", "knowledge": [f"know.{name}"], "tags": ["nice"]})
        out[f"know-{name}.json"] = _json({
            "schema": SCHEMA, "kind": "knowledge", "id": f"know.{name}", "title": f"{label}: tasks, knowledge and skills",
            "body_file": f"{name}.md", "source": SOURCE, "tags": ["nice"]})
        out[f"{name}.md"] = markdown(role, version)
    return out


def write(dest, path=NICE_FILE):
    """Write the hand-in files into dest, a new or empty folder; returns how many roles."""
    os.makedirs(dest, exist_ok=True)
    if os.listdir(dest):
        raise NiceError("the folder is not empty")
    files = handins(load(path))
    for name, text in files.items():
        with open(os.path.join(dest, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return len(files) // 3


def main(argv):
    argv = list(argv)
    path = NICE_FILE
    if "--file" in argv:
        at = argv.index("--file")
        if at + 1 >= len(argv):
            print(__doc__)
            return 2
        path = argv[at + 1]
        del argv[at:at + 2]
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    try:
        count = write(argv[0], path)
    except (NiceError, OSError, ValueError, KeyError) as error:
        print(f"loadout.nice: {error}", file=sys.stderr)
        return 1
    print(f"wrote {count} roles into {argv[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
