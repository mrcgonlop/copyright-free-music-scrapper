from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

if TYPE_CHECKING:
    from src.config import AppConfig

WEB_DIR = Path(__file__).parent


def create_app(config: AppConfig) -> FastAPI:
    app = FastAPI(title="Music Library")

    # Store config for access in routes
    app.state.config = config

    # Static files
    app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")

    # Serve downloaded audio files
    download_root = Path(config.download_root)
    download_root.mkdir(parents=True, exist_ok=True)
    app.mount("/audio", StaticFiles(directory=str(download_root)), name="audio")

    # Templates
    app.state.templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))

    # Routes
    from .routes import download, library, scraper

    app.include_router(library.router)
    app.include_router(scraper.router, prefix="/api/scraper")
    app.include_router(download.router, prefix="/api/download")

    return app
