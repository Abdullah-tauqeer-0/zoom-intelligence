"""
CRUD utilities for database operations.
Uses string IDs for cross-database compatibility (SQLite / Postgres).
"""

from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    Integration,
    LLMOutput,
    Meeting,
    RecordingFile,
    Tenant,
    Transcript,
    User,
)


# ── Tenant ──
async def create_tenant(db: AsyncSession, name: str) -> Tenant:
    tenant = Tenant(name=name)
    db.add(tenant)
    await db.flush()
    return tenant


# ── User ──
async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def create_user(
    db: AsyncSession,
    tenant_id: str,
    email: str,
    hashed_password: str,
    full_name: Optional[str] = None,
) -> User:
    user = User(
        tenant_id=tenant_id,
        email=email,
        hashed_password=hashed_password,
        full_name=full_name,
    )
    db.add(user)
    await db.flush()
    return user


# ── Integration ──
async def get_integration(
    db: AsyncSession, tenant_id: str, provider: str
) -> Optional[Integration]:
    result = await db.execute(
        select(Integration).where(
            Integration.tenant_id == tenant_id,
            Integration.provider == provider,
        )
    )
    return result.scalar_one_or_none()


async def upsert_integration(
    db: AsyncSession,
    tenant_id: str,
    provider: str,
    access_token: str,
    refresh_token: Optional[str] = None,
    token_expires_at=None,
    scopes: Optional[str] = None,
    extra_data: Optional[dict] = None,
) -> Integration:
    existing = await get_integration(db, tenant_id, provider)
    if existing:
        existing.access_token = access_token
        existing.refresh_token = refresh_token or existing.refresh_token
        existing.token_expires_at = token_expires_at or existing.token_expires_at
        existing.scopes = scopes or existing.scopes
        existing.extra_data = extra_data or existing.extra_data
        existing.status = "active"
        await db.flush()
        return existing

    integration = Integration(
        tenant_id=tenant_id,
        provider=provider,
        access_token=access_token,
        refresh_token=refresh_token,
        token_expires_at=token_expires_at,
        scopes=scopes,
        extra_data=extra_data,
    )
    db.add(integration)
    await db.flush()
    return integration


# ── Meeting ──
async def get_meeting_by_zoom_uuid(
    db: AsyncSession, zoom_uuid: str
) -> Optional[Meeting]:
    result = await db.execute(
        select(Meeting).where(Meeting.zoom_uuid == zoom_uuid)
    )
    return result.scalar_one_or_none()


async def create_meeting(
    db: AsyncSession,
    tenant_id: str,
    zoom_meeting_id: str,
    zoom_uuid: str,
    topic: Optional[str] = None,
    host_email: Optional[str] = None,
    start_time=None,
    end_time=None,
    duration_minutes: Optional[int] = None,
    participants: Optional[list] = None,
) -> Meeting:
    meeting = Meeting(
        tenant_id=tenant_id,
        zoom_meeting_id=zoom_meeting_id,
        zoom_uuid=zoom_uuid,
        topic=topic,
        host_email=host_email,
        start_time=start_time,
        end_time=end_time,
        duration_minutes=duration_minutes,
        participants=participants,
        status="recording_pending",
    )
    db.add(meeting)
    await db.flush()
    return meeting


async def list_meetings(
    db: AsyncSession,
    tenant_id: str,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Meeting]:
    query = select(Meeting).where(Meeting.tenant_id == tenant_id)
    if status:
        query = query.where(Meeting.status == status)
    query = query.order_by(Meeting.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    return list(result.scalars().all())


async def get_meeting_detail(
    db: AsyncSession, meeting_id: str
) -> Optional[Meeting]:
    result = await db.execute(
        select(Meeting)
        .where(Meeting.id == str(meeting_id))
        .options(
            selectinload(Meeting.recording_files),
            selectinload(Meeting.transcripts),
            selectinload(Meeting.llm_outputs),
            selectinload(Meeting.task_syncs),
        )
    )
    return result.scalar_one_or_none()


async def update_meeting_status(
    db: AsyncSession, meeting_id: str, status: str, error_message: Optional[str] = None
) -> None:
    result = await db.execute(select(Meeting).where(Meeting.id == str(meeting_id)))
    meeting = result.scalar_one_or_none()
    if meeting:
        meeting.status = status
        if error_message is not None:
            meeting.error_message = error_message
        await db.flush()


# ── Recording File ──
async def create_recording_file(
    db: AsyncSession,
    meeting_id: str,
    file_type: str,
    download_url: Optional[str] = None,
    storage_key: Optional[str] = None,
    file_size_bytes: Optional[int] = None,
    duration_seconds: Optional[int] = None,
) -> RecordingFile:
    recording = RecordingFile(
        meeting_id=meeting_id,
        file_type=file_type,
        download_url=download_url,
        storage_key=storage_key,
        file_size_bytes=file_size_bytes,
        duration_seconds=duration_seconds,
    )
    db.add(recording)
    await db.flush()
    return recording


# ── Transcript ──
async def create_transcript(
    db: AsyncSession,
    meeting_id: str,
    source: str,
    segments: list,
    full_text: Optional[str] = None,
    language: str = "en",
    confidence: Optional[str] = None,
) -> Transcript:
    transcript = Transcript(
        meeting_id=meeting_id,
        source=source,
        language=language,
        confidence=confidence,
        segments=segments,
        full_text=full_text,
    )
    db.add(transcript)
    await db.flush()
    return transcript


# ── LLM Output ──
async def create_llm_output(
    db: AsyncSession,
    meeting_id: str,
    output: dict,
    model_name: Optional[str] = None,
    version: int = 1,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
) -> LLMOutput:
    llm_output = LLMOutput(
        meeting_id=meeting_id,
        version=version,
        model_name=model_name,
        output=output,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )
    db.add(llm_output)
    await db.flush()
    return llm_output


async def get_latest_llm_output(
    db: AsyncSession, meeting_id: str
) -> Optional[LLMOutput]:
    result = await db.execute(
        select(LLMOutput)
        .where(LLMOutput.meeting_id == str(meeting_id))
        .order_by(LLMOutput.version.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()
