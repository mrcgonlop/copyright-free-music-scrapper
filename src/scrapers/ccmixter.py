from __future__ import annotations

import asyncio
from typing import AsyncIterator

import httpx

from .base import BaseScraper, TrackInfo
from .registry import register

# ccMixter sends very large HTTP headers (Set-Cookie, etc.)
# Increase h11's receive buffer limit from the default 16KB
import httpcore._async.http11 as _async_h11
import httpcore._sync.http11 as _sync_h11
_async_h11.AsyncHTTP11Connection.MAX_INCOMPLETE_EVENT_SIZE = 1024 * 1024  # 1MB
_sync_h11.HTTP11Connection.MAX_INCOMPLETE_EVENT_SIZE = 1024 * 1024

API_BASE = "http://ccmixter.org/api/query"


@register
class CcMixterScraper(BaseScraper):
    name = "ccmixter"

    def __init__(self, delay: float = 1.5):
        self.delay = delay
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            # ccMixter sends large response headers; disable keep-alive
            # to avoid h11 buffer overflow on connection reuse
            self._client = httpx.AsyncClient(
                timeout=60,
                follow_redirects=True,
                headers={
                    "User-Agent": "MusicScraper/1.0 (personal library tool)",
                    "Connection": "close",
                },
                verify=False,  # ccmixter has cert issues
            )
        return self._client

    def _make_track(self, entry: dict) -> TrackInfo:
        tags_str = entry.get("upload_tags", "")
        tags = [t.strip() for t in tags_str.split(",") if t.strip()]

        # Parse license
        license_name = entry.get("license_name", "")
        license_label = "CC"
        if "Noncommercial" in license_name or "NonCommercial" in license_name:
            license_label = "CC BY-NC"
        elif "Attribution" in license_name:
            license_label = "CC BY"

        # Get download URL from files array
        files = entry.get("files", [])
        download_url = ""
        duration_seconds = None
        for f in files:
            dl = f.get("download_url", "")
            if dl:
                download_url = dl
                # Parse duration from file_format_info
                fmt_info = f.get("file_format_info", {})
                if isinstance(fmt_info, dict):
                    ps = fmt_info.get("ps")
                    if ps:
                        try:
                            duration_seconds = int(float(ps))
                        except (ValueError, TypeError):
                            pass
                break

        source_url = entry.get("file_page_url", "")
        if not source_url:
            upload_id = entry.get("upload_id", "")
            source_url = f"https://ccmixter.org/files/id/{upload_id}" if upload_id else ""

        # Try to extract BPM from upload_extra if available
        bpm = None
        extra = entry.get("upload_extra", "")
        if isinstance(extra, dict):
            bpm_val = extra.get("bpm")
            if bpm_val:
                try:
                    bpm = int(float(bpm_val))
                except (ValueError, TypeError):
                    pass

        # Genre/mood from tags
        genre = "Remix"
        mood = "Unknown"
        genre_keywords = {
            "hip_hop": "Hip Hop", "electronic": "Electronic", "ambient": "Ambient",
            "rock": "Rock", "jazz": "Jazz", "classical": "Classical",
            "pop": "Pop", "folk": "Folk", "blues": "Blues", "metal": "Metal",
            "dance": "Dance", "techno": "Techno", "house": "House",
            "drum_and_bass": "Drum and Bass", "dubstep": "Dubstep",
            "acoustic": "Acoustic", "experimental": "Experimental",
        }
        mood_keywords = {
            "chill": "Chill", "happy": "Happy", "sad": "Sad", "dark": "Dark",
            "upbeat": "Upbeat", "mellow": "Mellow", "aggressive": "Aggressive",
            "peaceful": "Peaceful", "energetic": "Energetic", "dreamy": "Dreamy",
        }
        for tag in tags:
            tag_lower = tag.lower().replace(" ", "_")
            if tag_lower in genre_keywords:
                genre = genre_keywords[tag_lower]
            if tag_lower in mood_keywords:
                mood = mood_keywords[tag_lower]

        return TrackInfo(
            title=entry.get("upload_name", "Unknown"),
            artist=entry.get("user_real_name", "") or entry.get("user_name", "Unknown"),
            source_url=source_url,
            download_url=download_url,
            license=license_label,
            source_name="ccmixter",
            genre=genre,
            mood=mood,
            duration_seconds=duration_seconds,
            bpm=bpm,
            description=(entry.get("upload_description_plain", "") or "")[:500],
            album="",
            instruments="",
            isrc="",
            tags=tags[:20],
        )

    async def _api_request(self, params: dict) -> list[dict]:
        import json as jsonlib

        params["f"] = "json"
        params["dataview"] = "default"
        # Use a fresh client per request to avoid h11 buffer overflow
        # from ccMixter's large Set-Cookie headers accumulating
        async with httpx.AsyncClient(
            timeout=60,
            follow_redirects=True,
            verify=False,
            headers={
                "User-Agent": "MusicScraper/1.0 (personal library tool)",
                "Connection": "close",
            },
        ) as client:
            response = await client.get(API_BASE, params=params)
            response.raise_for_status()
            # ccMixter sometimes returns non-UTF-8 bytes; handle gracefully
            text = response.content.decode("utf-8", errors="replace")
            data = jsonlib.loads(text)
        if isinstance(data, list):
            return data
        return []

    async def search(
        self,
        query: str = "",
        genre: str = "",
        mood: str = "",
        page: int = 1,
    ) -> list[TrackInfo]:
        limit = 15
        params: dict = {
            "limit": limit,
            "offset": (page - 1) * limit,
            "sort": "rank",
        }
        if query:
            params["tags"] = query.lower().replace(" ", "_")
        if genre:
            params["tags"] = genre.lower().replace(" ", "_")

        entries = await self._api_request(params)
        tracks = [self._make_track(e) for e in entries]

        if mood:
            tracks = [t for t in tracks if mood.lower() in t.mood.lower()]

        return tracks

    async def fetch_all(self) -> AsyncIterator[TrackInfo]:
        """Iterate through ccMixter uploads."""
        offset = 0
        limit = 15  # Small batches - responses include full HTML descriptions

        while True:
            params = {
                "limit": limit,
                "offset": offset,
                "sort": "date",
                "lic": "open",  # Filter for open-licensed tracks
            }

            try:
                entries = await self._api_request(params)
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    await asyncio.sleep(10)
                    continue
                raise
            except Exception:
                # Skip pages with encoding or network errors
                offset += limit
                await asyncio.sleep(self.delay)
                continue

            if not entries:
                break

            for entry in entries:
                track = self._make_track(entry)
                # Only yield tracks that have a download URL
                if track.download_url:
                    yield track

            if len(entries) < limit:
                break

            offset += limit
            await asyncio.sleep(self.delay)

    async def get_download_url(self, track: TrackInfo) -> str:
        return track.download_url

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
