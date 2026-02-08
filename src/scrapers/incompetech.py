from __future__ import annotations

import asyncio
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from .base import BaseScraper, TrackInfo
from .registry import register

GENRE_MAP: dict[int, str] = {
    2: "African",
    3: "Blues",
    4: "Classical",
    5: "Contemporary",
    6: "Disco",
    7: "Electronica",
    8: "Funk",
    9: "Holiday",
    10: "Horror",
    11: "Jazz",
    12: "Latin",
    13: "Modern",
    14: "Musical",
    15: "Polka",
    16: "Pop",
    18: "Reggae",
    19: "Rock",
    20: "Silent Film Score",
    21: "Ska",
    22: "Soundtrack",
    23: "Stings",
    24: "Unclassifiable",
    25: "Urban",
    26: "World",
}

CATALOG_URL = "https://incompetech.com/music/royalty-free/pieces.json"
DOWNLOAD_BASE = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"


def _parse_duration(length_str: str) -> int | None:
    """Parse 'HH:MM:SS' or 'MM:SS' to total seconds."""
    parts = length_str.strip().split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
    except ValueError:
        pass
    return None


@register
class IncompetechScraper(BaseScraper):
    name = "incompetech"

    def __init__(self, delay: float = 1.0):
        self.delay = delay
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30,
                follow_redirects=True,
                headers={"User-Agent": "MusicScraper/1.0 (personal library tool)"},
            )
        return self._client

    def _make_track(self, entry: dict) -> TrackInfo:
        genre_id = int(entry.get("genre", 0))
        genre_name = GENRE_MAP.get(genre_id, "Unknown")
        filename = entry.get("filename", "")
        download_url = DOWNLOAD_BASE + quote(filename)

        feel = entry.get("feel", "")
        moods = [m.strip() for m in feel.split(",") if m.strip()]

        return TrackInfo(
            title=entry.get("title", "Unknown"),
            artist="Kevin MacLeod",
            source_url=download_url,
            download_url=download_url,
            license="CC BY 4.0",
            source_name="incompetech",
            genre=genre_name,
            mood=moods[0] if moods else "Unknown",
            duration_seconds=_parse_duration(entry.get("length", "")),
            bpm=int(entry["bpm"]) if entry.get("bpm") and str(entry["bpm"]) != "0" else None,
            description=entry.get("description", ""),
            album=entry.get("collection", ""),
            instruments=entry.get("instruments", ""),
            isrc=entry.get("isrc", ""),
            tags=moods,
        )

    async def _fetch_catalog(self) -> list[dict]:
        client = await self._get_client()
        response = await client.get(CATALOG_URL)
        response.raise_for_status()
        return response.json()

    async def search(
        self,
        query: str = "",
        genre: str = "",
        mood: str = "",
        page: int = 1,
    ) -> list[TrackInfo]:
        catalog = await self._fetch_catalog()
        results = []

        for entry in catalog:
            track = self._make_track(entry)

            if query and query.lower() not in track.title.lower():
                continue
            if genre and genre.lower() != track.genre.lower():
                continue
            if mood and mood.lower() not in track.mood.lower():
                continue

            results.append(track)

        page_size = 50
        start = (page - 1) * page_size
        return results[start : start + page_size]

    async def fetch_all(self) -> AsyncIterator[TrackInfo]:
        catalog = await self._fetch_catalog()
        for entry in catalog:
            yield self._make_track(entry)
            await asyncio.sleep(0)  # yield control

    async def get_download_url(self, track: TrackInfo) -> str:
        return track.download_url

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
