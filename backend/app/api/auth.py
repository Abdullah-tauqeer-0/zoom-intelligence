"""
Authentication routes: register, login, Zoom OAuth connect/callback.
"""

import logging
from datetime import timedelta, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db import crud
from app.db.database import get_db
from app.api.deps import get_current_user
from app.db.models import User
from app.schemas.auth import Token, UserCreate, UserLogin, UserResponse
from app.services.zoom_service import ZoomService

settings = get_settings()
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=Token, status_code=201)
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    """Register a new user and create their tenant."""
    existing = await crud.get_user_by_email(db, user_in.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Create tenant
    tenant_name = user_in.tenant_name or f"{user_in.email}'s Workspace"
    tenant = await crud.create_tenant(db, tenant_name)

    # Create user
    hashed_pw = hash_password(user_in.password)
    user = await crud.create_user(
        db,
        tenant_id=tenant.id,
        email=user_in.email,
        hashed_password=hashed_pw,
        full_name=user_in.full_name,
    )

    # Return JWT
    token = create_access_token(data={"sub": user.email, "tenant_id": str(tenant.id)})
    return Token(access_token=token)


@router.post("/login", response_model=Token)
async def login(user_in: UserLogin, db: AsyncSession = Depends(get_db)):
    """Authenticate and return a JWT."""
    user = await crud.get_user_by_email(db, user_in.email)
    if not user or not verify_password(user_in.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(
        data={"sub": user.email, "tenant_id": str(user.tenant_id)}
    )
    return Token(access_token=token)


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Get the current user profile."""
    return UserResponse(
        id=str(current_user.id),
        email=current_user.email,
        full_name=current_user.full_name,
        tenant_id=str(current_user.tenant_id),
        is_active=current_user.is_active,
    )


@router.post("/zoom/connect")
async def zoom_connect(current_user: User = Depends(get_current_user)):
    """Start Zoom OAuth flow — redirect user to Zoom authorization page."""
    state = str(current_user.tenant_id)
    url = ZoomService.get_oauth_authorize_url(state=state)
    return {"authorization_url": url}


@router.get("/zoom/callback")
async def zoom_callback(
    code: str,
    state: str = "",
    db: AsyncSession = Depends(get_db),
):
    """
    Zoom OAuth callback — exchange code for tokens and store.
    Redirects back to the frontend after success.
    """
    try:
        tokens = await ZoomService.exchange_code_for_tokens(code)

        # Calculate expiry
        expires_in = tokens.get("expires_in", 3600)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

        # Store the integration (state = tenant_id)
        tenant_id = state
        if tenant_id:
            await crud.upsert_integration(
                db,
                tenant_id=tenant_id,
                provider="zoom",
                access_token=tokens["access_token"],
                refresh_token=tokens.get("refresh_token"),
                token_expires_at=expires_at,
                scopes=tokens.get("scope"),
            )
            await db.commit()

        # Redirect to frontend
        return RedirectResponse(
            url=f"{settings.FRONTEND_URL}/settings?zoom=connected"
        )

    except Exception as e:
        logger.error(f"Zoom OAuth callback failed: {e}")
        return RedirectResponse(
            url=f"{settings.FRONTEND_URL}/settings?zoom=error&message={str(e)}"
        )
