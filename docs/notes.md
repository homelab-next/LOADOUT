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
| K01 | R | the ID is matched against `<prefix>.<slug>` (prefix one of the eleven, slug `[a-z0-9][a-z0-9-]{0,59}`) and the prefix against the kind. A kind that is not in the list (`unknown`) may carry any of the eleven prefixes. |
| K02 | R | `content_hash` is recomputed by family ruling 1 (every key the schema defines but `content_hash`); a float anywhere is refused at reading. The older "excluding `taken`" wording is not used: a key the schema does not define is a note. |
| K03 | R | a `state`, `trust_status` or `status` key at any depth of a record or decision is a hard problem. |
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
| K33 | R | `references_checked: true` needs a `catalogue` object and an `item_sha256`; with a supplied snapshot of the same content, an item hash that differs is a problem. |
| K34 | R | `references_checked: false` with a `catalogue` object needs a gap note or defaults row; `item_sha256` must then be null. |
| K35 | R, A | with a snapshot, a checked item that moved or went is a stale NOTE; in an answer a checked record shown without saying its staleness is not known is refused. |
| K36 | N | the record has no `suggested` field, so a model's content cannot be told from a person's. |
| K37 | N | what a command writes is not visible in a folder. |
| K38 | K | a gate (step or action) weaker than derived is refused; derived is the strictest of action, step and overlay, an unknown word read as `two-person`. |
| K39 | K | a destructive action's step shown more automatic than `manual` is refused. |
| K40 | K | a step whose action record is not stored, shown other than `manual` and `two-person`, is refused. |
| K41 | R, K | a memory or persona holding a gate, authority, action or similar key is refused; the kit may hold nothing the role's records (role lists, its loops' steps, its skills) do not grant; a memory in the kit must have the role or one of its loops in its scope. |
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
4. **Superseded.** Design 1.15 (versions) and 6.1 (`replaces` by ID) are read together: a version below the highest of its ID is
   superseded, and every version of an ID named in `replaces` by a record of another ID is superseded. A record whose `replaces`
   is its own ID is a version chain, not a replacement (version 1 doing so is a note). Cycles across IDs are hard (ruling 4).
   `replaces` names an ID, not `id@version`; another shape is a note.
5. **Winning decision.** 6.1 says "some decision has a winning decision of approve" and "every decision has a winning decision
   of reject". There is one winner per record version (later `date`, then higher DEC number, ruling 11), so the winner decides:
   approve gives `approved-stated`, reject `rejected-stated`, none `draft`. A decision binds ONE stored version
   (`target` + `target_version`) and the binding hash of that stored version; one that names a version not stored is hard (ruling
   4); one that does not match is a stale note. A decision word other than `approve` or `reject` is a note and counts for nothing,
   except `approved` and `rejected`, which are reserved (K08) and hard. An approval holding a reason, a rejection without one, a
   blank `by` and a bad `date` are hard (1.13). DEC numbers with a gap are a note (design says "sequential", not why).
6. **`reversible`.** The design says `yes`, `partly`, `no`, `unknown`; the decisions say true, false, unknown. The checker accepts
   all of them (booleans too) and notes any other word.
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
