"""The loadout command: describe the library, list what it holds, get one record or one part of it, list the gaps, write the
catalogue, print the hash of a record, print a template, say the effect of an action, print the kit of a role, store records
(add) and write a person's stated decision on a record (approve, reject).

With --json a command prints one library-answer/1 (or the catalogue, describe or kit document) and nothing else; a command line
that cannot be read is then answered with the error unknown-argument. Without --json it prints a text form. Only add, approve and
reject write, and only their own records under --data; nothing is run or fetched. Without --data a writing command is a dry run
over the shipped invented examples.

Exit 0 done; 3 served with something left out or odd; 1 refused or a failed check; 2 input it does not know or cannot read.
"""

import argparse
import os
import sys
import traceback

from . import act, catalogue, checkcmd, context, contract, describe, intake, serve, snapshot, store, template
from .canon import dumps
from .model import TOKEN

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "examples")
COMMANDS = ("describe", "catalogue", "get", "list", "gaps", "hash", "template", "action_effect", "kit", "scenarios", "add",
            "approve", "reject", "check")
WRITES = ("add", "approve", "reject")


class Unreadable(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def __init__(self, **kw):
        super().__init__(allow_abbrev=False, **kw)

    def error(self, message):
        raise Unreadable(message)


def parser():
    top = Parser(prog=TOKEN, description="Loops, operating instructions, actions, knowledge, objectives, utilities and tools: "
                                         "records only; nothing here acts.")
    common = Parser(add_help=False)
    common.add_argument("--json", action="store_true", help="print the library-answer/1 document")
    common.add_argument("--data", help="a data folder of stored records; without it the invented examples are read")
    common.add_argument("--context", help="the private folder; only its loadout/ folder is read (else FAMILY_PRIVATE_DIR)")
    snaps = Parser(add_help=False)
    snaps.add_argument("--catalogue", action="append", default=[], metavar="FILE",
                       help="one library's catalogue --json output (library-catalogue/1); repeatable")
    asof = Parser(add_help=False)
    asof.add_argument("--as-of", help="YYYY-MM-DD: a record past its review date, or an action past its authority, is flagged")
    sub = top.add_subparsers(dest="command", parser_class=Parser, required=True)
    sub.add_parser("describe", parents=[common], help="what the library emits")
    sub.add_parser("catalogue", parents=[common], help="the records as a library-catalogue/1 document")
    one = sub.add_parser("get", parents=[common, snaps, asof], help="one record, or one section of it")
    one.add_argument("id")
    one.add_argument("--section")
    many = sub.add_parser("list", parents=[common, snaps, asof], help="records and decisions")
    many.add_argument("--kind")
    many.add_argument("--status", help="a state (draft, approved-stated, ...) or a trust word")
    many.add_argument("--query")
    many.add_argument("--limit")
    gap = sub.add_parser("gaps", parents=[common, snaps, asof], help="records with a gap")
    gap.add_argument("--limit")
    for name, help_ in (("hash", "the hashes of a record"), ("action_effect", "the effect of an action after the caution rules")):
        sub.add_parser(name, parents=[common], help=help_).add_argument("id")
    sub.add_parser("template", parents=[common], help="a TOML template for a kind").add_argument("kind")
    sub.add_parser("check", parents=[common, snaps, asof],
                   help="the independent checker over the data folder: problems and notes (exit 0, 3, 1 or 2)")
    kit = sub.add_parser("kit", parents=[common, snaps, asof], help="everything an agent in a role carries")
    one_of = kit.add_mutually_exclusive_group(required=True)
    one_of.add_argument("--role", help="a role: the kit of everything the role carries")
    one_of.add_argument("--group", help="a group: the kit of each member LOADOUT holds, under the member's ref")
    one_of.add_argument("--persona", help="a persona: its text and the knowledge it names")
    kit.add_argument("--loop")
    kit.add_argument("--bodies", action="store_true",
                     help="with --role or --persona (and a group, for its personas): also print the Markdown body of each knowledge record the kit names (the body is on request)")
    only = Parser(add_help=False)
    only.add_argument("--json", action="store_true", help="print the library-answer/1 document")
    sub.add_parser("scenarios", parents=[only], help="run the invented end-to-end scenarios")
    add = sub.add_parser("add", parents=[common, snaps], help="store TOML or JSON records from files (needs --data)")
    add.add_argument("files", nargs="*", metavar="FILE")
    add.add_argument("--date", required=True, help="YYYY-MM-DD: nothing here reads a clock")
    for word in ("approve", "reject"):
        dec = sub.add_parser(word, parents=[common], help=f"write a stated {word} decision on a record (needs --data)")
        dec.add_argument("id")
        dec.add_argument("--by", required=True, help="who decides: a typed name proves nothing, so it is only stated")
        dec.add_argument("--date", required=True, help="YYYY-MM-DD: nothing here reads a clock")
        dec.add_argument("--reason", required=word == "reject", help="why")
    return top


def _limit(value):
    if value is None:
        return None
    return int(value) if value.isascii() and value.isdigit() else value


def text_of(document):
    """An answer as the text form: the status line first, then the notes, then what it says."""
    data = document["data"]
    head = document["trust"]["line"] if document.get("trust") else "status: none"
    out = [head] + [f"note: {note}" for note in document["notes"]]
    if "text" in data:
        out.append(data["text"])
    elif "items" in data and document["command"] == "gaps":
        out += [f"{row['id']}  {row['state']}  {row['title']}" for row in data["items"]]
        out += [f"  {g}" for row in data["items"] for g in row["gaps"]]
        out.append(f"total: {data['total']}" + (f", {data['more']} more not shown" if data["more"] else ""))
    elif "items" in data:
        out += [f"{row['id']}  {row['kind']}  {row['state'] or row.get('standing')}  {row['status']}  {row['title']}"
                for row in data["items"]]
        out.append(f"total: {data['total']}" + (f", {data['more']} more not shown" if data["more"] else ""))
    elif "action_effect" in data:
        out.append(f"{data['id']}  action_effect: {data['action_effect']}  gate: {data['gate']}  state: {data['state']}")
    elif "sha256" in data:
        out.append(f"{data['id']}  content_hash: {data['content_hash']}  sha256: {data['sha256']}")
    return "\n".join(out) + "\n"


def persona_kit_text(kit):
    persona = kit["persona"]
    out = [f"kit for {persona['id']}"] + [f"note: {n}" for n in kit["notes"]]
    out += [f"persona {persona['id']}  {persona['label']}", f"  text: {persona['text']}"]
    for row in kit["knowledge"]:
        out.append(f"knowledge {row['id']}  {row['label']}")
        out += ["  | " + line if line else "  |" for line in row.get("body", ())]
    out += [f"gap: {g}" for g in kit["gaps"]]
    return "\n".join(out) + "\n"


def kit_text(kit):
    if kit["schema"] == "loadout-persona-kit/1":
        return persona_kit_text(kit)
    out = [f"kit for {kit['role']}"] + [f"note: {n}" for n in kit["notes"]]
    for loop in kit["loops"]:
        out.append(f"loop {loop['id']}  {loop['label']}  requested mode: {loop['automation_mode']}")
        if "orient" in loop:
            out.append("  orient: " + (", ".join(f"{k} {v}" for k, v in loop["orient"].items()) or "no ranks stated"))
        out += [f"  rule: {rule['text']} ({rule['status']})" for rule in loop.get("rules", ())]
        for step in loop["steps"]:
            out.append(f"  step {step['name']}: gate {step['effective_gate']}, mode {step['effective_mode']}")
            if "doer" in step:
                doer = step["doer"]
                out.append(f"    doer {doer['role']} ({doer['shape']}): a request to whoever runs the loop; LOADOUT starts nothing")
    for key, word in (("sops", "sop"), ("actions", "action"), ("skills", "skill"), ("tools", "tool"), ("knowledge", "knowledge"),
                      ("memories", "memory"), ("personas", "persona")):
        for row in kit[key]:
            out.append(f"{word} {row['id']}  {row['label']}")
            out += ["  | " + line if line else "  |" for line in row.get("body", ())]
    out += [f"gap: {g}" for g in kit["gaps"]]
    return "\n".join(out) + "\n"


def _emit(out):
    sys.stdout.flush()
    sys.stdout.buffer.write(out.encode("utf-8"))
    sys.stdout.buffer.flush()


def _fail(command, code, message, as_json, private=False, nearest=()):
    document = contract.failure(command, code, message, nearest=nearest, private=private)
    if as_json:
        _emit(dumps(document))
    else:
        print(f"{TOKEN}: {message}", file=sys.stderr)
    return contract.exit_of(document)


def group_kit_text(kit):
    out = [f"kit for group {kit['group']} ({kit['type']})"] + [f"note: {n}" for n in kit["notes"]]
    if kit["purpose"]:
        out.append(f"purpose: {kit['purpose']}")
    for member in kit["members"]:
        head = f"member {member['ref']}  x{member['count']}" + ("  lead" if member["lead"] else "")
        if member["why"]:
            head += f"  why: {member['why']}"
        if member["note"] is not None:
            out.append(f"{head}: {member['note']}")
            continue
        out.append(head)
        if member["kit"] is not None:
            out += ["  " + line for line in kit_text(member["kit"]).splitlines()]
        elif member["persona"] is not None:
            out.append(f"  persona {member['persona']['id']}  {member['persona']['label']}")
            out.append(f"    text: {member['persona']['text']}")
    out += [f"gap: {g}" for g in kit["gaps"]]
    return "\n".join(out) + "\n"


def _add_bodies(library, kit, snaps):
    """Put the screened lines of each knowledge body under its row of a role kit; a body that is withheld says why in the notes."""
    for row in kit["knowledge"]:
        found, _ = serve.run(library, "get", snaps=snaps, id=row["id"], section="body", kind=None, status=None, query=None,
                             limit=None, role=None, loop=None, group=None)
        text = found.get("data", {}).get("text") if found.get("ok", True) else None
        if text:
            row["body"] = text.split("\n")
        kit["notes"] += [n for n in found.get("notes", ()) if n.startswith(("withheld: body", "cut: a line of the body"))
                         and n not in kit["notes"]]


def _print(document, as_json):
    if as_json:
        _emit(dumps(document))
    elif document.get("ok") is False:
        for said in [document["error"]["message"], *document["error"].get("problems", [])]:
            print(f"{TOKEN}: {said}", file=sys.stderr)
    elif document.get("schema") in ("loadout-kit/1", "loadout-persona-kit/1"):
        _emit(kit_text(document))
    elif document.get("schema") == "loadout-group-kit/1":
        _emit(group_kit_text(document))
    else:
        _emit(text_of(document))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    try:
        args = parser().parse_args(argv)
    except Unreadable:
        # the message repeats no value the caller typed
        made_out = next((word for word in argv if word in COMMANDS), "unknown")
        return _fail(made_out, "unknown-argument", f"the command line cannot be read: see {TOKEN} --help", as_json)
    except SystemExit as stop:      # --help
        return stop.code or 0
    command, as_json = args.command, args.json
    try:
        if command == "describe":
            _emit(dumps(describe.build()) if as_json else _describe_text(describe.build()))
            return 0
        if command == "template":
            body = template.build(args.kind)
            if body is None:
                return _fail(command, "unknown-id", f"unknown kind {serve.text.safe_id(args.kind)}; the kinds are: "
                             + ", ".join(template.KINDS), as_json, nearest=list(template.KINDS))
            if as_json:
                _emit(dumps(contract.answer("template", {"kind": args.kind, "text": body, "more": 0})))
            else:
                _emit(body)
            return 0
        if command == "scenarios":
            from . import scenarios
            document, code = scenarios.answer(scenarios.run_all())
            _print(document, as_json)
            return code
        overlay = context.load(context.resolve(args.context, os.environ))
        private = args.data is not None or overlay.used
        as_of = getattr(args, "as_of", None)
        try:
            serve.check_date(as_of)
        except serve.Refusal as refusal:
            return _fail(command, refusal.code, str(refusal), as_json, private)
        try:
            library = serve.Library(args.data if args.data is not None else DATA, private, as_of, overlay)
        except store.DataFolderError as error:
            return _fail(command, "bad-input", str(error), as_json, private)
        extra = list(overlay.notes)
        if command == "catalogue":
            document, incomplete = catalogue.build(library)
            _emit(dumps(document) if as_json else "".join(f"{row['id']}  {row['kind']}  {row['status']}  {row['title']}\n"
                                                          for row in document["items"]))
            for note in library.folder_notes() + extra:
                print(f"{TOKEN}: note: {note}", file=sys.stderr)
            return 3 if incomplete or overlay.problem else 0
        if command == "check":
            document, code = checkcmd.run(args.data if args.data is not None else DATA, list(args.catalogue), as_of, private)
            _print(document, as_json)
            return code
        snaps = snapshot.load(getattr(args, "catalogue", []) or [])
        overlay.add_snapshots(snaps)
        if command in WRITES:
            if command == "add":
                document, code = intake.run_add(library, args.data, args.files, args.date, snaps)
            else:
                document, code = act.run_decide(library, args.data, command, args.id, args.by, args.date,
                                                getattr(args, "reason", None))
            if document["ok"]:
                contract.add_notes(document, extra)
                code = 3 if code == 0 and overlay.problem else code
            _print(document, as_json)
            return code
        arguments = {"id": getattr(args, "id", None), "section": getattr(args, "section", None),
                     "kind": getattr(args, "kind", None), "status": getattr(args, "status", None),
                     "query": getattr(args, "query", None), "limit": _limit(getattr(args, "limit", None)),
                     "role": getattr(args, "role", None), "loop": getattr(args, "loop", None),
                     "group": getattr(args, "group", None), "persona": getattr(args, "persona", None)}
        document, code = serve.run(library, command, snaps=snaps, **arguments)
        if command == "kit" and args.bodies:
            if document.get("schema") in ("loadout-kit/1", "loadout-persona-kit/1"):
                _add_bodies(library, document, snaps)
            elif document.get("schema") == "loadout-group-kit/1":
                for member in document["members"]:
                    if member["kit"] is not None and member["kit"]["schema"] == "loadout-persona-kit/1":
                        _add_bodies(library, member["kit"], snaps)
        if document.get("ok", True) and document.get("schema") == contract.ANSWER:
            contract.add_notes(document, extra)
            code = 3 if code == 0 and overlay.problem else code
        _print(document, as_json)
        return code
    except BrokenPipeError:
        return 0
    except Exception:
        # whatever it is, no traceback reaches standard output: the detail is on standard error only
        traceback.print_exc(file=sys.stderr)
        return _fail(command, "internal", "an internal fault; the detail is on standard error", as_json)


def _describe_text(found):
    lines = [f"{found['library']} {found['version']}: {found['title']}", "commands:"]
    lines += [f"  {' '.join(command['example'])}" for command in found["commands"]]
    return "\n".join(lines) + "\n"
