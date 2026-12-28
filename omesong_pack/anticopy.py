"""Pluggable anti-copy n-gram verification backends (KL01 lyric & KL02 melody kill-lines).

Decouples open-source scoring from any proprietary archival corpus:
  - NullAntiCopyBackend: default no-op when no reference catalog is attached.
  - InMemoryNgramAntiCopyBackend: lightweight in-memory catalog for custom lists & tests.
  - SqliteNgramAntiCopyBackend: reads any user-supplied SQLite DB with tables
      lyric_ngrams(ngram TEXT, song_id INTEGER)
      melody_ngrams(ngram TEXT, midi_id INTEGER)
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Protocol

CJK_RE = re.compile(r"[\u4e00-\u9fff]")


class AntiCopyBackend(Protocol):
    def check(
        self,
        clean_lines: list[str],
        melody_5grams: list[str] | None = None,
    ) -> tuple[list[str], list[str], dict[str, Any]]:
        """Return (flagged_lyric_5grams, flagged_melody_5grams, detail_dict)."""
        ...

    def close(self) -> None:
        ...


class NullAntiCopyBackend:
    """Default zero-dependency anti-copy backend when no external corpus DB is configured."""

    def check(
        self,
        clean_lines: list[str],
        melody_5grams: list[str] | None = None,
    ) -> tuple[list[str], list[str], dict[str, Any]]:
        return [], [], {
            "backend": "null",
            "max_single_song_rare_lyric_5grams": 0,
            "max_single_midi_rare_melody_5grams": 0,
        }

    def close(self) -> None:
        return None


class InMemoryNgramAntiCopyBackend:
    """In-memory 5-gram anti-copy backend for custom user catalogs and unit tests."""

    def __init__(
        self,
        reference_songs: dict[int, list[str]] | None = None,
        reference_melodies: dict[int, list[str]] | None = None,
        *,
        lyric_min_hits: int = 3,
        melody_min_hits: int = 5,
    ) -> None:
        self.lyric_min_hits = lyric_min_hits
        self.melody_min_hits = melody_min_hits
        self.lyric_index: dict[str, set[int]] = {}
        self.melody_index: dict[str, set[int]] = {}

        for sid, lines in (reference_songs or {}).items():
            for ln in lines:
                comp = "".join(CJK_RE.findall(ln))
                for i in range(max(0, len(comp) - 4)):
                    self.lyric_index.setdefault(comp[i : i + 5], set()).add(int(sid))

        for mid, grams in (reference_melodies or {}).items():
            for g in grams:
                self.melody_index.setdefault(g.strip(), set()).add(int(mid))

    def check(
        self,
        clean_lines: list[str],
        melody_5grams: list[str] | None = None,
    ) -> tuple[list[str], list[str], dict[str, Any]]:
        cjk_5g: set[str] = set()
        for ln in clean_lines:
            comp = "".join(CJK_RE.findall(ln))
            for i in range(max(0, len(comp) - 4)):
                cjk_5g.add(comp[i : i + 5])

        song_hits: dict[int, set[str]] = {}
        for ng in cjk_5g:
            sids = self.lyric_index.get(ng)
            if sids and len(sids) <= 10:
                for sid in sids:
                    song_hits.setdefault(sid, set()).add(ng)
        top_l = max(song_hits.values(), key=len) if song_hits else set()
        l_flagged = sorted(top_l) if len(top_l) >= self.lyric_min_hits else []

        midi_hits: dict[int, set[str]] = {}
        if melody_5grams:
            for mg in {g.strip() for g in melody_5grams if g.split().count("0") <= 2}:
                mids = self.melody_index.get(mg)
                if mids and len(mids) <= 15:
                    for mid in mids:
                        midi_hits.setdefault(mid, set()).add(mg)
        top_m = max(midi_hits.values(), key=len) if midi_hits else set()
        m_flagged = sorted(top_m) if len(top_m) >= self.melody_min_hits else []

        return l_flagged, m_flagged, {
            "backend": "in_memory",
            "max_single_song_rare_lyric_5grams": len(top_l),
            "max_single_midi_rare_melody_5grams": len(top_m),
        }

    def close(self) -> None:
        return None


class SqliteNgramAntiCopyBackend:
    """User-pluggable read-only SQLite 5-gram anti-copy backend."""

    def __init__(
        self,
        db_path: str | Path,
        *,
        lyric_min_hits: int = 3,
        melody_min_hits: int = 5,
    ) -> None:
        self.db_path = Path(db_path)
        self.lyric_min_hits = lyric_min_hits
        self.melody_min_hits = melody_min_hits
        self._conn: sqlite3.Connection | None = (
            sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True) if self.db_path.is_file() else None
        )

    def check(
        self,
        clean_lines: list[str],
        melody_5grams: list[str] | None = None,
    ) -> tuple[list[str], list[str], dict[str, Any]]:
        if self._conn is None:
            return [], [], {
                "backend": "sqlite_missing",
                "max_single_song_rare_lyric_5grams": 0,
                "max_single_midi_rare_melody_5grams": 0,
            }

        cur = self._conn.cursor()
        cjk_5g: set[str] = set()
        for ln in clean_lines:
            comp = "".join(CJK_RE.findall(ln))
            for i in range(max(0, len(comp) - 4)):
                cjk_5g.add(comp[i : i + 5])

        song_rare_hits: dict[int, set[str]] = {}
        glist = sorted(cjk_5g)
        for i in range(0, len(glist), 350):
            ch = glist[i : i + 350]
            q = f"SELECT ngram, song_id FROM lyric_ngrams WHERE ngram IN ({','.join('?' * len(ch))})"
            by_ng: dict[str, set[int]] = {}
            for ng, sid in cur.execute(q, ch).fetchall():
                by_ng.setdefault(ng, set()).add(int(sid))
            for ng, sids in by_ng.items():
                if len(sids) <= 10:
                    for sid in sids:
                        song_rare_hits.setdefault(sid, set()).add(ng)

        top_l = max(song_rare_hits.values(), key=len) if song_rare_hits else set()
        l_flagged = sorted(top_l) if len(top_l) >= self.lyric_min_hits else []

        midi_rare_hits: dict[int, set[str]] = {}
        if melody_5grams:
            non_triv = sorted({mg for mg in melody_5grams if mg.split().count("0") <= 2})
            for i in range(0, len(non_triv), 350):
                ch = non_triv[i : i + 350]
                q = f"SELECT ngram, midi_id FROM melody_ngrams WHERE ngram IN ({','.join('?' * len(ch))})"
                by_mg: dict[str, set[int]] = {}
                for mg, mid in cur.execute(q, ch).fetchall():
                    by_mg.setdefault(mg, set()).add(int(mid))
                for mg, mids in by_mg.items():
                    if len(mids) <= 15:
                        for mid in mids:
                            midi_rare_hits.setdefault(mid, set()).add(mg)

        top_m = max(midi_rare_hits.values(), key=len) if midi_rare_hits else set()
        m_flagged = sorted(top_m) if len(top_m) >= self.melody_min_hits else []

        return l_flagged, m_flagged, {
            "backend": "sqlite",
            "max_single_song_rare_lyric_5grams": len(top_l),
            "max_single_midi_rare_melody_5grams": len(top_m),
        }

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
