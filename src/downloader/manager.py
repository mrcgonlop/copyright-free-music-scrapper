from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import httpx
from rich.progress import Progress, SpinnerColumn, TextColumn

from src.db.models import Track
from src.scrapers.base import TrackInfo

from .organizer import FileOrganizer
from .tagger import AudioTagger

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from src.config import AppConfig


class DownloadManager:
    """Orchestrates downloading, organizing, and tagging tracks."""

    def __init__(self, session: Session, config: AppConfig):
        self.session = session
        self.config = config
        self.organizer = FileOrganizer(Path(config.download_root))
        self.tagger = AudioTagger()
        self._client: httpx.AsyncClient | None = None
        self._semaphore = asyncio.Semaphore(config.download_concurrency)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=60,
                follow_redirects=True,
                headers={"User-Agent": self.config.user_agent},
            )
        return self._client

    async def download_track(self, track: Track) -> Path:
        """Download a single track, organize it, and tag it."""
        target_path = self.organizer.get_path(
            track.genre, track.mood, track.title, track.artist
        )

        client = await self._get_client()
        async with self._semaphore:
            async with client.stream("GET", track.download_url) as response:
                response.raise_for_status()
                with open(target_path, "wb") as f:
                    async for chunk in response.aiter_bytes(8192):
                        f.write(chunk)

        self.tagger.tag_file(target_path, track)

        track.is_downloaded = True
        track.local_path = str(target_path)
        track.downloaded_at = datetime.utcnow()
        track.file_size_bytes = target_path.stat().st_size
        self.session.commit()

        return target_path

    async def download_batch(self, tracks: list[Track]) -> list[Path]:
        """Download multiple tracks concurrently."""
        tasks = [self.download_track(track) for track in tracks]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        paths = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                print(f"  Failed to download '{tracks[i].title}': {result}")
            else:
                paths.append(result)
        return paths

    def store_track_info(self, info: TrackInfo) -> Track | None:
        """Store a TrackInfo in the database, skip if already exists."""
        existing = (
            self.session.query(Track)
            .filter_by(source_url=info.source_url)
            .first()
        )
        if existing:
            return None

        track = Track(
            title=info.title,
            artist=info.artist,
            album=info.album,
            genre=info.genre,
            mood=info.mood,
            duration_seconds=info.duration_seconds,
            bpm=info.bpm,
            description=info.description,
            instruments=info.instruments,
            tags=json.dumps(info.tags),
            source_name=info.source_name,
            source_url=info.source_url,
            download_url=info.download_url,
            license=info.license,
            isrc=info.isrc,
        )
        self.session.add(track)
        self.session.commit()
        return track

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
