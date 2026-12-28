# Lamellar × Ome Song Interface Specification (`v0.1.0`)

This document defines the exact integration contract between:
- **`lamellar26/lamellar`** (Lamellar Core Agent Armor Host, `>=0.2.12`)
- **`lamellar26/lamellar-pack-omesong`** (Lightweight pure-Python Music Quality & Poetics Armor Plate)
- **`omesong/ome-song`** (Independent AI Music Factory CLI & Multimodal Pipeline at `omesong.org`)
- **`lamellar26/lamellar-pack-bibleome`** (Optional upstream OIA Fuel producer for Scripture songwriting)

---

## 1. `pack.json` Manifest Contract

`lamellar-pack-omesong` conforms strictly to the Lamellar `0.2.12` pack manifest format:

```json
{
  "name": "omesong",
  "version": "0.1.0",
  "requires_core": "0.2.12",
  "description": "Ome Song Cantonese/Multilingual Music Quality & Poetics Armor Plate (100-pt 6-Dim Scorer, KL01-KL07 Kill-Lines, 12-bin Chroma Harmony, 20-pt Poetics Pre-Composition Gate)."
}
```

---

## 2. Lamellar `pack.py` Tool & Hook Exports

When mounted into `lamellar`, `pack.py` registers four deterministic, zero-GPU tools:

| Tool Name | Purpose | Required Arguments |
|---|---|---|
| `omesong_inspect_pack` | Return loaded pack version, archetypes, and Poetics gate thresholds | *(none)* |
| `omesong_route` | Deterministically route Fuel JSON (Bibleome OIA Fuel OR generic song topic) to 1 Musical Archetype + 1 Emotion Arc + 1 Scene Storyboard + 3 Rhetoric Moves | `fuel_json` (str), optional `lang` (`zh-HK`, `zh`, `en`) |
| `omesong_poetics_gate` | Run the 20-pt literary pre-composition gate (Scene 5 + Rhetoric 5 + Emotion 5 + Epigram Hook 5; pass `>= 15.0`) on draft lyrics with actionable remediation directives | `lyrics` (str), optional `mood` / `route_json` |
| `omesong_score` | Run the full 100-pt 6-Dimension Song Scorer + `KL01–KL07` hard kill-lines on lyrics + optional MIDI/MP3/real-ear telemetry | `song_id` (str), `lyrics` (str), optional `lang`, `mood`, `archetype_id`, `midi_path`, `mp3_path`, `precomputed_json` |

---

## 3. Universal Fuel Input Contract (OIA-Compatible + Domain-Agnostic)

`omesong_route` accepts BOTH **general songwriting prompts** and **Bibleome OIA Fuel JSON** without requiring Bibleome to be installed:

```json
{
  "topic": "Walking through a rainy harbor at dusk and finding quiet resolve",
  "mood": "lament",
  "lang": "zh-HK",
  "themes": ["雨夜", "歸途", "微光"],
  "source_text": "Optional source poem, story, or OIA passage text",
  "oia_ref": "Optional (e.g., Psalm 1:1-6 when piped from lamellar-pack-bibleome)"
}
```

- If `oia_ref` / `observation` / `interpretation` / `application` keys are present (Bibleome OIA Fuel), they are automatically flattened into `source_text` and `themes`.
- Otherwise, `topic`, `mood`, and `themes` drive routing directly for any secular, indie, pop, folk, or sacred song.

---

## 4. Pluggable Anti-Copy Protocol (`AntiCopyBackend`)

To keep open-source code cleanly decoupled from private archival databases:

```python
class AntiCopyBackend(Protocol):
    def check_lyrics(self, clean_lines: list[str]) -> tuple[list[str], dict[str, Any]]: ...
    def check_melody(self, melody_5grams: list[str]) -> tuple[list[str], dict[str, Any]]: ...
```

Built-in open implementations in `omesong_pack.anticopy`:
1. **`NullAntiCopyBackend`** (default when no index is configured — zero external files required).
2. **`InMemoryNgramAntiCopyBackend`** (accepts user-supplied lyric/melody reference lists for custom catalogs or unit tests).
3. **`SqliteNgramAntiCopyBackend(db_path)`** (reads any user-built SQLite database with tables `lyric_ngrams(ngram, song_id)` and `melody_ngrams(ngram, midi_id)`).

---

## 5. Standard Output Scorecard JSON Schema

Every call to `OmeSongScorer.score_song(...)` returns a deterministic JSON-serializable dict:

```json
{
  "song_id": "demo_01",
  "brand": "Ome Song",
  "lang": "zh-HK",
  "archetype_id": "open_hk_cantopop_ballad",
  "kill_lines": {
    "passed": true,
    "KL01_lyric_anticopy": true,
    "KL02_melody_anticopy": true,
    "KL03_hygiene": true,
    "KL04_vocal_caps": true,
    "KL05_cantonese_0243": true,
    "KL06_tail_clean": true,
    "KL07_vocal_completeness": true,
    "violations": []
  },
  "total_score": 88.5,
  "tier": "Ome Song Gold",
  "badge": "🥇 🧬 Ome Song Gold",
  "metrics_snapshot": { "...": "..." },
  "dimensions": {
    "prosody_phonetics": { "score": 23.0, "max": 25, "sub": { "1.1": 10.0, "1.2": 5.0, "1.3": 5.0, "1.4": 3.0 } },
    "melody_singability": { "score": 18.0, "max": 20, "sub": { "...": "..." } },
    "harmony_form": { "score": 13.5, "max": 15, "sub": { "...": "..." } },
    "arrangement_mix": { "score": 13.0, "max": 15, "sub": { "...": "..." } },
    "lyric_depth_imagery": { "score": 12.5, "max": 15, "sub": { "...": "..." } },
    "hook_structure": { "score": 8.5, "max": 10, "sub": { "...": "..." } }
  },
  "weakest_moves_to_apply": []
}
```
