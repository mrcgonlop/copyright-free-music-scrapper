from __future__ import annotations

import asyncio
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel

from src.db.models import ScrapeRun
from src.db.session import get_session
from src.downloader.manager import DownloadManager

import src.scrapers.incompetech  # noqa: F401
import src.scrapers.jamendo  # noqa: F401
import src.scrapers.freesound  # noqa: F401
import src.scrapers.ccmixter  # noqa: F401
from src.scrapers.registry import all_scrapers, available_names, get_scraper

router = APIRouter()


class ScrapeRequest(BaseModel):
    source: str = "all"


@router.get("/sources")
async def list_sources():
    return {"sources": available_names()}


@router.post("/run")
async def run_scrape(req: ScrapeRequest, request: Request):
    config = request.app.state.config
    session = get_session()
    manager = DownloadManager(session, config)

    scrapers = all_scrapers() if req.source == "all" else [get_scraper(req.source)]
    results = []

    # Inject API keys from config
    for s in scrapers:
        if hasattr(s, "client_id"):
            s.client_id = config.jamendo_client_id
        if hasattr(s, "api_key"):
            s.api_key = config.freesound_api_key

    for scraper in scrapers:
        # Skip scrapers that require API keys if not configured
        if scraper.name == "jamendo" and not config.jamendo_client_id:
            results.append({"source": "jamendo", "found": 0, "new": 0, "status": "skipped (no API key)"})
            continue
        if scraper.name == "freesound" and not config.freesound_api_key:
            results.append({"source": "freesound", "found": 0, "new": 0, "status": "skipped (no API key)"})
            continue
        run = ScrapeRun(source_name=scraper.name)
        session.add(run)
        session.commit()

        found = 0
        new = 0
        try:
            async for track_info in scraper.fetch_all():
                found += 1
                track = manager.store_track_info(track_info)
                if track:
                    new += 1
            run.status = "completed"
        except Exception as e:
            run.status = f"failed: {e}"
        finally:
            run.finished_at = datetime.utcnow()
            run.tracks_found = found
            run.tracks_new = new
            session.commit()
            await scraper.close()

        results.append({
            "source": scraper.name,
            "found": found,
            "new": new,
            "status": run.status,
        })

    session.close()
    return {"results": results}
