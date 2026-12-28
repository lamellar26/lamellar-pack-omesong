# lamellar-pack-omesong

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![Ome Song](https://img.shields.io/badge/Ome%20Song-omesong.org-amber)](https://omesong.org)
[![Powered by Lamellar](https://img.shields.io/badge/Powered%20by-Lamellar-emerald)](https://lamellar.org)

**Lightweight, 0% GPU Cantonese & Multilingual Song Quality + Poetics Armor Plate** for [Lamellar](https://lamellar.org) and [Ome Song](https://omesong.org).

> **輕量級、0% GPU 粵語／多語言 AI 音樂質檢與文學前閘能力甲**：只需純 Python + NumPy + PyYAML，零重型音訊模型依賴，既可獨立掛載進 `lamellar` 引擎，亦是主工場 [`omesong/ome-song`](https://github.com/omesong/ome-song) 的核心評分依賴。

---

## Which Package Should I Install?｜裝邊個包？

| Need / 需求 | Package | Dependencies |
|---|---|---|
| **Scoring, KL01–KL07 Kill-Lines, 20-pt Poetics Gate, Lamellar Agent Plugin**（評分、歌詞文學前閘、Lamellar 甲片） | **`lamellar-pack-omesong`** *(this repo)* | Pure Python + NumPy + PyYAML (`< 5 MB`, 0% GPU) |
| **Full Song Rescue, Real-Ear 0243 Audio QA, 4-Window Repaint, Auto Sheet Music PDF, 1080p Karaoke MV**（救歌診斷、0243 修唱、自動五線譜、K 歌 MV） | **[`omesong/ome-song`](https://github.com/omesong/ome-song)** | Installs `lamellar-pack-omesong` + optional `[audio]` (HTDemucs, Meta MMS_FA 300M, LilyPond, FFmpeg) |

---

## Core Capabilities｜核心能力

1. **100-Point 6-Dimension Song Scorer (`OmeSongScorer`)**:
   - **Prosody & Phonetics (25)** — Cantonese `0243` tone-melody alignment (`T1→4, T2/T3→3, T5/T6→2, T4→0`), breath-cell phrasing & anti-monotone line-length variance, open-vowel vs checked-stop (`-p/-t/-k`) coda check.
   - **Melody & Singability (20)** — Pure-Python SMF MIDI parser (vocal compass `G3–E5`, stepwise/leap ratio, breath rests, climax placement).
   - **Harmony & Form (15)** — Pure-NumPy **12-bin Chroma chord vocabulary, harmonic rhythm, and bridge/climax modulation detector** directly on audio.
   - **Arrangement & Mix (15)** — Dynamic LU spread, vocal-pocket clarity, clean natural outro decay.
   - **Lyric Depth & Imagery (15)** — Concrete sensory anchors, honest tension & concessive hinges, anti-abstraction stacking.
   - **Hook & Structure (10)** — Tail mutation, anaphora, perspective shift, repetition discipline.
2. **7 Hard Kill-Lines (`KL01–KL07`)**:
   - `KL01` / `KL02`: Pluggable 5-gram lyric & melody anti-copy interface (`Null` / `InMemory` / user-supplied `SQLite`).
   - `KL03`: AI cliché, meta-leak, and Simplified-Chinese hygiene guard (for `zh-HK`).
   - `KL04`: Singable vocal compass cap (`<= 19st`, `G3–E5`).
   - `KL05`: Honest real-ear Cantonese `0243 >= 72%` & strict inversion `<= 25%` (zero MIDI inflation).
   - `KL06`: Clean audio tail RMS `<= -30 dB`.
   - `KL07`: Vocal completeness (interior silence `< 20s`, active vocal `>= 42%`, and `tail_buffer_sec >= 2.5s` anti-cutoff).
3. **20-Point Literary Pre-Composition Gate (`PoeticsGate`)**:
   - Audits draft lyrics BEFORE synthesis (Scene 5 + Rhetoric 5 + Emotion Arc 5 + Epigram Hook 5; pass `>= 15.0/20`) with concrete rewrite directives.
4. **2 Original Open Demo Archetypes**:
   - `open_hk_cantopop_ballad` (4/4 HK Cantopop Ballad) & `open_triple_waltz_acoustic` (3/4 Acoustic Waltz), accepting both generic songwriting prompts and Bibleome OIA Fuel JSON.

---

## 5-Minute Quickstart

```bash
pip install lamellar-pack-omesong
```

### Python API

```python
from omesong_pack import OmeSongScorer, PoeticsGate, OpenCraftRouter

# 1. Route a generic prompt (or Bibleome OIA Fuel) to an archetype + storyboard
router = OpenCraftRouter()
route = router.route_fuel({"topic": "Rainy harbor evening", "mood": "waltz", "lang": "zh-HK"})
print(route["archetype_id"], route["prompt_brief"])

# 2. Pre-composition 20-point Poetics Gate
gate = PoeticsGate()
lyrics = """[Verse 1]
晨霧斜掛於枯柏枝椏間
粗石小徑印刻細長足痕
黑暗幽谷為何夜更漫長
我們卻在靜候黎明微光
[Chorus]
你以公義懷抱孤兒寡婦
靜聽山澗低迴應和清韻
[Outro]
晨霧漸散於枯柏樹影間
微光仍照亮歸途每一步"""
poetics = gate.audit(lyrics, mood="lament")
print("Poetics:", poetics["total_20"], "Passed:", poetics["passed"])

# 3. 100-Point Song Scorer + KL01-KL07
scorer = OmeSongScorer()
report = scorer.score_song(song_id="demo_01", lyrics=lyrics, lang="zh-HK", mood="lament")
print(report["total_score"], report["badge"], report["kill_lines"]["passed"])
```

### Lamellar CLI / Agent Plugin

Mount inside [Lamellar](https://github.com/lamellar26/lamellar) (`>= 0.2.12`) to expose `omesong_inspect_pack`, `omesong_route`, `omesong_poetics_gate`, and `omesong_score`:

```bash
lamellar omesong inspect
lamellar omesong poetics draft_lyrics.txt --mood lament
lamellar omesong score draft_lyrics.txt --mp3 song.mp3 --midi song.mid
```

---

## Open-Core Ecosystem｜開源生態互導

- **Ome Song Main Factory**: [omesong.org](https://omesong.org) · [`github.com/omesong/ome-song`](https://github.com/omesong/ome-song)
- **Lamellar Armor Core**: [lamellar.org](https://lamellar.org) · [`github.com/lamellar26/lamellar`](https://github.com/lamellar26/lamellar)
- **Flagship Showcase**: [music.bibleome.com](https://music.bibleome.com) · [`github.com/bibleome`](https://github.com/bibleome)

## License

Apache-2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
