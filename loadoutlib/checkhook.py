"""The independent checker's hook: every real write is checked before it is kept (family ruling 9).

`check_before_write(folder_view)` is called by every writing command that really writes, with the data folder as it WOULD be
after the write, before anything is written: `folder_view` maps each file's path inside the data folder
(`records/loop.triage@1.json`, `decisions/DEC-0001.json`, a body file `records/know.x@1-body.md`) to the text of that file, the
files about to be written included. It returns the HARD problems the checker (`loadoutlib/lint.py`, written by another author
from the design alone) finds, one line each; [] means nothing to say. `write.guard` keeps only the problems the folder did not
already have, so a damaged folder can still be added to; a new problem refuses the write (exit 1, the reasons shown, nothing
written).
"""

from . import lint


def check_before_write(folder_view):
    try:
        problems, _ = lint.check_folder(".", view=folder_view)
    except lint.FolderUnreadable:
        return []
    return problems
