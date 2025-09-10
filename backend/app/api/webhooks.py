"""
Zoom webhook receiver.

Handles:
- endpoint.url_validation (Zoom challenge-response)
- recording.completed (triggers the processing pipeline)
"""

import hashlib
import hmac
import logging

from fastapi import APIRouter, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends

from app.core.config import get_settings
from app.core.security import verify_zoom_webhook_signature
from app.db import crud
from app.db.database import get_db
from app.schemas.zoom import ZoomWebhookPayload

settings = get_settings()
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/zoom")
async def zoom_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_zm_request_timestamp: str = Header(default="", alias="x-zm-request-timestamp"),
    x_zm_signature: str = Header(default="", alias="x-zm-signature"),
):
    """
    Receive and process Zoom webhook events.

    Zoom first sends a URL validation challenge, then
    sends event payloads for recording.completed etc.
    """
    body = await request.body()
    payload_json = await request.json()

    # ── Handle URL Validation Challenge ──
    event = payload_json.get("event", "")
    if event == "endpoint.url_validation":
        plain_token = payload_json.get("payload", {}).get("plainToken", "")
        if not plain_token:
            raise HTTPException(400, "Missing plainToken")

        # Hash the token with the webhook secret
        hash_value = hmac.new(
            settings.ZOOM_WEBHOOK_SECRET_TOKEN.encode("utf-8"),
            plain_token.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        return {
            "plainToken": plain_token,
            "encryptedToken": hash_value,
        }

    # ── Verify Webhook Signature ──
    if settings.ZOOM_WEBHOOK_SECRET_TOKEN and x_zm_request_timestamp:
        is_valid = verify_zoom_webhook_signature(
            body, x_zm_request_timestamp, x_zm_signature
        )
        if not is_valid:
            logger.warning("Invalid Zoom webhook signature")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature",
            )

    # ── Handle recording.completed ──
    if event == "recording.completed":
        await _handle_recording_completed(payload_json, db)
        return {"status": "ok"}

    # ── Handle recording.transcript_completed ──
    if event == "recording.transcript_completed":
        logger.info("Transcript completed event received — handled via recording.completed flow")
        return {"status": "ok"}

    logger.info(f"Unhandled Zoom webhook event: {event}")
    return {"status": "ignored", "event": event}


async def _handle_recording_completed(payload_json: dict, db: AsyncSession):
    """Process a recording.completed webhook event."""
    payload = payload_json.get("payload", {})
    obj = payload.get("object", {})

    zoom_uuid = obj.get("uuid", "")
    zoom_meeting_id = str(obj.get("id", ""))
    topic = obj.get("topic", "")
    host_email = obj.get("host_email", "")
    start_time = obj.get("start_time")
    duration = obj.get("duration")

    if not zoom_uuid:
        logger.error("recording.completed webhook missing meeting UUID")
        return

    # Idempotency check
    existing = await crud.get_meeting_by_zoom_uuid(db, zoom_uuid)
    if existing:
        logger.info(f"Meeting {zoom_uuid} already exists, skipping duplicate webhook")
        return

    # Find the tenant by looking up the host's Zoom integration
    # For MVP, we'll create a meeting under the first matching integration
    # In production, you'd match by host_email or account_id
    from sqlalchemy import select
    from app.db.models import Integration
    result = await db.execute(
        select(Integration).where(
            Integration.provider == "zoom",
            Integration.status == "active",
        ).limit(1)
    )
    integration = result.scalar_one_or_none()

    if not integration:
        logger.warning(f"No active Zoom integration found for recording webhook (host: {host_email})")
        return

    tenant_id = integration.tenant_id

    # Create meeting record
    meeting = await crud.create_meeting(
        db,
        tenant_id=tenant_id,
        zoom_meeting_id=zoom_meeting_id,
        zoom_uuid=zoom_uuid,
        topic=topic,
        host_email=host_email,
        start_time=start_time,
        duration_minutes=duration,
    )
    await db.commit()

    logger.info(f"Created meeting {meeting.id} for Zoom meeting {zoom_uuid}")

    # Enqueue the processing pipeline
    from app.workers.tasks import process_meeting_pipeline
    process_meeting_pipeline.delay(
        str(meeting.id),
        str(tenant_id),
        zoom_uuid,
    )
