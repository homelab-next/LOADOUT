"""`loadout template KIND`: a commented TOML skeleton a person fills in (design 2.1). It reads no data folder."""

from .model import KINDS

COMMENT = {
    "loop": "A workflow as data: ordered steps. automation_mode is a REQUEST (manual, semi or auto) the host may only make stricter.",
    "sop": "An operating instruction in ordered steps. Point at other libraries' items as <token>:<id>; never copy their content.",
    "action": "One thing an agent may do. action_effect: read-only, changes or destructive; gate: none, approve or two-person.",
    "role": "A work role: what it is for and the records it may use, each by ID.",
    "persona": "How an agent in a role speaks and decides. Text only: a persona never grants an action.",
    "skill": "A named capability: what it needs and which tools and knowledge it uses.",
    "knowledge": "A domain-knowledge note. The body is a Markdown file beside this one, named in body_file.",
    "objective": "What a loop or a role is for. goals_ref is a pointer into the goals library.",
    "utility": "A helper defined in words: an output format, a comparison rule or a check routine.",
    "tool": "An index entry that points at the scripts library. No tool code and no command line goes here.",
    "memory": "What an agent carries between runs. A memory never grants an action, an authority or a gate.",
    "group": "A named set of members: roles, normally, or personas. A group grants nothing; it says who works together.",
    "unknown": "",
}
BODY = {
    "loop": '''trigger = ""                     # when the loop starts, in words
automation_mode = "manual"        # manual, semi or auto (a request)

[[steps]]
name = "first step"
action = "action.<slug>"          # an action record; or sop = "sop.<slug>"; or item = "<token>:<id>"
inputs = ""
outputs = ""
waits_for = ""
stop_condition = ""               # a step with no stop condition is a gap
# gate = "approve"                # none, approve or two-person: the step's own gate (the strictest of all gates counts)
# The keys the family's hub reads (all optional; a doer shape is a request, LOADOUT starts nothing):
# id = "first-step"               # the step's name in the loop; `next` names steps by it
# phase = "plans"                 # a module token: hunt, clear, harden, assess, s2t, learn, asq, goals, loadout, detect, publish, plans, dissect, eval, path, case, hub, notes
# hand_in = ["own-latest", "latest:goals", "inputs:strategy", "catalogues:*", "records:outcomes", "ledger:latest", "earlier:learn"]
# arguments = ["--period", "the first quarter"]   # plain words only: never a command, a path or a shell character
# argument_files = { "--supersede" = "latest:plans" }   # an option that names a FILE of the case, with the hand_in rule that says which
# doer = { role = "role.<slug>", shape = "person" }   # shape: person, single-agent, curated-swarm or graph
# needs_back = ["outcomes"]       # outcomes, ledger or decisions: what the case must hold before the next step
# ask = { path = true }           # only a plans step may ask path
# next = ["second-step"]          # step ids of this loop
# Two tables the hub reads beside the steps (optional; put them after the last step):
# [orient]                        # ranks: 1 is the most important; ask_at must not be greater than tell_at
# ask_at = 1
# tell_at = 3
# [[rule]]                        # any number: one line of words, and what checks it (a token, or the word nothing)
# text = "Every item of the plan names the goal it serves."
# checked_by = "nothing"          # nothing is shown as advisory''',
    "sop": '''
[[steps]]
name = "first step"
text = ""
references = []                   # each "<token>:<id>"''',
    "action": '''action_effect = "read-only"        # read-only, changes or destructive (unknown is read as destructive)
reversible = "unknown"            # true, false or unknown
gate = "approve"                  # none, approve or two-person (unknown is read as two-person)
authority = ""                    # "goals:AUT-NNNN" or a role name
prerequisites = ""
# valid_until = "YYYY-MM-DD"''',
    "role": '''purpose = ""
actions = []                      # action IDs
loops = []
skills = []
tools = []
knowledge = []
memories = []
# framework_ref = ""''',
    "persona": 'text = ""\n# role = "role.<slug>"',
    "skill": 'needs = ""\ntools = []\nknowledge = []',
    "knowledge": 'body_file = ""                    # the name of a Markdown file in this folder\nsource = "invented"\n# date = "YYYY-MM-DD"',
    "objective": 'statement = ""\n# goals_ref = "goals:OBJ-NNNN"',
    "utility": 'description = ""\n# format = ""\n# check_routine = ""',
    "tool": 'interface = ""\naction_effect = "read-only"\nprerequisites = ""\npoints_at = ""               # "scripts:<id>@<version>"',
    "memory": 'memory_kind = "fact"             # fact, preference, correction or pointer\nscope = []                   # role or loop IDs that may read it\nsource = ""\n# date = "YYYY-MM-DD"\ntext = ""',
    "group": '''purpose = ""                     # one line: what the group is for
type = "team"                     # an OPEN word: team, swarm, graph, cell and rotation are examples; a new word is kept
# lead = "role.<slug>"            # one of the members, by the same ref
# notes = ""

[[members]]
ref = "role.<slug>"               # a role or a persona record, by ID; one not yet held is only a note
# count = 1                       # a whole number, 1 or more (a ref is never written twice: use count)
# why = ""                        # one line''',
    "unknown": "",
}


def build(kind):
    """The TOML text of a template for a kind, or None where the kind is not one of the twelve."""
    if kind not in KINDS:
        return None
    prefix = KINDS[kind]
    lines = [f"# loadout-record/1: a {kind}. {COMMENT[kind]}",
             "# Fill it in and hand it to `loadout add`. Nothing here is required: what is missing is kept with a stated default.",
             f'schema = "loadout-record/1"', f'kind = "{kind}"', f'id = "{prefix}.<slug>"        # slug: [a-z0-9][a-z0-9-]{{0,59}}',
             'title = ""', "version = 1                      # a change is a NEW version", '# replaces = "<id>@<version>"',
             "tags = []", '# review_date = "YYYY-MM-DD"', BODY[kind]]
    return "\n".join(lines) + "\n"
