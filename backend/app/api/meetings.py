"""
Meeting API routes: list, detail, approve, rerun, delete.
"""

import logging
import shutil
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db import crud
from app.db.database import get_db
from app.db.models import User

settings = get_settings()
from app.schemas.meetings import (
    LLMOutputResponse,
    MeetingDetailResponse,
    MeetingListItem,
    RecordingFileResponse,
    TranscriptResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/meetings", tags=["meetings"])


@router.get("", response_model=list[MeetingListItem])
async def list_meetings(
    status_filter: str = Query(default=None, alias="status"),
    limit: int = Query(default=50, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List processed meetings for the current user's tenant."""
    meetings = await crud.list_meetings(
        db,
        tenant_id=current_user.tenant_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return [
        MeetingListItem(
            id=str(m.id),
            zoom_meeting_id=m.zoom_meeting_id,
            topic=m.topic,
            host_email=m.host_email,
            start_time=m.start_time,
            duration_minutes=m.duration_minutes,
            status=m.status,
            created_at=m.created_at,
        )
        for m in meetings
    ]


@router.get("/{meeting_id}", response_model=MeetingDetailResponse)
async def get_meeting(
    meeting_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get full meeting details including transcript, summary, action items."""
    meeting = await crud.get_meeting_detail(db, UUID(meeting_id))
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")

    # Ensure tenant match
    if meeting.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Access denied")

    return MeetingDetailResponse(
        id=str(meeting.id),
        zoom_meeting_id=meeting.zoom_meeting_id,
        zoom_uuid=meeting.zoom_uuid,
        topic=meeting.topic,
        host_email=meeting.host_email,
        start_time=meeting.start_time,
        end_time=meeting.end_time,
        duration_minutes=meeting.duration_minutes,
        participants=meeting.participants,
        status=meeting.status,
        error_message=meeting.error_message,
        recording_files=[
            RecordingFileResponse(
                id=str(rf.id),
                file_type=rf.file_type,
                storage_key=rf.storage_key,
                file_size_bytes=rf.file_size_bytes,
                duration_seconds=rf.duration_seconds,
            )
            for rf in meeting.recording_files
        ],
        transcripts=[
            TranscriptResponse(
                id=str(t.id),
                source=t.source,
                language=t.language,
                confidence=t.confidence,
                segments=t.segments,
                full_text=t.full_text,
            )
            for t in meeting.transcripts
        ],
        llm_outputs=[
            LLMOutputResponse(
                id=str(o.id),
                version=o.version,
                model_name=o.model_name,
                output=o.output,
                created_at=o.created_at,
            )
            for o in meeting.llm_outputs
        ],
        created_at=meeting.created_at,
        updated_at=meeting.updated_at,
    )


@router.post("/{meeting_id}/approve")
async def approve_meeting(
    meeting_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Approve the meeting analysis — locks the output."""
    meeting = await crud.get_meeting_detail(db, UUID(meeting_id))
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if meeting.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Access denied")
    if meeting.status not in ("ready", "approved"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve meeting in '{meeting.status}' status",
        )

    await crud.update_meeting_status(db, UUID(meeting_id), "approved")
    return {"status": "approved", "meeting_id": meeting_id}


@router.post("/{meeting_id}/rerun")
async def rerun_meeting(
    meeting_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Re-run the summarization pipeline for a meeting."""
    meeting = await crud.get_meeting_detail(db, UUID(meeting_id))
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if meeting.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Access denied")

    if not meeting.transcripts:
        raise HTTPException(
            status_code=400,
            detail="No transcript available to re-process",
        )

    await crud.update_meeting_status(db, UUID(meeting_id), "summarizing")
    await db.commit()

    from app.workers.tasks import summarize_meeting
    summarize_meeting.delay(str(meeting.id), str(meeting.tenant_id))

    return {"status": "rerun_queued", "meeting_id": meeting_id}


@router.delete("/{meeting_id}", status_code=204)
async def delete_meeting(
    meeting_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Hard delete a meeting and all related data (GDPR-style)."""
    meeting = await crud.get_meeting_detail(db, UUID(meeting_id))
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if meeting.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Delete from storage
    storage_path = Path(settings.STORAGE_DIR) / str(meeting.tenant_id) / meeting_id
    if storage_path.exists():
        shutil.rmtree(storage_path)

    # Delete from DB (cascade deletes related records)
    await db.delete(meeting)

    return None
