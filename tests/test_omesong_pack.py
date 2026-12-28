"""Unit and Lamellar integration tests for lamellar-pack-omesong."""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np

import pack as lamellar_pack
from omesong_pack import (
    CantoneseLexicon,
    InMemoryNgramAntiCopyBackend,
    OmeSongScorer,
    OpenCraftRouter,
    PoeticsGate,
)
from omesong_pack.midi_audio import analyze_waveform_acoustics


GOLD_CANTONESE_LYRICS = """[Verse 1]
晨霧斜掛於枯柏枝椏間
粗石小徑印刻細長足痕
黑暗幽谷為何夜更漫長
我們卻在靜候黎明微光
[Pre-Chorus]
縱然山嶺動搖星河消散
抬頭凝望風裏那盞燈火
[Chorus]
你以公義懷抱孤兒寡婦
靜聽山澗低迴應和清韻
你以公義懷抱我們前路
安然棲息於磐石蔭庇處
[Bridge]
我們一同謙卑回轉前來
輕拭淚眼踏過寒夜長街
[Outro]
晨霧漸散於枯柏樹影間
微光仍照亮歸途每一步"""


def test_cantonese_lexicon_0243_alignment() -> None:
    lex = CantoneseLexicon()
    syls = lex.extract_syllables_with_tones("晨霧斜掛於山嶺間")
    assert len(syls) == 8
    assert all(1 <= s["tone"] <= 6 for s in syls)

    # Matching contour deltas should yield strong 0243 alignment
    tones = [s["tone_0243"] for s in syls]
    matching_deltas = [tones[i + 1] - tones[i] for i in range(len(tones) - 1)]
    score = lex.compute_0243_alignment("晨霧斜掛於山嶺間", matching_deltas)
    assert score is not None and score >= 0.90


def test_pure_numpy_12bin_chroma_and_tail_acoustics() -> None:
    sr = 16000
    dur = 20
    t = np.linspace(0, dur, sr * dur, endpoint=False, dtype=np.float32)
    # Build multi-chord progression (C major -> G major -> A minor -> F major) with clean tail fade
    w = np.zeros_like(t)
    chord_freqs = [
        [261.63, 329.63, 392.00],  # C
        [196.00, 246.94, 293.66],  # G
        [220.00, 261.63, 329.63],  # Am
        [174.61, 220.00, 261.63],  # F
        [293.66, 369.99, 440.00],  # D (modulation shift in late half!)
    ]
    seg_len = sr * 4
    for idx, freqs in enumerate(chord_freqs):
        s0, s1 = idx * seg_len, (idx + 1) * seg_len
        tt = t[s0:s1]
        amp = 0.25 if idx % 2 == 0 else 0.12
        w[s0:s1] = amp * sum(np.sin(2.0 * math.pi * f * tt) for f in freqs) / len(freqs)
    # Apply exponential fade on last 3 seconds
    fade = np.exp(-np.linspace(0, 8, sr * 3, dtype=np.float32))
    w[-sr * 3 :] *= fade

    res = analyze_waveform_acoustics(w, sr=sr)
    assert res["tail_1s_rms_db"] <= -30.0
    assert res["audio_uniq_chords"] >= 3
    assert res["audio_mod_shift"] > 0.01


def test_poetics_gate_pass_and_bounce() -> None:
    gate = PoeticsGate()
    try:
        good = gate.audit(GOLD_CANTONESE_LYRICS, mood="lament")
        assert good["total_20"] >= 15.0, f"Expected pass, got {good}"
        assert good["passed"] is True

        weak_lyrics = "[Verse]\n在繁忙的都市裡星辰大海\n榮耀讚美頌讚尊貴大愛\n[Chorus]\n讚美歌聲響起"
        bad = gate.audit(weak_lyrics, mood="lament")
        assert bad["passed"] is False
        assert bad["signals"]["cliches_hit"]
        assert len(bad["remediations"]) >= 2
    finally:
        gate.close()


def test_scorer_gold_and_kl01_kl07_traps() -> None:
    anticopy = InMemoryNgramAntiCopyBackend(
        reference_songs={99: ["這是被鎖定的測試參考歌詞片段之一二三四五"]},
        reference_melodies={77: ["+2 +1 -2 +3 -1", "+1 -2 +3 -1 +2", "-2 +3 -1 +2 -3", "+3 -1 +2 -3 +1", "-1 +2 -3 +1 +2"]},
    )
    scorer = OmeSongScorer(anticopy=anticopy)
    try:
        gold_pre = {
            "yue_melody_alignment_score": 0.90,
            "yue_inversion_ratio": 0.08,
            "melody_range_semitones": 14,
            "melody_max_pitch": 74,
            "melody_min_pitch": 60,
            "stepwise_ratio": 0.56,
            "leap_ratio": 0.22,
            "avg_rest_gap_sec": 0.58,
            "melody_climax_pos_ratio": 0.72,
            "chorus_register_lift_st": 4.5,
            "roman_progression_summary": "i - VII - VI - III - iv - Vsus4 - I",
            "cadence_type": "Picardy Major (i->I)",
            "bpm_weighted_mean": 78.0,
            "tempo_change_count": 1,
            "time_sig_primary": "4/4",
            "syncopation_ratio": 0.42,
            "harmonic_rhythm_per_bar": 0.85,
            "velocity_spread": 45.0,
            "vocal_pocket_clash": False,
            "distinct_instrument_count": 5,
            "active_track_count": 5,
            "max_interior_gap_sec": 4.0,
            "vocal_active_pct": 76.0,
            "tail_buffer_sec": 8.5,
        }
        r_gold = scorer.score_song(
            song_id="gold_demo",
            lyrics=GOLD_CANTONESE_LYRICS,
            lang="zh-HK",
            mood="lament",
            precomputed=gold_pre,
        )
        assert r_gold["kill_lines"]["passed"] is True, r_gold["kill_lines"]
        assert r_gold["total_score"] >= 88.0, r_gold["dimensions"]
        assert r_gold["tier"] == "Ome Song Gold"

        # Trap triggering KL01, KL02, KL03 (cliche + simplified), KL04, KL05, KL06, KL07 (tail vocal cutoff + silence gap)
        trap_ly = "[Verse]\n在繁忙的都市裡看见這是被鎖定的測試參考歌詞片段之一二三四五\n[Chorus]\n歌聲響起"
        trap_pre = {
            "yue_melody_alignment_score": 0.61,
            "yue_inversion_ratio": 0.34,
            "melody_range_semitones": 22,
            "melody_max_pitch": 79,
            "melody_min_pitch": 52,
            "melody_5grams": ["+2 +1 -2 +3 -1", "+1 -2 +3 -1 +2", "-2 +3 -1 +2 -3", "+3 -1 +2 -3 +1", "-1 +2 -3 +1 +2"],
            "audio_features": {"tail_1s_rms_db": -14.2, "tail_1s_peak_db": -8.0},
            "max_interior_gap_sec": 26.5,
            "vocal_active_pct": 31.0,
            "tail_buffer_sec": 0.8,
        }
        r_trap = scorer.score_song(song_id="trap_demo", lyrics=trap_ly, lang="zh-HK", precomputed=trap_pre)
        assert r_trap["kill_lines"]["passed"] is False
        assert r_trap["tier"] == "Reject"
        for k in (
            "KL01_lyric_anticopy",
            "KL02_melody_anticopy",
            "KL03_hygiene",
            "KL04_vocal_caps",
            "KL05_cantonese_0243",
            "KL06_tail_clean",
            "KL07_vocal_completeness",
        ):
            assert r_trap["kill_lines"][k] is False, f"Failed to trigger {k}: {r_trap['kill_lines']}"
    finally:
        scorer.close()


def test_router_accepts_generic_and_oia_fuel() -> None:
    router = OpenCraftRouter()
    r1 = router.route_fuel({"topic": "Rainy harbor evening", "mood": "waltz", "lang": "zh-HK"})
    assert r1["archetype_id"] == "open_triple_waltz_acoustic"

    r2 = router.route_fuel({
        "oia_ref": "Psalm 1",
        "mood": "wisdom",
        "observation": "Tree planted by streams of water",
        "themes": ["溪水", "扎根"],
    })
    assert r2["archetype_id"] == "open_hk_cantopop_ballad"
    assert "streams of water" in r2["normalized_fuel"]["source_text"]


def test_lamellar_pack_register_integration() -> None:
    class MockLamellarAPI:
        def __init__(self) -> None:
            self.tools: dict[str, Any] = {}
            self.commands: dict[str, Any] = {}

        def add_tool(self, spec: dict[str, Any], fn: Any) -> None:
            self.tools[spec["function"]["name"]] = fn

        def add_command(self, name: str, fn: Any, desc: str) -> None:
            self.commands[name] = (fn, desc)

    api = MockLamellarAPI()
    lamellar_pack.register(api)
    assert set(api.tools.keys()) == {
        "omesong_inspect_pack",
        "omesong_route",
        "omesong_poetics_gate",
        "omesong_score",
    }
    assert "omesong" in api.commands

    inspected = json.loads(api.tools["omesong_inspect_pack"]({}, {}))
    assert inspected["version"] == "0.1.1"
    assert len(inspected["archetypes"]) == 2

    routed = json.loads(api.tools["omesong_route"]({"fuel_json": json.dumps({"topic": "Harbor rain", "mood": "lament"})}, {}))
    assert routed["archetype_id"] == "open_triple_waltz_acoustic"

    poetics = json.loads(api.tools["omesong_poetics_gate"]({"lyrics": GOLD_CANTONESE_LYRICS, "mood": "lament"}, {}))
    assert poetics["passed"] is True
