# LOADOUT: notes from the build

## Design points settled while building

Where the design is silent, contradicts itself or cannot be built as written, the cautious reading was built, and each such point
is listed here. The family rulings at the end of `docs/design.md` were applied wherever they speak (one hash rule, one-line text,
the placeholder, gaps and defaults stored on the record, nothing reads a clock, a dry run without `--data`, every write checked
before it is kept, the exit codes of a read, "stated", examples made by running the library, documentation ranges only). The rulings
of the sibling libraries LEARN and ASQ (the one-line reading, `cut:` notes counted in `data.more`, the snapshot rule) were reused.

1. **Without `--data`** `add`, `approve` and `reject` write nothing and say what they would do (`written: false`); the shipped
   invented examples are read. With `--data` the folder must already exist (exit 2 if not).
2. **Two hashes (family ruling 1).** `content_hash` is the SHA-256 of the canonical JSON of every key the schema defines except
   `content_hash`; a decision's `target_sha256` is the same over every key INCLUDING `content_hash` (design K05 says only "the
   record's canonical JSON"). `loadout hash ID` prints both (`content_hash`, `sha256`). A key the schema does not define changes
   neither hash and is reported as a note; a float in a stored record cannot be hashed and the file is left out.
3. **One winning decision.** Design 6.1 says "some decision approves" for `approved-stated` and "every decision rejects" for
   `rejected-stated`, which contradicts ruling 11 and leaves two decisions in conflict undecided. Built: the winner is the non-stale
   decision with the later `date`, then the higher DEC number, and its word gives the state. A decision on a superseded record has
   the standing `superseded`; one naming a record that is not stored is an `orphan`; an unknown word is `unrecognised`.
4. **Two ways to be superseded, and the form of `replaces`.** A version is superseded when a higher version of its ID is stored
   (K43) and when another record names it in `replaces` (design 6.1). `replaces` is `<id>@<version>` (that version) or `<id>` (every
   version of that ID, except itself and later ones). A cycle in `replaces` is a hard problem: `add` refuses the record that would
   close one; a hand-made cycle is tolerated on a read (both records are superseded, with a note).
5. **A version that is not stated is 1** (defaults row `version: 1 (default)`); the same `<id>@<version>` again is not stored (a
   record is written once) and is named in the answer. If every readable file is of that kind the answer is exit 1 (design 8.1: a
   duplicate ID is refused); if some were stored it is exit 3. `version` must be a whole number from 1 to 999999, anything else is
   read as 1.
6. **The kind and the ID of a hand-in.** A kind that is absent is taken from the ID's prefix, else `unknown` (note `kind not stated,
   kept as unknown`; an unknown word: `kind not in the known list, kept as unknown`). An ID that is not `<prefix>.<slug>` for its
   kind is made from the rest of what it says, else from the title, else `unnamed-` and 12 hex digits of a hash of the hand-in, so the
   same hand-in is always the same ID (note `id not of the form ... read as X`). An unknown kind has the prefix `unknown.`.
7. **`add --date` is required** (family ruling 7): it is the `created` of a record that does not state a valid one (defaults row).
8. **The exits of `add`.** Some files readable, some not, or a record refused as a duplicate or a cycle: exit 3, each named. None
   readable: exit 2. Readable files all refused: exit 1. A cut: exit 3. A gap note on a stored record is content, not
   incompleteness (exit 0).
9. **A decision file given to `add` (settled by R11)** (design 2.3 names `loadout-decision/1` as a readable schema) is stored as the next
   `DEC-NNNN` only when it names a stored (or just staged) record version and its exact hash, says approve or reject, names who and a
   date, and gives a reason for a reject; otherwise it is left out with the reason, exit 3. Its own `id` is not used.
10. **Two optional fields the design used but did not define (settled by R1: now in its field tables):** `review_date` (every kind) and `valid_until` (action, the end of the
    authority). With `--as-of` a record past its `review_date` carries the flag `review-due` and an action past `valid_until`
    `lapsed`, beside the state, never replacing it, and the kit and `gaps` say so in new wordings (`<id> is due for review
    (review_date D)`, `action <id> has a lapsed authority (valid_until D)`). Without `--as-of` nothing is judged and the answer says
    so. A lapsed authority changes no gate or mode.
11. **Exit 3 for gaps.** Design 4.4 says a gap makes a kit exit 3; ruling 10 says a list of gaps alone is exit 0. Built: `gaps` is
    exit 0. A kit is exit 3 only when it is incomplete: it names a record that is not stored, a reference is not found or is
    stale, a cut, a damaged data folder or an overlay note. A draft, a tool with no `points_at`, a missing stop condition or an empty
    memory scope are gaps in the kit and not exit 3.
12. **A step that names no action** (only an SOP or an item, or nothing) has no stated effect: it is read as `destructive`, its
    effective gate is `two-person` (or the strictest of the step's and the overlay's) and its mode `manual`, with the gap
    `step <name> names no action`. (Design 3.1 allows a step with only an SOP; 4.3 reads the unknown as the strictest.)
13. **An action a role's loop uses that the role does not name** is the gap `role <role> does not name action <id> used by step <name>
    of loop <loop>` (new wording); the kit's `actions` hold only the actions the role names. It changes no gate or mode.
14. **Memories in a kit.** Design 3.2 gathers the memories the role names whose scope matches; 3.3 says "included only when its scope
    includes the role or a loop". Built: every live memory whose scope names the role or a loop of the kit is carried (so a private
    memory scoped to a role needs no edit of the role), and a memory the role names whose scope does not match is the gap `role <role>
    names memory <id> but its scope does not include the role or a loop of the kit` (new wording) and is not carried; an empty scope is
    `memory <id> names no scope` and is not carried.
15. **The order of a kit (design 7.2)** is read as: the sections in the order of the role record's lists (loops, SOPs, actions,
    skills, tools, knowledge, memories), each section sorted by ID. Persona records whose `role` is the role are carried too
    (`personas`; design 1.14's field list has none).
16. **Every unapproved record is labelled `draft`** (`label`), and for every kind the gap is `<kind> <id> is not approved-stated
    (state: <state>)` (the table names the action only). A rejected record is served, with its state.
17. **The kit is printed as `loadout-kit/1` itself**, not inside `library-answer/1`; it carries `library`, `version`, `private`,
    `notes`, `cut` and `complete`. A step is `{name, action, sop, item, inputs, outputs, waits_for, stop_condition, own_gate,
    action_gate, action_effect, action_state, effective_gate, requested_mode, effective_mode, action_found}`. A step with no action
    record shows `action_effect: destructive` (read as), never null.
18. **Reference checks (settled by R2)** keep one row per reference in `reference_checks` (`ref`, `checked`, `catalogue`, `item_sha256`, `reason`),
    as ASQ does, not the three single fields of design 2.7: a record may hold several. References are a loop step's `item`, an SOP
    step's `references`, a tool's `points_at`, an objective's `goals_ref` and an action's `authority` when it is of the form
    `<token>:<id>`. A `scripts:` pointer with no `@version` is the gap `tool points_at names no version`.
19. **An unknown `memory_kind`** is kept as written (design 1.12) with a note; every other unknown word is replaced by its cautious
    default (family ruling 5): effect `destructive`, gate `two-person`, mode `manual`, reversible `unknown`, a step gate
    `two-person`.
20. **`action_effect` of a record with no effect** (a persona, a role) answers `destructive` with a note (design Q9's default says
    `read-only`; "unknown is destructive" wins). A decision is refused (exit 2).
21. **`list` and `get`.** Rows carry `id` = `<id>@<version>` (each version is a record; the catalogue's item IDs are the same),
    `get` takes `<id>` (the highest version) or `<id>@<version>`. `--status` takes a state word or a trust word; `--kind decision` lists
    decisions. `loadout_find` is `list` with a query: every word must be part of the ID, kind, title or any text or list of the record.
22. **`approve` and `reject` are not written twice** (design Q5): the same word as the winning decision is exit 0 with a note and
    nothing is written. A superseded version, a private record and a decision ID are refused. A decision dated before the winner is
    written and counts for nothing (said in the answer).
23. **The danger screen is a Python module** (`loadoutlib/danger.py`, as in the sibling libraries), not `rules/danger.toml`; the
    classes and their order are the design's. Its pinned vocabulary is the library's own words and wordings, never withheld.
24. **The body of a knowledge note** is read beside the hand-in (a plain file name only, no folder), cut at 100,000 bytes, with control
    and format characters removed (a tab becomes a space, CRLF a newline), stored as `<id>@<version>-body.md` with its SHA-256 in the
    record. It is served only by `get` (`--section body`), screened line by line, and not at all where the file does not match its
    hash.
25. **Trust.** `skeleton` is a record with no title and no text, list or step of its own; every other is `drafted`; nothing is above
    that. Catalogue items for actions and tools carry their own (cautiously read) `action_effect`, every other item `read-only`.
26. **An empty or non-table TOML or JSON** is unreadable (not a table); an empty TOML file is a table with no key and is kept as an
    unknown record. A `schema` that is absent is read as `loadout-record/1`.
27. **Cuts are counted** as design 2.6: `cut: N steps not stored`, `cut: N actions not stored` (the list's own name), `cut: N tags not
    stored`, `cut: N files not processed`, and `cut: N gap notes not stored` for the notes beyond 20; each makes the answer
    `cut: true` and counts in `data.more`.
28. **The overlay** (design 10 is brief): `roles.toml`, `gates.toml` with `[gates]` (an action ID and a gate word) and `[modes]` (a
    loop or action ID and a mode word), `records/` and `catalogues/`. A gate word that is not a gate is read as `two-person`, a mode
    that is not a mode as `manual`. A private record whose ID the data folder holds is not used, one never supersedes anything
    (`replaces` is ignored), and it has no decision (so it is always a draft; `approve` refuses it).
29. **Scenarios** are `data/scenarios/<name>/scenario.toml` with steps (as in the sibling libraries), not `expect.toml`; nine are
    shipped, the names of design 13.4 that this library can show without an independent checker among them.
30. **The independent checker** is `loadoutlib/lint.py`; `loadoutlib/checkhook.py` runs it once per real write over the folder as it
    would be (and a second time only to tell a problem the folder already had from one the write brings): R15.
31. **`describe`'s `action_effect` vocabulary** lists `read-only` and `changes` for the commands (a command writes only its own
    records); `vocab.action_effects` lists the three words of an action.

# LOADOUT: notes on the independent checker

The checker is `loadoutlib/lint.py`. It was written from `docs/design.md` (its family rulings override the rest),
`docs/decisions.md` (which overrides both) and `docs/outline.md` alone. It imports the standard library only, shares no code
with the library and states the hash rule, the one-line fold, the IDs, the derived states and both caution tables again.

## Checker: invariants and how each is checked

Where: **R** = over the stored records and decisions (`check_folder`, `derive_states`); **A** = over one `library-answer/1`
(`check_answer`); **K** = over one `loadout-kit/1` (`check_kit`, with `derive_kit` as the oracle); **N** = not checkable by this
checker. A problem line starts with the K-number it concerns, or `FILE`, `SCHEMA`, `REF`, `CYCLE`, `KIT`, `NAME`; a note with
`NOTE`, `GAP` or a K-number.

| K | Where | How, or why not |
|---|---|---|
| K01 | R | the ID is matched against `<prefix>.<slug>` (prefix one of the twelve, slug `[a-z0-9][a-z0-9-]{0,59}`) and the prefix against the kind. A kind that is not in the list (`unknown`) may carry any of the twelve prefixes. |
| K02 | R | `content_hash` is recomputed by family ruling 1 (every key the schema defines but `content_hash`); a float anywhere is refused at reading. The older "excluding `taken`" wording is not used: a key the schema does not define is a note. |
| K03 | R | a `state`, `trust_status`, `status`, `effective_gate` or `effective_mode` key at any depth of a record or decision is a hard problem (R14). |
| K04 | A, K | a state shown beside an `id` (with `@version`, a `version` key, or else the live version) must equal the derived one; in a kit every entry's `state` must equal it. |
| K05 | R, A | a decision whose `target_sha256` is not the binding hash of its record version is a stale NOTE (never a problem); a decision shown in an answer with a stale hash needs a note that says `stale`. |
| K06 | A, K | a state shown as `approved-stated` or `rejected-stated`, or a decision shown, needs a note with the word `stated` and a note saying it is a claim written in a file (ruling 11); the words `approved` and `rejected` as a state are refused. |
| K07 | R | the command line is not checkable; a stored decision without `by` or `date` is a hard problem. |
| K08 | R, A | a decision word `approved` or `rejected` is refused; an answer showing trust `reviewed` or `tested`, or a trust word outside the four, is refused. |
| K09 | N | intake behaviour: the checker sees only what was stored, not what was refused. |
| K10 | N | intake exit codes are not visible in a folder. |
| K11 | R | gap notes are single lines of at most 1000 characters, at most 20 of them. |
| K12 | R, A, K | stored text is one folded line under its cap (a text over its cap is hard; one not folded is a note); a kit's knowledge entry holds title and hash only. |
| K13 | A, R | a `[withheld: x]` placeholder must name one of the seven classes, and the notes must say text was withheld; a stored text that imitates the placeholder is a note (ruling 3). The danger screen itself (`rules/danger.toml`) is not read. |
| K14 | A, K | a traceback in the output is refused. The exit of a crash is not checkable. |
| K15 | A, K | the sources of non-determinism that show in text (path, host, user, clock time) are refused; byte-for-byte repetition is tested by running twice, not by the checker. |
| K16 | R, A | `created`, a decision's `date`, a knowledge or memory `date` must be real `YYYY-MM-DD` dates; `as_of` and the dates of an answer likewise. Argument parsing is not checkable. |
| K17 | N | `describe` reading no folder is behaviour, not content. |
| K18 | N | the MCP surface is not in the folder. |
| K19 | K | `check_kit(..., overlay_gates=)` refuses a gate weaker than the strictest of action, step and overlay. |
| K20 | R | a stale decision is only ever a note. |
| K21 | N | exit codes of `catalogue` are not checkable. |
| K22 | A | the eight envelope keys, their types, `library` equal to `loadout`, `data` with ok true, `error` with ok false. |
| K23 | A | an answer with ok false holds `error` with a `code` and a `message`; that the code is `unknown-id` for an unknown ID needs the command, which is not known to the checker. |
| K24 | A | `cut: true` needs `data.more` as an integer of at least 1. |
| K25 | N | about the library's modules (a source scan); the checker's own imports are asserted by `tests/test_lint_independent.py`. |
| K26 | R | a defaults row must be one of the design's wordings and agree with the record; an absent field with a stated default needs its row; an empty or absent field needs the gap note of design 2.4 and a gap note must not say what the record does not show. All notes. |
| K27 | R, A | a control or format character (tab and newline included) in a stored one-line text, a body file (other than newline), or an answer text is a problem. |
| K28 | A, K, R | no absolute machine path, home or temporary folder, host name, user name or clock time in an output; a `body_file` is a plain file name. |
| K29 | R | a cycle of `replaces` across IDs is a problem; the version chain is read from versions and file names. That the library never edits a record is not checkable from the content. |
| K30 | A | `cut: false` with `data.more` above zero, or with a `cut:` note, is refused. |
| K31 | R | the ID and version in a record equal those in its file name; no two files hold one (ID, version); versions are integers of at least 1. |
| K32 | R | `content_hash` and `body_sha256` recompute from the stored bytes; a body that is missing, too large, not UTF-8 or holding control characters is refused. |
| K33 | R | a `reference_checks` row with `checked: true` needs a `catalogue` object and an `item_sha256` (R2); with a supplied snapshot of the same content, an item hash that differs is a problem. |
| K34 | R | an unchecked row with a `catalogue` object needs a `reason`, a gap note or a defaults row; `item_sha256` must then be null. |
| K35 | R, A | with a snapshot, a checked item that moved or went is a stale NOTE; in an answer (given the snapshots of the read) a checked record shown `fresh` or without saying its staleness is not known, when no snapshot was supplied, is refused (R18). |
| K36 | N | the record has no `suggested` field, so a model's content cannot be told from a person's. |
| K37 | N | what a command writes is not visible in a folder. |
| K38 | K | a gate (step or action) weaker than derived is refused; derived is the strictest of action, step and overlay, an unknown word read as `two-person`. |
| K39 | K | a destructive action's step shown more automatic than `manual` is refused. |
| K40 | K | a step whose action record is not stored, shown other than `manual` and `two-person`, is refused. |
| K41 | R, K | a memory or persona holding a gate, authority, action or similar key is refused; the kit may hold nothing the role's records (the role's own lists and its skills' tools and knowledge, shown with `via_skills`) do not grant; a memory in the kit must have the role or one of its loops in its scope. |
| K42 | N | `template` reading no folder is behaviour. |
| K43 | R, A, K | the highest version of an ID is live and earlier ones are `superseded`, derived by `derive_states`; shown states are compared (K04). |
| K44 | K | a loop's shown mode more automatic than its stored request, or a step mode above the derived one, is refused. |
| K45 | R, K | an unknown `action_effect` word is a note, read as `destructive`; a kit action or tool shown less severe than derived is refused. |
| K46 | R, K | an unknown gate word is a note, read as `two-person`; a kit gate that is not a gate word is refused. |
| K47 | R, K | an unknown automation mode is a note, read as `manual`; a kit mode that is not a mode word is refused. |
| K48 | R, K | a tool's `points_at` must start `scripts:` and no tool text may look like a command line (heuristic below); a kit tool entry holds a pointer, no `command`-like key. Running a loop or holding a credential is not checkable. |

The command-line heuristic (kept narrow, applied to the `title`, `interface`, `prerequisites` and `points_at` of a tool and to
a kit's tool entries): a shell program from a short list (`sudo curl wget bash sh zsh python pwsh ssh nc rm chmod chown pip npm git
docker kubectl`) followed by an argument at the start of the text or after `; & | ( `` ` `` or `$(`; a long option (` --name`); a
prompt sign (`$ `, `# `, `> ` then text); a pipe into a shell; command substitution, backticks, `&&` or `||`.

## Checker: design points

Each place the design is silent or contradicts itself, and the reading taken. A problem is raised only where the design or a
family ruling clearly says so; otherwise the reading yields a note.

1. **Hash.** K02 says "excluding `content_hash` and `taken`"; family ruling 1 overrides it: every key the schema defines except
   `content_hash`. A decision binds to every defined key with `content_hash`. The defined keys of a record are the common ones,
   the kind's own and `references_checked`, `catalogue`, `item_sha256` (design 2.7 puts them on records that carry references;
   they are accepted on any kind). Other keys are a note.
2. **Missing versus mistyped.** The design keeps a record with a missing field and a gap note or defaults row (2.3, 2.4). A missing
   field is therefore a NOTE (the expected gap note or defaults row is named); a field of the wrong type or a list over its cap is a
   hard problem, as the field tables state types and caps. The common fields `schema`, `id`, `kind`, `version`, `created`,
   `content_hash` are required: absent is hard.
3. **Layout.** `records/<id>@<version>.json`, body `records/<id>@<version>-body.md`, `decisions/DEC-NNNN.json`. A `.json` file
   that does not fit its folder's name pattern is hard (the ID and version live in the name); other files are a note. A folder with
   neither subfolder is a note, a folder that is not there is unreadable (exit 2).
4. **Superseded.** (Settled by R4: `replaces` is `<id>@<version>` or `<id>`.) Design 1.15 (versions) and 6.1 (`replaces`) are read together: a version below the highest of its ID is
   superseded, and every version of an ID named in `replaces` by a record of another ID is superseded. A record whose `replaces`
   is its own ID is a version chain, not a replacement (version 1 doing so is a note). Cycles across IDs are hard (ruling 4).
   `replaces` names an ID, not `id@version`; another shape is a note.
5. **Winning decision.** 6.1 says "some decision has a winning decision of approve" and "every decision has a winning decision
   of reject". There is one winner per record version (later `date`, then higher DEC number, ruling 11), so the winner decides:
   approve gives `approved-stated`, reject `rejected-stated`, none `draft`. A decision binds ONE stored version
   (`target` + `target_version`) and the binding hash of that stored version; one that names a version not stored is hard (ruling
   4); one that does not match is a stale note. A decision word other than `approve` or `reject` is a note and counts for nothing,
   except `approved` and `rejected`, which are reserved (K08) and hard. An approval whose reason is neither null nor a non-blank string (a reason on an approval is allowed, 2026-12-11), a rejection without one, a
   blank `by` and a bad `date` are hard (1.13). DEC numbers with a gap are a note (design says "sequential", not why).
6. **`reversible`.** Settled by R9: `true`, `false`, `unknown`; the checker notes any other word.
7. **Unknown kind.** Intake keeps it as `unknown` with the gap note `kind not in the known list, kept as unknown`. `unknown` with
   that note is quiet; `unknown` without it, or any other word, is a note; no kind-specific field is checked.
8. **Step without an action.** The tables give no row for it. Its mode is the loop's (read cautiously: unknown is `manual`) and its
   gate the strictest of its own and the overlay's. A step's own gate that is null or absent counts as `none`.
9. **Overlay gates.** `overlay_gates` is a dict whose keys are an action ID, a loop ID, `<loop id>/<step name>` or `*`, each a gate
   word (an unknown word is read as `two-person`). The overlay can only raise a gate. No overlay mode constraint is modelled (the
   design names none beyond "added caution").
10. **Kit contents.** 7.1 says each section holds what "the role names", 3.2 that skills bring their tools and knowledge, 3.3 that
    a memory is included only when its scope names the role or a loop of the role, 7.2 that items are "in the order they appear
    in the role record's lists" yet "sorted by ID". Reading taken: each section is sorted by ID; actions are those the role names
    plus those its (kept) loops' steps name; tools and knowledge are those the role itself names (a skill's are not expanded, but
    `check_kit` accepts them as granted); memories are those the role names whose scope includes the role or one of its loops; with
    `--loop` only that loop is carried (it must be one the role names, else unknown). A role that is not a stored role, or a loop
    the role does not name, is `UnknownId` (exit 2 of the command). A wrong order in a checked kit is a problem only as `KIT`.
11. **Kit gaps.** Only the fourteen wordings of 7.1 are derived. `names no item of the <token> catalogue` is given without a
    subject, as the table has it, so two such gaps collapse into one line (the count variant is
    `names <N> items of the <token> catalogue: a person must choose`). A step that names an action not stored gives the step gap, the
    role-names gap if the role lists it, and `role <role> uses action <id> but no action record defines it` for any action a kept
    loop uses. 3.1's "references are not checked" note is not a gap: `derive_kit` lists the tokens without a snapshot under `unchecked`.
    Every action in the kit that is not `approved-stated` is a gap (a superseded or rejected one too).
12. **Gate and mode keys of a kit step.** The design gives no key names for a resolved step. `check_kit` reads the gate from
    `effective_gate` (else `gate`) and the mode from `effective_mode` (else `effective_automation_mode`, `mode`,
    `automation_mode`) and refuses a step that shows neither. A key the kit schema does not define is a problem (nothing may grant
    beyond the schema), except `notes`, `cut`, `as_of`, `private`, `unchecked`, `library`, `version`, `command`.
13. **K16 against K28.** K16 wants a UTC time `...Z`, K28 forbids any clock time in an output. The checker refuses any clock time
    in an answer or kit and checks only dates and arguments for K16.
14. **K06 wording.** Ruling 11 adds the sentence "a claim written in a file" to the word `stated`; both are required in the notes.
15. **K13 and the placeholder.** The danger screen's rules file is not read, so the checker cannot tell what should have been
    withheld; it checks the placeholder's class and that the notes say something was withheld.
16. **Tools.** `points_at` is `scripts:<id>@<version>` (the design says "with a version" and gives no syntax; `@` is taken from
    the `<id>@<version>` file naming). `scripts:<id>` without a version is a note; anything not starting `scripts:` is hard.
17. **References.** A `<token>:<id>` not found in a supplied snapshot, a role list entry, a step action or SOP, a `replaces`, a
    memory scope or a persona role that is not stored are `GAP` notes (ruling 4). A reference not shaped `<token>:<id>` is a note,
    as is an ID in the wrong list. `loadout:<id>` references resolve inside the folder. A checked record is compared with a snapshot
    through the references it holds to the catalogue's library: one reference gives a hash comparison (hard when the snapshot's
    content hash is the same, stale note otherwise), several only a presence check, because the design has one `item_sha256`.
18. **Cycles.** A loop naming itself (or any loop or SOP chain) through steps' `sop` and `loadout:` items is `CYCLE` (hard).
19. **Dates.** `as_of` only turns a date after it (a record's `created`, a decision's `date`) into a note; the design's
    `review_date` and `valid_until` have no field table, so `review-due` and `lapsed` are not derived; an answer showing them
    without `as_of` is refused.
20. **Body files.** A stored body over 100,000 bytes is hard (the cap truncates at intake); the file must be named as the storage
    table says (otherwise a note); a body named but not stored is hard; `body_sha256` null with a body, or a hash with none, is a note.
21. **Persona and memory.** "Never grants" is checked as the absence of keys named like a grant (`gate`, `authority`, `action(s)`,
    `grants`, `allows`, `permits`, `permission(s)`, `approves`); text content cannot be judged, so a memory that says "you may wipe"
    is data, and `check_kit` only ensures such text cannot add an action to the kit.
22. **Counts as notes.** Two steps of one record with one name, a step with a missing key, an unknown key, and a version chain with a
    gap are notes: the design is silent.

# LOADOUT: the reconciliation of the builder's points and the checker's

The two lists above were written apart. Set side by side (2026-12-08) they agree as follows; the rulings are in
`docs/decisions.md` ("Rulings of the reconciliation", R1 to R19) and the design is amended. B = a builder point, C = a checker point.

| Points | Outcome | Who was wrong |
|---|---|---|
| B2, C1, C20 (hash) | one rule, family ruling 1, over every defined key; a decision binds to the same keys with `content_hash`; the design's K02 text is replaced | the design (K02) |
| B3, C5 (winning decision) | the winner (later `date`, then higher DEC number) among the decisions bound to the exact hash gives the state | the design (6.1 wording) |
| B4, C4 (superseded, `replaces`) | R4: by a higher version and by `replaces` in either form | the design and the checker |
| B5, C22 (version, duplicates) | a version not stated is 1 with its row (R5); a gap in the versions is a note | the checker (row), the design (silent) |
| B6, C7 (unknown kind) | kept as `unknown` with the prefix `unknown.` (R3) | the checker |
| B9 (a decision file) | R11 | the design (silent) |
| B10, C19 (`review_date`, `valid_until`) | R1: schema keys; `review-due` and `lapsed` are derived with `--as-of` | the checker and the design |
| B11 (exit 3) | a gap alone is exit 0; a kit exits 3 when incomplete | the design (4.4) |
| B12, C8 (a step with no action) | R6 | the checker |
| B13 (an action the role does not name) | R10, a gap; the kit's actions are the role's | the checker |
| B14, C10 (memories) | R10: design 7.1 | the checker |
| B15, C10 (order, personas) | sorted by ID in every section; personas are a section (R8) | the design (7.2) |
| B16, C11 (the unapproved gap) | R10: every kind | the design (the table named actions only) |
| B17, C12 (kit keys) | R8: one set of names, the library's | the checker |
| B18, C1 (reference rows) | R2 | the design and the checker |
| B19, B20, C6 (unknown words) | an unknown word is kept with the cautious default and a note; `reversible` is R9 | the design (vocabulary), the library (words) |
| B26 to B27 (empty files, cuts) | agree: counted `cut:` notes; an empty table is unreadable | none |
| B28, C9 (overlay) | R12; the overlay's gates only raise; no mode constraint is modelled by the checker, only stricter modes pass | the design (silent) |
| B29 (scenarios) | scenarios are TOML steps with `breaks` refused by the checker | the design (13.4 said `expect.toml`) |
| B30 (the checker's hook) | wired: `loadoutlib/checkhook.py` calls `lint.check_folder` with the folder as it would be (R15) | the builder's stand-in |
| B31 (`describe` vocabulary) | agree | none |
| C13 (K16, K28) | R13 | the design (K16) |
| C14 (K06 wording) | both sentences are required: `stated` and `a claim written in a file` | none |
| C15 (K13) | the screen's rules are not read by the checker; only the placeholder and the note | none |
| C16 (tools) | `points_at` is `scripts:<id>@<version>`; without a version it is a note | none |
| C17, C18 (references, cycles) | a reference to a record that is not stored is a gap, never a problem; a cycle is hard | none |
| C21 (persona, memory) | a grant-named key is a problem in a record and in a kit entry | none |
| B1, B7, B8, B21 to B25 | builder points of intake and reading the checker cannot see (dry run, `--date`, exits, `list` and `get`, the screen, bodies, trust) | none |

Other disagreements found by running the checker over everything the library prints: the answer's `text` holds line feeds (R17); a
kit lists a gap withheld by the screen once (R10); a decider's name that is also a design word is not a leak (the checker's NAME rule
skips words of the design and words a record holds); the checker takes the snapshots of a read (R18).

## Loop steps the hub reads

One loop format exists: `loadout-record/1`, kind `loop`, and LOADOUT is its home. The hub (HUB, docs/slice-2.md section 3) reads
that record and no second one; its nine step keys are LOADOUT's too: `id`, `phase`, `hand_in`, `arguments`, `argument_files`, `doer`,
`needs_back`, `ask`, `next`, beside LOADOUT's own (`name`, `action`, `sop`, `item`, `inputs`, `outputs`, `waits_for`,
`stop_condition`, `gate`). Value shapes are in docs/design.md 1.2 and in `loadout describe` (`vocab.loop_step_keys`, `phases`,
`hand_in_forms`, `doer_shapes`, `needs_back`, `ask`). Every key is optional and kept as given by `add`, `get`, `list`,
`catalogue --json` and `kit`; a step without them is stored and hashed exactly as before.

What the checker does with them:

| Odd thing | Reading |
|---|---|
| a key of the wrong type, a `doer` that is not `{role, shape}`, an `ask` that is not a table of `true` | a problem (the write is refused) |
| an `arguments` entry that looks like a path or holds a shell character (`/ \ ~ .. ; | & $ ` < > ( ) { } [ ] * ? ! " '` or a drive letter) | a problem, `ARGS`: a loop file never names a command or a path |
| an `argument_files` that is not a table of at most 10 option names, each with one rule text; an option that is not `--` and a plain token (letters, digits, `-`) | a problem (`ARGS` for the option name) |
| a `phase` that is no module token; a `hand_in` rule of no known form; a `needs_back` word not known | a note, kept as written; the note says a hub will refuse to run a loop holding it |
| an `arguments` entry or an `argument_files` option that the runner supplies itself (`--case`, `--made-at`, `--out`, `--context`, `--json`, `--ask`, `--help`, `-h`); an `argument_files` option also in `arguments`; an `argument_files` rule of no known form, or one that cannot name one file (`records:*`, `catalogues:*`, `ledger:blank`) | a note, with the same words |
| a `next` naming no step of the loop (a step is its `id`, else its `name`) | a note, which says a hub will refuse to run the loop |
| two steps with one `id` | a note |
| a `doer.role` that names no stored role record (`role.x`, or the bare slug `x`) | a gap, never a refusal; the kit says so and is served incomplete (exit 3) |
| a `doer.shape` that is not known | read as `person`, with a gap note (`add` stores `person`) that says a hub will refuse the shape as given |
| an `ask` token other than `path`, or `path` on a step that is not `plans` | a note, with the same words |

A doer is a request. The kit shows each step's `doer` as `{role, shape, role_found}` and says plainly that the shape is a request to
whoever runs the loop, that LOADOUT starts nothing, and that a doer role never grants an action, an authority or a gate (the rule
for a memory or a persona): the step's effective gate and mode come from its action as before.

A bare long option in `arguments` (`--period`) is shown as it is: by itself it names no command, and the danger screen would
otherwise withhold every such argument as command-shaped. Any other text of an argument is screened as any text is.

Tolerant library, strict runner. LOADOUT keeps what it cannot vouch for (an unknown `phase`, `hand_in` rule, `needs_back` word or
`doer.shape`, a runner-owned option, an `ask` that is not `path` on a `plans` step) and notes it, so a loop file is never lost; each
such note ends "a hub will refuse to run a loop holding it". `loadout check` gains no new problem from this, and `loadout kit` for a
loop with such a step lists it as a gap, "step S of loop L: a hub will refuse this step: <why>" (a gap, not an incomplete kit:
exit 0 unless another gap makes it incomplete). The hub is the strict one: it refuses the whole loop before it runs anything.

`argument_files` is a table `{"--supersede": "latest:plans"}`: an option that must name a file of the case, with the one `hand_in`
rule that says which. LOADOUT keeps it, shows it (`get`, `kit`) and checks the form; resolving the rule is the hub's.

Two lists are copies, because LOADOUT must work with no sibling beside it. The module tokens (`model.PHASES`, `lint.PHASE_TOKENS`)
are copied from HUB's `hublib/data/registry.toml`, which is the source: where HUB is beside this repository,
`tests/test_loop_keys.py` compares the copies with the registry's tokens, and otherwise it skips with a printed reason. The
runner-owned options (`model.RUNNER_OWNED`, `lint.RUNNER_OWNED`) are copied from `RUNNER_OWNED` of HUB's `hublib/loop.py` and are
compared the same way.

Where the hub's reader and LOADOUT differ: the hub refuses what LOADOUT keeps with a note (an unknown `phase`, a `hand_in` rule, a
`needs_back` word, a `doer.shape`, a `next` that names no step) and the hub also refuses an argument that names a runner-owned
flag (`--case`, `--out`, ...); LOADOUT now notes that last one too. A loop LOADOUT accepts with notes may still be refused by the
hub, and the notes say so, a `next` that names no step included. The hub requires `id` and `phase` on every step; LOADOUT does not (a step may be only LOADOUT's own keys).

## Loop tables the hub reads

Beside the step keys, a loop record may hold two optional tables that the hub reads (HUB docs/orient.md sections 2 and 5): `[orient]`
and `[[rule]]`. Both are stored only where given, in the record as `orient` (a table) and `rule` (a list of tables), and both are
among the keys the content hash covers; a loop with neither is read, stored, hashed, checked and printed exactly as before (the
shipped loops other than `loop.hub-weekly-plan` are unchanged, byte for byte). Both are hostile data like any text of a record.

| Odd thing | Reading |
|---|---|
| `orient` that is not a table; `ask_at` or `tell_at` that is not a whole number of 1 or more (0, a negative number, a text, a boolean, a fraction) | a problem (the write is refused) |
| `ask_at` greater than `tell_at` when both are given | a problem: a finding asked at rank N or more important and told at M or more important makes asked the stricter, so `ask_at` must not exceed `tell_at` |
| an unknown key inside `orient` | kept (a text, a number or a boolean; at most 10 keys), and a note |
| a `rule` that is not a list of tables; a rule with no `text`, or a `text` that is not one printable line | a problem |
| a rule with no `checked_by`, or a `checked_by` that is not a token (lower case letters, digits, `.`, `_`, `-`, at most 60) | a problem; `nothing` is a token |
| an unknown key inside a rule | a note (the library leaves it out of the stored rule, with a gap note) |

The library is tolerant where it can be: it keeps a whole-number rank as given, drops a value it cannot keep (a fraction, a list) with
a gap note, and leaves it to the checker to say whether a kept rank is a rank. LOADOUT does not know which checks a hub has and does
not judge the name in `checked_by`. Where LOADOUT shows a loop record to a person (`get`, `kit`, printed or as data) a rule with
`checked_by = "nothing"` reads `advisory: checked by nothing`; a rule with a name reads `checked by <name>, as the loop states
(LOADOUT does not know that check)`. LOADOUT never calls a rule enforced: only a check of the hub that runs the loop can enforce one.
The kit carries the tables as `orient` and `rules` (each rule `{text, checked_by, status}`) in the loop's row, only where the loop has
them. `loadout describe` names the keys under `vocab.loop_tables`, and `loadout template loop` shows them.

A `next` that names no step of the loop is a note, as before, and its words now say what follows: "a hub will refuse to run a loop
holding it". `loop.hub-weekly-plan` is the shipped loop that carries both tables; HUB ships its own loop file and does not copy it.

## Groups, and what a group is not

A `group` record (design 1.17) names members, normally roles or personas, with a type that is an open word; `team`, `swarm`,
`graph`, `cell` and `rotation` are words in use, and a new word is kept, never refused, and listed by the catalogue. A group is not a
profile: many things called groups are really profiles, and a profile is a later design that LOADOUT does not make, so a group of one
member is only a note that it may be one.

| Odd thing | Reading |
|---|---|
| a member `ref` that names no record LOADOUT holds | a note, "not yet in this loadout" (a group may be written before its roles arrive) |
| a member `ref` that names a record that is neither a role nor a persona | a note that says which kind |
| the same `ref` twice | a problem: name it once and use `count` |
| a `lead` that is not one of the members | a problem |
| exactly one member, with count 1 | a note: a group of one member may be a profile rather than a group |
| a group with no purpose, no type or no members | a gap note, as for any record |
| a `count` that is no whole number of 1 or more, an entry that is no table or names no `ref` | the library reads the count as 1 or leaves the entry out, each with a gap note |
| a group holding a key that grants (`gate`, `actions`, `authority`, ...) | a problem (K41): a group grants nothing |

`loadout kit --group ID` prints `loadout-group-kit/1`: under each member's ref, the kit of the member where LOADOUT holds it (a role's
`loadout-kit/1`, a persona's text), else "not yet in this loadout". Every text is hostile data, as in every record. The library was
not given a version bump for this: it has none that changes (`0.1.0` is the release of every output), so no existing record or
output changed; the shipped examples gained two groups, `group.incident-desk` (a team of three roles, one of them the NICE work role
`role.nice-og-wrl-013`, held since "The NICE work roles" below) and `group.sweep-cell` (a swarm with a lead and counts).

A loop step's `doer` may also name a `group` (`doer = { role = "role.triage-analyst", shape = "curated-swarm", group = "group.sweep-cell" }`); `role` stays required and is the role that answers for the step. The reader keeps the key only where given. A group not held is a note ("not yet in this loadout"), a record of another kind is a problem, and a group on a step whose shape is `person` or `single-agent` is a note ("a group on a step done by one doer"). `loop.hub-weekly-plan` carries one on its swarm step.

## The NICE work roles

Many agents are profiles loaded with markdown files, so each of the 42 work roles of the NIST NICE Framework v2.2.0 is stored as a
`role` record and a `knowledge` record that holds the markdown. No kind was added: a `role` names its knowledge, and a `knowledge`
record holds a Markdown body (design 1.8). For `OG-WRL-013` they are `role.nice-og-wrl-013` (title, the NICE description as its
purpose, `framework_ref` "NICE 2.2.0 OG-WRL-013", `knowledge = ["know.nice-og-wrl-013"]`) and `know.nice-og-wrl-013`, whose body
(`records/know.nice-og-wrl-013@1-body.md`) starts "You work in the NICE Framework v2.2.0 role OG-WRL-013, ..." and lists the role's
tasks, knowledge and skills, one statement to a line. A work role names no action, loop, tool or memory, so it grants no authority
and no gate (its gap note says "role names no actions"); all 84 records were imported as drafts and the owner approved them as imported on 2026-12-11 (stated decisions, state `approved-stated`; a typed name proves nothing). Approving a role grants nothing: a role that names no action still grants none.
`loadout kit --role role.nice-og-wrl-013` lists the knowledge row, and `--bodies` prints the body under it (JSON: `body`, a list of
lines); without the flag no kit changes, as the body is on request.

Where it came from. `loadoutlib/data/reference/nice/v2-2-0_nf_components.json` is NIST's file, byte for byte (source, download date,
SHA-256 and the note that it is a work of the United States Government are in the README beside it). It is read by
`loadoutlib/nice.py` alone, with no network. The markdown is the text of the NICE skill files of the CASE workbench, without their
front matter (the record holds the id and title); the 42 were compared and are equal in substance and in bytes after that front matter.

How to regenerate. `python3 -m loadoutlib.nice DEST` writes, into a new or empty folder, three files per role (a role and a
knowledge JSON hand-in, and the `.md`); `loadout add` stores them like any hand-in. `python3 -m tests.make_examples --ship` does both
and replaces the shipped examples, which a test makes again and compares byte for byte: the same input gives the same bytes.
The shipped records are those, so a change of `nice.py` or of the file shows as a changed record.

To move to a newer NICE release. Put the new file beside the old one, name it with `--file` (or change `NICE_FILE` in `nice.py`), update
the pinned hash in `tests/test_nice.py` and the README, and ship again. A record is written once: the new roles are new versions
(`replaces` is not set by the generator), so decide with the data folder in hand whether old drafts are replaced. A role that
NICE drops is not deleted by anything here.

The group example `group.incident-desk` named `role.nice-og-wrl-013` before it was held; its kit now holds the role's kit, and
its `why` text was written before the role arrived and was shortened once it did.

## The personas from CASE

Many agents are profiles loaded with markdown, so the 14 personas of the CASE workbench (adversary, analyst, assistant, composer,
evaluator, loop-builder, orchestrator, osint-analyst, planner, proposer, publisher, reflector, researcher, reviewer) are held here
and CASE reads them from here.

How a persona holds its markdown. A role is what is done and a persona is how an agent speaks, so a persona gets no role of its own.
The `persona` kind gained one optional key, `knowledge`: a list of knowledge record IDs, as a role's, and a knowledge record
holds a Markdown body (design 1.8). It is held only where given, so a persona without it reads, hashes and prints as before (a
test compares the shipped `persona.calm-triager`, whose hash did not change). `persona.analyst` has the title "Analyst", as `text`
the first line of the markdown, and `knowledge = ["know.persona-analyst"]`; `know.persona-analyst` has as its body
(`records/know.persona-analyst@1-body.md`) the CASE file after its front matter, byte for byte. 28 records, imported as drafts and approved by the owner as imported on 2026-12-11 (`approved-stated`; a persona never grants an action).

`loadout kit --persona persona.analyst [--bodies]` prints `loadout-persona-kit/1`: the persona and its text, the knowledge row, and with
`--bodies` the markdown under it (JSON: `body`, a list of lines). `--role`, `--group` and `--persona` are one only. A group member that
is a persona naming knowledge shows that kit under its ref (`kit`; with `--bodies`, as for every member that has knowledge, role members too, its markdown), and one that names none shows as
before. `loadout get persona.analyst` lists the knowledge under `equipment`. The independent checker has a check for the persona kit
(`lint.check_persona_kit`): only knowledge the persona names, the derived state and label, the body hash, every gap listed.
The MCP tool `loadout_kit` still takes a role only.

Front matter. All 14 files use exactly `kind: persona`, `id` and `title`; `id` and `title` became the record's, `kind` selects the
record kind. No other key was found. The importer refuses a file with any other key (it names the file and the key), so a key with
no place in a persona record is never dropped silently. K41 still refuses any grant key (`gate`, `actions`, `authority`, ...) on a
persona, and `knowledge` is not one; none of the 14 holds a grant. Every text was read for private strings (home paths, host
names, addresses, names): none.

How to regenerate. `python3 -m loadoutlib.personas SOURCE_DIR DEST` (standard library only, no network) writes three files per
persona into a new or empty folder, which `loadout add` stores like any hand-in; the same input gives the same bytes.
`python3 -m tests.make_examples --ship` does both from `tests/fixtures/personas` (the 14 CASE files copied byte for byte, so no test
reads CASE) and a test makes the examples again and compares them byte for byte.

A title that began with a persona's own title and a colon ("Assistant: ...") was withheld by the danger screen as a chat-turn
instruction, so the knowledge title reads "Persona Assistant, the markdown it is loaded with".

## The rest of CASE's context

What was in CASE's `sample/context` besides the 42 roles and 14 personas, and where it went. 20 records, imported as drafts (nobody
approved them), by `python3 -m loadoutlib.casecontext SOURCE_DIR DEST` (`loadoutlib.context` is the private overlay, so the importer
has another name). The 15 source files it reads are copied under `tests/fixtures/case-context` (README there); `python3 -m
tests.make_examples --ship` imports them with the others, and a test compares the shipped records with a fresh import.

Mapped, with the judgement calls:

- `rules.md` (`base-rules`) becomes `know.rules-base-rules`, the markdown as body. Rules are text an agent is loaded with, so knowledge.
- Each skill (`ask-the-person`, `building-loops`, `find-the-device`, `sat-ach`, `writing-guide`) becomes `skill.<id>` naming
  `know.skill-<id>`, whose body is the markdown after the front matter, byte for byte (5 + 5). A skill states no `needs` or tools: none is invented.
- Each procedure (`assemble-sop`, `research-sop`) becomes knowledge `know.procedure-<id>`, NOT an `sop` record: a procedure is free
  text and an sop needs steps, which would be made up. Knowledge keeps the text whole.
- The standard `icd203` becomes `know.standard-icd203`; its body is the YAML file whole (it has no front matter), so the terms and ranges are as CASE has them.
- Each profile becomes `group.profile-<id>`, type `profile` (an open word), one member per stage: `persona.<persona>`, with as why
  "Stage S, agent A: <goal>. Procedure know.procedure-X. Skills skill.Y. References Z (memory, not held here)." The rules and the
  standard are named in the group's notes; the framework is named but not held. A group grants nothing, which is right for a profile.
  The one-stage profiles (`triage`, `loop-builder`) are groups of one, with the library's own note that this may be a profile rather
  than a group. A stage's `agent` word (it differs from the persona for `loop-builder`, whose agent is `builder`) is kept in the why only.
  The kit of a group shows its personas; the skills and knowledge a why names are read with `loadout get`, because a group's kit
  follows only roles and personas.
- The why of the persona `assistant` was withheld in a kit as an instruction, not for "You propose; the analyst decides." but for its
  label "agent assistant:", which the chat-turn rule read as a turn marker. The rule now passes `assistant:` right after the word
  `agent`; a marker anywhere else still withholds. The danger screen still withholds the body of `know.skill-building-loops`
  (command-shape, the backtick row: it quotes inline code and SQL for the builder to use). The records hold both whole; nothing was
  cut or reworded to get past the screen, and the test that the invented examples are never withheld exempts the SQL import by name.

Left in CASE, and why:

- `objective.yaml` (`sample-objective`): CASE reads its chain and its measures with their targets as data. The `objective` kind holds a
  statement only, so an import would drop the measures or invent a rendering of them. Left.
- `framework.yaml` (`intel-cycle`, the six phases) and `schemas/*.yaml` (13 JSON Schemas the run checks replies against): data the code
  reads and enforces, not text an agent is loaded with. Not agent material, left.
- The 14 personas (`personas/`) and the 42 roles: already here.

How CASE uses it (grep of `src/agents/context.ts`, `src/cli/loops.ts`): every profile, rules, skill, procedure and standard is
loaded by id at run time (`partOf`, `loadProfile`), so CASE must keep its copies as it does for the personas; none can be dropped
like the NICE role texts. Refused with the file's name: a front matter key other than `kind`, `id`
and `title`, a profile key other than `kind`, `id`, `title`, `rules`, `framework`, `standard`, `stages`, and a stage key other than
`agent`, `persona`, `goal`, `procedure`, `skills`, `references` (CASE also reads a stage `gates` list; no
file here has one, so it is refused until one does). Every text was read for host names, addresses, home paths and people's names: none.

