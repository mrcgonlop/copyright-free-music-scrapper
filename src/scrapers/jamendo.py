from __future__ import annotations

import asyncio
from typing import AsyncIterator

import httpx

from .base import BaseScraper, TrackInfo
from .registry import register

API_BASE = "https://api.jamendo.com/v3.0"

# Map Jamendo speed values to mood-like labels
SPEED_MAP = {
    "verylow": "Very Calm",
    "low": "Calm",
    "medium": "Moderate",
    "high": "Energetic",
    "veryhigh": "Very Energetic",
}


@register
class JamendoScraper(BaseScraper):
    name = "jamendo"

    def __init__(self, client_id: str = "", delay: float = 1.0):
        self.client_id = client_id
        self.delay = delay
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30,
                follow_redirects=True,
            )
        return self._client

    def _make_track(self, entry: dict) -> TrackInfo:
        musicinfo = entry.get("musicinfo") or {}
        tags_info = musicinfo.get("tags") or {}
        genres = tags_info.get("genres") or []
        instruments = tags_info.get("instruments") or []
        vartags = tags_info.get("vartags") or []

        speed = musicinfo.get("speed", "")
        mood = SPEED_MAP.get(speed, "Unknown")
        # Use vartags as mood if available (e.g. "groovy", "happy")
        if vartags:
            mood = vartags[0].title()

        genre = genres[0].title() if genres else "Unknown"
        license_url = entry.get("license_ccurl", "")

        # Derive a short license label from the CC URL
        license_label = "CC"
        if "by-nc-nd" in license_url:
            license_label = "CC BY-NC-ND"
        elif "by-nc-sa" in license_url:
            license_label = "CC BY-NC-SA"
        elif "by-nc" in license_url:
            license_label = "CC BY-NC"
        elif "by-sa" in license_url:
            license_label = "CC BY-SA"
        elif "by-nd" in license_url:
            license_label = "CC BY-ND"
        elif "by" in license_url:
            license_label = "CC BY"

        download_url = entry.get("audiodownload", "") or entry.get("audio", "")
        source_url = entry.get("shareurl", "") or f"https://www.jamendo.com/track/{entry.get('id', '')}"

        return TrackInfo(
            title=entry.get("name", "Unknown"),
            artist=entry.get("artist_name", "Unknown"),
            source_url=source_url,
            download_url=download_url,
            license=license_label,
            source_name="jamendo",
            genre=genre,
            mood=mood,
            duration_seconds=entry.get("duration"),
            bpm=None,  # Jamendo doesn't provide exact BPM
            description="",
            album=entry.get("album_name", ""),
            instruments=", ".join(instruments),
            isrc="",
            tags=genres + vartags,
        )

    async def _api_request(self, endpoint: str, params: dict) -> dict:
        if not self.client_id:
            raise ValueError(
                "Jamendo client_id is required. "
                "Get one at https://devportal.jamendo.com/ and set MUSIC_JAMENDO_CLIENT_ID in .env"
            )
        params["client_id"] = self.client_id
        params["format"] = "json"
        params.setdefault("include", "musicinfo")

        client = await self._get_client()
        response = await client.get(f"{API_BASE}/{endpoint}/", params=params)
        response.raise_for_status()
        return response.json()

    async def search(
        self,
        query: str = "",
        genre: str = "",
        mood: str = "",
        page: int = 1,
    ) -> list[TrackInfo]:
        params: dict = {
            "limit": 50,
            "offset": (page - 1) * 50,
            "audiodownload_allowed": "true",
        }
        if query:
            params["search"] = query
        if genre:
            params["tags"] = genre.lower()

        data = await self._api_request("tracks", params)
        tracks = [self._make_track(entry) for entry in data.get("results", [])]

        if mood:
            tracks = [t for t in tracks if mood.lower() in t.mood.lower()]

        return tracks

    async def fetch_all(self) -> AsyncIterator[TrackInfo]:
        """Iterate through the entire Jamendo catalog with downloadable tracks."""
        offset = 0
        limit = 200  # max per request

        while True:
            params = {
                "limit": limit,
                "offset": offset,
                "audiodownload_allowed": "true",
                "fullcount": "true",
                "order": "id",
            }

            data = await self._api_request("tracks", params)
            results = data.get("results", [])
            if not results:
                break

            for entry in results:
                if entry.get("audiodownload_allowed"):
                    yield self._make_track(entry)

            headers = data.get("headers", {})
            total = headers.get("results_fullcount", 0)
            offset += limit

            if offset >= total:
                break

            await asyncio.sleep(self.delay)

    async def get_download_url(self, track: TrackInfo) -> str:
        return track.download_url

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
