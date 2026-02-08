from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from src.db.models import Track
from src.db.session import get_session
from src.downloader.manager import DownloadManager

router = APIRouter()


class BatchDownloadRequest(BaseModel):
    track_ids: list[int]


@router.post("/track/{track_id}")
async def download_track(track_id: int, request: Request):
    config = request.app.state.config
    session = get_session()

    track = session.query(Track).get(track_id)
    if not track:
        session.close()
        raise HTTPException(404, "Track not found")

    if track.is_downloaded:
        session.close()
        return {"status": "already_downloaded", "path": track.local_path}

    manager = DownloadManager(session, config)
    try:
        path = await manager.download_track(track)
        return {"status": "downloaded", "path": str(path)}
    except Exception as e:
        raise HTTPException(500, f"Download failed: {e}")
    finally:
        await manager.close()
        session.close()


@router.post("/batch")
async def download_batch(req: BatchDownloadRequest, request: Request):
    config = request.app.state.config
    session = get_session()

    tracks = session.query(Track).filter(
        Track.id.in_(req.track_ids),
        Track.is_downloaded == False,
    ).all()

    if not tracks:
        session.close()
        return {"status": "nothing_to_download", "downloaded": 0}

    manager = DownloadManager(session, config)
    try:
        paths = await manager.download_batch(tracks)
        return {"status": "completed", "downloaded": len(paths)}
    except Exception as e:
        raise HTTPException(500, f"Batch download failed: {e}")
    finally:
        await manager.close()
        session.close()


@router.get("/stream/{track_id}")
async def stream_track(track_id: int):
    """Proxy-stream a track's audio so the browser always gets same-origin audio."""
    session = get_session()
    try:
        track = session.query(Track).get(track_id)
        if not track:
            raise HTTPException(404, "Track not found")

        # If downloaded locally, serve the local file
        if track.is_downloaded and track.local_path:
            from pathlib import Path
            local = Path(track.local_path)
            if local.exists():
                def iter_file():
                    with open(local, "rb") as f:
                        while chunk := f.read(65536):
                            yield chunk
                return StreamingResponse(iter_file(), media_type="audio/mpeg")

        # Otherwise proxy from the remote URL
        url = track.download_url
        if not url:
            raise HTTPException(404, "No audio URL available")
    finally:
        session.close()

    async def stream_remote():
        async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
            async with client.stream("GET", url) as resp:
                async for chunk in resp.aiter_bytes(65536):
                    yield chunk

    return StreamingResponse(stream_remote(), media_type="audio/mpeg")
