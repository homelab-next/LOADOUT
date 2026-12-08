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
