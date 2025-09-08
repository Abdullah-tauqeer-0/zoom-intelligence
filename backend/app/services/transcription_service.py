"""
Transcription service: OpenAI Whisper API + Zoom VTT fallback.
"""

import json
import logging
import re
from pathlib import Path
from typing import Optional

import openai

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


class TranscriptionService:
    """Handles audio-to-text transcription via Whisper API or Zoom VTT parsing."""

    def __init__(self):
        self.client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)

    def transcribe_audio(
        self,
        audio_path: Path,
        language: str = "en",
    ) -> dict:
        """
        Transcribe an audio file using OpenAI Whisper API.

        Returns canonical transcript format:
        {
            "segments": [{"t0": float, "t1": float, "speaker": str|null, "text": str}],
            "language": str,
            "confidence": float|null,
            "full_text": str
        }
        """
        logger.info(f"Transcribing audio file: {audio_path}")

        with open(audio_path, "rb") as audio_file:
            response = self.client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                language=language,
                response_format="verbose_json",
                timestamp_granularities=["segment"],
            )

        # Build canonical segments from Whisper response
        segments = []
        if hasattr(response, "segments") and response.segments:
            for seg in response.segments:
                segments.append({
                    "t0": round(seg.get("start", seg.get("t0", 0.0)), 2),
                    "t1": round(seg.get("end", seg.get("t1", 0.0)), 2),
                    "speaker": None,  # Whisper doesn't do diarization
                    "text": seg.get("text", "").strip(),
                })

        full_text = response.text if hasattr(response, "text") else ""

        return {
            "segments": segments,
            "language": response.language if hasattr(response, "language") else language,
            "confidence": None,  # Whisper API doesn't expose per-segment confidence
            "full_text": full_text,
        }

    @staticmethod
    def parse_zoom_vtt(vtt_content: str) -> dict:
        """
        Parse a Zoom VTT transcript file into canonical format.

        Zoom VTT format:
        WEBVTT

        1
        00:00:01.000 --> 00:00:05.000
        Speaker Name: Some text here

        Returns canonical format same as transcribe_audio.
        """
        segments = []
        lines = vtt_content.strip().split("\n")
        i = 0

        # Skip WEBVTT header
        while i < len(lines) and not re.match(r"\d+$", lines[i].strip()):
            i += 1

        while i < len(lines):
            line = lines[i].strip()

            # Skip cue number
            if re.match(r"^\d+$", line):
                i += 1
                continue

            # Parse timestamp line
            ts_match = re.match(
                r"(\d{2}:\d{2}:\d{2}\.\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}\.\d{3})",
                line,
            )
            if ts_match:
                t0 = _vtt_ts_to_seconds(ts_match.group(1))
                t1 = _vtt_ts_to_seconds(ts_match.group(2))

                # Collect text lines until blank line or next cue
                i += 1
                text_lines = []
                while i < len(lines) and lines[i].strip():
                    text_lines.append(lines[i].strip())
                    i += 1

                full_line = " ".join(text_lines)

                # Try to extract speaker name ("Speaker Name: text")
                speaker = None
                text = full_line
                speaker_match = re.match(r"^(.+?):\s*(.+)$", full_line)
                if speaker_match:
                    speaker = speaker_match.group(1).strip()
                    text = speaker_match.group(2).strip()

                segments.append({
                    "t0": round(t0, 2),
                    "t1": round(t1, 2),
                    "speaker": speaker,
                    "text": text,
                })
            else:
                i += 1

        full_text = " ".join(s["text"] for s in segments)

        return {
            "segments": segments,
            "language": "en",
            "confidence": None,
            "full_text": full_text,
        }

    @staticmethod
    def parse_zoom_vtt_file(vtt_path: Path) -> dict:
        """Parse a VTT file from disk."""
        with open(vtt_path, "r", encoding="utf-8") as f:
            return TranscriptionService.parse_zoom_vtt(f.read())


def _vtt_ts_to_seconds(ts: str) -> float:
    """Convert VTT timestamp (HH:MM:SS.mmm) to seconds."""
    parts = ts.split(":")
    hours = int(parts[0])
    minutes = int(parts[1])
    sec_parts = parts[2].split(".")
    seconds = int(sec_parts[0])
    millis = int(sec_parts[1]) if len(sec_parts) > 1 else 0
    return hours * 3600 + minutes * 60 + seconds + millis / 1000.0
