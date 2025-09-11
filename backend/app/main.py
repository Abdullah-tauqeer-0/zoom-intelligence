"""
Zoom Intelligence Service — FastAPI Application
"""

import logging
import uuid

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.api import auth, webhooks, meetings

settings = get_settings()

# ── Logging ──
logging.basicConfig(
    level=logging.DEBUG if settings.APP_ENV == "development" else logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

# ── Demo analysis data ──
DEMO_ANALYSIS = {
    "summary_short": "Sprint review covering auth module completion, database migration blocker, and deployment planning. Key decision: deploy Monday if migration resolved, otherwise Wednesday.",
    "summary_long": "The team conducted a sprint review with three participants: Alice (Project Lead), Bob (Backend Engineer), and Charlie (Database Engineer).\n\nBob reported completion of the authentication module, implementing JWT tokens with refresh capability. Alice inquired about the database migration, which needs to be done by Friday.\n\nCharlie raised a blocker: a circular dependency in the PostgreSQL schema migration foreign keys. Alice identified this as a risk and assigned Charlie to write up the issue and tag Bob, who agreed to review by Wednesday.\n\nBob also suggested discussing API rate limiting before the next release. Alice agreed and added it to the next meeting agenda.\n\nThe team decided on the deployment date: Monday if the migration is resolved, Wednesday as the fallback. Clear ownership was assigned for each action item.",
    "decisions": [
        {"decision": "Deploy Monday if migration is resolved, otherwise Wednesday", "context": "Contingent on Charlie resolving the circular dependency in the schema migration"},
        {"decision": "API rate limiting discussion added to next meeting agenda", "context": "Bob raised this as important for the next release"}
    ],
    "action_items": [
        {"task": "Write up the circular dependency issue and tag Bob", "owner": "Charlie", "due_date": "2026-02-19", "priority": "high", "is_suggested_date": False},
        {"task": "Review Charlie's database migration issue", "owner": "Bob", "due_date": "2026-02-19", "priority": "high", "is_suggested_date": False},
        {"task": "Resolve PostgreSQL schema migration circular dependency", "owner": "Charlie", "due_date": "2026-02-21", "priority": "high", "is_suggested_date": True},
        {"task": "Prepare API rate limiting proposal for next meeting", "owner": "Bob", "due_date": "2026-02-24", "priority": "medium", "is_suggested_date": True}
    ],
    "risks": [
        {"risk": "Circular dependency in PostgreSQL foreign keys may delay deployment", "mitigation": "Charlie to document the issue; Bob to review by Wednesday"},
        {"risk": "API rate limiting not implemented before release", "mitigation": "Scheduled for discussion in next meeting"}
    ],
    "open_questions": [
        "What is the specific circular dependency in the foreign keys?",
        "Are there any other blockers besides the migration?",
        "What rate limiting strategy should be used (token bucket, sliding window)?"
    ],
    "follow_up_email": "Subject: Sprint Review Summary — Feb 17, 2026\n\nHi team,\n\nHere's a quick summary from today's sprint review:\n\n✅ Completed:\n- Authentication module with JWT + refresh tokens (Bob)\n\n🚧 In Progress:\n- Database migration — blocker identified (circular FK dependency)\n\n📋 Action Items:\n1. Charlie: Write up the circular dependency issue and tag Bob (by Wed)\n2. Bob: Review the migration issue (by Wed)\n3. Charlie: Resolve the migration (by Fri)\n\n📅 Deployment:\n- Target: Monday 2/24 if migration resolved, otherwise Wednesday 2/26\n\n📌 Next Meeting:\n- API rate limiting discussion\n\nBest,\nZoom Intelligence Bot"
}


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Zoom Intelligence Service",
        description=(
            "Automatically transcribe, summarize, and extract action items "
            "from Zoom meeting recordings using LangChain + LangGraph."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # ── CORS ──
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            settings.FRONTEND_URL,
            "http://localhost:3000",
            "http://localhost:3001",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ──
    app.include_router(auth.router)
    app.include_router(webhooks.router)
    app.include_router(meetings.router)

    # ── Startup ──
    @app.on_event("startup")
    async def on_startup():
        logger.info("Starting Zoom Intelligence Service...")
        from app.db.database import engine, Base
        from app.db import models  # noqa: F401 — ensure models are registered

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables ensured.")

    # ── Health Check ──
    @app.get("/health", tags=["system"])
    async def health():
        return {"status": "ok", "version": "0.1.0"}

    # ── Dev-only test endpoint (runs synchronously, no Celery/OpenAI needed) ──
    if settings.APP_ENV == "development":

        @app.post("/webhooks/zoom/test", tags=["dev"])
        async def test_webhook_trigger(
            topic: str = "Sprint Review — Feb 17",
            zoom_uuid: str = None,
        ):
            """
            Dev-only: simulate a full pipeline run.
            Creates a meeting with sample transcript and demo analysis.
            No Celery or OpenAI API key required.
            """
            from sqlalchemy import select
            from app.db.database import async_session_factory
            from app.db import models, crud

            if zoom_uuid is None:
                zoom_uuid = f"test-{uuid.uuid4().hex[:8]}"

            async with async_session_factory() as db:
                # Find the first user's tenant (the registered user)
                result = await db.execute(
                    select(models.User).limit(1)
                )
                user = result.scalar_one_or_none()

                if not user:
                    return {"error": "No registered user found. Register at POST /auth/register first."}

                tenant_id = user.tenant_id

                # Ensure a Zoom integration exists for this tenant
                result = await db.execute(
                    select(models.Integration).where(
                        models.Integration.tenant_id == tenant_id,
                        models.Integration.provider == "zoom",
                    ).limit(1)
                )
                integration = result.scalar_one_or_none()

                if not integration:
                    integration = await crud.upsert_integration(
                        db,
                        tenant_id=tenant_id,
                        provider="zoom",
                        access_token="demo-token",
                    )
                    await db.commit()

                # Check idempotency
                existing = await crud.get_meeting_by_zoom_uuid(db, zoom_uuid)
                if existing:
                    return {
                        "message": "Meeting already exists",
                        "meeting_id": str(existing.id),
                        "status": existing.status,
                    }

                # Create meeting
                meeting = await crud.create_meeting(
                    db,
                    tenant_id=integration.tenant_id,
                    zoom_meeting_id="123456789",
                    zoom_uuid=zoom_uuid,
                    topic=topic,
                    host_email="alice@example.com",
                    duration_minutes=30,
                )

                # Create sample transcript
                sample_transcript = [
                    {"t0": 0.0, "t1": 5.2, "speaker": "Alice", "text": "Good morning everyone, let's get started with our sprint review."},
                    {"t0": 5.5, "t1": 12.0, "speaker": "Bob", "text": "Sure. I finished the authentication module this week. We're using JWT tokens with refresh capability."},
                    {"t0": 12.3, "t1": 20.0, "speaker": "Alice", "text": "Great progress. What about the database migration? We need that done by Friday."},
                    {"t0": 20.5, "t1": 30.0, "speaker": "Charlie", "text": "I'm working on it. There's a blocker with the PostgreSQL schema migration — we have a circular dependency in the foreign keys."},
                    {"t0": 30.5, "t1": 38.0, "speaker": "Alice", "text": "That's a risk. Charlie, can you write up the issue and tag Bob? Bob, can you review by Wednesday?"},
                    {"t0": 38.5, "t1": 45.0, "speaker": "Bob", "text": "Yes, I'll review it. Also, I think we should discuss the API rate limiting before the next release."},
                    {"t0": 45.5, "t1": 55.0, "speaker": "Alice", "text": "Good point. Let's add that to the next meeting agenda. For now, let's decide on the deployment date. I propose next Monday."},
                    {"t0": 55.5, "t1": 62.0, "speaker": "Charlie", "text": "Monday works for me if the migration is resolved. Otherwise we should push to Wednesday."},
                    {"t0": 62.5, "t1": 70.0, "speaker": "Alice", "text": "Agreed. So the decision is: deploy Monday if migration is resolved, otherwise Wednesday. Charlie owns the migration, Bob reviews. Let's wrap up."},
                ]
                sample_text = " ".join(
                    f"{s['speaker']}: {s['text']}" for s in sample_transcript
                )

                await crud.create_transcript(
                    db,
                    meeting_id=meeting.id,
                    source="whisper",
                    segments=sample_transcript,
                    full_text=sample_text,
                    language="en",
                    confidence="0.95",
                )

                # Store pre-computed analysis (demo mode, no LLM call)
                await crud.create_llm_output(
                    db,
                    meeting_id=meeting.id,
                    output=DEMO_ANALYSIS,
                    model_name="gpt-4o (demo)",
                    version=1,
                )

                await crud.update_meeting_status(db, meeting.id, "ready")
                await db.commit()

                return {
                    "message": "✅ Demo meeting created with transcript + analysis",
                    "meeting_id": str(meeting.id),
                    "status": "ready",
                    "view_at": f"http://localhost:3000/meetings/{meeting.id}",
                }

    return app


# ── App instance ──
app = create_app()
