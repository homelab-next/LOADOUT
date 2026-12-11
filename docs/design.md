LOADOUT: Loops, Operating instructions, Actions, Domain knowledge, Objectives, Utilities, Tools — design of the first slices

Date: 2026-12-07; amended 2026-12-08 by the rulings of the reconciliation (docs/decisions.md). Status: usable for exercises only,
not reviewed by a person. Design for stages A and B. Package `loadoutlib`, command `loadout`, token `loadout`.
Python 3.11+, standard library only. Apache-2.0.

Sources: the family's shared contract, the decisions in `docs/decisions.md` and the outline. This design overrides the
outline; the decisions override this design.

## Intent

LOADOUT is the equipment library for the family. It holds the standing definitions that CASE and its agents
need to run: loop definitions as data, operating instructions that point at other libraries by ID, action
permissions with effect labels and gates, roles, personas, skills, domain knowledge, objectives, utilities,
tools, and memories. It takes no action: no network contact, no credentials, no change to any system. An
executor reads LOADOUT's records and acts, with a person passing every gate.

The hard part is **caution**: every rule must ensure that a missing, unknown or strange value makes the
system MORE cautious, never less. A step's gate is the strictest of its action's gate and the step's own.
A loop's automation mode is cut to manual for any step whose action is destructive or changes without
approval. An unknown effect is read as destructive. An unknown gate is read as two-person. A missing action
record makes the step manual. LOADOUT never lowers a gate.

## Scope of these slices

**Stage A** (the library by ID with the shared contract): `loadout describe --json`, `loadout catalogue
--json`, `loadout get ID [--section S] --json`, `loadout list [--kind K] [--status S] --json`,
`loadout gaps [--json]`, `loadout hash ID --json`, `loadout template KIND --json`, and the read-only MCP
server.

**Stage B** (the first useful slice): `loadout add FILE... [--catalogue FILE] --json`, `loadout approve ID
--by N --date D --json`, `loadout reject ID --by N --date D --reason R --json`, `loadout kit --role ROLE
[--loop ID] [--as-of D] --json`, `loadout action_effect ID --json`. A working loop definition with stages,
gates and references. Three action records with correct effect and gate. One SOP referencing HUNT and CLEAR
IDs. Private overlay with a binding file.

Not in these slices: authenticated decision records, automatic staleness detection, a web interface,
integration with CASE's publish gate, a scheduled review agent, outcome records, text search (`loadout find`),
domain-knowledge body files beyond the seed, utility records beyond the seed, tool descriptions beyond the seed.

## Goals

- Deterministic ID assignment: the same input gives the same IDs, in any process, at any time.
- Every action record carries a falsifiable effect, gate and authority.
- Nothing required or refused: missing or strange input degrades with stated defaults and gap notes.
- Nothing computed is stored: lifecycle state and trust status are derived on every read.
- Caution only increases: no record or overlay ever lowers a gate or makes a record accepted without a person.
- The kit is the main output: everything an agent in a role carries, with every gap stated.

## Anti-goals

- A model's approval treated as accepted.
- A data file claiming `reviewed` or `tested` status.
- A command line, product name or real host in public content.
- Text from records acted on as an instruction.
- Silent dropping of any input file.
- A stored field that holds a computed value (state, trust, staleness).
- LOADOUT running a loop, contacting a system, or holding a credential.
- A gate lowered by any record, overlay or command.

## 1. The records

### 1.1 Common fields of `loadout-record/1`

Every record is a JSON document with schema `loadout-record/1`. Common fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"loadout-record/1"` |
| `id` | string | `<prefix>.<slug>`, e.g. `loop.intel-cycle`; slug is `[a-z0-9][a-z0-9-]{0,59}` |
| `kind` | string | one of: `loop`, `sop`, `action`, `role`, `persona`, `skill`, `knowledge`, `objective`, `utility`, `tool`, `memory`, `group` |
| `title` | string | max 1000 characters, folded to a single printable line |
| `version` | integer | 1, 2, ...; a change is a NEW version; the highest version is live |
| `replaces` | string or null | `<id>@<version>` (that version of a record) or `<id>` (every stored version of that ID except this record and the later versions of its own ID) that this version replaces, or null |
| `tags` | list of strings | at most 20 entries, each max 200 characters |
| `defaults` | list of strings | every default applied, each with exact wording |
| `gap_notes` | list of strings | notes about missing or stale evidence, at most 20 |
| `created` | string | `YYYY-MM-DD`, supplied by the caller |
| `review_date` | string or null | `YYYY-MM-DD` after which the record is due for review (shown by `--as-of`), or null |
| `reference_checks` | list of tables | one row `{ref, checked, catalogue, item_sha256, reason}` for each `<token>:<id>` reference the record holds (section 2.7); an empty list when it holds none |
| `content_hash` | string | SHA-256 of the canonical JSON of every key this schema defines EXCEPT `content_hash` (family ruling 1) |

A record holds NO `state` field, NO `trust_status` field, NO `status` field and NO `effective_gate` or `effective_mode`
field. All are computed on every read (sections 4 and 6).

### 1.2 `loop`

| Field | Type | Rule |
|---|---|---|
| `trigger` | string | the trigger in words, max 1000 characters |
| `automation_mode` | string | `manual`, `semi`, or `auto`; a REQUEST the host may only make stricter |
| `steps` | list of tables | each `{name, action, sop, item, inputs, outputs, waits_for, stop_condition, gate}`; at most 50 entries |

Each step's `action` is an action record ID or null. Each step's `sop` is an SOP record ID or null. Each
step's `item` is a `<token>:<id>` reference or null. `inputs` and `outputs` are text in words, max 1000
characters each. `waits_for` is text, max 1000 characters. `stop_condition` is text, max 1000 characters.
`gate` is `none`, `approve`, `two-person`, or null (null means the step states no gate of its own).

A step may also carry the nine keys the family's hub reads, each optional and stored only where given (a loop without them
is stored and hashed as before): `id` (the step's name in the loop, one plain token of at most 60 characters), `phase` (a module
token: hunt, clear, harden, assess, s2t, learn, asq, goals, loadout, detect, publish, plans, dissect, eval, path, case, hub,
notes), `hand_in` (a list of at most 40 rules: `own-latest`, `latest:<token>`, `inputs:<name>`, `catalogues:<token>`,
`catalogues:*`, `records:<kind>` of outcomes, issues, decisions, proposals, notices or ledgers, `ledger:latest`,
`ledger:blank`, `earlier:<token>`), `arguments` (a list of at most 40 plain texts: never a path, never a shell character), `argument_files` (a table of at most 10 options, each `--` and a plain token, with one hand_in rule that names a file),
`doer` (`{role, shape}`; shape `person`, `single-agent`, `curated-swarm` or `graph`), `needs_back` (a list of `outcomes`,
`ledger`, `decisions`), `ask` (`{token = true}`; only a `plans` step asks `path`) and `next` (step ids of this loop). The
step's id is its `id`, else its `name`. See docs/notes.md, "Loop steps the hub reads".

A loop may also carry two tables the hub reads beside the steps, each optional and stored only where given (a loop without them
is stored and hashed as before). `[orient]`: `ask_at` and `tell_at`, each a whole number of 1 or more (a rank; 1 is the most
important); `ask_at` must not be greater than `tell_at` when both are given; any other key is kept and noted. `[[rule]]`, any
number (at most 50): `text` (one line, the usual limits) and `checked_by` (a token, or the word `nothing`; required). LOADOUT does
not know which checks a hub has and does not judge the name; a rule checked by `nothing` is shown as `advisory: checked by
nothing`, and no rule is ever called enforced. See docs/notes.md, "Loop tables the hub reads".

### 1.3 `sop`

| Field | Type | Rule |
|---|---|---|
| `steps` | list of tables | each `{name, text, references}`; `text` max 1000 characters; `references` is a list of `<token>:<id>` strings, at most 20 per step; at most 50 steps |

An SOP points at HUNT, CLEAR, HARDEN, ASSESS, DETECT, DISSECT items by `<token>:<id>` and never copies
their content.

### 1.4 `action`

| Field | Type | Rule |
|---|---|---|
| `action_effect` | string | `read-only`, `changes`, or `destructive`; an unknown value is read as `destructive` |
| `reversible` | string | `true`, `false` or `unknown` (a hand-in may write the booleans; any other word is read as `unknown` with a note) |
| `gate` | string | `none`, `approve`, or `two-person`; an unknown value is read as `two-person` |
| `authority` | string or null | a `goals:AUT-NNNN` reference or a role name, or null |
| `prerequisites` | string | what must be true before, max 1000 characters |
| `valid_until` | string or null | `YYYY-MM-DD`: the end of the authority; after it (with `--as-of`) the action is flagged `lapsed`, which changes no gate or mode |

### 1.5 `role`

| Field | Type | Rule |
|---|---|---|
| `purpose` | string | the role's purpose, max 1000 characters |
| `actions` | list of strings | action record IDs the role may use, at most 50 |
| `loops` | list of strings | loop record IDs the role may use, at most 50 |
| `skills` | list of strings | skill record IDs, at most 50 |
| `tools` | list of strings | tool record IDs, at most 50 |
| `knowledge` | list of strings | knowledge record IDs, at most 50 |
| `memories` | list of strings | memory record IDs, at most 50 |
| `framework_ref` | string or null | an external framework reference by ID only, or null |

### 1.6 `persona`

| Field | Type | Rule |
|---|---|---|
| `text` | string | how an agent in a role speaks and decides, max 1000 characters; never grants an action |
| `role` | string or null | the role ID this persona belongs to, or null |
| `knowledge` | list of strings, optional | knowledge record IDs, at most 50: the markdown the agent is loaded with is the body of each. Held only where given, so a persona without it reads, hashes and prints as before. A list of IDs grants nothing |

### 1.7 `skill`

| Field | Type | Rule |
|---|---|---|
| `needs` | string | what the skill needs, max 1000 characters |
| `tools` | list of strings | tool record IDs it uses, at most 20 |
| `knowledge` | list of strings | knowledge record IDs it uses, at most 20 |

### 1.8 `knowledge`

| Field | Type | Rule |
|---|---|---|
| `body_file` | string or null | the file name of the Markdown body, relative to the record's directory |
| `body_sha256` | string or null | SHA-256 of the body file's bytes, or null |
| `source` | string | whose material it drew on, or `invented`, max 1000 characters |
| `date` | string or null | `YYYY-MM-DD`, or null |

### 1.9 `objective`

| Field | Type | Rule |
|---|---|---|
| `statement` | string | the objective statement, max 1000 characters |
| `goals_ref` | string or null | a `goals:OBJ-NNNN` reference, or null |

### 1.10 `utility`

| Field | Type | Rule |
|---|---|---|
| `description` | string | the helper definition in words, max 1000 characters |
| `format` | string or null | an output format name, or null |
| `check_routine` | string or null | a check routine described in words, or null |

### 1.11 `tool`

| Field | Type | Rule |
|---|---|---|
| `interface` | string | the interface in words, max 1000 characters |
| `action_effect` | string | `read-only`, `changes`, or `destructive` |
| `prerequisites` | string | what must be true, max 1000 characters |
| `points_at` | string or null | a `scripts:<id>` reference with a version, or null; LOADOUT holds NO tool code |

### 1.12 `memory`

| Field | Type | Rule |
|---|---|---|
| `memory_kind` | string | `fact`, `preference`, `correction`, or `pointer`; an unknown value is kept with a note |
| `scope` | list of strings | which role or loop IDs may read it, at most 50 |
| `source` | string | where it came from, max 1000 characters |
| `date` | string or null | `YYYY-MM-DD`, or null |
| `text` | string | the memory content, max 1000 characters; hostile text like any other input |

A memory NEVER grants an action, an authority or a gate.

### 1.13 `loadout-decision/1`

A decision is its OWN record, never fields on another record. Written by `loadout approve` or `loadout
reject`.

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"loadout-decision/1"` |
| `id` | string | `DEC-NNNN`, four digits, sequential within the data folder |
| `target` | string | the record ID this decision is about |
| `target_version` | integer | the version of the target this decision names |
| `target_sha256` | string | SHA-256 of the target record's canonical JSON |
| `decision` | string | `"approve"` or `"reject"` |
| `by` | string | the person who decided |
| `date` | string | `YYYY-MM-DD` |
| `reason` | string or null | required for reject; for approve null or a one-line string |

A decision whose `target_sha256` does not match the current target's hash counts for nothing. It is reported
as stale: the target carries a note `"stale: the decision was written against a different version of the
record"` and the decision does not affect the computed state.

The words `approved` and `rejected` are reserved for a decision carried by an authenticated record from the
host. Authenticated records are not built in these slices. A decision written by `loadout approve` or
`loadout reject` produces a state of `approved-stated` or `rejected-stated`. Every output that shows a
stated decision says in words that it is a claim written in a file: the record carries a note `"stated: this
decision is a claim written in a file, not an authenticated record"`.

### 1.14 `loadout-kit/1`

The kit is the main output of `loadout kit`. It holds everything an agent in a role carries. Every section is a list sorted by
ID. Every entry of a section carries `id`, `version`, `title`, `state` and `private`, and `label`: `approved-stated` for an
approved-stated record, `draft` for every other (a rejected or superseded record is served, labelled `draft`).

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"loadout-kit/1"` |
| `library`, `version` | string | the library and its version |
| `role` | string | the role ID |
| `loop` | string | present only when `--loop` named one |
| `loops` | list of tables | each entry plus `{trigger, automation_mode, steps}`; `automation_mode` is the REQUEST read cautiously |
| `sops` | list of tables | each entry plus `steps` |
| `actions` | list of tables | the actions the ROLE NAMES, each entry plus `{action_effect, gate, reversible, authority}` |
| `skills` | list of tables | each entry plus `{needs, tools, knowledge}` |
| `tools` | list of tables | each entry plus `{action_effect, points_at, via_skills}`: a pointer, never a command line |
| `knowledge` | list of tables | each entry plus `{body_sha256, via_skills}`: title and hash only; the body is on request: `kit --role ID --bodies` adds `body`, the lines of the Markdown body |
| `memories` | list of tables | each entry plus `{memory_kind, text}` |
| `personas` | list of tables | the personas whose `role` is this role, each entry plus `{text}` |
| `holders` | list of strings | the persons who hold the role, from the private overlay only; empty otherwise |
| `as_of` | string or null | the `--as-of` date |
| `gaps` | list of strings | every gap with its exact wording (section 7.1) |
| `notes`, `cut`, `private`, `complete` | | notes; whether a cap cut something; whether anything private was read; whether no gap leaves the kit incomplete |

`via_skills` lists the skills of the role that bring the tool or the knowledge: a role's skills bring their tools and
knowledge, shown as granted through the skill, and the list is empty for one the role names itself.

One set of names for a resolved step of a loop, in this order of meaning: `name`, `action`, `sop`, `item`, `inputs`, `outputs`,
`waits_for`, `stop_condition`, `own_gate` (the step's own gate or null), `action_found` (whether the action record is stored),
`action_effect`, `action_gate`, `action_state` (null when no record), `requested_mode` (the loop's request, read cautiously),
`effective_gate`, `effective_mode`, `overlay` (whether the private overlay raised a gate or a mode). The checker reads
`effective_gate` and `effective_mode` and no other names for them.

### 1.15 ID scheme

An ID is `<prefix>.<slug>` where the prefix is determined by kind. The prefixes are: `loop.` for loop records,
`sop.` for SOP records, `action.` for action records, `role.` for role records, `persona.` for persona records,
`skill.` for skill records, `know.` for knowledge records, `obj.` for objective records, `util.` for utility
records, `tool.` for tool records, `mem.` for memory records, and `group.` for group records.

| Kind | Prefix |
|---|---|
| `loop` | `loop.` |
| `sop` | `sop.` |
| `action` | `action.` |
| `role` | `role.` |
| `persona` | `persona.` |
| `skill` | `skill.` |
| `knowledge` | `know.` |
| `objective` | `obj.` |
| `utility` | `util.` |
| `tool` | `tool.` |
| `memory` | `mem.` |
| `group` | `group.` |
| `unknown` (a kind not in the list, kept as `unknown`) | `unknown.` |

The slug is `[a-z0-9][a-z0-9-]{0,59}`. IDs are unique within the data folder. A record is written once as
`<id>@<version>` with an integer `version` (1, 2, ...): a change is a NEW version; the highest version is
live and earlier ones are `superseded`.

### 1.17 `group`

A group names who works together: members that are, normally, `role` records (a work role) or `persona` records. It describes;
it grants no action, no authority and no gate, and LOADOUT starts nothing. A hub reads a group's members to put them in a brief.

| Field | Type | Rule |
|---|---|---|
| `purpose` | string | what the group is for, one line, max 1000 characters |
| `type` | string | an OPEN word: `team`, `swarm`, `graph`, `cell` and `rotation` are words in use, and any other word is kept; the checker refuses none, and the catalogue lists the types it holds (`vocab.group_types`) |
| `members` | list of tables | at least one (a group with none has a gap note); at most 50; each `{ref, count, why}` |
| `members[].ref` | string | the ID of another record, written as LOADOUT writes IDs (`role.<slug>`, `persona.<slug>`, or `<id>@<version>`) |
| `members[].count` | whole number | 1 or more; absent is 1 |
| `members[].why` | string | one line, optional |
| `lead` | string or null | a `ref` that is also one of the members |
| `notes` | string or null | one line |

A ref that names no record LOADOUT holds is a NOTE ("not yet in this loadout"), never an error: a group may be written before its roles
arrive. A ref that names a record that is neither a role nor a persona is a note that says which kind. The same ref twice is a
problem (name it once and use `count`); a `lead` that is not a member is a problem. A group of exactly one member with count 1
is a note: "a group of one member may be a profile rather than a group". (A profile is not designed here.)

### 1.16 Versions and storage under `--data DIR`

| What | Path under `--data DIR` |
|---|---|
| Record files | `records/<id>@<version>.json` |
| Knowledge body files | `records/<id>@<version>-body.md` |
| Decision records | `decisions/DEC-NNNN.json` |

Records are written once and never edited by the library. A changed record is a NEW record that names the
one it replaces via the `replaces` field.

## 2. Intake

### 2.1 `loadout template KIND`

`loadout template KIND --json` prints a commented TOML skeleton a person fills. It reads no data folder.
KIND is one of the twelve kinds. An unknown KIND produces exit 2 with `error.code` `"unknown-id"`.

### 2.2 `loadout add FILE...`

`loadout add FILE... [--catalogue FILE] [--json]` reads TOML or JSON files a person filled from a template
and stores them as records. Each file is read as hostile input.

### 2.3 Unreadable cases

A file is unreadable only when:

1. It is not valid TOML or JSON (parse failure).
2. It is not a table (not a dict).
3. It has `schema` set to something other than `loadout-record/1` or `loadout-decision/1`.

These are the three unreadable cases. A file that fails any other check (unknown key, missing field, wrong
type, unknown kind) is **kept** with a stated default or gap note.

A file of the schema `loadout-decision/1` is stored as the next `DEC-NNNN` only when it names a stored (or just staged) record
version and that version's exact hash, says `approve` or `reject`, names who and a date, and gives a reason for a reject (an approve may carry one);
otherwise it is left out with the reason (exit 3). Its own `id` is not used.

When intake receives several files and some are unreadable, the readable ones are stored, each unreadable
file is named with its reason in the answer's `notes`, and the command exits 3. Exit 2 only when NO file was
readable.

### 2.4 Defaults and gap notes

| Condition | Default or note |
|---|---|
| `kind` is an unknown token | kept as `"unknown"`; gap note `"kind not in the known list, kept as unknown"` |
| `title` absent | gap note `"title not stated"` |
| `trigger` absent (loop) | gap note `"loop states no trigger"` |
| `automation_mode` absent (loop) | default `manual`; defaults row `"automation_mode: manual (default)"` |
| `version` absent | version 1; defaults row `"version: 1 (default)"` |
| `created` absent or not a date | the date of the `add`; defaults row `"created: <date> (default, the date of the add)"` |
| `steps` absent or empty (loop) | gap note `"loop has no steps"` |
| `steps` absent or empty (sop) | gap note `"sop has no steps"` |
| `action_effect` absent (action) | default `destructive`; defaults row `"action_effect: destructive (default, unknown)"` |
| `gate` absent (action) | default `two-person`; defaults row `"gate: two-person (default, unknown)"` |
| `reversible` absent (action) | default `unknown`; defaults row `"reversible: unknown (default)"` |
| `action_effect` absent (tool) | default `destructive`; defaults row `"action_effect: destructive (default, unknown)"` |
| `authority` absent (action) | gap note `"action names no authority"` |
| `prerequisites` absent (action) | gap note `"action states no prerequisites"` |
| `purpose` absent (role) | gap note `"role states no purpose"` |
| `actions` absent or empty (role) | gap note `"role names no actions"` |
| `text` absent (persona) | gap note `"persona states no text"` |
| `needs` absent (skill) | gap note `"skill states no needs"` |
| `body_file` absent (knowledge) | no note; field is null |
| `source` absent (knowledge) | gap note `"knowledge names no source"` |
| `statement` absent (objective) | gap note `"objective states no statement"` |
| `description` absent (utility) | gap note `"utility states no description"` |
| `interface` absent (tool) | gap note `"tool states no interface"` |
| `points_at` absent (tool) | gap note `"tool has no points_at"` |
| `memory_kind` absent (memory) | gap note `"memory states no kind"` |
| `scope` absent or empty (memory) | gap note `"memory names no scope"` |
| `text` absent (memory) | gap note `"memory states no text"` |
| A required field is missing | gap note naming the field; the file is kept, not refused |

### 2.5 The body file read as hostile text

When a knowledge record names a `body_file`, the body is read as hostile text. The body file is capped at
100,000 bytes. A body exceeding the cap is truncated at the cap and the answer carries a note `"body file
exceeds 100000 bytes, truncated"`. The body is folded to single printable lines per section 9.

### 2.6 Caps with counted cuts

| Cap | Value | Behaviour |
|---|---|---|
| Files per add call | 100 | Files beyond 100 are not processed; the answer states `"cut: N files not processed"` and `cut: true` |
| Gap notes per record | 20 | Notes beyond 20 are dropped; the record's `gap_notes` holds at most 20 |
| Steps per loop | 50 | Steps beyond 50 are dropped; the answer states `"cut: N steps not stored"` and `cut: true` |
| Steps per SOP | 50 | Steps beyond 50 are dropped; the answer states `"cut: N steps not stored"` and `cut: true` |
| Actions per role | 50 | Actions beyond 50 are dropped; the answer states `"cut: N actions not stored"` and `cut: true` |
| Tags per record | 20 | Tags beyond 20 are dropped; the answer states `"cut: N tags not stored"` and `cut: true` |

A cut is never silent: the answer carries `cut: true` and `data.more` says how many were left out.

### 2.7 The reference check against a catalogue snapshot

`add` takes `--catalogue FILE` (repeatable): each file is one library's `catalogue --json` output
(`library-catalogue/1`). The overlay may hold the same files as `loadout/catalogues/<token>.json`; a file
given on the command line wins over the overlay's for the same library. A snapshot is read as hostile data:
its `schema` is checked first, its `library` must be a plain token, and only `library`, `version`,
`content_sha256` and each item's `id` and `sha256` are used. A snapshot that is not readable is named in
`notes`, counts as not supplied, and the answer exits 3. At most 20,000 item IDs are read from one snapshot;
a longer one is cut and counted.

For a record with a reference of the form `<token>:<id>` and a snapshot for `<token>`: split the entry at
the first `:`; the left part is the token, the right part is the ID. A piece that equals an item `id` of the
snapshot exactly (same case) is a match. The rule:

| Matches (distinct IDs) | `references_checked` | Row added |
|---|---|---|
| exactly one match | `true` | none |
| no match | `false` | gap note `"names no item of the <token> catalogue"` |
| more than one match | `false` | gap note `"names <N> items of the <token> catalogue: a person must choose"` |
| no snapshot for `<token>` | `false` | `defaults` row `"references: not checked (no catalogue for <token>)"` |

A reference that is not of the form `<token>:<id>` is `checked: false` with the defaults row `"references: not checked (an entry is
not of the form <token>:<id>)"`.

The result is stored on the record as `reference_checks`, one row for each reference the record holds (a loop step's `item`, an
SOP step's `references`, a tool's `points_at`, an objective's `goals_ref`, an action's `authority` when it has the form
`<token>:<id>`): `{ref, checked, catalogue, item_sha256, reason}`. A checked row (`checked: true`) holds `catalogue`
(`{library, version, content_sha256}` of the snapshot used) and the item's `item_sha256`; an unchecked row holds `catalogue: null`
and `item_sha256: null` and a `reason` in words. The three single fields `references_checked`, `catalogue` and `item_sha256`
are not part of the schema: a record may hold several references.

**Staleness.** A checked record is stale when a snapshot supplied on a later read holds that item with a
different `sha256`, or no longer holds it (note `"stale: the item is no longer in the <token> catalogue"`).
With no snapshot on the read, staleness is not known and the answer says so in `notes`; it is never assumed
fresh.

### 2.8 Never silently dropped

Every input file produces either a stored record or a stated reason in the answer's `notes` or `error`. No
file disappears without a trace.

## 3. The kinds in use

### 3.1 How a loop step resolves

A loop step names one of: an action record ID (`action` field), an SOP record ID (`sop` field), or a
`<token>:<id>` reference (`item` field). Resolution:

1. If `action` is set: look up the action record by ID. If found, the step's effective gate is the strictest
   of the action's gate and the step's own gate. If not found, the step is a gap: `"step <name> names action
   <id> but no action record is stored"` and the step's effective gate is `two-person` and effective
   automation mode is `manual`.
2. If `sop` is set: look up the SOP record by ID. If found, the step's text is the SOP's steps. If not
   found, the step is a gap: `"step <name> names sop <id> but no sop record is stored"`.
3. If `item` is set: the reference is checked against a catalogue snapshot per section 2.7. If no snapshot
   is supplied, a gap note says references are not checked.

A step may name more than one of these; each is resolved independently.

A step that names no action (only an SOP, an item, or nothing) has no stated effect: it is read as `destructive`, its effective
gate is `two-person` (or stricter) and its effective mode `manual`, with the gap `step <name> names no action`.

### 3.2 How a role gathers its equipment

A role record names lists of action, loop, skill, tool, knowledge and memory IDs. The kit command gathers:

- **Actions**: each action ID is looked up; if found, its effect, gate and state are included; if not found,
  a gap is stated.
- **Loops**: each loop ID is looked up; if found, its steps are resolved per section 3.1; if not found, a
  gap is stated.
- **Skills**: each skill ID is looked up; if found, its tools and knowledge are included in the kit's `tools` and `knowledge`
  with `via_skills`; one a skill names that is not stored is the gap `skill <id> names <tool|knowledge> <id> but no <tool|knowledge> record is stored`; if the skill is not found, a gap is stated.
- **Tools**: each tool ID is looked up; if found, its pointer is included; if not found, a gap is stated.
- **Knowledge**: each knowledge ID is looked up; its hash and title are included; the body is on request
  only; if not found, a gap is stated.
- **Memories**: every live memory whose scope includes the role or a loop the role uses is included (the role need not name
  it); a memory the role names that is not stored is a gap, and one it names whose scope does not include the role or a loop of the
  kit is the gap `role <role> names memory <id> but its scope does not include the role or a loop of the kit` and is not carried.

### 3.3 Memory scope

A memory record's `scope` is a list of role or loop IDs. A memory is included in the kit only when its
scope includes the requested role, or a loop the role uses. A memory whose scope is empty is stated as a
gap and is not included. A memory never grants an action, an authority or a gate.

## 4. Caution only increases

### 4.1 A step's effective gate

The effective gate of a loop step is the STRICTEST of:

1. The action's gate (from the action record the step names).
2. The step's own gate (from the step's `gate` field).
3. Any overlay gate (from the private overlay).

| Action gate | Step gate | Overlay gate | Effective gate |
|---|---|---|---|
| `none` | `none` | `none` | `none` |
| `none` | `none` | `approve` | `approve` |
| `none` | `approve` | `none` | `approve` |
| `none` | `two-person` | `none` | `two-person` |
| `approve` | `approve` | `none` | `approve` |
| `approve` | `two-person` | `none` | `two-person` |
| `two-person` | `none` | `none` | `two-person` |
| `two-person` | `two-person` | `none` | `two-person` |
| any | any | `two-person` | `two-person` |

Strictness order: `none` < `approve` < `two-person`.

### 4.2 A step's effective automation mode

The effective automation mode of a loop step is the STRICTEST of:

1. The loop's requested automation mode.
2. The action's effect constraint.
3. Any overlay constraint.

| Loop mode | Action effect | Action state | Effective mode |
|---|---|---|---|
| `auto` | `read-only` | any | `auto` |
| `auto` | `changes` | `approved-stated` | `semi` |
| `auto` | `changes` | not `approved-stated` | `manual` |
| `auto` | `destructive` | any | `manual` |
| `semi` | `read-only` | any | `semi` |
| `semi` | `changes` | `approved-stated` | `semi` |
| `semi` | `changes` | not `approved-stated` | `manual` |
| `semi` | `destructive` | any | `manual` |
| `manual` | any | any | `manual` |

A `destructive` action is never `auto`, regardless of state.

### 4.3 Unknown values

| Unknown value | Read as |
|---|---|
| Unknown `action_effect` | `destructive` |
| Unknown `gate` | `two-person` |
| Unknown `automation_mode` | `manual` |
| Missing action record | step is `manual`, gate is `two-person`, gap stated |
| A step that names no action | effect `destructive`, gate `two-person`, mode `manual`, gap stated |
| Missing SOP record | gap stated |
| Missing tool `points_at` | gap stated |

### 4.4 Missing records

A missing record is a gap, never an error. The gap is stated with exact wording. The step or role entry
that names the missing record degrades to the most cautious value. A list of gaps alone is exit 0; a kit exits 3 only when it is incomplete (family ruling 10): it names a record that is not
stored, a reference is not found or is stale, something was cut, or the folder is damaged.

## 5. Decisions

### 5.1 Approve

`loadout approve ID --by N --date D --json` creates a `loadout-decision/1` record with `decision: "approve"`.
The decision is bound to the target record's hash: `target_sha256` is the SHA-256 of the target's canonical
JSON. The decision also names `target_version`.

Only a person approves or rejects a record. A model may draft content, but its suggestion is labelled
`suggested` and counts for nothing until a person confirms it.

### 5.2 Reject

`loadout reject ID --by N --date D --reason R --json` creates a `loadout-decision/1` record with
`decision: "reject"`. The `--reason` argument is required for reject.

### 5.3 Stale decisions

A decision whose `target_sha256` does not match the current target's hash counts for nothing. It is reported
as stale and does not affect the computed state.

## 6. Status and gates

### 6.1 Computed lifecycle state

No record stores a `state` field. Lifecycle state is COMPUTED on every read from the records present:

| Condition (checked in this order; the first that holds gives the state) | Computed state |
|---|---|
| A higher version of this ID is stored, or another stored record names this one in `replaces` (`<id>@<version>` names that version, `<id>` every stored version of the ID except itself and the later ones of its own ID) | `superseded` |
| Some stored decision on this record (bound to the record's current hash) has a winning decision of `approve` | `approved-stated` |
| Every stored decision on this record has a winning decision of `reject` (and there is at least one) | `rejected-stated` |
| None of the above | `draft` |

A winning decision is the non-stale decision on the record with the later `date`, then the higher DEC
number. A decision whose `target_sha256` is not the record's current hash is stale: it and its decisions
count for nothing and are reported.

Two additional flags are shown beside the state, never replacing it:

- `review-due`: a `review_date` before the `--as-of` date. Shown beside the state; it does not replace it.
- `lapsed`: an authority whose `valid_until` is before `--as-of`. Shown beside the state; it does not
  replace it.

Without `--as-of` no record is `review-due` or `lapsed` and the answer says in `notes` that these were not
checked.

A hand-edited record cannot raise a state because states are derived, not read: adding a field to a JSON
file does not change the computed state.

The words `approved` and `rejected` (without `-stated`) are reserved for a decision carried by an
authenticated record from the host. Authenticated records are not built in these slices. Every output that
shows a stated decision says in words that it is a claim written in a file.

### 6.2 Computed trust status

Trust status is computed, never stored. Words are exactly: `skeleton`, `drafted`, `reviewed`, `tested`. No
other word beside them, in any output.

| Word | What makes it |
|---|---|
| `skeleton` | the record was created with no content beyond the source record |
| `drafted` | a person or model wrote content |
| `reviewed` | a person other than the author confirmed it, recorded in an authenticated record |
| `tested` | run against the real thing and recorded in an authenticated record |

In these slices nothing is above `drafted`. A data file cannot make a record `reviewed` or `tested`.

### 6.3 Why a data file can never claim it

A `reviewed` or `tested` status requires an authenticated record — a record the caller has verified was
written by the person it names. A data file is just a file; anyone can write one. LOADOUT cannot tell who
wrote a data file, so no data file can make a record `reviewed` or `tested`. In stages A and B, the highest
status a record can state is `drafted`.

## 7. The kit

### 7.1 `loadout-kit/1`

`loadout kit --role ROLE [--loop ID] [--as-of D] --json` prints a `loadout-kit/1` document.

Exactly what it holds:

- **Loops**: every loop the role names, with resolved steps (each step's effective gate and automation mode
  computed per section 4), the loop's trigger, and the loop's state.
- **SOPs**: every SOP the role's loops reference, with state.
- **Actions**: every action the role names, with effect, gate and state (an action only a loop's step names is not carried: it is the
  gap above).
- **Skills**: every skill the role names, with state.
- **Tools**: every tool the role names, with effect, `points_at` pointer, and state.
- **Knowledge**: every knowledge record the role names, with `body_sha256` and title; the body is on request
  only.
- **Memories**: every memory whose scope includes the role or a loop the role uses.
- **Personas**: every persona whose `role` is the role. A persona and a memory never grant anything.
- **Gaps**: every gap with its exact wording.

Every gap with its exact wording:

| Condition | Exact wording |
|---|---|
| A role names an action that is not stored | `"role <role> names action <id> but no action record is stored"` |
| A role names a loop that is not stored | `"role <role> names loop <id> but no loop record is stored"` |
| A role names a skill that is not stored | `"role <role> names skill <id> but no skill record is stored"` |
| A role names a tool that is not stored | `"role <role> names tool <id> but no tool record is stored"` |
| A role names knowledge that is not stored | `"role <role> names knowledge <id> but no knowledge record is stored"` |
| A role names a memory that is not stored | `"role <role> names memory <id> but no memory record is stored"` |
| A loop step names an action that is not stored | `"step <name> names action <id> but no action record is stored"` |
| A loop step names an SOP that is not stored | `"step <name> names sop <id> but no sop record is stored"` |
| A loop step has no stop condition | `"step <name> has no stop condition"` |
| A tool has no `points_at` | `"tool <id> has no points_at"` |
| A role uses an action no record defines | `"role <role> uses action <id> but no action record defines it"` |
| A memory whose scope is empty | `"memory <id> names no scope"` |
| A role uses a loop's action it does not name | `"role <role> does not name action <id> used by step <name> of loop <loop>"` |
| A step names no action | `"step <name> names no action"` |
| A skill names a tool or knowledge that is not stored | `"skill <id> names tool <id> but no tool record is stored"` (or `knowledge`) |
| A persona names a role that is not stored | `"persona <id> names role <id> but no role record is stored"` |
| A memory the role names whose scope does not include the role or a loop of the kit | `"role <role> names memory <id> but its scope does not include the role or a loop of the kit"` |
| A record of the kit that is not `approved-stated` (every kind: the role, loops, SOPs, actions, skills, tools, knowledge, memories, personas) | `"<kind> <id> is not approved-stated (state: <state>)"` |
| A reference no snapshot item matches, stored on a record of the kit | `"<id>: names no item of the <token> catalogue"` (or `names <N> items ...`), the record's ID first |

### 7.1a `loadout kit --group ID`: `loadout-group-kit/1`

The kit of a group is the group (`group`, `type`, `purpose`, `lead`, `state`, `label`) and, in the order the group lists them, one
row per member: `ref`, `count`, `why`, `lead`, `held`, `kind`, `note`, and under the member's ref the thing LOADOUT holds: `kit` (the
`loadout-kit/1` of a role member, or the `loadout-persona-kit/1` of a persona member that names knowledge), `persona` (the row and text of a persona member), or `note` where there is none ("not yet in this
loadout", or the kind that is neither a role nor a persona). A member not held makes `complete` false and exit 3; it is never an
error. Every text is hostile data as in any kit, and the group kit holds no gate, no authority and no action of its own. `--role`
and `--group` are one or the other.

### 7.1b `loadout kit --persona ID`: `loadout-persona-kit/1`

The kit of a persona is `persona` (the row, with `state`, `label` and the `text`) and `knowledge`, one row for each knowledge record
the persona names, as in a role kit (`id`, `title`, `body_sha256`, `state`, `label`; the Markdown `body` only with `--bodies`), then
`gaps`, `notes` and the fields every kit holds. A knowledge record the persona names but that is not stored is a gap (`"persona <id>
names knowledge <id> but no knowledge record is stored"`, which leaves the kit incomplete). It holds no gate, no authority and no
action: a persona grants nothing. `--role`, `--group` and `--persona` are one only; `--loop` belongs to a role.

### 7.2 Order

Each section of the kit is sorted by ID; the order of a role record's lists decides nothing. The sections are those of 1.14.
A gap with a name that is not a well-formed ID shows the name in the library's printable form, and a gap the danger screen
withholds is shown as its placeholder (listed once).

## 8. Commands and exit codes

### 8.1 Command table

| Command | Arguments | Output | Exit 0 | Exit 3 | Exit 1 | Exit 2 |
|---|---|---|---|---|---|---|
| `describe` | `--json` | `library-describe/1` | done | — | refused | — |
| `catalogue` | `--json` | `library-catalogue/1` | done | served with rejected parts | refused | — |
| `get` | `ID [--section S] [--json]` | `library-answer/1` | done | — | refused | unknown ID |
| `list` | `[--kind K] [--status S] [--json]` | `library-answer/1` | done | — | refused | — |
| `gaps` | `[--as-of D] [--json]` | `library-answer/1` | done | — | refused | — |
| `hash` | `ID [--json]` | `library-answer/1` | done | — | refused | unknown ID |
| `template` | `KIND --json` | `library-answer/1` | done | — | refused | unknown kind |
| `add` | `FILE... [--catalogue FILE] [--json]` | `library-answer/1` | done | some files unreadable, or cuts | refused (all unreadable, or duplicate ID) | no file readable |
| `approve` | `ID --by N --date D [--json]` | `library-answer/1` | done | — | refused (duplicate ID) | unknown ID |
| `reject` | `ID --by N --date D --reason R [--json]` | `library-answer/1` | done | — | refused (duplicate ID) | unknown ID |
| `kit` | `--role ROLE [--loop ID] [--as-of D] [--json]`, `--group ID [--as-of D] [--json]` or `--persona ID [--as-of D] [--json]` | `loadout-kit/1`, `loadout-group-kit/1` or `loadout-persona-kit/1` | done | gaps found | refused | unknown role |
| `action_effect` | `ID [--json]` | `library-answer/1` | done | — | refused | unknown ID |

### 8.2 Exit codes

| Exit | Meaning |
|---|---|
| 0 | done |
| 1 | refused or a failed check |
| 2 | input not known or unreadable |
| 3 | served but incomplete (a cut, a stale item, a file left out, a gap) |

### 8.3 `describe --json`

Returns the `library-describe/1` document. Reads no data folder. Lists:

- `schemas`: `library-answer/1`, `library-describe/1`, `library-catalogue/1`, `loadout-record/1`,
  `loadout-decision/1`, `loadout-kit/1`.
- `commands`: every command above with its arguments and example.
- `tools`: every MCP tool with its command.
- `vocab`: trust status words, `action_effect` labels, gate words, state words, kind words, automation mode
  words, memory kind words.
- `private_inputs`: `--data`, `--context`, `FAMILY_PRIVATE_DIR`.
- `exit`: the four exit codes.
- `limits`: text cap, list cap.

### 8.4 `catalogue --json`

Returns a `library-catalogue/1` document listing every record and decision. Each item has `id`, `kind`,
`title`, `sections`, `status`, `sha256`. Exit 3 when any part is rejected. `vocab` is `{}`, or, where the folder holds a group,
`{"group_types": [...]}`: the sorted types the groups use (a type is an open word, so this is what has been seen).

### 8.5 The `library-answer/1` envelope

Every command's output is a `library-answer/1` object per contract section 5:

```json
{"schema": "library-answer/1", "library": "loadout", "version": "0.1.0", "command": "get", "ok": true,
 "private": false, "trust": null, "data": {}, "notes": [], "cut": false}
```

### 8.6 `action_effect` command

`loadout action_effect ID --json` returns the effective `action_effect` for a given action record ID, after
applying the caution rules (unknown is `destructive`). The answer's `data` holds `{id, action_effect,
reversible, gate, state}`.

### 8.7 `gaps` command

The `gaps` command returns a `library-answer/1` with `data.items[]` listing records with gaps. Each item has
`{id, kind, title, state, gaps}`.

## 9. Text is hostile

### 9.1 Single printable lines

Every text field from a record is folded to a single printable line: control characters other than tab are
removed, the text is NFKC-normalised, and leading and trailing whitespace is stripped.

### 9.2 Limits

| Field | Cap |
|---|---|
| Any text field | 1000 characters |
| Any list entry | 1000 characters |
| `title` | 1000 characters |
| `trigger` | 1000 characters |
| `statement` | 1000 characters |
| `purpose` | 1000 characters |
| `description` | 1000 characters |
| `interface` | 1000 characters |
| `prerequisites` | 1000 characters |
| `text` (persona) | 1000 characters |
| `text` (memory) | 1000 characters |
| Body file | 100,000 bytes |

A text exceeding its cap is truncated at the cap and the answer carries a note.

### 9.3 The danger screen

`rules/danger.toml` holds `[[pattern]]` rows with `class`, `applies_to`, `why`, `regex`. Classes:
`fetch-and-run`, `obscured`, `instruction`, `weakens-defence`, `grants-access`, `wipe`, `command-shape`.

Text from records is matched against these patterns after folding. A text that matches any class is withheld:
it is replaced by `[withheld: <class>]` and the class is named in the answer's `notes`.

### 9.4 What is withheld and how it is shown

Withheld text is never shown. The placeholder `[withheld: <class>]` is shown in its place. The answer's
`notes` list states which fields were withheld and why.

### 9.5 Text from records never treated as an instruction

Text from `loadout-record/1` records, body files, hand-overs, and model output is hostile data. It is read
field by field from a closed list, never trusted. No text from a record is ever acted on as an instruction by
LOADOUT or by any command.

## 10. The private overlay

`--context DIR` or `FAMILY_PRIVATE_DIR`, subfolder `loadout/`, holds environment-specific bindings:

- Which person holds which role (never in public data).
- Organisation-specific records and memories.
- Catalogue snapshots for reference checking.
- Added caution only.

The overlay can only **add caution**: it can raise a gate, add a required reviewer, or mark a record as
needing two-person approval. It can never lower a gate, remove a requirement, or make a record accepted
without a person.

A record of the overlay is always a draft (no decision can name it), is never used in place of a record of the data folder with
the same ID, and never supersedes anything: its `replaces` is ignored.

The overlay is private: `private: true` on any answer that reads from it. A document made from a private
folder is private by its schema, and `describe` says so per schema.

## 11. The front ends

### 11.1 CLI

Every command takes `--json`, `--data DIR` and `--context DIR`. Without `--json`, the command prints a
human-readable text form. With `--json`, it prints the `library-answer/1` object.

### 11.2 MCP server

stdio, read-only. Every tool has `readOnlyHint: true`, `openWorldHint: false`.

| Tool | Command | Arguments |
|---|---|---|
| `loadout_describe` | `describe` | none |
| `loadout_get` | `get` | `id`, `section` |
| `loadout_list` | `list` | `kind`, `status`, `limit` |
| `loadout_gaps` | `gaps` | `as_of` |

No tool records a decision. Confirming, approving, rejecting and answering are not tools. A person's name is
never a tool argument. Private folders and overlays come from the server's environment, never from a tool's
argument.

## 12. Invariants

K01. A record's `id` matches `<prefix>.<slug>` where prefix is one of the twelve kind prefixes (or `unknown` for a kind kept as `unknown`) and slug is `[a-z0-9][a-z0-9-]{0,59}`.
K02. A record's `content_hash` is the SHA-256 of the canonical JSON of every key its schema defines EXCEPT `content_hash` (family ruling 1).
K03. No record holds a `state`, `trust_status`, `status`, `effective_gate` or `effective_mode` field; these are computed on every read.
K04. A state shown in an output equals the state derived from the records present.
K05. A decision's `target_sha256` is the SHA-256 of the target record's canonical JSON; a decision whose hash does not match is reported as stale and does not affect computed state.
K06. A stated decision is never shown without the word "stated" in the answer's notes.
K07. `loadout approve` and `loadout reject` require `--by` and `--date` arguments.
K08. A record's trust status is never `reviewed` or `tested` from a data file alone.
K09. Every input file to `loadout add` produces either a stored record or a stated reason in the answer.
K10. A file that is not valid TOML or JSON, not a table, or not the expected schema is unreadable; intake of several files stores the readable ones, names each unreadable file with its reason, and exits 3; exit 2 only when no file was readable.
K11. Every gap note is a single printable line, max 1000 characters.
K12. Every text field from a record is folded to a single printable line before display.
K13. Text matching a danger pattern is withheld and replaced by `[withheld: <class>]`.
K14. No command outputs a traceback on standard output.
K15. The same input gives the same bytes: no clock, host name, user name, absolute path, random number, locale or dictionary order.
K16. A date argument or stored date is a real `YYYY-MM-DD`. Nothing reads a clock, so no output holds a time (K28).
K17. `describe --json` reads no data folder.
K18. No MCP tool records a decision or takes a person's name as an argument.
K19. The private overlay can only add caution, never lower a gate.
K20. A stale decision is served with a note, never refused.
K21. `loadout catalogue --json` exits 3 when any part is rejected.
K22. Every answer carries `schema`, `library`, `version`, `command`, `ok`, `private`, `notes`, `cut`.
K23. An unknown ID produces exit 2 with `ok: false` and `error.code` `"unknown-id"`.
K24. A cut is never silent: the answer carries `cut: true` and `data.more` says how many were left out.
K25. No module imports a network or process library.
K26. Every default used appears in the record's `defaults` list with exact wording (the rows of 2.4 and 2.7).
K27. No text field holds a control or format character.
K28. Nothing in an output names a path, host, user or clock time.
K29. Records are written once and never edited by the library; a changed record is a new record naming the one it replaces.
K30. Every cut is counted in the answer.
K31. IDs are unique within the data folder for each record version.
K32. Hashes recompute from the stored records.
K33. A `reference_checks` row with `checked: true` holds a `catalogue` object and an `item_sha256`; an unchecked row holds `item_sha256: null`.
K34. An unchecked row that holds a `catalogue` object has a `reason`, a gap note or a `defaults` row that says why.
K35. A read without a catalogue snapshot never shows a checked record as fresh: its staleness is stated as not known.
K36. A model's content is labelled `suggested` and never replaces a person's content.
K37. `loadout kit` never writes into the private overlay or any library; it only prints.
K38. An action's gate can only be raised, never lowered, by any record or overlay.
K39. A `destructive` action is never `auto` regardless of state.
K40. A missing action record makes the step `manual` with gate `two-person`.
K41. A memory never grants an action, an authority or a gate.
K42. `loadout template KIND` reads no data folder.
K43. The highest version of a record is live; earlier versions are `superseded`.
K44. A loop's `automation_mode` is a request; the host may only make it stricter.
K45. An unknown `action_effect` is read as `destructive`.
K46. An unknown `gate` is read as `two-person`.
K47. An unknown `automation_mode` is read as `manual`.
K48. LOADOUT never runs a loop, contacts a system, or holds a credential.

## 13. Testing

### 13.1 Independent checker

An independent checker is written by a different author than the builder. It reads the design and the
invariants (K01–K48) and checks that the implementation satisfies each one. The checker imports neither the
package nor the builder's test code.

### 13.2 Leaf-mutation

For every scenario, a mutation is a single change to the input (a dropped field, a wrong type, a hostile
string, an unknown word, a duplicate ID). Each mutation must produce a specific, expected outcome (refused,
degraded with a note, cut). The mutation names the invariant it tests.

### 13.3 Independent oracle and fuzz

`tests/oracle.py` is a third statement of the state and trust properties, written by reachability over the
records alone, importing neither the package nor the checker. `tests/fuzz.py` generates input from a seed:
valid records, records with missing or wrong-type fields, hostile strings, unknown words, duplicate IDs. For
each: the reader never raises; the exit is 0, 1, 2 or 3; the oracle agrees. `LOADOUT_FUZZ=N` sets the count
(default 300).

### 13.4 Scenarios with deliberate breaks

`data/scenarios/<name>/` holds invented scenarios. Each has input files and an `expect.toml` stating what
should happen. Scenarios include: `basic-intake`, `hostile-text`, `empty-intake`, `duplicate-intake`,
`stale-decision`, `missing-reason`, `over-cap`, `unknown-kind`, `duplicate-id`, `model-content`,
`missing-action`, `unknown-effect`, `unknown-gate`, `destructive-auto`, `superseded-record`, `memory-scope`,
`tool-no-pointer`, `no-stop-condition`.

### 13.5 Bounds

Text cap: 1000 characters. List cap: 100 entries. Files per add: 100. Gap notes per record: 20. Body file
cap: 100,000 bytes. MCP text cap: 60,000 characters. MCP message cap: 1,000,000 bytes. MCP rate: 600 calls
per minute.

### 13.6 Temp-folder hygiene

Tests create temporary data folders, run commands, check results, and remove the folder. No test leaves files
behind. No test reads from or writes to the user's home folder.

## 14. Risks

- **Permission sprawl.** Action records accumulate. Without periodic review, an agent may hold permissions it
  no longer needs. Mitigation: `loadout gaps` and a review cycle.
- **Model-drafted content.** A model may write a plausible but wrong action permission. Mitigation: `drafted`
  is a lead, never advice; person gate.
- **Stale references.** HUNT, CLEAR and HARDEN plans change; LOADOUT's references name IDs. Mitigation:
  catalogue snapshots, staleness notes.
- **Private overlay drift.** The private overlay holds environment-specific bindings. Mitigation: kept
  outside every repository, as the family convention requires.
- **Gate bypass.** If CASE enforces gates from action records, a malformed or missing gate field could let an
  agent act without approval. Mitigation: unknown gate is `two-person`, unknown effect is `destructive`,
  missing action record is `manual`.
- **Single point of truth.** If LOADOUT is wrong, every library that references it is wrong. Mitigation:
  review records, hash-named confirmations.
- **Scope creep into CASE.** CASE hosts and runs loops; LOADOUT supplies records. Mitigation: LOADOUT never
  runs anything.

## 15. Deferred

- Authenticated decision records (the host's work; until then, decisions are `stated`).
- Automatic staleness detection.
- A web interface.
- Integration with CASE's publish gate.
- A scheduled review agent.
- Outcome records (`loadout-outcome/1`).
- Text search (`loadout find`).
- Domain-knowledge body files beyond the seed.
- Utility records beyond the seed.
- Tool descriptions beyond the seed.
- Fetching a library's catalogue: these slices only read snapshot files a person or the host supplies.

## Family rulings that hold here

These were settled while the sibling libraries were built and reconciled. They hold in this design wherever it is silent,
and they override it where it says otherwise.

1. **One hash rule.** A record's `content_hash` is the SHA-256 of the canonical JSON (keys sorted, separators `,` and `:`,
   UTF-8, no floating-point number) of every key the record's schema defines EXCEPT `content_hash`. A decision binds to the
   SHA-256 of the canonical JSON of every key the schema defines, `content_hash` included. A key the schema does not
   define changes neither hash and is reported as a note. No other definition is accepted by the checker.
2. **One-line text.** Before a text is stored: NFKC, format characters removed, white space (tab and newline included)
   folded to one space, other control characters removed, stripped, cut at its cap with a note. A stored one-line text that
   holds a tab, a newline, a control or a format character is a hard problem. A body file is multi-line: it is checked for
   size, encoding, its hash, and control or format characters other than newline.
3. **A text that imitates the placeholder** `[withheld: ...]` is itself withheld as `obscured`.
4. **A reference to a record that is not stored is a gap,** stated with exact wording, and the record is still stored. Only a
   cycle (in `replaces` or any parent chain) and a decision naming a record that is not stored are hard problems.
5. **An unknown word of a vocabulary is kept with the stated default and a note.** It is never a hard problem and never a
   refusal. A missing optional key reads as its default with no note.
6. **Gap notes and defaults are stored** on the record as optional `gap_notes` and `defaults` lists, so a reader of the
   record sees why something is unchecked or defaulted. Absent reads as empty.
7. **Nothing reads a clock.** A writing command takes `--date`; a read that judges dates takes `--as-of`; without `--as-of`
   nothing is judged against a date and the answer says so in `notes`.
8. **Without `--data` a writing command is a dry run** over the shipped invented examples: it prints what it would store and
   writes nothing. With `--data` the folder must already exist.
9. **Every write is checked before it is kept.** The independent checker runs over the folder as it would be; a hard problem
   the write would add refuses it (exit 1, the reasons shown, nothing written). A folder that is already damaged can still
   be written to. Records are written once, atomically, and never overwritten.
10. **Exit codes of a read.** 0 when whole; 3 when something is left out, cut, stale or the folder is damaged; a list of
    gaps alone is exit 0. A person's bad argument is exit 2. A cut note makes the answer `cut: true` and is counted.
11. **A stated decision is always shown with the word "stated"** and the sentence that it is a claim written in a file. A
    winning decision is the non-stale one with the later `date`, then the higher DEC number.
12. **The shipped examples are made by running the library** and compared byte for byte in a test; the scenarios' deliberate
    breaks are refused by the independent checker, which is the oracle of the fuzz.
13. **Sample addresses are in the documentation ranges only,** in tests as much as in data.

## Questions for the owner

Each question states the default used unless told otherwise.

1. **Should `loadout add` accept a directory of TOML or JSON files as well as individual files?** Default:
   no, only individual files are accepted. A directory is an error (exit 2).
2. **Should the reference check on a record default to unchecked when no catalogue is supplied?** Default:
   yes, `references_checked` is `false` and a `defaults` row says why.
3. **Should `loadout gaps` list records past their review date, lapsed authorities, or both?** Default: both.
4. **Should the MCP server support a `loadout_add` tool?** Default: no. Add is a CLI-only command because it
   writes records and a person should be at the keyboard.
5. **Should `loadout approve` and `loadout reject` be idempotent?** Default: yes. Approving an already-
   approved record exits 0 with a note; rejecting an already-rejected record exits 0 with a note.
6. **Should the `kind` field be settable after intake?** Default: no, it is set at intake. Changing it
   requires writing a new record, which is a person's action outside LOADOUT's commands.
7. **Should `loadout kit` include records with no decision?** Default: yes, all records are included; those
   without a winning approve decision are labelled `draft`.
8. **Should a loop step that names both an action and an SOP resolve both?** Default: yes, each is resolved
   independently.
9. **Should `loadout action_effect` work for non-action kinds?** Default: yes, it returns the effect for any
   record that has an `action_effect` field; for others it returns `read-only` with a note.
