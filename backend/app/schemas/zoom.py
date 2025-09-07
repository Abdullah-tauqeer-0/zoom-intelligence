"""
Pydantic schemas for Zoom webhook payloads.
"""

from typing import Any, Optional
from pydantic import BaseModel


class ZoomRecordingFilePayload(BaseModel):
    id: Optional[str] = None
    meeting_id: Optional[str] = None
    recording_start: Optional[str] = None
    recording_end: Optional[str] = None
    file_type: Optional[str] = None  # MP4, M4A, TIMELINE, TRANSCRIPT, CHAT, CC
    file_extension: Optional[str] = None
    file_size: Optional[int] = None
    download_url: Optional[str] = None
    recording_type: Optional[str] = None  # audio_only, shared_screen_with_speaker_view, etc.
    status: Optional[str] = None


class ZoomRecordingPayload(BaseModel):
    uuid: Optional[str] = None
    id: Optional[int] = None
    host_id: Optional[str] = None
    host_email: Optional[str] = None
    topic: Optional[str] = None
    type: Optional[int] = None
    start_time: Optional[str] = None
    duration: Optional[int] = None
    total_size: Optional[int] = None
    recording_count: Optional[int] = None
    recording_files: Optional[list[ZoomRecordingFilePayload]] = None
    participant_audio_files: Optional[list[ZoomRecordingFilePayload]] = None


class ZoomWebhookPayload(BaseModel):
    """Top-level Zoom webhook event payload."""
    event: str  # e.g. "recording.completed", "endpoint.url_validation"
    event_ts: Optional[int] = None
    payload: Optional[dict[str, Any]] = None
    download_token: Optional[str] = None

    # For endpoint.url_validation
    plain_token: Optional[str] = None
