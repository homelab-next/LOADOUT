# LOADOUT

LOADOUT: Loops, Operating instructions, Actions, Domain knowledge, Objectives, Utilities, Tools.

**LOADOUT runs nothing.** It keeps records and prints. It never runs a loop, a tool or a command, and it contacts no system. A
kit is a description of what a role carries: the host (CASE, a person) decides what to do with it and may only be stricter, never
more permissive. `approved-stated` is a claim written in a file by someone who typed a name: it is not an authenticated decision,
and nothing is done because of it.

**Status: usable for exercises only. It has not been reviewed by a person.** Stages A and B of the design (`docs/design.md`,
overridden where `docs/decisions.md` says so) are built. Built: `loadout-record/1` with all twelve kinds (loop, sop, action, role,
persona, skill, knowledge with its Markdown body, objective, utility, tool with `points_at`, memory, group); IDs `<prefix>.<slug>` and
write-once versions `<id>@<version>`; `loadout-decision/1` bound to the hash of one record version; the derived states `draft`,
`approved-stated`, `rejected-stated`, `superseded`; the caution rules (the strictest gate wins, `destructive` is never `auto`, a
`changes` action that is not approved-stated makes an `auto` or `semi` step `manual`, unknown words are read cautiously);
`loadout-kit/1`; intake from TOML or JSON hand-ins; the check of references against catalogue snapshots; the danger screen; the
private overlay; the read-only MCP server; the independent checker (`loadoutlib/lint.py`, written from the design alone and sharing
no code with the library), which checks every write before it is kept and is the command `loadout check`; invented examples made
by running the library; invented scenarios, each with deliberate breaks of the stored folder and of the printed kit that the
checker must refuse; a seeded fuzz whose every answer goes through the checker.
Not built: authenticated decisions (the host's work, so `approved` and `rejected` do not exist yet), automatic staleness detection, outcome records, a web
interface, a scheduled review agent. Real records live in your own data folder (`--data DIR`), never in this repository, which
ships invented examples only. Python 3.11 or later, standard library only. Package `loadoutlib`, command `loadout`, token `loadout`.

## Use

Every command takes `--json` (print the `library-answer/1` document), `--data DIR` (a data folder of stored records; without it
the invented examples shipped in `loadoutlib/data/examples` are read, and a command that writes only says what it would do; with
it the folder must already exist) and `--context DIR` (the private folder, else `FAMILY_PRIVATE_DIR`).

```sh
loadout describe --json
loadout list
loadout list --kind action --status approved-stated
loadout list --query spring
loadout get loop.triage-cycle
loadout get know.alert-fatigue --section body
loadout get action.notify-owner@1   # superseded by version 2, served with a note
loadout get action.remove-access-grant --as-of 2026-12-01   # flagged review-due and lapsed beside the state
loadout get action.nope   # exit 2: an unknown ID, with the nearest valid IDs
loadout get action.add-case-note --as-of 2026-13-01   # exit 2: not a date
loadout gaps --as-of 2026-12-01
loadout hash action.collect-evidence
loadout action_effect action.mystery-step
loadout template loop
loadout kit --role role.evidence-clerk
loadout kit --role role.triage-analyst --as-of 2026-12-01   # exit 3: it names records that are not stored
loadout kit --role role.triage-analyst --loop loop.weekly-review --json   # exit 3
loadout kit --role role.nobody   # exit 2: an unknown role
loadout catalogue --json
loadout check   # exit 3: the independent checker says no problem, only the notes of the invented gaps
loadout check --as-of 2026-12-01 --json   # exit 3
loadout add loadoutlib/data/inbox/action-review-queue.toml --date 2026-01-02   # a dry run: nothing is written without --data
loadout approve action.update-ticket-priority --by "B. Reviewer" --date 2026-03-12   # a dry run: approved-stated is a claim written in a file
loadout reject action.update-ticket-priority --by "B. Reviewer" --date 2026-03-12 --reason "The gate is too weak for the effect." --json   # a dry run
loadout scenarios
```

Exit codes: 0 done; 3 served but incomplete (a damaged or odd data folder, a stale decision or reference, a cut, a file left
out, and for a kit a record it names that is not stored); 1 refused or a failed check; 2 input not known or unreadable (an unknown
ID, a data folder that cannot be read, a command line that cannot be read). A list of gaps alone is exit 0. `loadout check [--data DIR] [--catalogue FILE]... [--as-of D]` runs the independent checker over the data
folder: exit 0 clean, 3 only notes, 1 a problem (listed), 2 a folder that cannot be read; the same checker runs over the folder as
it would be before `add`, `approve` or `reject` keeps a write, and a write that would bring a problem is refused (exit 1, nothing
written). It is also `python3 -m loadoutlib.lint --data DIR`. A traceback never
reaches standard output.

## The NICE work roles

The 42 work roles of the NIST NICE Framework v2.2.0 are shipped as `role.nice-<cat>-wrl-<nnn>` records, each naming a
`know.nice-<cat>-wrl-<nnn>` knowledge record whose Markdown body is the text a profile is loaded with. `loadout kit --role
role.nice-og-wrl-013 --bodies` prints it. They are made from NIST's file (`loadoutlib/data/reference/nice/`) by
`python3 -m loadoutlib.nice DEST`; see `docs/notes.md`, "The NICE work roles".

## The personas from CASE

The 14 personas of the CASE workbench (adversary to reviewer) are shipped approved-stated (the owner approved them as imported, 2026-12-11; a typed name proves nothing, and a persona never grants an action): `persona.<id>` (its title, as text the first
line of its markdown, and `knowledge = ["know.persona-<id>"]`) and `know.persona-<id>`, whose body is the markdown the agent is
loaded with, byte for byte. No role is made for a persona. `loadout kit --persona persona.analyst --bodies` prints it; a group may
name `persona.analyst` and shows the same kit. They are made from a folder of markdown files with front matter by
`python3 -m loadoutlib.personas SOURCE_DIR DEST`; see `docs/notes.md`, "The personas from CASE".

## Groups

A `group` record names who works together: members (`{ref, count, why}`, normally a `role` or a `persona`), a `type` that is an open
word (`team`, `swarm`, `graph`, `cell`, `rotation` are words in use; the catalogue lists the types it holds), an optional `lead` that is
one of the members, and `notes`. A member that LOADOUT does not hold yet is a note ("not yet in this loadout"), never an error; the same
member twice and a lead that is no member are problems; a group of one member is a note that it may be a profile (a profile is a later
design, not made here). A group grants nothing. `loadout kit --group ID` prints the kit of each member that LOADOUT holds, under the
member's ref. The shipped examples are `group.incident-desk` and `group.sweep-cell`.

## What a kit says

`loadout kit --role ROLE [--loop ID] [--as-of D] [--catalogue FILE]...` prints `loadout-kit/1`: the loops the role names with every
step resolved, the SOPs those steps use, the actions the role names with effect and gate, skills, tools (pointers only, never code or a command
line) and knowledge (title and hash; the body only on `get`) of the role and of its skills (shown as granted through the skill),
the memories whose scope names the role or a loop, the personas of the role, and every gap with its
exact wording. For each step it shows the step's own gate, the action's gate, the **effective gate** (the strictest of the action's
gate, the step's gate and the overlay's) and the **effective mode** (`manual`, `semi` or `auto`): the loop's mode is a request,
cut to `manual` for a `destructive` action and for a `changes` action that is not approved-stated, to at most `semi` for an
approved-stated one, and `destructive` is never `auto`. A step that names no action is read as `destructive`, `two-person` and `manual`. An effect that is not a known word is read as `destructive`, a gate as
`two-person`, a mode as `manual`, and a missing action record is a gap that makes the step `manual` and `two-person`. A record that
is not approved-stated is served and labelled `draft`. A memory or a persona never grants an action, an authority or a gate.

## Records

Eleven kinds, each written once as `records/<id>@<version>.json` and never edited (a change is a new version; the highest is live
and earlier ones are `superseded`). A knowledge note's body is `records/<id>@<version>-body.md`. A decision is
`decisions/DEC-NNNN.json`: a person approves or rejects ONE record version, bound to its hash; one made against another version
of the record counts for nothing and is served with a note. Nothing computed is stored: the state is derived on every read, in
this order: `superseded`, `approved-stated`, `rejected-stated`, `draft`. A typed name proves nothing. A hand-added `state` field
changes nothing. A text from a record is hostile data: it is read as one printable line, cut at its limit and screened (a text
that is plainly a trap is shown as `[withheld: <class>]`); nothing in a record is acted on. `loadout template KIND` prints a
TOML template; `loadout add FILE...` reads TOML or JSON hand-ins and keeps whatever it can read, with a stated default or a gap
note for what is missing or odd; only a file that cannot be read at all is turned away.

## Loop steps the hub reads

A loop step may carry `id`, `phase`, `hand_in`, `arguments`, `argument_files` (option name to one `hand_in` rule), `doer` (`{role, shape}`), `needs_back`, `ask` and `next`, the keys the
family's hub reads, beside LOADOUT's own: one loop format, and LOADOUT is its home. `add` keeps them, `get`, `list`, `catalogue` and
`kit` show them, `loadout template loop` lists them and `loadout describe` names their words. The checker refuses an `arguments`
entry that looks like a path or holds a shell character; an unknown `phase`, `hand_in` rule or `next` is a note, a `doer.role`
that is not stored is a gap, and an unknown `doer.shape` is read as `person`. A doer shape is a request to whoever runs the loop:
LOADOUT starts nothing, and a doer role never grants an action, an authority or a gate.
The library is tolerant and the hub is strict: a word LOADOUT keeps with a note (an unknown `phase`, `hand_in` rule, `needs_back` word
or `doer.shape`, an option the runner supplies itself, an `ask` that is not `path` on a `plans` step) is a word a hub will refuse to
run, and the note says so; `loadout kit` lists such a step as a gap. A `next` that names no step of the loop is such a note too.
A loop may also carry an `[orient]` table (`ask_at`, `tell_at`: ranks, 1 the most important, `ask_at` not above `tell_at`) and any number
of `[[rule]]` tables (`text`, and `checked_by`: a token or `nothing`); `get` and `kit` show them, a rule checked by nothing as
`advisory: checked by nothing`, and LOADOUT never calls a rule enforced. See `docs/notes.md`.

## The private overlay

`--context DIR` (or `FAMILY_PRIVATE_DIR`) names the private folder; only its `loadout/` subfolder is read: `roles.toml` (who holds
a role), `gates.toml` (a gate that can only be raised, a mode that can only be lowered), `records/` (extra private records and
memories, always drafts, never replacing a record of the data folder) and `catalogues/<token>.json` (snapshots). It can only add
caution. An answer that read it says `private: true`. See `docs/context.md`.

## The MCP server

`python3 -m loadoutlib.mcp [--data DIR]` is a read-only MCP server over stdio with six tools: `loadout_describe`, `loadout_get`,
`loadout_list`, `loadout_find`, `loadout_gaps`, `loadout_kit`. No tool writes or records a decision, and none takes a person's name
or a folder: the private folder comes from the server's environment.

## Tests

`python3 -m unittest discover -t . -s tests` (about a minute); see `docs/testing.md`. Design points the design left open, or
that could not be built as written, are in `docs/notes.md`. The shared contract of the family's libraries is `docs/contract.md`.

Licence: Apache-2.0.

## The rest of CASE's context

CASE's rules, 5 skills, 2 procedures, the likelihood standard and 6 profiles are shipped as drafts (20 records): `know.rules-<id>`,
`skill.<id>` with `know.skill-<id>` (the markdown it is loaded with), `know.procedure-<id>`, `know.standard-<id>`, and one
`group.profile-<id>` per profile (type `profile`, a member per stage naming its persona; the stage's goal, procedure and skills are the
member's why). None grants anything. `loadout kit --group group.profile-device-check` shows them. They are made by
`python3 -m loadoutlib.casecontext SOURCE_DIR DEST`; see `docs/notes.md`, "The rest of CASE's context".
