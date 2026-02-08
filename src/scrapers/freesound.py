from __future__ import annotations

import asyncio
from typing import AsyncIterator

import httpx

from .base import BaseScraper, TrackInfo
from .registry import register

API_BASE = "https://freesound.org/apiv2"

# License display names
LICENSE_MAP = {
    "Attribution": "CC BY",
    "Attribution NonCommercial": "CC BY-NC",
    "Creative Commons 0": "CC0",
}


@register
class FreesoundScraper(BaseScraper):
    name = "freesound"

    def __init__(self, api_key: str = "", delay: float = 1.0):
        self.api_key = api_key
        self.delay = delay
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            if not self.api_key:
                raise ValueError(
                    "Freesound API key is required. "
                    "Get one at https://freesound.org/apiv2/apply and set MUSIC_FREESOUND_API_KEY in .env"
                )
            self._client = httpx.AsyncClient(
                timeout=30,
                follow_redirects=True,
                headers={"Authorization": f"Token {self.api_key}"},
            )
        return self._client

    def _make_track(self, entry: dict) -> TrackInfo:
        tags = entry.get("tags", [])
        license_raw = entry.get("license", "")

        # Parse license from URL like "https://creativecommons.org/licenses/by/4.0/"
        license_label = "CC"
        for key, label in LICENSE_MAP.items():
            if key.lower() in license_raw.lower():
                license_label = label
                break

        # Use tags for genre/mood heuristics
        genre = "Sound Effect"
        mood = "Unknown"
        genre_keywords = {
            "music": "Music", "ambient": "Ambient", "electronic": "Electronic",
            "drum": "Percussion", "bass": "Bass", "guitar": "Guitar",
            "piano": "Piano", "synth": "Electronic", "vocal": "Vocal",
            "nature": "Nature", "field-recording": "Field Recording",
        }
        for tag in tags:
            tag_lower = tag.lower()
            for keyword, genre_name in genre_keywords.items():
                if keyword in tag_lower:
                    genre = genre_name
                    break

        mood_keywords = ["relaxing", "calm", "happy", "sad", "dark", "bright",
                         "energetic", "peaceful", "dramatic", "scary", "upbeat"]
        for tag in tags:
            if tag.lower() in mood_keywords:
                mood = tag.title()
                break

        # Preview URLs from the response
        previews = entry.get("previews", {})
        download_url = previews.get("preview-hq-mp3", "") or previews.get("preview-lq-mp3", "")

        source_url = f"https://freesound.org/people/{entry.get('username', '')}/sounds/{entry.get('id', '')}/"

        return TrackInfo(
            title=entry.get("name", "Unknown"),
            artist=entry.get("username", "Unknown"),
            source_url=source_url,
            download_url=download_url,
            license=license_label,
            source_name="freesound",
            genre=genre,
            mood=mood,
            duration_seconds=int(entry.get("duration", 0)) if entry.get("duration") else None,
            bpm=None,  # Available via analysis but not in search results by default
            description=entry.get("description", "")[:500],
            album="",
            instruments="",
            isrc="",
            tags=tags[:20],  # Limit tag count
        )

    async def _api_request(self, endpoint: str, params: dict) -> dict:
        client = await self._get_client()
        response = await client.get(f"{API_BASE}/{endpoint}", params=params)
        response.raise_for_status()
        return response.json()

    async def search(
        self,
        query: str = "",
        genre: str = "",
        mood: str = "",
        page: int = 1,
    ) -> list[TrackInfo]:
        search_terms = []
        if query:
            search_terms.append(query)
        if genre:
            search_terms.append(genre)
        if mood:
            search_terms.append(mood)

        params: dict = {
            "query": " ".join(search_terms) if search_terms else "music",
            "page": page,
            "page_size": 50,
            "fields": "id,name,tags,username,license,duration,description,previews",
            "filter": 'duration:[10 TO *]',  # Skip very short clips
        }

        data = await self._api_request("search/text/", params)
        return [self._make_track(entry) for entry in data.get("results", [])]

    async def fetch_all(self) -> AsyncIterator[TrackInfo]:
        """Iterate through Freesound music-tagged sounds."""
        page = 1
        max_pages = 100  # Safety limit (~15K sounds)

        while page <= max_pages:
            params = {
                "query": "music",
                "page": page,
                "page_size": 150,
                "fields": "id,name,tags,username,license,duration,description,previews",
                "filter": 'duration:[10 TO *]',
                "sort": "created_desc",
            }

            try:
                data = await self._api_request("search/text/", params)
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    # Rate limited, wait and retry
                    await asyncio.sleep(10)
                    continue
                raise

            results = data.get("results", [])
            if not results:
                break

            for entry in results:
                yield self._make_track(entry)

            if not data.get("next"):
                break

            page += 1
            await asyncio.sleep(self.delay)

    async def get_download_url(self, track: TrackInfo) -> str:
        return track.download_url

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
