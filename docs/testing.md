# LOADOUT: the tests

Run them all (about 30 seconds):

    python3 -m unittest discover -t . -s tests

One file: `python3 -m unittest tests.test_fuzz`. Nothing is left in a temporary folder (`tests/test_tmp_hygiene.py` holds that, and
every test makes its folders through `tests/support.py`, which removes each by its exact path).

## How the suite is organised

| Files | What they hold |
|---|---|
| `test_text`, `test_canon`, `test_danger` | the one-line reading, the hash (no float), the danger screen and its pinned vocabulary |
| `test_rules` | every row of design 4.1 and of 4.2 as corrected in docs/decisions.md, the unknown values, an overlay that only raises |
| `test_state`, `test_snapshot`, `test_write` | the derived state in the order of design 6.1, decisions (winner, stale, orphan), hand edits, catalogue snapshots, write-once and the checker hook |
| `test_intake` | every row of design 2.4 and 2.6, the three unreadable cases, hostile input, the body file, the reference check, duplicates and the order of files |
| `test_act` | approve and reject: bound to the hash, never written twice, refusals |
| `test_kit` | each step's effective gate and mode, every gap with its exact wording, memory scope, personas, tools and knowledge as pointers |
| `test_group` | the `group` kind: reading a member, the open type word, the checker's notes and problems (a ref not held, a repeated ref, a lead that is no member, a group of one), `get`, the catalogue's types, `kit --group` and its hostile text |
| `test_context`, `test_mcp` | the private overlay (only caution, private answers), the read-only MCP server |
| `test_cli_read`, `test_contract` | the read commands and their exits; the family's shared contract test (copied from ASQ with `RUN` set), with `contract_shapes.json` |
| `test_examples`, `make_examples.py` | the shipped example folder is made by running the library; a test makes it again and compares the bytes; it covers every kind, state, caution row and gap |
| `test_scenarios` | the nine invented end-to-end runs (`loadout scenarios`) |
| `test_fuzz`, `randomrec.py`, `oracle.py` | the seeded fuzz and the independent re-derivation of the state and of every step's gate and mode |
| `test_breaks` | leaf mutations of a copy of the examples, each with the outcome the design gives it |
| `test_bounds` | each cap, at the cap and one past it, with a time budget |
| `test_docs` | every README command runs with the exit it says; the first screen says what the library is and is not |
| `test_privacy` | nothing private anywhere in the repository |
| `test_tmp_hygiene` | no test makes a temporary folder except through the helper; a slice of the suite leaves a temporary folder empty |

## The fuzz

`LOADOUT_FUZZ=N` sets how many seeds (default 60, about 15 seconds), `LOADOUT_FUZZ_START=K` the first; with `LOADOUT_FUZZ` set the
run prints the share of each exit code at the end. A seed makes hand-ins of the eleven kinds (TOML and JSON, with missing and
mistyped fields, hidden characters, look-alike letters, planted instructions, over-long texts, addresses in the documentation
ranges, unknown words, references to records that are not stored, bodies of every shape), maybe catalogue snapshots, and a coherent
role with loops and actions so that most seeds make a kit with steps. It drives them through `add`, `approve`, `reject`, `kit` and
the reads and holds: never a traceback or an internal fault; never exit 1 for honest or odd input (a design refusal is the only
exception, and says which); every answer in the envelope of the contract; the stored folder reads back with no note; the states
shown equal those of `tests/oracle.py`, which re-derives them from the raw files; for every step of every kit the effective gate
is never weaker, and the effective mode never more automatic, than the two tables of the design allow (`oracle.step_rules`, written
again from the tables, importing nothing of the package), and `destructive` is never `auto`; the same read gives the same bytes;
the same files in the reverse order store the same bytes.

The fuzz also gives every `--json` answer to `lint.check_answer` and every kit to `lint.check_kit` with each step compared with
`lint.derive_kit` (the checker is the oracle beside `tests/oracle.py`); `tests/support.inproc` does so for every test.

## The independent checker

`loadoutlib/lint.py` was written from the design alone by another author and shares no code with the library (its AST test is
`tests/test_lint_independent.py`). `loadoutlib/checkhook.py:check_before_write(folder_view)` runs it once per real write over the
folder as it would be; a hard problem the write would add refuses it (exit 1). `loadout check` runs it over a folder. The tests:
`test_lint`, `test_lint_leaf_mutation` (one change of every leaf of every record), `test_checker_breaks` (every deliberate break of
`loadoutlib/breaks.py`: 33 of a stored folder, 22 of a printed kit, each refused or noted as the design says), `test_scenarios`
(each scenario ends in a folder the checker passes, and at least six have ten breaks refused) and `test_rulings` (one test for each
ruling of the reconciliation, docs/decisions.md). Temporary folders come from `tests/support.tmp` only, and one guard in
`test_tmp_hygiene` reads the code of every test module to say so.
