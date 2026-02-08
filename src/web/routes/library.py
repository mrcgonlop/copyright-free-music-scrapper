from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Query, Request
from sqlalchemy import func

from src.db.models import Track
from src.db.session import get_session

router = APIRouter()


@router.get("/")
async def library_page(request: Request):
    templates = request.app.state.templates
    return templates.TemplateResponse("library.html", {"request": request})


@router.get("/api/tracks")
async def list_tracks(
    q: Optional[str] = Query(None, description="Search query"),
    genre: Optional[str] = Query(None),
    mood: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    downloaded: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
):
    session = get_session()
    query = session.query(Track)

    if q:
        query = query.filter(
            Track.title.ilike(f"%{q}%")
            | Track.artist.ilike(f"%{q}%")
            | Track.instruments.ilike(f"%{q}%")
        )
    if genre:
        query = query.filter(Track.genre == genre)
    if mood:
        query = query.filter(Track.mood == mood)
    if source:
        query = query.filter(Track.source_name == source)
    if downloaded is not None:
        query = query.filter(Track.is_downloaded == downloaded)

    total = query.count()
    tracks = query.offset((page - 1) * per_page).limit(per_page).all()

    session.close()
    return {
        "tracks": [
            {
                "id": t.id,
                "title": t.title,
                "artist": t.artist,
                "genre": t.genre,
                "mood": t.mood,
                "bpm": t.bpm,
                "duration_seconds": t.duration_seconds,
                "instruments": t.instruments,
                "description": t.description,
                "tags": json.loads(t.tags) if t.tags else [],
                "source_name": t.source_name,
                "license": t.license,
                "is_downloaded": t.is_downloaded,
                "local_path": t.local_path,
                "download_url": t.download_url,
            }
            for t in tracks
        ],
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page,
    }


@router.get("/api/genres")
async def list_genres():
    session = get_session()
    results = (
        session.query(Track.genre, func.count(Track.id))
        .group_by(Track.genre)
        .order_by(Track.genre)
        .all()
    )
    session.close()
    return [{"name": name, "count": count} for name, count in results]


@router.get("/api/moods")
async def list_moods():
    session = get_session()
    results = (
        session.query(Track.mood, func.count(Track.id))
        .group_by(Track.mood)
        .order_by(func.count(Track.id).desc())
        .all()
    )
    session.close()
    return [{"name": name, "count": count} for name, count in results]
