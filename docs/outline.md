# LOADOUT: Loops, Operating instructions, Actions, Domain knowledge, Objectives, Utilities, Tools — outline

Date: 2026-12-07. An outline for the owner to review, not a design. Framework: NIST SP 800-61r3 (CSMP) and CSF 2.0.

## 1. Purpose

LOADOUT is the **equipment library** for the family: it holds standing instructions, loop definitions, action permissions, domain knowledge, objectives and tool descriptions that CASE and its agents need to run, previously baked into CASE's code. It takes no action: no network contact, no credentials, no change to any system. An executor reads LOADOUT's records and acts, with a person passing every gate.

The seven words, as jobs:

- **Loops**: workflows as data — the intel-cycle loop (HUNT → CLEAR → HARDEN → ASSESS), lessons-learned feedback, any repeatable sequence. Each loop is a named record with stages, entry/exit conditions and gate references.
- **Operating instructions**: SOPs and runbooks, each a structured record that **points at** HUNT plans, CLEAR procedures and HARDEN measures by ID rather than copying content.
- **Actions**: what an agent may do, with `action_effect` labels (`read-only`, `changes`, `destructive`), reversibility, and gate requirements. An action record is a permission with boundaries, not a command.
- **Domain knowledge**: reference material agents need — technique summaries, platform notes, taxonomy fragments.
- **Objectives**: goals an agent or loop works toward, linked to Strat2Task taskings and HUNT/CLEAR/HARDEN items by reference.
- **Utilities**: helper definitions — output formats, check routines, comparison rules — that agents and loops invoke.
- **Tools**: an index of what tools exist and how they are reached (name, interface, effect, prerequisites). A tool record
  POINTS AT a script or tool in the owner's separate scripts library by ID and version; LOADOUT holds no tool code.
- **Memories** (owner decision, 2026-12-07): what an agent carries between runs is equipment too. LOADOUT holds memory
  records as data: the kind (fact, preference, standing correction, pointer), its scope (which role or loop may read
  it), its source and date, and its trust status. Organisation-specific memories live only in the private overlay; a
  memory is hostile text like any other input and never grants an authority or passes a gate.

LOADOUT sits **beside** CASE: CASE ingests, organises and runs loops; LOADOUT supplies the definitions. In the intel cycle it is the **preparation and sustainment** layer — it tells agents what to do and what they may do.

## 2. What it owns (and what it does not own)

LOADOUT owns the **records that describe and constrain agent and loop behaviour**: loop definitions, operating instructions, action permissions, domain-knowledge fragments, objective records, utility definitions and tool descriptions. It owns the schema, the catalogue, the trust status of each record, and the private overlay.

LOADOUT does **not** own:

- **HUNT**, **CLEAR**, **HARDEN**, **ASSESS** — LOADOUT references these by ID, never copies content.
- **CASE** — CASE hosts and runs loops; LOADOUT supplies what to run.
- **PATH** — PATH reaches data sources; LOADOUT does not define sources or pivots.
- **Strat2Task** — Strat2Task writes taskings; LOADOUT's objectives link to them but do not replace the chain.
- **The CTI agent method** (separate repo) — prompts, profiles and persona live there, not here.

## 3. The objects

### 3.1 The item: a record, pulled by ID

One item per **record ID** (e.g. `loop-intel-cycle`, `act-query-lake`, `sop-exfil-triage`). Each record has a `kind` and sections. The skeleton is generated from a seed file so every declared ID exists from day one at status `skeleton`.

Sections (each `loadout get loop-intel-cycle --section stages [--json]`):

| section | content |
|---|---|
| `summary` | what this record is and why it exists |
| `stages` | ordered stages with entry/exit conditions and gate references (loops and SOPs) |
| `references` | IDs of HUNT plans, CLEAR procedures, HARDEN measures, ASSESS checks it points at |
| `constraints` | what must be true before, what must not happen, who decides |
| `effect` | `action_effect` and `reversible` where the record authorises an action |
| `roles` | which roles or personas may invoke this record |
| `sources` | whose public material it drew on, or `invented` |

Catalogue `kind` is one of `loop`, `sop`, `action`, `knowledge`, `objective`, `utility`, `tool`. `action_effect` is `read-only` for knowledge, objectives and tool descriptions; `changes` or `destructive` for actions and loops that trigger changes. `status` is per record, computed from hash-named review records.

### 3.2 Record format: `loadout-record/1`

A JSON document with reserved keys per the contract (`schema`, `library`, `version`, `sha256`, `taken`). Own keys: `id`, `kind`, `title`, `sections`, `status`, `action_effect`, `reversible`, `references[]` (each `{library, id, sections?}`), `roles[]`, `tags[]`.

### 3.3 ID scheme

An ID is `[a-z][a-z0-9-]{1,63}`, unique within the catalogue. Prefixes by kind: `loop-`, `sop-`, `act-`, `know-`, `obj-`, `util-`, `tool-`. A reference to another library's item is `<token>:<id>` (e.g. `hunt:T1053.005`).

### 3.4 Trust status

Status words, weakest first: `skeleton` (ID exists, no content), `drafted` (written, unchecked), `reviewed` (a person other than the author passed this hash), `tested` (used in a run and the outcome recorded). A model may only draft; a model's review never makes `reviewed`.

### 3.5 The private overlay

One folder (`--context DIR` or `FAMILY_PRIVATE_DIR`, subfolder `loadout/`) holds organisation-specific content: real role names, real tool endpoints, environment bindings. Kept outside every repository. A binding file `bindings/<env>.toml` maps record IDs to local values (tool URLs, role assignments, approval chains).

## 4. Inputs and outputs

| From | What | Record it arrives in | What LOADOUT does with it |
|---|---|---|---|
| Owner / person | loop definitions, SOPs, action permissions | hand-written TOML or JSON, checked by `loadout check` | stored, hashed, catalogued |
| HUNT | technique IDs, gap types | `library-catalogue/1` snapshot | referenced by `references` in SOPs and actions |
| CLEAR | procedure IDs, handover fields | `library-catalogue/1` snapshot | referenced by `references` |
| HARDEN | measure IDs | `library-catalogue/1` snapshot | referenced by `references` |
| ASSESS | check IDs | `library-catalogue/1` snapshot | referenced by `verify` in actions |
| Strat2Task | taskings, objectives | `strat2task export case` output | linked by `obj-` records |
| CASE | loop run requests | CASE reads LOADOUT's catalogue and records | LOADOUT supplies; CASE executes |
| Nobody yet | agent personas and prompts | — | **gap**: the CTI agent method repo is separate |

**Migration from the old material.** The owner's earlier material includes workflow packs (ordered steps with triggers and test fixtures), action schemas (name, tier, approval flag, handler, parameters, timeout), agent profiles (persona with grants and capabilities), tool catalogues (server records with capability contracts), and runbooks (ordered steps with verification). A person converts these by hand or with a one-off importer: each workflow pack becomes a `loop-` record (trigger → entry condition, steps → stages, fixtures → test data); each action schema becomes an `act-` record (name → ID, tier mapped to `action_effect`, approval flag → gate, handler/params left in private bindings); each runbook becomes an `sop-` record (ordered steps → stages, verify → ASSESS reference). What is **deliberately left behind**: handler scripts, manifest entries naming real targets, module playbooks and roles, deploy digests, model IDs, example profiles naming real roles, images, and service registries. The old tier vocabulary (`read`, `write`, `execute`) is replaced by the contract's `action_effect` set (`read-only`, `changes`, `destructive`).

**With nothing supplied**: every command works with the seed file alone. Missing references produce a gap note (`"references hunt:T1053.005 but no hunt catalogue was at hand"`), never an error. `loadout gaps` lists records whose references cannot be resolved.

**Commands**: `loadout get ID [--section S] [--json]` → `library-answer/1`; `loadout list [--kind K] [--status S] [--tag T] [--json]` → `library-answer/1`; `loadout catalogue --json [--date D]` → `library-catalogue/1`; `loadout describe --json` → `library-describe/1`; `loadout check FILE [--json]` → validates a record; `loadout gaps [--json]` → unresolvable references; `loadout hash ID [--json]` → `sha256`. MCP tools: `loadout_describe`, `loadout_get`, `loadout_list`, `loadout_find`, `loadout_gaps`; read-only, no tool approves.

## 5. Boundaries with neighbouring repositories

**HUNT**: HUNT owns the hunt plan per technique. LOADOUT's SOPs and actions reference HUNT plan IDs; they never contain the plan's steps. Overlap to decide: whether LOADOUT holds a "hunt readiness" checklist or whether that is ASSESS's job.

**CLEAR**: CLEAR owns the incident response plan. LOADOUT's SOPs may reference a CLEAR procedure by ID. LOADOUT does not hold the procedure's content. Overlap: whether a "response loop" definition lives in LOADOUT or in CASE's configuration.

**HARDEN**: HARDEN owns hardening measures. LOADOUT's actions may authorise applying a HARDEN measure; the action record names the measure ID and carries the `action_effect` and gate. LOADOUT does not hold the measure's content.

**ASSESS**: ASSESS owns audit checks. LOADOUT's actions reference an ASSESS check ID in their `verify` section so that after execution someone can confirm the change. LOADOUT does not define the check.

**Strat2Task**: Strat2Task writes taskings. LOADOUT's `obj-` records link to a tasking by ID. LOADOUT does not replace the strategy chain.

**CASE**: CASE is the host and runner. LOADOUT supplies records; CASE reads them and acts. LOADOUT never runs a loop, never contacts a system, never holds a credential. CASE never defines a loop's stages in its own code.

**PATH**: PATH reaches data sources. LOADOUT's actions may name a PATH pivot by ID, but LOADOUT does not define sources, pivots or routes.

**LEARN**: LEARN (Lessons, Evidence, Analysis, Root Causes, Next Steps) owns lessons-learned from any phase; groups lessons by root cause; emits proposals (content changes for HUNT, CLEAR, HARDEN, ASSESS; objective changes for Strat2Task) that a person accepts. It consumes `improvement/1` records. LOADOUT's loops may reference a LEARN record by ID (e.g. a loop stage that triggers a lessons-learned review), but LOADOUT does not hold the lesson or the proposal.

**ASQ**: ASQ (Analytical Structured Questions) is the question register: PIRs, CCIRs, FFIRs and RFIs. A question has a kind, who asks, who may answer, why it matters, priority, due date and an answer with provenance; answers flow back as context to the libraries. It is not an assessment or scoring library (that is ASSESS). LOADOUT's action records may reference an ASQ question ID as a prerequisite gate, but LOADOUT does not define or score the question.

**GOALS**: GOALS (Guidance, Objectives, Authorities, Lines, Strategy) holds the content of strategy and guidance documents at strategic, operational and tactical levels, objectives, authorities (who may decide or approve what: feeds the person-only gate roles), and lines of effort. Strat2Task is the chain engine that checks and turns it into taskings; GOALS holds the content, not the chain. LOADOUT's `obj-` records link to GOALS entries by ID but do not define or track goals themselves.

**LOADOUT** (this library) fills the gaps the old material left: no persona or skill content library (that is the CTI agent method repo), no SOP corpus beyond examples, Objectives and Utilities not modelled, no tool index by domain, effect label vocabulary was tier-based rather than the contract's named effect set, no portable security playbooks.

## 6. Trust and review model

Status is **computed** from records that name a hash, never typed into a data file. Tiers: `none` (`skeleton`), `draft` (`drafted`), `checked` (`reviewed`), `proven` (`tested`).

**Person-only gates**: a model may draft content (status `drafted`) but never makes a record `reviewed` or `tested`. A model may propose a change; a person accepts or refuses. No tool in the MCP server approves, accepts or confirms.

**Hostile-text rules**: text from packs, models, web pages and hand-overs is hostile data. Every text field is rendered as single printable lines with a danger screen. No command lines, product names, host names, IP addresses or file paths appear in public content. Invented example data only in public repositories.

**No command lines in public content**: an action record says "apply the measure named by HARDEN:M1032 on platform windows", never the command that does it. Commands live in private bindings and approved procedures.

## 7. Risks

1. **Stale references.** HUNT, CLEAR and HARDEN plans change; LOADOUT's references name IDs and optionally hashes. A reference to a changed plan is a note, not an error, but an agent may act on outdated instructions.
2. **Permission sprawl.** Action records accumulate. Without periodic review, an agent may hold permissions it no longer needs. `loadout gaps` and a review cycle are needed.
3. **Model-drafted content.** A model may write a plausible but wrong action permission (e.g. wrong `action_effect`). Drafted status is a lead, not advice; a person must review before use.
4. **Private overlay drift.** The private overlay holds environment-specific bindings. If not versioned or reviewed, it diverges from what the records expect.
5. **Overlap with CASE configuration.** CASE already holds some loop and role definitions. Pulling them out without a clear migration path leaves two sources of truth.
6. **Scope creep into the CTI agent method.** Agent personas, prompts and profiles belong in the separate CTI repo.
7. **Licence.** Referenced frameworks (NICE/DoD work-role, ATT&CK) have terms; reference IDs only until checked.
8. **Gate bypass.** If CASE enforces gates from action records, a malformed or missing gate field could let an agent act without approval. The contract's cautious reading (unknown gate is the strictest) must be tested.

## 8. Staged build plan

**Stage A — the library by ID with the shared contract.** Copy the contract test from HUNT. Token `loadout`. First commit with: `loadout describe --json`, `loadout get`, `loadout list`, `loadout catalogue --json`, `loadout check`, `loadout gaps`, `loadout hash`, MCP server (read-only). Seed file with invented records for each kind. Contract test passes. Shippable when: `loadout catalogue --json` lists every seed record with honest `action_effect` and `status`.

**Stage B — the first useful slice.** A working loop definition (`loop-intel-cycle`) with stages, gates and references to HUNT and CLEAR IDs. Three action records (`act-query-lake`, `act-run-hunt-plan`, `act-apply-hardening`) with correct `action_effect` and gate. One SOP (`sop-exfil-triage`) referencing a HUNT plan and a CLEAR procedure. Private overlay with a binding file. CASE can read the catalogue and resolve references. Shippable when: CASE starts a loop from LOADOUT's definition and stops at the first gate.

**Stage C — later.** Domain-knowledge records for the top techniques. Utility records for output formats and comparison rules. Tool descriptions for PATH pivots and external services. `loadout find` (MCP only) for text search. Outcome records (`loadout-outcome/1`) linking a run to the records it used. Review records that move status to `reviewed` and `tested`.

**Deferred**: agent personas and prompts (CTI agent method repo), risk acceptance (executor's register), offensive content, benchmark reproduction (CIS/STIG text).

## 9. Owner decisions needed

1. **Token and package name**: `loadout` for the token, `loadout` for the command. (Recommended: yes, it matches the repo name and fits the contract's `[a-z][a-z0-9]{1,15}` rule.)
2. **Does LOADOUT compose plans** (like HARDEN does from CLEAR's handover) or only serve records? (Recommended: serve records only in stage A; compose in stage C if a real need appears.)
3. **Gate words**: reuse the family's existing set (`none`, `approve`, `two-person`) or define new ones? (Recommended: reuse.)
4. **Role framework**: NICE/DoD work-role IDs, or free-text role names? (Recommended: free-text in public content, NICE IDs in the private overlay.)
5. **Migration path from CASE**: decided by the owner (2026-12-07): CASE EXPORTS its loops, roles and other definitions
   in LOADOUT's record format; LOADOUT never reads CASE's configuration and has no `migrate` command.
6. **Licences**: ATT&CK technique IDs referenced; NICE work-role framework referenced by ID only. (Recommended: reference IDs, no text, until each licence is checked.)
7. **Whether LOADOUT holds a "hunt readiness" checklist** or whether that is ASSESS's job. (Recommended: ASSESS owns the check; LOADOUT may hold a reference to it.)
8. **Versioning of the private overlay**: should it be in a private repo or just a folder? (Recommended: a folder outside every repository, like HUNT's and CLEAR's bindings.)

