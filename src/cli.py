from __future__ import annotations

import asyncio
import json
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from src.config import load_config
from src.db.models import Track
from src.db.session import get_session, init_db
from src.downloader.manager import DownloadManager

# Import to trigger registration
import src.scrapers.incompetech  # noqa: F401
import src.scrapers.jamendo  # noqa: F401
import src.scrapers.freesound  # noqa: F401
import src.scrapers.ccmixter  # noqa: F401
from src.scrapers.registry import all_scrapers, available_names, get_scraper

app = typer.Typer(help="Copyright-free music scraper and library manager.")
console = Console()


@app.command()
def scrape(
    source: str = typer.Option("all", help="Scraper name or 'all'"),
) -> None:
    """Discover tracks from music sources and store them in the database."""
    config = load_config()
    init_db(config.database_url)
    session = get_session()
    manager = DownloadManager(session, config)

    scrapers = all_scrapers() if source == "all" else [get_scraper(source)]

    # Inject API keys from config
    for scraper in scrapers:
        if hasattr(scraper, "client_id"):
            scraper.client_id = config.jamendo_client_id
        if hasattr(scraper, "api_key"):
            scraper.api_key = config.freesound_api_key

    for scraper in scrapers:
        if scraper.name in ("jamendo", "freesound"):
            key = config.jamendo_client_id if scraper.name == "jamendo" else config.freesound_api_key
            if not key:
                console.print(f"  [yellow]Skipping {scraper.name} (no API key configured)[/yellow]")
                continue
        console.print(f"[bold]Scraping: {scraper.name}[/bold]")

        async def run() -> tuple[int, int]:
            found = 0
            new = 0
            async for track_info in scraper.fetch_all():
                found += 1
                track = manager.store_track_info(track_info)
                if track:
                    new += 1
            await scraper.close()
            return found, new

        found, new = asyncio.run(run())
        console.print(f"  Found {found} tracks, {new} new.")

    session.close()
    console.print("[green]Scraping complete.[/green]")


@app.command()
def download(
    track_id: Optional[int] = typer.Option(None, help="Download a specific track by ID"),
    genre: Optional[str] = typer.Option(None, help="Download all tracks of a genre"),
    all_tracks: bool = typer.Option(False, "--all", help="Download all undiscovered tracks"),
) -> None:
    """Download tracks from the library."""
    config = load_config()
    init_db(config.database_url)
    session = get_session()
    manager = DownloadManager(session, config)

    query = session.query(Track).filter_by(is_downloaded=False)

    if track_id:
        query = session.query(Track).filter_by(id=track_id)
    elif genre:
        query = query.filter(Track.genre.ilike(f"%{genre}%"))
    elif not all_tracks:
        console.print("[red]Specify --track-id, --genre, or --all[/red]")
        raise typer.Exit(1)

    tracks = query.all()
    if not tracks:
        console.print("No tracks to download.")
        raise typer.Exit()

    console.print(f"Downloading {len(tracks)} track(s)...")

    async def run() -> list:
        paths = await manager.download_batch(tracks)
        await manager.close()
        return paths

    paths = asyncio.run(run())
    console.print(f"[green]Downloaded {len(paths)} track(s).[/green]")
    session.close()


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="Host to bind to"),
    port: int = typer.Option(8000, help="Port to listen on"),
) -> None:
    """Start the web UI."""
    import uvicorn

    from src.config import load_config
    from src.web.app import create_app

    config = load_config()
    init_db(config.database_url)

    web_app = create_app(config)
    console.print(f"[bold]Starting web UI at http://{host}:{port}[/bold]")
    uvicorn.run(web_app, host=host, port=port)


@app.command()
def stats() -> None:
    """Show library statistics."""
    config = load_config()
    init_db(config.database_url)
    session = get_session()

    total = session.query(Track).count()
    downloaded = session.query(Track).filter_by(is_downloaded=True).count()

    table = Table(title="Library Statistics")
    table.add_column("Metric", style="bold")
    table.add_column("Value")
    table.add_row("Total tracks", str(total))
    table.add_row("Downloaded", str(downloaded))
    table.add_row("Pending", str(total - downloaded))

    from sqlalchemy import func

    genre_counts = (
        session.query(Track.genre, func.count(Track.id))
        .group_by(Track.genre)
        .order_by(func.count(Track.id).desc())
        .all()
    )
    table.add_row("", "")
    table.add_row("[bold]Genres[/bold]", "")
    for genre_name, count in genre_counts:
        table.add_row(f"  {genre_name}", str(count))

    console.print(table)
    console.print(f"\nAvailable scrapers: {', '.join(available_names())}")
    session.close()


if __name__ == "__main__":
    app()
