"""
LangGraph-based LLM pipeline for meeting intelligence.

State machine with 3 stages:
  1. Cleanup — remove filler, fix punctuation, detect sections
  2. Extract — structured extraction (summary, decisions, action items, risks)
  3. Enrich — infer owners, suggest due dates, draft follow-up email

Uses structured output with Pydantic schemas for reliable extraction.
"""

import logging
from typing import Annotated, Optional, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from app.core.config import get_settings
from app.schemas.meetings import MeetingAnalysis

settings = get_settings()
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# State definition
# ─────────────────────────────────────────────
class PipelineState(TypedDict):
    """State flowing through the LangGraph pipeline."""

    # Input
    raw_transcript: str
    participants: list[dict]  # [{"name": "...", "email": "..."}]

    # Stage 1 output
    cleaned_transcript: Optional[str]

    # Stage 2 output
    analysis: Optional[dict]  # MeetingAnalysis as dict

    # Stage 3 output
    enriched_analysis: Optional[dict]

    # Metadata
    model_name: str
    prompt_tokens: int
    completion_tokens: int
    error: Optional[str]


# ─────────────────────────────────────────────
# LLM setup
# ─────────────────────────────────────────────
def _get_llm(temperature: float = 0.0) -> ChatOpenAI:
    return ChatOpenAI(
        model="gpt-4o",
        temperature=temperature,
        api_key=settings.OPENAI_API_KEY,
    )


# ─────────────────────────────────────────────
# Stage 1: Cleanup
# ─────────────────────────────────────────────
CLEANUP_SYSTEM_PROMPT = """You are a meeting transcript cleaner. Given a raw meeting transcript:

1. Remove filler words (um, uh, you know, like, etc.) while preserving meaning
2. Fix obvious punctuation and grammar issues
3. Insert paragraph breaks at topic/section boundaries
4. Mark section headers where clear topic shifts occur (prefix with "## ")
5. Keep speaker labels intact (format: "Speaker Name: text")
6. Preserve all substantive content — do NOT summarize or remove content

Return the cleaned transcript as plain text."""


async def cleanup_node(state: PipelineState) -> dict:
    """Stage 1: Clean the raw transcript."""
    logger.info("Pipeline Stage 1: Transcript cleanup")
    try:
        llm = _get_llm(temperature=0.0)
        response = await llm.ainvoke([
            SystemMessage(content=CLEANUP_SYSTEM_PROMPT),
            HumanMessage(content=f"Clean this transcript:\n\n{state['raw_transcript']}"),
        ])

        tokens_used = response.response_metadata.get("token_usage", {})
        return {
            "cleaned_transcript": response.content,
            "prompt_tokens": state.get("prompt_tokens", 0)
            + tokens_used.get("prompt_tokens", 0),
            "completion_tokens": state.get("completion_tokens", 0)
            + tokens_used.get("completion_tokens", 0),
        }
    except Exception as e:
        logger.error(f"Cleanup stage failed: {e}")
        return {
            "cleaned_transcript": state["raw_transcript"],
            "error": f"Cleanup failed: {str(e)}",
        }


# ─────────────────────────────────────────────
# Stage 2: Structured Extraction
# ─────────────────────────────────────────────
EXTRACT_SYSTEM_PROMPT = """You are a meeting intelligence analyst. Analyze the provided meeting transcript and extract structured information.

Rules:
- summary_short: 2-3 sentence executive summary
- summary_long: Detailed summary covering all major topics discussed (3-5 paragraphs)
- decisions: Key decisions made during the meeting, with context
- action_items: Concrete tasks assigned or volunteered. For each:
  - task: Clear, actionable description
  - owner: Person responsible (use their name from the transcript, or "Unassigned")
  - due_date: If a date was mentioned, use YYYY-MM-DD format. Otherwise null.
  - priority: "low", "medium", or "high" based on urgency signals in the conversation
- risks: Risks, blockers, or concerns raised
- open_questions: Unresolved questions that need follow-up
- follow_up_email: Draft a brief follow-up email summarizing outcomes and action items
- next_agenda_suggestions: Topics that should be discussed in the next meeting

Be precise. Only extract what was actually discussed — do not hallucinate or infer beyond what's in the transcript. Cite speaker names when attributing ownership."""


async def extract_node(state: PipelineState) -> dict:
    """Stage 2: Extract structured meeting analysis."""
    logger.info("Pipeline Stage 2: Structured extraction")
    try:
        llm = _get_llm(temperature=0.0)
        structured_llm = llm.with_structured_output(MeetingAnalysis)

        transcript = state.get("cleaned_transcript") or state["raw_transcript"]

        response = await structured_llm.ainvoke([
            SystemMessage(content=EXTRACT_SYSTEM_PROMPT),
            HumanMessage(content=f"Analyze this meeting transcript:\n\n{transcript}"),
        ])

        # Get token usage from the underlying response
        analysis_dict = response.model_dump()

        return {
            "analysis": analysis_dict,
            "model_name": "gpt-4o",
        }
    except Exception as e:
        logger.error(f"Extraction stage failed: {e}")
        return {
            "analysis": None,
            "error": f"Extraction failed: {str(e)}",
        }


# ─────────────────────────────────────────────
# Stage 3: Enrichment
# ─────────────────────────────────────────────
ENRICH_SYSTEM_PROMPT = """You are refining meeting analysis output. Given the analysis and participant list:

1. Match action item owners to actual participant names/emails where possible
2. For action items without explicit due dates, suggest reasonable dates based on urgency
   - Mark suggested dates with is_suggested_date: true
3. Verify no action items are duplicated
4. Ensure the follow-up email is professional, concise, and includes all action items
5. Suggest next meeting agenda items based on open questions and unfinished topics

Return the complete refined analysis."""


async def enrich_node(state: PipelineState) -> dict:
    """Stage 3: Enrich analysis with participant data and inferred details."""
    logger.info("Pipeline Stage 3: Enrichment")

    analysis = state.get("analysis")
    if not analysis:
        return {"enriched_analysis": None, "error": "No analysis to enrich"}

    try:
        llm = _get_llm(temperature=0.1)
        structured_llm = llm.with_structured_output(MeetingAnalysis)

        participants_str = ""
        if state.get("participants"):
            participants_str = "\n".join(
                f"- {p.get('name', 'Unknown')} ({p.get('email', 'no email')})"
                for p in state["participants"]
            )
        else:
            participants_str = "No participant list available."

        import json
        analysis_json = json.dumps(analysis, indent=2, default=str)

        response = await structured_llm.ainvoke([
            SystemMessage(content=ENRICH_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Participant list:\n{participants_str}\n\n"
                    f"Current analysis:\n{analysis_json}\n\n"
                    "Please refine and enrich this analysis."
                )
            ),
        ])

        enriched = response.model_dump()

        tokens_used = {}
        return {
            "enriched_analysis": enriched,
            "prompt_tokens": state.get("prompt_tokens", 0)
            + tokens_used.get("prompt_tokens", 0),
            "completion_tokens": state.get("completion_tokens", 0)
            + tokens_used.get("completion_tokens", 0),
        }
    except Exception as e:
        logger.error(f"Enrichment stage failed, using unenriched analysis: {e}")
        return {"enriched_analysis": analysis}


# ─────────────────────────────────────────────
# Graph construction
# ─────────────────────────────────────────────
def _should_continue_after_extract(state: PipelineState) -> str:
    """Decide if we should enrich or end (if extraction failed)."""
    if state.get("analysis") is None:
        return "end"
    return "enrich"


def build_pipeline() -> StateGraph:
    """Build and compile the meeting intelligence LangGraph pipeline."""
    graph = StateGraph(PipelineState)

    # Add nodes
    graph.add_node("cleanup", cleanup_node)
    graph.add_node("extract", extract_node)
    graph.add_node("enrich", enrich_node)

    # Define edges
    graph.set_entry_point("cleanup")
    graph.add_edge("cleanup", "extract")
    graph.add_conditional_edges(
        "extract",
        _should_continue_after_extract,
        {"enrich": "enrich", "end": END},
    )
    graph.add_edge("enrich", END)

    return graph.compile()


# ─────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────
async def run_meeting_pipeline(
    transcript_text: str,
    participants: Optional[list[dict]] = None,
) -> dict:
    """
    Run the full meeting intelligence pipeline.

    Args:
        transcript_text: The full meeting transcript text
        participants: Optional list of participant dicts [{name, email}]

    Returns:
        {
            "analysis": MeetingAnalysis dict,
            "model_name": str,
            "prompt_tokens": int,
            "completion_tokens": int,
            "error": str | None
        }
    """
    pipeline = build_pipeline()

    initial_state: PipelineState = {
        "raw_transcript": transcript_text,
        "participants": participants or [],
        "cleaned_transcript": None,
        "analysis": None,
        "enriched_analysis": None,
        "model_name": "gpt-4o",
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "error": None,
    }

    result = await pipeline.ainvoke(initial_state)

    # Use enriched analysis if available, fall back to base analysis
    final_analysis = result.get("enriched_analysis") or result.get("analysis")

    return {
        "analysis": final_analysis,
        "model_name": result.get("model_name", "gpt-4o"),
        "prompt_tokens": result.get("prompt_tokens", 0),
        "completion_tokens": result.get("completion_tokens", 0),
        "error": result.get("error"),
    }
