from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from mutagen.id3 import COMM, ID3, TALB, TBPM, TCON, TIT2, TPE1, TXXX, WCOP
from mutagen.mp3 import MP3

if TYPE_CHECKING:
    from src.db.models import Track


class AudioTagger:
    """Writes ID3v2.4 tags to MP3 files."""

    def tag_file(self, path: Path, track: Track) -> None:
        audio = MP3(str(path))
        if audio.tags is None:
            audio.add_tags()
        tags = audio.tags

        tags.add(TIT2(encoding=3, text=track.title))
        tags.add(TPE1(encoding=3, text=track.artist))
        tags.add(TALB(encoding=3, text=track.album or ""))
        tags.add(TCON(encoding=3, text=track.genre))

        if track.bpm:
            tags.add(TBPM(encoding=3, text=str(track.bpm)))

        tags.add(COMM(encoding=3, lang="eng", desc="mood", text=track.mood))
        tags.add(WCOP(url=track.source_url))
        tags.add(TXXX(encoding=3, desc="license", text=track.license))
        tags.add(TXXX(encoding=3, desc="source", text=track.source_name))

        audio.save()
