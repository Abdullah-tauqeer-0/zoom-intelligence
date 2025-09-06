"""
Pydantic schemas for meeting API responses and LLM structured outputs.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel


# ── Action Item ──
class ActionItem(BaseModel):
    task: str
    owner: Optional[str] = None
    due_date: Optional[str] = None  # YYYY-MM-DD or null
    priority: str = "medium"  # low | medium | high
    is_suggested_date: bool = False


class Decision(BaseModel):
    decision: str
    context: Optional[str] = None


class Risk(BaseModel):
    risk: str
    mitigation: Optional[str] = None


# ── LLM Structured Output ──
class MeetingAnalysis(BaseModel):
    """The complete structured output from the LLM pipeline."""
    summary_short: str
    summary_long: str
    decisions: list[Decision] = []
    action_items: list[ActionItem] = []
    risks: list[Risk] = []
    open_questions: list[str] = []
    follow_up_email: Optional[str] = None
    next_agenda_suggestions: list[str] = []


# ── Transcript Segment ──
class TranscriptSegment(BaseModel):
    t0: float
    t1: float
    speaker: Optional[str] = None
    text: str


# ── API Response Schemas ──
class RecordingFileResponse(BaseModel):
    id: str
    file_type: str
    storage_key: Optional[str] = None
    file_size_bytes: Optional[int] = None
    duration_seconds: Optional[int] = None

    class Config:
        from_attributes = True


class TranscriptResponse(BaseModel):
    id: str
    source: str
    language: str
    confidence: Optional[str] = None
    segments: list[dict]
    full_text: Optional[str] = None

    class Config:
        from_attributes = True


class LLMOutputResponse(BaseModel):
    id: str
    version: int
    model_name: Optional[str] = None
    output: dict  # MeetingAnalysis as dict
    created_at: datetime

    class Config:
        from_attributes = True


class MeetingListItem(BaseModel):
    id: str
    zoom_meeting_id: Optional[str] = None
    topic: Optional[str] = None
    host_email: Optional[str] = None
    start_time: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class MeetingDetailResponse(BaseModel):
    id: str
    zoom_meeting_id: Optional[str] = None
    zoom_uuid: Optional[str] = None
    topic: Optional[str] = None
    host_email: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    participants: Optional[list[dict]] = None
    status: str
    error_message: Optional[str] = None
    recording_files: list[RecordingFileResponse] = []
    transcripts: list[TranscriptResponse] = []
    llm_outputs: list[LLMOutputResponse] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
