"""
agent/states.py
---------------
Defines the CallState TypedDict and all conversation state constants
for the Aria lead-qualification agent.

State flow:
  GREET → COLLECT_PROGRAM → COLLECT_COUNTRY → COLLECT_TIMELINE
  → COLLECT_SCORE → COLLECT_BUDGET → [HANDLE_OBJECTION] → CLOSE
"""

from typing import Optional, List
from typing_extensions import TypedDict


# ─────────────────────────────────────────────
# State name constants
# ─────────────────────────────────────────────

GREET = "GREET"
COLLECT_PROGRAM  = "COLLECT_PROGRAM"
COLLECT_COUNTRY  = "COLLECT_COUNTRY"
COLLECT_TIMELINE = "COLLECT_TIMELINE"
COLLECT_SCORE    = "COLLECT_SCORE"
COLLECT_BUDGET   = "COLLECT_BUDGET"
HANDLE_OBJECTION = "HANDLE_OBJECTION"
CLOSE            = "CLOSE"
END              = "__end__"   # LangGraph's special end marker

# Ordered list used to determine "next" state automatically
STATE_SEQUENCE: List[str] = [
    GREET,
    COLLECT_PROGRAM,
    COLLECT_COUNTRY,
    COLLECT_TIMELINE,
    COLLECT_SCORE,
    COLLECT_BUDGET,
    CLOSE,
]

# States where the agent is actively collecting a data field
COLLECTION_STATES = {
    COLLECT_PROGRAM,
    COLLECT_COUNTRY,
    COLLECT_TIMELINE,
    COLLECT_SCORE,
    COLLECT_BUDGET,
}

# ─────────────────────────────────────────────
# Intent signal keyword lists
# ─────────────────────────────────────────────

HIGH_INTENT_KEYWORDS: List[str] = [
    "gre", "gmat", "sat", "visa", "scholarship", "sop", "lor",
    "fall 2025", "spring 2026", "fall 2026",
    "paying myself", "loan approved", "self funded",
    "nyu", "mit", "stanford", "georgia tech", "carnegie mellon",
    "columbia", "ucla", "usc", "purdue", "uc san diego",
    "ms cs", "mba", "masters", "phd",
]

LOW_INTENT_SIGNALS: List[str] = [
    "not sure", "maybe", "just exploring", "depends",
    "will think", "call me later", "busy right now",
    "not interested", "already decided",
]

NEED_MORE_INFO_SIGNALS: List[str] = [
    "how much does it cost", "what is the roi", "is it worth it",
    "what are my chances", "will i get a scholarship",
    "what programs", "success rate", "how long",
]

# Phrases that trigger HANDLE_OBJECTION state
OBJECTION_PHRASES: List[str] = [
    "not sure", "maybe later", "busy", "will call back",
    "call me later", "not right now", "thinking about it",
    "let me think", "not interested",
]

# RAG trigger keywords — if any appear in user utterance, fire ChromaDB
RAG_TRIGGER_KEYWORDS: List[str] = [
    "chances", "gpa", "gre score", "scholarship", "visa",
    "acceptance rate", "cutoff", "admit", "requirements",
    "cost", "tuition", "international",
    # university names:
    "mit", "stanford", "harvard", "columbia", "nyu",
    "georgia tech", "carnegie mellon", "ucla", "usc", "purdue",
    "university of michigan", "boston university", "northeastern",
    "ut austin", "university of washington",
    "oxford", "cambridge", "imperial", "lse",
    "university of toronto", "mcgill", "ubc",
    "tu berlin", "rwth", "lmu munich",
]


# ─────────────────────────────────────────────
# CallState — shared across the entire call
# ─────────────────────────────────────────────

class CallState(TypedDict):
    """
    Captures everything collected during one student call.
    Persists across all LangGraph node executions for a single call.
    """
    program:              Optional[str]   # e.g. "Masters", "MBA", "PhD"
    country:              Optional[str]   # e.g. "USA", "UK", "Canada"
    timeline:             Optional[str]   # e.g. "Fall 2026", "not decided"
    test_score:           Optional[str]   # e.g. "GRE 320", "not given yet"
    budget:               Optional[str]   # e.g. "self-funded", "loan needed"
    objection_handled:    bool            # True after one objection probe
    conversation_history: List[dict]      # [{role, content}] for LLM context
    current_state:        str             # current STATE constant


def initial_call_state() -> CallState:
    """Returns a fresh CallState for a new call."""
    return CallState(
        program=None,
        country=None,
        timeline=None,
        test_score=None,
        budget=None,
        objection_handled=False,
        conversation_history=[],
        current_state=GREET,
    )


def get_next_state(current: str, objection_triggered: bool = False) -> str:
    """
    Returns the next state after `current`.
    Inserts HANDLE_OBJECTION if objection_triggered and not yet done.
    Uses STATE_SEQUENCE to determine natural flow.
    """
    if objection_triggered:
        return HANDLE_OBJECTION

    try:
        idx = STATE_SEQUENCE.index(current)
        return STATE_SEQUENCE[idx + 1]
    except (ValueError, IndexError):
        return CLOSE


def is_field_already_collected(state: CallState, target_state: str) -> bool:
    """
    Checks whether the data field for `target_state` was already collected
    earlier in the conversation (e.g. student mentioned budget during GREET).
    Used to skip states intelligently.
    """
    mapping = {
        COLLECT_PROGRAM:  state.get("program"),
        COLLECT_COUNTRY:  state.get("country"),
        COLLECT_TIMELINE: state.get("timeline"),
        COLLECT_SCORE:    state.get("test_score"),
        COLLECT_BUDGET:   state.get("budget"),
    }
    return bool(mapping.get(target_state))
