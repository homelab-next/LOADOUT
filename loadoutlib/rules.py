"""The caution rules (design 4, decisions.md): caution only ever increases. Pure functions of words; no record, no clock, no file.

Strictness of a gate: none < approve < two-person. Autonomy of a mode: manual < semi < auto. Whatever is unknown is read in the
cautious direction: an effect that is not a known word is `destructive`, a gate that is not a known word is `two-person`, a mode
that is not a known word is `manual`. A gate is never lowered and a mode is never raised by anything here.
"""

from .model import EFFECTS, GATES, MODES


def read_gate(word):
    return word if isinstance(word, str) and word in GATES else "two-person"


def read_effect(word):
    return word if isinstance(word, str) and word in EFFECTS else "destructive"


def read_mode(word):
    return word if isinstance(word, str) and word in MODES else "manual"


def strictest_gate(*words):
    """The strictest of some gates; a word that is not a gate is two-person. None means no gate stated and is left out."""
    return max((read_gate(w) for w in words if w is not None), key=GATES.index, default="none")


def effective_gate(action_gate, step_gate, overlay_gate=None):
    """Design 4.1: the strictest of the action's gate, the step's own gate and the overlay's gate. The action's gate is always
    read (a missing or unknown one is two-person); a step or an overlay that states none (None) adds nothing."""
    return strictest_gate(read_gate(action_gate), step_gate, overlay_gate)


def effective_mode(loop_mode, effect, action_approved, overlay_mode=None):
    """Design 4.2 with the ruling of decisions.md: the strictest of the loop's requested mode, the action's effect constraint
    and the overlay's mode. `destructive` is never auto; `changes` is manual unless the action is approved-stated, and then at
    most semi; `read-only` leaves the requested mode; `manual` stays manual."""
    mode = read_mode(loop_mode)
    effect = read_effect(effect)
    if effect == "destructive":
        mode = "manual"
    elif effect == "changes":
        mode = min(mode, "semi" if action_approved else "manual", key=MODES.index)
    if overlay_mode is not None:
        mode = min(mode, read_mode(overlay_mode), key=MODES.index)
    return mode
