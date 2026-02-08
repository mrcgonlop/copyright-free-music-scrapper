from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .base import BaseScraper

_SCRAPERS: dict[str, type[BaseScraper]] = {}


def register(cls: type[BaseScraper]) -> type[BaseScraper]:
    """Decorator to register a scraper class."""
    _SCRAPERS[cls.name] = cls
    return cls


def get_scraper(name: str) -> BaseScraper:
    """Get an instance of a registered scraper by name."""
    if name not in _SCRAPERS:
        available = ", ".join(_SCRAPERS.keys()) or "(none)"
        raise ValueError(f"Unknown scraper '{name}'. Available: {available}")
    return _SCRAPERS[name]()


def all_scrapers() -> list[BaseScraper]:
    """Get instances of all registered scrapers."""
    return [cls() for cls in _SCRAPERS.values()]


def available_names() -> list[str]:
    """List all registered scraper names."""
    return list(_SCRAPERS.keys())
