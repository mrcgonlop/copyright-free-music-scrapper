from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncIterator


@dataclass
class TrackInfo:
    """Unified metadata returned by all scrapers."""

    title: str
    artist: str
    source_url: str
    download_url: str
    license: str
    source_name: str
    genre: str = "Unknown"
    mood: str = "Unknown"
    duration_seconds: int | None = None
    bpm: int | None = None
    description: str = ""
    album: str = ""
    instruments: str = ""
    isrc: str = ""
    tags: list[str] = field(default_factory=list)


class BaseScraper(ABC):
    """Abstract base class for music source scrapers."""

    name: str = "base"

    @abstractmethod
    async def search(
        self,
        query: str = "",
        genre: str = "",
        mood: str = "",
        page: int = 1,
    ) -> list[TrackInfo]:
        """Search/browse tracks on the source."""
        ...

    @abstractmethod
    async def fetch_all(self) -> AsyncIterator[TrackInfo]:
        """Yield every discoverable track from the source."""
        ...

    @abstractmethod
    async def get_download_url(self, track: TrackInfo) -> str:
        """Resolve the final download URL for a track."""
        ...
