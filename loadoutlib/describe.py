"""What LOADOUT emits, as library-describe/1: its schemas, commands, tools and words. It reads no data folder (K17), so it is
public and the same wherever it is asked.

Only the commands that are built are listed: the contract test runs every example. `tools` lists the six tools of the read-only
MCP server (design 11.2): none of them writes, and none takes a person's name.
"""

from . import __version__, contract
from .answer import SECTIONS
from .model import (BODY_BYTES, CONTRACT, DECISION, DECISION_WORDS, DOER_SHAPES, EFFECTS, FLAGS, GATES, GROUP_KIT, GROUP_MEMBER_KINDS, PERSONA_KIT,
                    GROUP_TYPE_EXAMPLES, HAND_IN_FORMS, HUB_STEP_KEYS, ORIENT_KEYS, RULE_KEYS, KIT,
                    KINDS, LIBRARIES, LIST_CAP, MEMORY_KINDS, MODES, NEEDS_BACK, PHASES, RECORD, REVERSIBLE, ROWS_CAP, STANDINGS,
                    STATES, STEP_KEYS, TEXT_CAP, TOKEN)

STATUS = (
    ("skeleton", "none", "a record with no title, text, list or step of its own: nothing beyond what every record has"),
    ("drafted", "draft", "a person or a model wrote content; nobody else has confirmed it"),
    ("reviewed", "checked", "a person other than the author confirmed it, in an authenticated record from the host"),
    ("tested", "proven", "run against the real thing and recorded in an authenticated record from the host"),
)

SCHEMAS = {
    contract.CATALOGUE: {"private": True, "hash": {"field": "content_sha256", "without": ["content_sha256", "taken"]}},
    contract.DESCRIBE: {"private": False, "hash": None},
    # "private" here is of the schema; each answer says its own
    contract.ANSWER: {"private": False, "hash": None, "maps": ["trust.status", "data.items[].status"]},
    RECORD: {"private": True, "form": "json", "hash": {"field": "content_hash", "without": ["content_hash"]}},
    DECISION: {"private": True, "form": "json", "hash": None},
    KIT: {"private": True, "form": "json", "hash": None},
    GROUP_KIT: {"private": True, "form": "json", "hash": None},
    PERSONA_KIT: {"private": True, "form": "json", "hash": None},
}

DATA_EXAMPLES = "loadoutlib/data/inbox"
COMMANDS = (
    {"name": "describe", "emits": contract.DESCRIBE, "arguments": [], "action_effect": "read-only",
     "example": ["describe", "--json"]},
    {"name": "catalogue", "emits": contract.CATALOGUE, "arguments": [], "action_effect": "read-only",
     "example": ["catalogue", "--json"]},
    {"name": "get", "emits": contract.ANSWER, "arguments": ["id", "section", "as-of", "catalogue"],
     "action_effect": "read-only", "example": ["get", "loop.triage-cycle", "--json"],
     "unknown": ["get", "loop.no-such-loop", "--json"]},
    {"name": "list", "emits": contract.ANSWER, "arguments": ["kind", "status", "query", "limit", "as-of", "catalogue"],
     "action_effect": "read-only", "example": ["list", "--kind", "action", "--json"]},
    {"name": "gaps", "emits": contract.ANSWER, "arguments": ["limit", "as-of", "catalogue"], "action_effect": "read-only",
     "example": ["gaps", "--as-of", "2026-12-01", "--json"]},
    {"name": "hash", "emits": contract.ANSWER, "arguments": ["id"], "action_effect": "read-only",
     "example": ["hash", "action.collect-evidence", "--json"], "unknown": ["hash", "action.no-such-action", "--json"]},
    {"name": "template", "emits": contract.ANSWER, "arguments": ["kind"], "action_effect": "read-only",
     "example": ["template", "loop", "--json"], "unknown": ["template", "no-such-kind", "--json"]},
    {"name": "action_effect", "emits": contract.ANSWER, "arguments": ["id"], "action_effect": "read-only",
     "example": ["action_effect", "action.update-ticket-priority", "--json"],
     "unknown": ["action_effect", "action.no-such-action", "--json"]},
    {"name": "kit", "emits": KIT, "arguments": ["role", "group", "loop", "as-of", "catalogue"], "action_effect": "read-only",
     "example": ["kit", "--role", "role.triage-analyst", "--as-of", "2026-12-01", "--json"],
     "unknown": ["kit", "--role", "role.no-such-role", "--json"]},
    {"name": "check", "emits": contract.ANSWER, "arguments": ["as-of", "catalogue"], "action_effect": "read-only",
     "example": ["check", "--as-of", "2026-12-01", "--json"]},
    {"name": "scenarios", "emits": contract.ANSWER, "arguments": [], "action_effect": "read-only",
     "example": ["scenarios", "--json"]},
    # without --data these write nothing: they say what they would do (the example reads the shipped examples)
    {"name": "add", "emits": contract.ANSWER, "arguments": ["files", "catalogue", "date"], "action_effect": "changes",
     "example": ["add", f"{DATA_EXAMPLES}/action-review-queue.toml", "--date", "2026-01-02", "--json"]},
    # a decision is a claim written in a file: `approved-stated` / `rejected-stated`; no MCP tool writes one
    {"name": "approve", "emits": contract.ANSWER, "arguments": ["id", "by", "date"], "action_effect": "changes",
     "example": ["approve", "action.update-ticket-priority", "--by", "B. Reviewer", "--date", "2026-03-12", "--json"]},
    {"name": "reject", "emits": contract.ANSWER, "arguments": ["id", "by", "date", "reason"], "action_effect": "changes",
     "example": ["reject", "action.update-ticket-priority", "--by", "B. Reviewer", "--date", "2026-03-12", "--reason",
                 "The gate is too weak for the effect.", "--json"]},
)

# the MCP server's tools, each with the command it answers as (a find is a list with a query)
TOOLS = (("describe", "describe"), ("find", "list"), ("gaps", "gaps"), ("get", "get"), ("kit", "kit"), ("list", "list"))


def build():
    return {
        "schema": contract.DESCRIBE, "contract": CONTRACT,
        "library": TOKEN, "version": __version__,
        "title": "Loops, operating instructions, actions, domain knowledge, objectives, utilities and tools: records, decisions and kits",
        "schemas": {name: dict(rule) for name, rule in SCHEMAS.items()},
        "commands": [dict(command) for command in COMMANDS],
        "tools": [{"name": f"{TOKEN}_{name}", "command": command} for name, command in TOOLS],
        "vocab": {
            "status": [{"word": word, "tier": tier, "means": means} for word, tier, means in STATUS],
            "status_scope": None,
            "states": list(STATES),
            "standings": list(STANDINGS),
            "flags": list(FLAGS),
            "decisions": list(DECISION_WORDS),
            "sections": {kind: list(names) for kind, names in SECTIONS.items()},
            "kinds": [*KINDS, "unknown"],
            "id_prefixes": dict(KINDS),
            # `changes` writes a record under --data; nothing changes a system
            "action_effect": ["read-only", "changes"],
            "action_effects": list(EFFECTS),
            "reversible": list(REVERSIBLE),
            "gates": list(GATES),
            "automation_modes": list(MODES),
            "memory_kinds": list(MEMORY_KINDS),
            # the loop step keys the family's hub reads: optional, kept as given, a shape is a request and starts nothing
            "loop_step_keys": {"loadout": list(STEP_KEYS), "hub": list(HUB_STEP_KEYS)},
            "loop_tables": {"orient": list(ORIENT_KEYS), "rule": list(RULE_KEYS)},
            "phases": list(PHASES),
            "hand_in_forms": list(HAND_IN_FORMS),
            "doer_shapes": list(DOER_SHAPES),
            "needs_back": list(NEEDS_BACK),
            "ask": {"path": "plans"},
            "libraries": list(LIBRARIES),
            # a group type is an OPEN word: these are examples in use, the checker refuses no other and the catalogue lists the
            # types it holds; a member is the ID of a record LOADOUT holds, normally one of these kinds
            "group_type_examples": list(GROUP_TYPE_EXAMPLES),
            "group_member_kinds": list(GROUP_MEMBER_KINDS),
        },
        "common_arguments": ["json", "data", "context"],
        "private_inputs": ["--data", "--context", "FAMILY_PRIVATE_DIR"],
        # the private overlay: only its loadout/ folder is read, only to add caution; an answer that read it is private
        "overlay": {"folder": "loadout", "files": ["loadout/catalogues/<token>.json", "loadout/roles.toml", "loadout/gates.toml",
                                                   "loadout/records/"],
                    "adds": "caution only: who holds a role, a gate that can only be raised, a mode that can only be lowered, "
                            "private records and memories (always drafts), snapshots to compare with",
                    "private": True},
        "exit": {"0": "done", "1": "refused or a failed check", "2": "input it does not know or cannot read",
                 "3": "served, incomplete"},
        "limits": {"text": TEXT_CAP, "list": LIST_CAP, "rows": ROWS_CAP, "mcp_text": 60_000, "files_per_add": 100,
                   "gap_notes": 20, "steps": 50, "role_list": 50, "tags": 20, "body_bytes": BODY_BYTES,
                   "snapshot_items": 20_000, "record_bytes": 1 << 20},
    }
