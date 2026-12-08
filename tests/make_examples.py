"""Make the shipped example folder (loadoutlib/data/examples) BY RUNNING THE LIBRARY: nothing in it is hand-written.

    python3 -m tests.make_examples DEST      make the folder at DEST (a new or empty folder)
    python3 -m tests.make_examples --ship    replace the shipped folder with a fresh one

The inputs are the invented hand-in files and catalogue snapshots under loadoutlib/data. The sequence is the one a person would
type: add the files in four calls (the first version of an action before its second), then the stated decisions. A test makes the
folder again and compares it with the shipped one byte for byte. It covers every kind and every state: action.notify-owner@1 is
superseded; the actions, the loops, the roles, the objective, the SOP, the tool and the knowledge note the kit needs are
approved-stated; action.bulk-close-tickets and action.mystery-step (approved, then rejected later) are rejected-stated; the rest
are drafts. The kit of role.triage-analyst shows every row of the caution tables and every gap of design 7.1.
"""

import shutil
import sys
from pathlib import Path

from loadoutlib import canon
from .support import CATALOGUES, INBOX, REPO, release, run, tmp

SHIPPED = REPO / "loadoutlib" / "data" / "examples"
SNAPS = [x for name in ("hunt", "harden", "scripts") for x in ("--catalogue", CATALOGUES / f"{name}-example.json")]
HELD_BACK = ("action-review-queue.toml", "action-notify-owner-v1.json", "action-notify-owner-v2.json")


def inbox(*names):
    return [INBOX / n for n in names]


def steps():
    rest = sorted(p.name for p in INBOX.iterdir() if p.suffix in (".toml", ".json") and p.name not in HELD_BACK)
    approve = ["action.read-alert-queue", "action.collect-evidence", "action.add-case-note",
               "action.remove-access-grant", "sop.evidence-collection", "loop.triage-cycle", "role.triage-analyst",
               "role.evidence-clerk", "persona.calm-triager", "skill.log-reading", "know.alert-fatigue", "tool.queue-reader",
               "util.summary-format", "mem.short-notes"]
    out = [["add", *inbox("action-notify-owner-v1.json"), "--date", "2026-01-02"],
           ["approve", "action.notify-owner@1", "--by", "A. Lead", "--date", "2026-01-03"],
           ["add", *inbox("action-notify-owner-v2.json"), "--date", "2026-01-04"],
           ["add", *[INBOX / n for n in rest], *SNAPS, "--date", "2026-01-05"],
           ["approve", "obj.faster-triage", "--by", "A. Lead", "--date", "2026-01-06"]]
    out += [["approve", x, "--by", "A. Lead", "--date", "2026-01-06"] for x in approve]
    out += [["approve", "action.notify-owner", "--by", "A. Lead", "--date", "2026-01-07"],
            ["approve", "action.mystery-step", "--by", "A. Lead", "--date", "2026-02-01"],
            ["reject", "action.mystery-step", "--by", "B. Reviewer", "--date", "2026-02-05", "--reason",
             "Nobody can say what it does."],
            ["reject", "action.bulk-close-tickets", "--by", "B. Reviewer", "--date", "2026-02-05", "--reason",
             "The gate is too weak for the effect."]]
    return out


def build(dest):
    """Make the folder at dest; every command must exit 0 or 3, else RuntimeError names it."""
    dest = Path(dest)
    dest.mkdir(exist_ok=True)
    for argv in steps():
        code, out, err = run([*argv, "--data", dest])
        if code not in (0, 3):
            raise RuntimeError(f"{argv[0]} exited {code}: {out[:400]} {err[:300]}")
    return dest


def main(argv):
    if argv == ["--ship"]:
        work = tmp()
        try:
            made = build(work / "examples")
            for kind in ("records", "decisions"):
                shutil.rmtree(SHIPPED / kind, ignore_errors=True)
                shutil.copytree(made / kind, SHIPPED / kind)
        finally:
            release(work)
        return 0
    if len(argv) == 1 and not argv[0].startswith("-"):
        build(argv[0])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
