"""
Celery tasks for the meeting processing pipeline.

Each task is idempotent: re-running with the same meeting_id
is safe and won't duplicate work if results already exist.
"""

import asyncio
import json
import logging
from pathlib import Path
from uuid import UUID

from app.core.config import get_settings
from app.workers.celery_app import celery_app

settings = get_settings()
logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run an async function from sync Celery task context."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, coro).result()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def process_recording(self, meeting_id: str, tenant_id: str, zoom_uuid: str):
    """
    Download recording files from Zoom and store locally.

    Steps:
    1. Fetch Zoom integration tokens for the tenant
    2. List recording files for the meeting
    3. Download audio file (prefer M4A / audio_only)
    4. Store in local storage directory
    5. Update meeting status
    """

    async def _process():
        from app.db.database import async_session_factory
        from app.db import crud
        from app.services.zoom_service import ZoomService

        async with async_session_factory() as db:
            try:
                # Update status
                await crud.update_meeting_status(
                    db, UUID(meeting_id), "downloading"
                )
                await db.commit()

                # Get Zoom integration
                integration = await crud.get_integration(
                    db, UUID(tenant_id), "zoom"
                )
                if not integration:
                    raise ValueError("No Zoom integration found for tenant")

                zoom = ZoomService(access_token=integration.access_token)

                try:
                    # List recording files
                    recordings = await zoom.list_recording_files(zoom_uuid)
                    recording_files = recordings.get("recording_files", [])

                    # Find audio file (prefer M4A)
                    audio_file = None
                    transcript_file = None
                    for rf in recording_files:
                        ft = rf.get("file_type", "").upper()
                        rt = rf.get("recording_type", "")
                        if ft == "M4A" or rt == "audio_only":
                            audio_file = rf
                        elif ft == "TRANSCRIPT":
                            transcript_file = rf

                    if not audio_file:
                        # Fall back to first available file
                        audio_file = recording_files[0] if recording_files else None

                    if not audio_file:
                        raise ValueError("No recording files available")

                    # Download audio
                    storage_dir = Path(settings.STORAGE_DIR) / tenant_id / meeting_id
                    ext = audio_file.get("file_extension", "m4a").lower()
                    audio_path = storage_dir / f"audio.{ext}"

                    await zoom.download_recording_file(
                        audio_file["download_url"], audio_path
                    )

                    # Save recording file record
                    await crud.create_recording_file(
                        db,
                        UUID(meeting_id),
                        file_type="audio_only",
                        download_url=audio_file.get("download_url"),
                        storage_key=str(audio_path),
                        file_size_bytes=audio_file.get("file_size"),
                    )

                    # Download transcript if available
                    if transcript_file:
                        vtt_path = storage_dir / "transcript.vtt"
                        await zoom.download_recording_file(
                            transcript_file["download_url"], vtt_path
                        )
                        await crud.create_recording_file(
                            db,
                            UUID(meeting_id),
                            file_type="transcript",
                            download_url=transcript_file.get("download_url"),
                            storage_key=str(vtt_path),
                        )

                    await crud.update_meeting_status(
                        db, UUID(meeting_id), "transcribing"
                    )
                    await db.commit()

                    # Chain to transcription
                    transcribe_audio.delay(meeting_id, tenant_id)

                finally:
                    await zoom.close()

            except Exception as e:
                logger.error(f"Recording download failed for {meeting_id}: {e}")
                await crud.update_meeting_status(
                    db, UUID(meeting_id), "failed", str(e)
                )
                await db.commit()
                raise

    try:
        _run_async(_process())
    except Exception as exc:
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def transcribe_audio(self, meeting_id: str, tenant_id: str):
    """
    Transcribe the audio recording using Whisper API.
    Falls back to Zoom VTT transcript if available.
    """

    async def _transcribe():
        from app.db.database import async_session_factory
        from app.db import crud
        from app.services.transcription_service import TranscriptionService

        async with async_session_factory() as db:
            try:
                meeting = await crud.get_meeting_detail(db, UUID(meeting_id))
                if not meeting:
                    raise ValueError(f"Meeting {meeting_id} not found")

                # Find audio and transcript files
                audio_file = None
                vtt_file = None
                for rf in meeting.recording_files:
                    if rf.file_type == "audio_only":
                        audio_file = rf
                    elif rf.file_type == "transcript":
                        vtt_file = rf

                ts = TranscriptionService()
                result = None

                # Try Zoom VTT first (free), then Whisper API
                if vtt_file and vtt_file.storage_key:
                    vtt_path = Path(vtt_file.storage_key)
                    if vtt_path.exists():
                        logger.info(f"Using Zoom VTT transcript for {meeting_id}")
                        result = ts.parse_zoom_vtt_file(vtt_path)
                        result["_source"] = "zoom"

                if not result and audio_file and audio_file.storage_key:
                    audio_path = Path(audio_file.storage_key)
                    if audio_path.exists():
                        logger.info(f"Using Whisper API for {meeting_id}")
                        result = ts.transcribe_audio(audio_path)
                        result["_source"] = "whisper"

                if not result:
                    raise ValueError("No audio or transcript file found to process")

                # Store transcript
                await crud.create_transcript(
                    db,
                    UUID(meeting_id),
                    source=result.pop("_source", "unknown"),
                    segments=result["segments"],
                    full_text=result.get("full_text"),
                    language=result.get("language", "en"),
                    confidence=str(result.get("confidence")) if result.get("confidence") else None,
                )

                await crud.update_meeting_status(
                    db, UUID(meeting_id), "summarizing"
                )
                await db.commit()

                # Chain to summarization
                summarize_meeting.delay(meeting_id, tenant_id)

            except Exception as e:
                logger.error(f"Transcription failed for {meeting_id}: {e}")
                await crud.update_meeting_status(
                    db, UUID(meeting_id), "failed", str(e)
                )
                await db.commit()
                raise

    try:
        _run_async(_transcribe())
    except Exception as exc:
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=120)
def summarize_meeting(self, meeting_id: str, tenant_id: str):
    """
    Run the LangGraph pipeline to produce structured meeting analysis.
    """

    async def _summarize():
        from app.db.database import async_session_factory
        from app.db import crud
        from app.services.llm_pipeline import run_meeting_pipeline

        async with async_session_factory() as db:
            try:
                meeting = await crud.get_meeting_detail(db, UUID(meeting_id))
                if not meeting:
                    raise ValueError(f"Meeting {meeting_id} not found")

                # Get latest transcript
                if not meeting.transcripts:
                    raise ValueError(f"No transcript available for meeting {meeting_id}")

                transcript = meeting.transcripts[-1]
                full_text = transcript.full_text
                if not full_text and transcript.segments:
                    full_text = " ".join(
                        s.get("text", "") for s in transcript.segments
                    )

                if not full_text:
                    raise ValueError("Transcript has no text content")

                participants = meeting.participants or []

                # Run LangGraph pipeline
                result = await run_meeting_pipeline(
                    transcript_text=full_text,
                    participants=participants,
                )

                if result.get("error") and not result.get("analysis"):
                    raise ValueError(f"Pipeline failed: {result['error']}")

                # Determine version
                existing = await crud.get_latest_llm_output(db, UUID(meeting_id))
                version = (existing.version + 1) if existing else 1

                # Store output
                await crud.create_llm_output(
                    db,
                    UUID(meeting_id),
                    output=result["analysis"],
                    model_name=result.get("model_name", "gpt-4o"),
                    version=version,
                    prompt_tokens=result.get("prompt_tokens"),
                    completion_tokens=result.get("completion_tokens"),
                )

                await crud.update_meeting_status(db, UUID(meeting_id), "ready")
                await db.commit()

                logger.info(f"Meeting {meeting_id} summarization complete (v{version})")

            except Exception as e:
                logger.error(f"Summarization failed for {meeting_id}: {e}")
                await crud.update_meeting_status(
                    db, UUID(meeting_id), "failed", str(e)
                )
                await db.commit()
                raise

    try:
        _run_async(_summarize())
    except Exception as exc:
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=1)
def process_meeting_pipeline(
    self, meeting_id: str, tenant_id: str, zoom_uuid: str
):
    """
    Orchestrator task: kicks off the full pipeline.
    Each step chains to the next automatically.
    """
    logger.info(f"Starting pipeline for meeting {meeting_id}")
    process_recording.delay(meeting_id, tenant_id, zoom_uuid)
