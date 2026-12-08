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
9. **A decision file given to `add`** (design 2.3 names `loadout-decision/1` as a readable schema) is stored as the next
   `DEC-NNNN` only when it names a stored (or just staged) record version and its exact hash, says approve or reject, names who and a
   date, and gives a reason for a reject; otherwise it is left out with the reason, exit 3. Its own `id` is not used.
10. **Two optional fields the design uses but does not define:** `review_date` (every kind) and `valid_until` (action, the end of the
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
18. **Reference checks** keep one row per reference in `reference_checks` (`ref`, `checked`, `catalogue`, `item_sha256`, `reason`),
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
30. **The independent checker** is not here: `loadoutlib/checkhook.py` returns `[]` and is called once per real write with the folder
    as it would be (and a second time only to tell a problem the folder already had from one the write brings). Tests that need
    its refusal use a stand-in.
31. **`describe`'s `action_effect` vocabulary** lists `read-only` and `changes` for the commands (a command writes only its own
    records); `vocab.action_effects` lists the three words of an action.
