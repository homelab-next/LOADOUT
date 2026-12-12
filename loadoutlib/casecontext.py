"""The rest of the CASE workbench's agent context (rules, skills, procedures, a standard, profiles), turned into hand-in files (no network, no clock).

    python3 -m loadoutlib.casecontext SOURCE_DIR DEST

(`loadoutlib.context` is the private overlay; this is the importer for CASE's `sample/context` folder.) SOURCE_DIR holds, all optional:

    rules.md, skills/*.md, procedures/*.md   markdown with front matter holding exactly `kind`, `id` and `title`
                                             (kind rules, skill, procedure)
    standards/*.yaml                         a standard: a YAML file with `kind: standard`, `id` and `title` among its top-level keys
    *profile.yaml                            a profile: the small YAML shape CASE reads (see PROFILE_KEYS and STAGE_KEYS)

Any other front matter key, any other kind, any other profile or stage key is refused with the file's name: nothing is dropped
silently. DEST must be a new or empty folder. What each makes (a body is the text after the front matter, byte for byte; a
standard's body is the whole file):

    rules.md             know.rules-<id>       knowledge with the markdown as its body
    skills/<f>.md        skill.<id>            title, `knowledge = [know.skill-<id>]`; and know.skill-<id> with the markdown
    procedures/<f>.md    know.procedure-<id>   knowledge only: a procedure is free text, a sop record needs steps, which would be invented
    standards/<f>.yaml   know.standard-<id>    knowledge with the file as its body
    *profile.yaml        group.profile-<id>    type `profile`; one member per stage, the stage's persona, and as its why the stage's
                                               agent, goal, procedure, skills and references, naming the records above

A profile grants nothing and neither does a skill: a group holds no action, authority or gate. Nothing here makes a persona, a role
or an action. The same input gives the same bytes.
"""

import json
import os
import re
import sys

SCHEMA = "loadout-record/1"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,59}\Z")
FRONT = ("kind", "id", "title")
MARKDOWN = {"rules.md": "rules"}
FOLDERS = {"skills": "skill", "procedures": "procedure"}
PROFILE_KEYS = ("kind", "id", "title", "rules", "framework", "standard", "stages")
STAGE_KEYS = ("agent", "persona", "goal", "procedure", "skills", "references")
SOURCE = "a file of the CASE workbench's sample context"


class ContextError(Exception):
    pass


def front_matter(name, raw):
    """(front matter dict, body text) of a markdown file's bytes."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ContextError(f"{name}: not UTF-8")
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise ContextError(f"{name}: no front matter between two --- lines")
    end = lines.index("---", 1)
    front = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(":")
        if not sep or key.strip() != key or not key or key in front:
            raise ContextError(f"{name}: front matter line `{line}` is not a single `key: value`")
        front[key] = value.strip()
    extra = sorted(set(front) - set(FRONT))
    if extra:
        raise ContextError(f"{name}: front matter key(s) with no place in a record: {', '.join(extra)}")
    for key in FRONT:
        if not front.get(key):
            raise ContextError(f"{name}: front matter has no `{key}`")
    if not SLUG.match(front["id"]):
        raise ContextError(f"{name}: id `{front['id']}` is not a lowercase slug")
    body = "\n".join(lines[end + 1:])
    if not body.strip():
        raise ContextError(f"{name}: no text after the front matter")
    return front, body


def _list(name, value):
    if not (value.startswith("[") and value.endswith("]")):
        raise ContextError(f"{name}: `{value}` is not a [list]")
    items = [x.strip() for x in value[1:-1].split(",") if x.strip()]
    for item in items:
        if not SLUG.match(item):
            raise ContextError(f"{name}: `{item}` is not a lowercase slug")
    return items


def parse_profile(name, raw):
    """The profile of a file's bytes, as {id, title, rules, framework, standard, stages: [(stage, {key: value})]}; the shape is closed."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ContextError(f"{name}: not UTF-8")
    top, stages, current = {}, [], None
    in_stages = False
    for line in text.split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        key, sep, value = line.strip().partition(":")
        value = value.strip()
        if not sep or not key or "\t" in line:
            raise ContextError(f"{name}: line `{line}` is not `key: value`")
        if indent == 0:
            in_stages, current = False, None
            if key in top or key not in PROFILE_KEYS:
                raise ContextError(f"{name}: profile key `{key}` has no place in a group record" if key not in top else f"{name}: key `{key}` twice")
            if key == "stages":
                if value:
                    raise ContextError(f"{name}: stages must be a block")
                in_stages = True
            else:
                top[key] = value
        elif in_stages and indent == 2:
            if value or not SLUG.match(key):
                raise ContextError(f"{name}: stage line `{line}` is not a stage name")
            current = {}
            stages.append((key, current))
        elif in_stages and indent == 4 and current is not None:
            if key in current or key not in STAGE_KEYS:
                raise ContextError(f"{name}: stage key `{key}` has no place in a group record" if key not in current else f"{name}: stage key `{key}` twice")
            current[key] = _list(name, value) if key in ("skills", "references") else value
        else:
            raise ContextError(f"{name}: line `{line}` is out of shape")
    if top.get("kind") != "profile":
        raise ContextError(f"{name}: kind is `{top.get('kind')}`, not profile")
    for key in ("id", "title", "rules"):
        if not top.get(key):
            raise ContextError(f"{name}: profile has no `{key}`")
    if not SLUG.match(top["id"]):
        raise ContextError(f"{name}: id `{top['id']}` is not a lowercase slug")
    if not stages:
        raise ContextError(f"{name}: profile has no stages")
    for stage, body in stages:
        for key in ("agent", "persona", "goal"):
            if not body.get(key):
                raise ContextError(f"{name}: stage `{stage}` has no `{key}`")
        if not SLUG.match(body["persona"]):
            raise ContextError(f"{name}: persona `{body['persona']}` is not a lowercase slug")
    return {**top, "stages": stages}


def parse_standard(name, raw):
    """(id, title) of a standard file; the file is kept whole."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ContextError(f"{name}: not UTF-8")
    top = {}
    for line in text.split("\n"):
        if line and not line[0].isspace() and not line.startswith("#"):
            key, sep, value = line.partition(":")
            if sep and key not in top:
                top[key] = value.strip()
    if top.get("kind") != "standard":
        raise ContextError(f"{name}: kind is `{top.get('kind')}`, not standard")
    if not top.get("id") or not top.get("title") or not SLUG.match(top["id"]):
        raise ContextError(f"{name}: a standard needs a slug `id` and a `title`")
    return top["id"], top["title"]


def _json(document):
    return json.dumps(document, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _know(name, title, body_file, tag):
    return _json({"schema": SCHEMA, "kind": "knowledge", "id": f"know.{name}", "title": title, "body_file": body_file,
                  "source": SOURCE, "tags": [tag]})


def _why(stage, body, rules):
    parts = [f"Stage {stage}, agent {body['agent']}: {body['goal']}"]
    if body.get("procedure"):
        parts.append(f"Procedure know.procedure-{body['procedure']}.")
    if body.get("skills"):
        parts.append("Skills " + ", ".join(f"skill.{s}" for s in body["skills"]) + ".")
    if body.get("references"):
        parts.append("References " + ", ".join(body["references"]) + " (memory, not held here).")
    return " ".join(parts)


def handins(source):
    """{file name: bytes} for what the source folder holds, in the order of the names."""
    out, ids = {}, set()

    def claim(kind, ident, name):
        if (kind, ident) in ids:
            raise ContextError(f"{name}: {kind} id `{ident}` is held by another file")
        ids.add((kind, ident))

    def read(rel):
        with open(os.path.join(source, rel), "rb") as handle:
            return handle.read()

    def listing(folder, suffix):
        path = os.path.join(source, folder)
        return sorted(f"{folder}/{n}" for n in os.listdir(path) if n.endswith(suffix)) if os.path.isdir(path) else []

    if os.path.exists(os.path.join(source, "rules.md")):
        front, body = front_matter("rules.md", read("rules.md"))
        if front["kind"] != "rules":
            raise ContextError(f"rules.md: kind is `{front['kind']}`, not rules")
        claim("rules", front["id"], "rules.md")
        name = f"rules-{front['id']}"
        out[f"know-{name}.json"] = _know(name, f"Rules {front['title']}", f"{name}.md", "rules")
        out[f"{name}.md"] = body.encode()
    for folder, kind in FOLDERS.items():
        for rel in listing(folder, ".md"):
            front, body = front_matter(rel, read(rel))
            if front["kind"] != kind:
                raise ContextError(f"{rel}: kind is `{front['kind']}`, not {kind}")
            claim(kind, front["id"], rel)
            name = f"{kind}-{front['id']}"
            out[f"know-{name}.json"] = _know(name, f"{kind.capitalize()} {front['title']}, the markdown it is loaded with", f"{name}.md", kind)
            out[f"{name}.md"] = body.encode()
            if kind == "skill":
                out[f"skill-{front['id']}.json"] = _json({
                    "schema": SCHEMA, "kind": "skill", "id": f"skill.{front['id']}", "title": front["title"],
                    "knowledge": [f"know.{name}"], "tags": ["skill"]})
    for rel in listing("standards", ".yaml"):
        raw = read(rel)
        ident, title = parse_standard(rel, raw)
        claim("standard", ident, rel)
        name = f"standard-{ident}"
        out[f"know-{name}.json"] = _know(name, f"Standard {title}", f"{name}.yaml", "standard")
        out[f"{name}.yaml"] = raw
    profiles = sorted(n for n in os.listdir(source) if n.endswith("profile.yaml"))
    for rel in profiles:
        p = parse_profile(rel, read(rel))
        claim("profile", p["id"], rel)
        notes = [f"Rules know.rules-{p['rules']}."]
        if p.get("standard"):
            notes.append(f"Standard know.standard-{p['standard']}.")
        if p.get("framework"):
            notes.append(f"Framework {p['framework']} (not held here).")
        out[f"group-profile-{p['id']}.json"] = _json({
            "schema": SCHEMA, "kind": "group", "id": f"group.profile-{p['id']}", "title": f"Profile {p['title']}", "type": "profile",
            "purpose": f"The profile {p['title']} of the CASE workbench: for each stage the persona, its goal and what the stage is given.",
            "notes": " ".join(notes),
            "members": [{"ref": f"persona.{b['persona']}", "why": _why(s, b, p["rules"])} for s, b in p["stages"]],
            "tags": ["profile"]})
    if not out:
        raise ContextError("the folder holds nothing to import")
    return {k: (v if isinstance(v, bytes) else v.encode("utf-8")) for k, v in out.items()}


def write(source, dest):
    """Write the hand-in files into dest, a new or empty folder; returns the number of files."""
    files = handins(source)
    os.makedirs(dest, exist_ok=True)
    if os.listdir(dest):
        raise ContextError("the folder is not empty")
    for name, data in files.items():
        with open(os.path.join(dest, name), "wb") as handle:
            handle.write(data)
    return len(files)


def main(argv):
    if len(argv) != 2 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    try:
        count = write(argv[0], argv[1])
    except (ContextError, OSError) as error:
        print(f"loadout.casecontext: {error}", file=sys.stderr)
        return 1
    print(f"wrote {count} files into {argv[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
