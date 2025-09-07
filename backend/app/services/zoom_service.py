"""
Zoom API service: OAuth flow, recording download, transcript fetch.
"""

import logging
from pathlib import Path
from typing import Optional

import httpx

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

ZOOM_OAUTH_AUTHORIZE_URL = "https://zoom.us/oauth/authorize"
ZOOM_OAUTH_TOKEN_URL = "https://zoom.us/oauth/token"
ZOOM_API_BASE = "https://api.zoom.us/v2"


class ZoomService:
    """Handles all Zoom API interactions."""

    def __init__(self, access_token: str, download_token: Optional[str] = None):
        self.access_token = access_token
        self.download_token = download_token
        self._client = httpx.AsyncClient(
            timeout=60.0,
            headers={"Authorization": f"Bearer {self.access_token}"},
        )

    async def close(self):
        await self._client.aclose()

    # ── OAuth helpers (class methods) ──

    @staticmethod
    def get_oauth_authorize_url(state: str = "") -> str:
        """Build the Zoom OAuth authorization URL."""
        params = {
            "response_type": "code",
            "client_id": settings.ZOOM_CLIENT_ID,
            "redirect_uri": settings.ZOOM_REDIRECT_URI,
        }
        if state:
            params["state"] = state
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{ZOOM_OAUTH_AUTHORIZE_URL}?{query}"

    @staticmethod
    async def exchange_code_for_tokens(code: str) -> dict:
        """
        Exchange an authorization code for access/refresh tokens.
        Returns: {access_token, refresh_token, expires_in, token_type, scope}
        """
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                ZOOM_OAUTH_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.ZOOM_REDIRECT_URI,
                },
                auth=(settings.ZOOM_CLIENT_ID, settings.ZOOM_CLIENT_SECRET),
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def refresh_access_token(refresh_token: str) -> dict:
        """Refresh an expired access token."""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                ZOOM_OAUTH_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
                auth=(settings.ZOOM_CLIENT_ID, settings.ZOOM_CLIENT_SECRET),
            )
            resp.raise_for_status()
            return resp.json()

    # ── Recording APIs ──

    async def list_recording_files(self, meeting_uuid: str) -> dict:
        """
        List recording files for a given meeting.
        Zoom API: GET /meetings/{meetingId}/recordings
        """
        # Double-encode UUID if it starts with / or contains //
        encoded_uuid = meeting_uuid
        if meeting_uuid.startswith("/") or "//" in meeting_uuid:
            import urllib.parse
            encoded_uuid = urllib.parse.quote(
                urllib.parse.quote(meeting_uuid, safe=""), safe=""
            )

        url = f"{ZOOM_API_BASE}/meetings/{encoded_uuid}/recordings"
        resp = await self._client.get(url)
        resp.raise_for_status()
        return resp.json()

    async def download_recording_file(
        self,
        download_url: str,
        save_path: Path,
    ) -> Path:
        """
        Download a recording file from Zoom.
        Uses the download_token if provided (from webhook payload).
        """
        # Append download token to URL
        url = download_url
        if self.download_token:
            separator = "&" if "?" in url else "?"
            url = f"{url}{separator}access_token={self.download_token}"

        save_path.parent.mkdir(parents=True, exist_ok=True)

        async with httpx.AsyncClient(timeout=300.0, follow_redirects=True) as client:
            headers = {}
            if not self.download_token:
                headers["Authorization"] = f"Bearer {self.access_token}"

            async with client.stream("GET", url, headers=headers) as response:
                response.raise_for_status()
                with open(save_path, "wb") as f:
                    async for chunk in response.aiter_bytes(chunk_size=8192):
                        f.write(chunk)

        logger.info(f"Downloaded recording to {save_path}")
        return save_path

    async def get_meeting_details(self, meeting_id: str) -> dict:
        """Fetch meeting details including participants."""
        url = f"{ZOOM_API_BASE}/meetings/{meeting_id}"
        resp = await self._client.get(url)
        resp.raise_for_status()
        return resp.json()

    async def get_meeting_participants(self, meeting_uuid: str) -> list:
        """Fetch participant list for a past meeting."""
        try:
            encoded_uuid = meeting_uuid
            if meeting_uuid.startswith("/") or "//" in meeting_uuid:
                import urllib.parse
                encoded_uuid = urllib.parse.quote(
                    urllib.parse.quote(meeting_uuid, safe=""), safe=""
                )

            url = f"{ZOOM_API_BASE}/past_meetings/{encoded_uuid}/participants"
            resp = await self._client.get(url)
            resp.raise_for_status()
            data = resp.json()
            return data.get("participants", [])
        except Exception as e:
            logger.warning(f"Failed to fetch participants: {e}")
            return []
