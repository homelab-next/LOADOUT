# LOADOUT: decisions

Date: 2026-12-07. These override the outline where they differ. The design (docs/design.md) is built on them.

- Package `loadoutlib`, command `loadout`, token `loadout`. Python standard library only. Apache-2.0. The library takes no action: it holds
  records and prints. CASE (the host) ingests and RUNS loops; LOADOUT never runs anything, never reads CASE's configuration and has no migrate
  command: CASE EXPORTS its loops, roles and other definitions as files in LOADOUT's record format, and a person adds them with `loadout add`.
- One record format, `loadout-record/1`, with a `kind`. Kinds and their own fields (a field table for EACH is required):
  `loop` (a workflow as data: ordered steps; each step names an action, an SOP or a library item `<token>:<id>`, its inputs and outputs in words,
  what it waits for, a stop condition; the trigger in words; the automation mode `manual`, `semi` or `auto` as a REQUEST the host may only make stricter),
  `sop` (an operating instruction or runbook: ordered steps in words that POINT AT HUNT, CLEAR, HARDEN, ASSESS, DETECT, DISSECT items by
  `<token>:<id>` and never copy their content),
  `action` (one thing an agent may do: `action_effect` (`read-only`, `changes`, `destructive`; `reversible` true/false/unknown), the gate word
  (`none`, `approve`, `two-person`), the authority role that may approve it as a `goals:AUT-NNNN` reference or a role name, prerequisites in words),
  `role` (a work role: purpose, the actions and loops it may use, an optional external framework reference by ID only),
  `persona` (how an agent in a role speaks and decides: text; never grants an action),
  `skill` (a named capability: what it needs, which tools and knowledge it uses),
  `knowledge` (a domain-knowledge note: body in a Markdown file beside the record with `body_sha256`, hostile text, size cap; source and date),
  `objective` (what a loop or role is for: text plus an optional `goals:OBJ-NNNN` reference; LOADOUT holds the pointer, GOALS holds the objective),
  `utility` (a helper definition: an output format, a comparison rule, a check routine described in words),
  `tool` (an index entry: name, interface in words, `action_effect`, prerequisites, and `points_at`: a `scripts:<id>` reference with a version into
  the owner's separate scripts library; LOADOUT holds NO tool code and NO command line),
  `memory` (what an agent carries between runs: `memory_kind` fact, preference, correction or pointer; scope: which roles or loops may read it;
  source and date; a memory NEVER grants an action, an authority or a gate and is hostile text like any other input).
- IDs are a kind prefix and a slug: `loop.<slug>`, `sop.<slug>`, `action.<slug>`, `role.<slug>`, `persona.<slug>`, `skill.<slug>`, `know.<slug>`,
  `obj.<slug>`, `util.<slug>`, `tool.<slug>`, `mem.<slug>`; slug `[a-z0-9][a-z0-9-]{0,59}`. A record is written once as `<id>@<version>` with an integer
  `version` (1, 2, ...): a change is a NEW version; the highest version is live and earlier ones are `superseded`. Decisions are `DEC-NNNN`.
- `loadout-decision/1`: a person approves or rejects ONE record version, bound to its hash. Nothing computed is stored. State is derived on every
  read: `draft`, `approved-stated`, `rejected-stated`, `superseded`. A typed name proves nothing: `approved` waits for an authenticated record.
- Caution only ever increases: a step's gate is the STRICTEST of the action's gate and the step's own; a loop's requested automation mode is cut to
  `manual` for any step whose action is `changes` or `destructive` unless that action's record is `approved-stated`, and `destructive` is never
  `auto`; an unknown effect is read as `destructive`, an unknown gate as `two-person`, a missing action record as a gap that makes the step `manual`.
- The main output is the KIT: `loadout kit --role ROLE [--loop ID] [--as-of D]` prints `loadout-kit/1`: everything an agent in that role carries:
  its loops with resolved steps, SOPs, the actions it may use with effect and gate, skills, tools (pointers only), knowledge (hash and title, body
  on request), memories in scope, and every GAP: a reference to a record that is not stored, a `<token>:<id>` not found in a supplied catalogue
  snapshot (the snapshot rule of LEARN's design, section 4.6), a role that uses an action no record defines, a loop step with no stop
  condition, a tool with no `points_at`, an unapproved record (served, labelled `draft`).
- Intake: `loadout template KIND` prints a TOML template; `loadout add FILE...` reads TOML or JSON records as hostile input; only an unreadable
  file is turned away; unknown kinds and words are kept with stated defaults.
- Public content: no command lines, no product names, no real names; roles not persons. The private overlay (the family's one private repository;
  LOADOUT reads only its `loadout/` subfolder) holds which person holds a role, organisation-specific records and memories, catalogue snapshots:
  added caution only. Real records live in the owner's data folder (`--data DIR`).

## Ruling made while reviewing the design draft

- A semi-automatic loop step whose action changes a system and is not approved-stated is manual, like an automatic one.

## Rulings of the reconciliation

Made 2026-12-08 when the library (stages A and B), the independent checker (`loadoutlib/lint.py`), the shipped examples and the
design were set side by side. The design is amended where these say so; docs/notes.md says who was wrong in each (R1 to R19) and
folds the builder's 31 points and the checker's 22 into one list. Each has a test in tests/test_rulings.py.

- R1. `review_date` (every kind), `valid_until` (action) and `reference_checks` (every kind) are schema keys: in the field tables, defined, hashed. The checker was wrong to call them unknown.
- R2. `reference_checks` (one row `{ref, checked, catalogue, item_sha256, reason}` for each reference) replaces the single `references_checked`, `catalogue`, `item_sha256` of design 2.7: a record may hold several references. The design and the checker were wrong.
- R3. A kind kept as `unknown` has the ID prefix `unknown.`. The checker's file-name rule was wrong.
- R4. `replaces` is `<id>@<version>` (that version) or `<id>` (every stored version of that ID except itself and later ones of its own ID); a version is superseded by a higher version of its ID and by a `replaces`; a cycle is a hard problem. The design (an ID only) and the checker (an ID, whole IDs) were wrong.
- R5. The defaults rows `version: 1 (default)`, `created: <date> (default, the date of the add)`, `reversible: unknown (default)`, the tool's `action_effect: destructive (default, unknown)` and `references: not checked (an entry is not of the form <token>:<id>)` are the design's, as 2.4 and 2.7 now list them. The design was silent; the checker was wrong to note them.
- R6. A step that names no action is `destructive`, `two-person` and `manual`, with the gap `step <name> names no action`. The checker was wrong.
- R7. A role's skills bring their tools and knowledge: they are in the kit's `tools` and `knowledge`, each with `via_skills`; the checker accepts them only so. The library did not expand them.
- R8. One set of kit step keys, the library's (`own_gate`, `action_gate`, `action_found`, `requested_mode`, `effective_gate`, `effective_mode`, `overlay` beside the step's own), in design 1.14. Every kit entry has a `label` (`draft` unless approved-stated); every section is sorted by ID. The checker's alternative key names are gone.
- R9. `reversible` is `true`, `false` or `unknown` (booleans are read as the words). The design (`yes`, `partly`, `no`) and the library were wrong.
- R10. A kit's `actions` are the actions the role names; one only a loop's step names is the gap `role <role> does not name action <id> used by step <name> of loop <loop>`. A kit's memories are every live memory whose scope names the role or a loop of the kit (design 7.1; the checker followed 3.2 and was wrong). Every unapproved record of the kit is a gap, of every kind. A reference gap is said under the record's ID. A name that is not a well-formed ID is shown in the library's printable form, so the checker derives no gap for it; a withheld gap is a placeholder, listed once.
- R11. A decision file given to `add` is stored as the next `DEC-NNNN` only when it names a stored (or staged) record version and its exact hash, says approve or reject, names who and a date, and gives a reason for a reject; otherwise it is left out with the reason (exit 3).
- R12. A record of the private overlay is always a draft, never used in place of a record of the data folder with the same ID, and never supersedes anything: its `replaces` is ignored.
- R13. Nothing reads a clock, so no output holds a time (K28); K16 is about dates only. The design's "a time is UTC" was wrong.
- R14. `effective_gate` and `effective_mode` are computed, never stored: a stored one is a hard problem with `state`, `trust_status` and `status` (K03). The checker was wrong to let them pass as unknown keys.
- R15. Every write is checked by the independent checker before it is kept: the folder as it would be after the write is checked, and a write that would ADD a hard problem is refused with exit 1, the checker's reasons in the answer, nothing written. A problem the folder already had is not the write's. `loadout check` runs the checker over a folder (exit 0 clean, 3 only notes, 1 a problem, 2 unreadable).
- R16. The hash rule is family ruling 1 (every defined key but `content_hash`); the design's K02 ("excluding `content_hash` and `taken`") was wrong.
- R17. Only `data.text`, the text form of a record or section, holds line feeds; every other text of an answer is one line (K27).
- R18. A checked record is shown `fresh` only with a snapshot of its library on the read; without one the answer says staleness is not known (K35). The checker now takes the snapshots a read was given.
- R19. A kit's gap that the library takes from a stored gap note (a reference no snapshot item matched) is the stored note, under the record's ID; it is the checker that was wrong to derive it from a snapshot supplied later.
