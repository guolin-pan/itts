"""Abstract TTS backend interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from ..schemas import Voice


class AbstractTTS(ABC):
    """Backend that lists available voices and synthesizes audio for them."""

    backend_id: str = "abstract"

    @abstractmethod
    def list_voices(self) -> list[Voice]:
        """Return the list of voices this backend supports."""

    @abstractmethod
    def has_voice(self, voice_id: str) -> bool:
        """Return True if voice_id is known."""

    @abstractmethod
    def preview_path(self, voice_id: str) -> Path:
        """Return the absolute path to a small pre-recorded preview clip."""

    @abstractmethod
    async def synthesize(self, text: str, voice_id: str, out_path: Path) -> None:
        """Generate an MP3 for `text` using `voice_id` and write it to out_path.

        Implementations may overwrite an existing file at out_path.
        """

    async def bootstrap_assets(self) -> None:
        """Optional: ensure any backend-specific assets exist on disk.

        Called once at application startup, and again as a fallback when a
        preview file is missing at request time. Default implementation is a
        no-op.
        """
        return None
