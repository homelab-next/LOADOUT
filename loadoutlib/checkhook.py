"""The independent checker's hook: every real write is checked before it is kept.

`check_before_write(folder_view)` is called once per real write with the data folder as it WOULD be after the write, before
anything is written: `folder_view` maps each file's path inside the data folder (`records/loop.triage@1.json`) to the text of
that file, the files about to be written included. It returns a list of lines, each one HARD problem the checker finds; []
means nothing to say. A non-empty answer refuses the write (exit 1, the reasons shown, nothing written), unless the folder
already had the same problem (`write.guard`). The checker is written by another author, from the design alone, and is not part
of this library: until it is wired in, this returns [].
"""


def check_before_write(folder_view):
    return []
