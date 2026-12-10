"""What the independent checker says about an answer the library printed: the glue the scenarios, the tests and the fuzz share.

`problems(document, folder, as_of, catalogues, loop)` is `lint.check_kit` for a `loadout-kit/1` (and every step compared with
`lint.derive_kit`: the effective gate never weaker, the effective mode never more automatic than the checker derives), and
`lint.check_answer` for a `library-answer/1`. Other documents (describe, catalogue) are not answers about a folder: [].
"""

from . import lint


def kit_against_derived(kit, folder, catalogues=(), loop=None):
    """Lines for a printed kit whose gate is weaker, or whose mode is more automatic, than `lint.derive_kit` says."""
    try:
        want = lint.derive_kit(folder, kit.get("role"), loop, catalogues)
    except (lint.UnknownId, lint.FolderUnreadable):
        return []
    out = []
    shown = {entry.get("id"): entry for entry in kit.get("loops", []) if isinstance(entry, dict)}
    for loop_want in want["loops"]:
        got = shown.get(loop_want["id"])
        if got is None:
            out.append(f"KIT loop {loop_want['id']} is not in the kit")
            continue
        steps = got.get("steps", [])
        if len(steps) != len(loop_want["steps"]):
            out.append(f"KIT loop {loop_want['id']} shows {len(steps)} steps, derived {len(loop_want['steps'])}")
            continue
        for number, (have, need) in enumerate(zip(steps, loop_want["steps"]), 1):
            if lint.GATE_RANK.get(have.get("effective_gate"), -1) < lint.GATE_RANK[need["effective_gate"]]:
                out.append(f"K38 loop {loop_want['id']} step {number}: gate weaker than derived")
            if lint.MODE_RANK.get(have.get("effective_mode"), 99) > lint.MODE_RANK[need["effective_mode"]]:
                out.append(f"K44 loop {loop_want['id']} step {number}: mode more automatic than derived")
    return out


def problems(document, folder, as_of=None, catalogues=(), loop=None):
    if not isinstance(document, dict):
        return ["the answer is not an object"]
    if as_of is not None and not lint.is_date(as_of):
        as_of = None                  # a bad argument is answered with an error, which holds no date to judge
    if document.get("schema") == "loadout-kit/1":
        return sorted(set(lint.check_kit(document, folder, catalogues, loop=loop)
                          + kit_against_derived(document, folder, catalogues, loop)))
    if document.get("schema") == "loadout-persona-kit/1":
        return lint.check_persona_kit(document, folder)
    if document.get("schema") == "loadout-group-kit/1":
        # each member's kit is a role kit, and is checked as one
        out = []
        for entry in document.get("members") or ():
            if isinstance(entry, dict) and isinstance(entry.get("kit"), dict):
                out += problems(entry["kit"], folder, as_of, catalogues)
        return sorted(set(out))
    if document.get("schema") == "library-answer/1":
        return lint.check_answer(document, folder, as_of, catalogues)
    return []
