"""
agent/graph.py
--------------
LangGraph state machine for Aria — the student lead-qualification voice agent.

Architecture:
  - One StateGraph with nodes per conversation state
  - A central dispatcher routes each utterance to the correct node
  - Each node: calls Groq → extracts data → determines next state
  - MemorySaver checkpointer keeps CallState alive between utterances
  - The graph is compiled once at startup; each call gets its own thread_id

Usage (per call):
    agent = LeadAgent(groq_api_key, rag_service)
    response_text, is_done = await agent.process(user_utterance)
"""

import asyncio
import json
import re
import httpx
from typing import Optional, Tuple, Annotated
import operator

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from typing_extensions import TypedDict

from agent.states import (
    CallState,
    GREET, COLLECT_PROGRAM, COLLECT_COUNTRY, COLLECT_TIMELINE,
    COLLECT_SCORE, COLLECT_BUDGET, HANDLE_OBJECTION, CLOSE,
    STATE_SEQUENCE, OBJECTION_PHRASES, RAG_TRIGGER_KEYWORDS,
    initial_call_state, get_next_state, is_field_already_collected,
)
from agent.prompts import STATE_PROMPT_MAP, rag_answer_prompt


# ─────────────────────────────────────────────
# Internal graph state (extends CallState)
# ─────────────────────────────────────────────

class AgentGraphState(TypedDict):
    """Full state passed through the LangGraph during one utterance cycle."""
    # CallState fields
    program:              Optional[str]
    country:              Optional[str]
    timeline:             Optional[str]
    test_score:           Optional[str]
    budget:               Optional[str]
    objection_handled:    bool
    conversation_history: Annotated[list, operator.add]   # append-only
    current_state:        str
    # Per-turn transient fields
    user_utterance:       str      # incoming student speech
    agent_response:       str      # outgoing Aria response
    rag_context:          str      # injected knowledge if RAG triggered
    call_ended:           bool     # True when CLOSE state completes


# ─────────────────────────────────────────────
# Groq LLM caller (async, lightweight)
# ─────────────────────────────────────────────

async def _call_groq(api_key: str, prompt: str, model: str = "llama-3.1-8b-instant") -> dict:
    """
    Calls Groq chat completions API with a single user message.
    Returns parsed JSON dict from the model response.
    Falls back to a safe default if parsing fails.
    """
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "temperature": 0.3,
        "max_tokens": 350,
        "messages": [
            {"role": "user", "content": prompt}
        ],
    }

    timeout = httpx.Timeout(8.0, connect=4.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()

    raw_text = resp.json()["choices"][0]["message"]["content"].strip()

    # Strip markdown code fences if model wraps JSON in ```json ... ```
    raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
    raw_text = re.sub(r"\s*```$", "", raw_text)

    # Find JSON object in response
    match = re.search(r"\{[\s\S]*\}", raw_text)
    if not match:
        return {
            "response": "Sorry, could you repeat that?",
            "next_state": None,
            "extracted": {},
            "objection_detected": False,
        }

    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {
            "response": "Sorry, I missed that — could you say it again?",
            "next_state": None,
            "extracted": {},
            "objection_detected": False,
        }


def _format_history(history: list) -> str:
    """Formats conversation_history list into a readable string for the LLM."""
    if not history:
        return "(conversation just started)"
    lines = []
    for turn in history[-10:]:   # last 10 turns to keep prompt short
        role = "Student" if turn.get("role") == "user" else "Aria"
        lines.append(f"{role}: {turn.get('content', '')}")
    return "\n".join(lines)


def _extract_fields(state: AgentGraphState, extracted: dict) -> dict:
    """
    Merges LLM-extracted fields into the current state dict.
    Only overwrites a field if it was None (first extraction wins).
    """
    updates = {}
    for field in ["program", "country", "timeline", "test_score", "budget"]:
        val = extracted.get(field)
        if val and val != "null" and state.get(field) is None:
            updates[field] = val
    return updates


def _check_rag_trigger(utterance: str) -> bool:
    """Returns True if the utterance should trigger a RAG lookup."""
    low = utterance.lower()
    return any(kw in low for kw in RAG_TRIGGER_KEYWORDS)


def _check_objection(utterance: str) -> bool:
    """Returns True if the utterance contains an objection phrase."""
    low = utterance.lower()
    return any(phrase in low for phrase in OBJECTION_PHRASES)


# ─────────────────────────────────────────────
# LangGraph node builder
# ─────────────────────────────────────────────

def _make_state_node(state_name: str, groq_api_key: str, rag_service=None):
    """
    Factory: creates an async LangGraph node function for `state_name`.
    The node:
      1. Optionally fires RAG if question detected
      2. Calls Groq with the state-specific prompt
      3. Extracts fields from LLM response
      4. Determines next state
      5. Returns updated graph state
    """
    prompt_fn = STATE_PROMPT_MAP[state_name]

    async def node_fn(state: AgentGraphState) -> dict:
        utterance = state.get("user_utterance", "")
        history_str = _format_history(state.get("conversation_history", []))
        rag_context = ""

        # ── RAG check (only in collection states, not in greeting/close) ──
        if rag_service and state_name not in {GREET, CLOSE, HANDLE_OBJECTION}:
            if _check_rag_trigger(utterance):
                try:
                    docs = await asyncio.to_thread(rag_service.query, utterance, n_results=2)
                    if docs:
                        rag_context = "\n".join(docs)
                        # Override prompt with RAG-augmented version
                        from agent.prompts import rag_answer_prompt as rag_prompt_fn
                        prompt = rag_prompt_fn(history_str, utterance, rag_context)
                        llm_result = await _call_groq(groq_api_key, prompt)
                        response_text = llm_result.get("response", "Let me check that for you.")

                        # Update history
                        new_turns = [
                            {"role": "user",      "content": utterance},
                            {"role": "assistant",  "content": response_text},
                        ]

                        # Don't advance state when answering a factual question
                        return {
                            "agent_response":       response_text,
                            "rag_context":          rag_context,
                            "conversation_history": new_turns,
                            "call_ended":           False,
                        }
                except Exception as rag_err:
                    print(f"[RAG] Error during lookup: {rag_err}")

        # ── Standard state-specific LLM call ──
        prompt = prompt_fn(history_str, utterance)
        llm_result = await _call_groq(groq_api_key, prompt)

        response_text    = llm_result.get("response", "Could you repeat that?")
        suggested_next   = llm_result.get("next_state")
        extracted        = llm_result.get("extracted", {}) or {}
        objection_flag   = llm_result.get("objection_detected", False)

        # ── Field extraction ──
        field_updates = _extract_fields(state, extracted)

        # ── Objection detection (double-check with keyword list) ──
        if not state.get("objection_handled") and (
            objection_flag or _check_objection(utterance)
        ):
            next_state = HANDLE_OBJECTION
        elif suggested_next and suggested_next != "null":
            next_state = suggested_next
        else:
            next_state = get_next_state(state_name)

        # Skip states whose field was already captured
        while next_state in {
            COLLECT_PROGRAM, COLLECT_COUNTRY, COLLECT_TIMELINE,
            COLLECT_SCORE, COLLECT_BUDGET
        } and is_field_already_collected(
            {**state, **field_updates}, next_state  # type: ignore
        ):
            next_state = get_next_state(next_state)

        # Update conversation history (append semantics via Annotated[list, operator.add])
        new_turns = [
            {"role": "user",     "content": utterance},
            {"role": "assistant", "content": response_text},
        ]

        call_ended = (next_state in (CLOSE, END, "__end__") and state_name == CLOSE)

        updates = {
            "agent_response":       response_text,
            "rag_context":          rag_context,
            "current_state":        next_state,
            "call_ended":           call_ended,
            "conversation_history": new_turns,   # operator.add appends this
            **field_updates,
        }

        # Handle objection tracking
        if state_name == HANDLE_OBJECTION:
            updates["objection_handled"] = True

        return updates

    node_fn.__name__ = f"node_{state_name.lower()}"
    return node_fn


# ─────────────────────────────────────────────
# Dispatcher router (entry point node)
# ─────────────────────────────────────────────

def _dispatcher(state: AgentGraphState) -> str:
    """
    Routes to the correct node based on state.current_state.
    This is used as the conditional edge from the dispatch node.
    """
    cs = state.get("current_state", GREET)
    valid_states = {
        GREET, COLLECT_PROGRAM, COLLECT_COUNTRY, COLLECT_TIMELINE,
        COLLECT_SCORE, COLLECT_BUDGET, HANDLE_OBJECTION, CLOSE,
    }
    return cs if cs in valid_states else CLOSE


# ─────────────────────────────────────────────
# Graph factory — called once at startup
# ─────────────────────────────────────────────

def build_graph(groq_api_key: str, rag_service=None):
    """
    Builds and compiles the LangGraph state machine.
    Returns a compiled graph with MemorySaver checkpointing.
    Call this ONCE at app startup.
    """
    workflow = StateGraph(AgentGraphState)

    # Register one node per conversation state
    all_states = [
        GREET, COLLECT_PROGRAM, COLLECT_COUNTRY, COLLECT_TIMELINE,
        COLLECT_SCORE, COLLECT_BUDGET, HANDLE_OBJECTION, CLOSE,
    ]
    for sname in all_states:
        workflow.add_node(sname, _make_state_node(sname, groq_api_key, rag_service))

    # Dispatcher node: just reads state and routes to right node
    async def dispatch_noop(state: AgentGraphState) -> dict:
        return {}   # no-op, just for routing

    workflow.add_node("dispatch", dispatch_noop)
    workflow.set_entry_point("dispatch")

    # Conditional edge: dispatch → correct state node
    workflow.add_conditional_edges(
        "dispatch",
        _dispatcher,
        {s: s for s in all_states},
    )

    # All state nodes lead to END (one utterance = one graph invocation)
    for sname in all_states:
        workflow.add_edge(sname, END)

    checkpointer = MemorySaver()
    return workflow.compile(checkpointer=checkpointer)


# ─────────────────────────────────────────────
# LeadAgent class — one instance per active call
# ─────────────────────────────────────────────

class LeadAgent:
    """
    Wraps the compiled LangGraph for a single phone call.
    Usage:
        agent = LeadAgent(groq_api_key, thread_id, graph)
        response, is_done = await agent.process("I want to do Masters in USA")
    """

    def __init__(self, thread_id: str, graph, initial_state: Optional[dict] = None):
        self.thread_id = thread_id
        self.graph = graph
        # Load initial state (fresh call or resumed)
        if initial_state is None:
            initial_state = initial_call_state()
        self._state: dict = dict(initial_state)
        self._state.setdefault("agent_response", "")
        self._state.setdefault("rag_context", "")
        self._state.setdefault("call_ended", False)
        self._state.setdefault("user_utterance", "")

    async def process(self, user_utterance: str) -> Tuple[str, bool]:
        """
        Process one student utterance.
        Returns: (agent_response_text, call_is_ended)
        """
        # Inject utterance into state
        self._state["user_utterance"] = user_utterance

        config = {"configurable": {"thread_id": self.thread_id}}

        # Invoke graph — LangGraph checkpointer maintains state between calls
        result = await self.graph.ainvoke(self._state, config=config)

        # Merge results back into local state copy
        self._state.update(result)

        response_text = result.get("agent_response", "Could you repeat that?")
        call_ended    = result.get("call_ended", False)

        # Also done if state is CLOSE and utterance was last exchange
        if result.get("current_state") in (CLOSE, END, "__end__"):
            call_ended = True

        return response_text, call_ended

    def get_call_state(self) -> CallState:
        """Returns a CallState snapshot for lead scoring."""
        return CallState(
            program=self._state.get("program"),
            country=self._state.get("country"),
            timeline=self._state.get("timeline"),
            test_score=self._state.get("test_score"),
            budget=self._state.get("budget"),
            objection_handled=self._state.get("objection_handled", False),
            conversation_history=self._state.get("conversation_history", []),
            current_state=self._state.get("current_state", GREET),
        )

    def get_transcript(self) -> str:
        """Returns full conversation as readable text for lead scoring."""
        lines = []
        for turn in self._state.get("conversation_history", []):
            role = "Student" if turn.get("role") == "user" else "Aria"
            lines.append(f"{role}: {turn.get('content', '')}")
        return "\n".join(lines)
