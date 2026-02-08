from __future__ import annotations

import re
from pathlib import Path


class FileOrganizer:
    """Places downloaded files into genre/mood directory structure."""

    def __init__(self, root: Path):
        self.root = root

    def get_path(self, genre: str, mood: str, title: str, artist: str) -> Path:
        safe_genre = self._sanitize(genre) or "Unknown"
        safe_mood = self._sanitize(mood) or "Unknown"
        safe_filename = self._sanitize(f"{artist} - {title}") + ".mp3"
        path = self.root / safe_genre / safe_mood / safe_filename
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def _sanitize(name: str) -> str:
        """Remove filesystem-unsafe characters."""
        return re.sub(r'[<>:"/\\|?*]', "_", name).strip()
