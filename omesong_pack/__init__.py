"""lamellar-pack-omesong: Lightweight Cantonese/Multilingual Song Quality & Poetics Armor Plate."""

from __future__ import annotations

__version__ = "0.1.1"

from .anticopy import (
    AntiCopyBackend,
    InMemoryNgramAntiCopyBackend,
    NullAntiCopyBackend,
    SqliteNgramAntiCopyBackend,
)
from .cantonese import (
    CJK_RE,
    JYUTPING_TO_0243,
    JYUTPING_TO_RANK,
    SIMPLIFIED_ONLY,
    CantoneseLexicon,
)
from .midi_audio import analyze_mp3_acoustics, parse_midi_file
from .poetics_gate import PoeticsGate
from .router import OpenCraftRouter, normalize_fuel
from .scorer import OmeSongScorer

__all__ = [
    "__version__",
    "AntiCopyBackend",
    "NullAntiCopyBackend",
    "InMemoryNgramAntiCopyBackend",
    "SqliteNgramAntiCopyBackend",
    "CJK_RE",
    "JYUTPING_TO_0243",
    "JYUTPING_TO_RANK",
    "SIMPLIFIED_ONLY",
    "CantoneseLexicon",
    "parse_midi_file",
    "analyze_mp3_acoustics",
    "OpenCraftRouter",
    "normalize_fuel",
    "PoeticsGate",
    "OmeSongScorer",
]
