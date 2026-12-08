# LOADOUT: the private overlay

LOADOUT reads one private folder besides the data folder: `--context DIR`, else the folder the environment variable
`FAMILY_PRIVATE_DIR` names (the argument wins). Only its `loadout/` subfolder is read, and only four things in it:

| File | What it holds | Effect |
|---|---|---|
| `loadout/roles.toml` | `[roles]` then `"role.triage-analyst" = ["Name", ...]` | who holds a role: shown in a kit of that role (`holders`), nothing more. It grants nothing. |
| `loadout/gates.toml` | `[gates]` then `"action.remove-access-grant" = "two-person"`; `[modes]` then `"loop.triage-cycle" = "manual"` | an overlay gate for every step that uses the action, an overlay mode for every step of the loop or that uses the action. The effective gate is the strictest of the action's, the step's and the overlay's; the effective mode the strictest (least automatic) of the loop's request, the action's effect and the overlay's. A word that is not a gate is read as `two-person`, one that is not a mode as `manual`. |
| `loadout/records/` | record files (`<id>@<version>.json`, as `add` writes them) and bodies | extra private records and memories, merged as private: always `draft` (they have no decision), labelled private, never replacing or superseding a record of the data folder (an ID the data folder holds is not used, `replaces` is ignored). `approve` of one is refused. |
| `loadout/catalogues/<token>.json` | one library's `catalogue --json` output (`library-catalogue/1`) | a snapshot to check references and staleness against, for a library the command line gave none for. A snapshot given with `--catalogue` for the same library wins. |

## What the overlay cannot do (K19)

- It cannot lower a gate or raise an automation mode: only the strictest word counts, so an overlay of `none` changes nothing.
- It cannot make anything approved: nothing in it sets a state, a trust word or a permission; a file that holds `state = "approved-stated"`
  or any other key changes nothing (those keys are never read).
- It cannot make a stale reference fresh: a snapshot is more to compare with, and the command line's snapshot wins.
- It is never in a public output: an answer that read it says `private: true`. `describe` reads no folder at all and is the same
  wherever it is asked. `kit` and every other command only print; nothing is ever written into the overlay.

## Hostile files

The overlay is read as hostile data, like every input: the `loadout/` folder, its `catalogues/` and `records/` folders and every file
in them are read only when they are real (a link is never followed); `<token>.json` names must be a plain token, anything else is left
out with a note, and a snapshot of another library than its name says is not used; at most 100 snapshot files are read and the
two tables at most 500 rows each (a cut is counted); `roles.toml` and `gates.toml` are read to 64 KiB as TOML, each name one printable
line, each key a record ID; what is wrong is a note that names the file inside `loadout/` and never a path of the machine, and the
answer is exit 3.

The MCP server reads the overlay from its own environment only (`FAMILY_PRIVATE_DIR`): no tool argument names a folder.
