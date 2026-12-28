"""Ome Song 100-Point 6-Dimension Song Scorer & KL01–KL07 Hard Kill-Lines Engine.

Zero GPU, zero proprietary database dependency:
  - Stage 0: 7 Hard Kill-Lines (KL01 lyric anti-copy, KL02 melody anti-copy, KL03 hygiene/no-simplified,
    KL04 singable vocal compass <=19st & G3-E5, KL05 honest real-ear Cantonese 0243 >=72% & inv <=25%,
    KL06 clean tail RMS <=-30dB, KL07 vocal completeness + tail vocal cutoff >=2.5s).
  - Stage 1: 100-Point Score across 6 Dimensions x 20 Quantitative Sub-metrics:
      1. Prosody & Phonetics (25)   [1.1..1.4]
      2. Melody & Singability (20)  [2.1..2.4]
      3. Harmony & Form (15)        [3.1..3.3]  (incl. pure-NumPy 12-bin Chroma chord & modulation analysis)
      4. Arrangement & Mix (15)     [4.1..4.3]
      5. Lyric Depth & Imagery (15) [5.1..5.3]
      6. Hook & Structure (10)      [6.1..6.3]
  - Stage 2: 4-Tier Certification (Gold >=88, Certified 78-87, Needs Polish 65-77, Reject)
    with actionable remediation directives.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from pypinyin import Style, lazy_pinyin
except ImportError:
    Style = None
    lazy_pinyin = None

from .anticopy import AntiCopyBackend, NullAntiCopyBackend, SqliteNgramAntiCopyBackend
from .cantonese import (
    CHECKED_STOP_RE,
    CJK_RE,
    NASAL_FINALS_RE,
    OPEN_FINALS_RE,
    SIMPLIFIED_ONLY,
    CantoneseLexicon,
)
from .midi_audio import analyze_mp3_acoustics, parse_midi_file
from .router import OpenCraftRouter

CONCRETE_IMAGERY_ZH = [
    "溪", "水", "河", "泉", "海", "浪", "雨", "露", "雲", "風", "火", "煙", "山", "嶺", "谷", "岩", "石", "磐",
    "土", "塵", "沙", "地", "田", "樹", "葉", "果", "枝", "根", "草", "花", "麥", "穗", "藤", "柏", "松", "林",
    "日", "月", "星", "晨", "曉", "夜", "暗", "霧", "影", "光", "燈", "路", "道", "徑", "門", "牆", "城", "殿",
    "壇", "帳", "幕", "舟", "船", "網", "杖", "竿", "盾", "弓", "箭", "劍", "冠", "袍", "衣", "襟", "淚", "血",
    "手", "腳", "眼", "耳", "口", "膝", "肩", "羊", "鷹", "雀", "獅", "酒", "餅", "油", "鹽", "瓦", "器", "爐", "窗", "港",
]
CONCRETE_IMAGERY_EN = [
    "stream", "river", "water", "ocean", "wave", "rain", "dew", "cloud", "wind", "fire", "mountain", "valley",
    "rock", "stone", "dust", "earth", "tree", "leaf", "fruit", "root", "grass", "wheat", "sun", "moon", "star",
    "dawn", "night", "shadow", "lamp", "path", "road", "gate", "wall", "city", "temple", "altar", "tent",
    "rod", "staff", "shield", "sword", "crown", "robe", "tear", "blood", "hand", "foot", "sheep", "eagle", "bread", "window", "harbor",
]
ABSTRACT_STACK_ZH = ["榮耀", "奇妙", "大能", "偉大", "配得", "讚美", "稱頌", "尊貴", "敬拜", "慈愛", "信實", "聖潔"]
TENSION_ZH = ["淚", "哭", "哀", "苦", "痛", "破", "碎", "暗", "孤", "獨", "為何", "幾時", "軟弱", "重擔", "黑夜", "幽谷", "試煉", "跌倒", "困惑", "靜候"]
TENSION_EN = ["tear", "weep", "dark", "valley", "broken", "grief", "cry", "wait", "shadow", "how long", "why", "weak", "heavy", "storm", "alone"]
CONCESSIVE_PIVOTS_ZH = ["然而", "但", "卻", "縱然", "雖然", "就算", "即使", "仍然", "仍要", "依然", "唯獨", "惟獨"]
CONCESSIVE_PIVOTS_EN = ["yet", "still", "though", "even when", "but", "nevertheless", "however"]

DEPTH_DOMAINS_ZH = {
    "communal_we": ["我們", "我哋", "眾民", "萬民", "同伴", "弟兄", "姊妹", "一同", "齊聲"],
    "justice_compassion": ["公義", "公平", "窮人", "貧窮", "孤兒", "寡婦", "受壓", "伸冤", "憐憫", "善良"],
    "confession_honesty": ["認罪", "悔改", "驕傲", "虧欠", "回轉", "潔淨", "寬恕", "過犯", "誠實"],
    "everyday_wisdom": ["智慧", "工作", "城市", "鄰舍", "家庭", "謙卑", "日常", "安靜", "節制", "腳步", "時機"],
    "nature_cosmos": ["創造", "穹蒼", "萬物", "諸天", "大地", "山嶺", "海洋", "星宿"],
}
SPOKEN_CANTONESE_SLANG = ["喺度", "咁樣", "唔好意思", "真係好", "搞掂", "點解會咁", "呢啲嘢"]

SUB_TO_DIRECTIVES = {
    "1.1": ["cantonese_0243_tone_lock", "conjunct_stepwise_melody"],
    "1.2": ["breath_cell_phrasing", "anti_monotone_line_length_variety"],
    "1.3": ["open_vowel_chorus_rhyme", "avoid_checked_stops_on_climax"],
    "1.4": ["hk_written_register_discipline"],
    "2.1": ["vocal_compass_guardrail_G3_E5"],
    "2.2": ["stepwise_leap_recovery_balance"],
    "2.3": ["phrase_breath_rest_architecture"],
    "2.4": ["late_climax_placement", "verse_to_chorus_register_lift"],
    "3.1": ["harmonic_color_vocabulary"],
    "3.2": ["bpm_syncopation_fit"],
    "3.3": ["cadence_and_bridge_modulation_lift"],
    "4.1": ["section_dynamic_lu_contrast"],
    "4.2": ["vocal_pocket_frequency_carving"],
    "4.3": ["ensemble_build_and_clean_outro_fade"],
    "5.1": ["concrete_sensory_anchor_first", "ban_abstract_cliche_stacking"],
    "5.2": ["earned_hope_concessive_hinge"],
    "5.3": ["depth_perspective_expansion"],
    "6.1": ["chorus_tail_mutation_or_anaphora_hook"],
    "6.2": ["perspective_shift_zoom"],
    "6.3": ["repetition_budget_discipline"],
}


class OmeSongScorer:
    """100-Point 6-Dimension Song Scorer & KL01–KL07 Hard Kill-Lines Engine."""

    def __init__(
        self,
        *,
        pack_dir: str | Path | None = None,
        anticopy: AntiCopyBackend | None = None,
        anticopy_db: str | Path | None = None,
        lexicon: CantoneseLexicon | None = None,
    ) -> None:
        self.router = OpenCraftRouter(pack_dir=pack_dir)
        self.lex = lexicon or CantoneseLexicon()
        if anticopy is not None:
            self.anticopy: AntiCopyBackend = anticopy
        elif anticopy_db:
            self.anticopy = SqliteNgramAntiCopyBackend(anticopy_db)
        else:
            self.anticopy = NullAntiCopyBackend()

    def close(self) -> None:
        self.anticopy.close()

    def score_song(
        self,
        *,
        song_id: str,
        lyrics: str,
        lang: str = "zh-HK",
        archetype_id: str | None = None,
        genre: str = "trust",
        mood: str = "trust",
        midi_path: str | Path | None = None,
        mp3_path: str | Path | None = None,
        precomputed: dict[str, Any] | None = None,
        chords_list: list[str] | None = None,
        skip_anticopy: bool = False,
    ) -> dict[str, Any]:
        """Score a song across KL01–KL07 + 6 Dimensions / 20 Sub-metrics (total 100.0)."""
        eff_lang = "zh-HK" if lang in ("yue", "zh-HK") else ("zh" if lang in ("zh", "zh-TW", "中文", "國語") else "en")
        is_yue = eff_lang == "zh-HK"
        is_cjk = eff_lang in ("zh-HK", "zh")

        rt = self.router.route(genre=genre, mood=mood, lang=eff_lang, archetype_id=archetype_id, source_text=lyrics)
        arch = rt["archetype"]
        mp = arch.get("musical_profile") or {}
        loc = self.router.get_locale(eff_lang)

        sections: list[tuple[str, list[str]]] = []
        cur_sec = "verse"
        cur_lines: list[str] = []
        for raw in (lyrics or "").splitlines():
            ln = raw.strip()
            if not ln:
                continue
            m = re.match(r"^\[([^\]]+)\]$", ln)
            if m:
                if cur_lines:
                    sections.append((cur_sec, cur_lines))
                    cur_lines = []
                cur_sec = m.group(1).strip().lower()
            else:
                cur_lines.append(ln)
        if cur_lines:
            sections.append((cur_sec, cur_lines))
        clean_lines = [ln for _, ls in sections for ln in ls]
        body = "\n".join(clean_lines)
        verse1_text = "\n".join(sections[0][1]) if sections else body[:120]
        chorus_lines = [ln for sec, ls in sections if "chorus" in sec or "refrain" in sec for ln in ls]
        if not chorus_lines and len(clean_lines) >= 4:
            chorus_lines = clean_lines[len(clean_lines) // 3 : (2 * len(clean_lines)) // 3]

        mf: dict[str, Any] = dict(precomputed or {})
        if midi_path and Path(midi_path).is_file():
            try:
                parsed_m = parse_midi_file(midi_path)
                for k, v in parsed_m.items():
                    mf.setdefault(k, v)
            except Exception:
                pass
        af: dict[str, Any] = dict(mf.get("audio_features") or {})
        if mp3_path and Path(mp3_path).is_file():
            try:
                af.update(analyze_mp3_acoustics(mp3_path))
            except Exception:
                pass

        yue_0243 = mf.get("yue_melody_alignment_score")
        if is_yue and yue_0243 is None and mf.get("contour_deltas"):
            yue_0243 = self.lex.compute_0243_alignment(body, mf["contour_deltas"])

        # ==================== STAGE 0: KILL-LINES (KL01–KL07) ====================
        if skip_anticopy:
            l_hits, m_hits, ac_detail = [], [], {"backend": "skipped"}
        else:
            l_hits, m_hits, ac_detail = self.anticopy.check(clean_lines, mf.get("melody_5grams"))

        kl_violations: list[str] = []
        kl01 = len(l_hits) == 0
        if not kl01:
            kl_violations.append(f"KL01_LYRIC_COPY({len(l_hits)} rare 5g/same song): {l_hits[:4]}")
        kl02 = len(m_hits) == 0
        if not kl02:
            kl_violations.append(f"KL02_MELODY_COPY({len(m_hits)} rare 5g/same midi): {m_hits[:3]}")

        hygiene_errs: list[str] = []
        for pat in (loc.get("ai_cliche_blacklist") or []) + (loc.get("meta_leak_blacklist") or []):
            if pat and pat.lower() in body.lower():
                hygiene_errs.append(f"blacklist:{pat}")
        if is_yue:
            simp = sorted({c for c in body if c in SIMPLIFIED_ONLY})
            if simp:
                hygiene_errs.append(f"simplified:{''.join(simp[:6])}")
        kl03 = len(hygiene_errs) == 0
        if not kl03:
            kl_violations.append(f"KL03_HYGIENE: {hygiene_errs[:3]}")

        rng_st = mf.get("melody_range_semitones")
        max_p = mf.get("melody_max_pitch")
        min_p = mf.get("melody_min_pitch")
        kl04_errs: list[str] = []
        if rng_st is not None and rng_st > 19:
            kl04_errs.append(f"range={rng_st}>19")
        if max_p is not None and max_p > 76:
            kl04_errs.append(f"max_pitch={max_p}>76(E5)")
        if min_p is not None and min_p < 55:
            kl04_errs.append(f"min_pitch={min_p}<55(G3)")
        kl04 = len(kl04_errs) == 0
        if not kl04:
            kl_violations.append(f"KL04_VOCAL_CAP: {','.join(kl04_errs)}")

        kl05 = True
        yue_inv = mf.get("yue_inversion_ratio")
        if is_yue and yue_0243 is not None:
            if float(yue_0243) < 0.72:
                kl05 = False
                kl_violations.append(f"KL05_YUE_0243: {float(yue_0243):.3f}<0.72")
            if yue_inv is not None and float(yue_inv) > 0.25:
                kl05 = False
                kl_violations.append(f"KL05_YUE_INV: {float(yue_inv):.3f}>0.25")

        kl06 = True
        tail_rms_db = af.get("tail_1s_rms_db")
        tail_db = af.get("tail_1s_peak_db")
        if tail_rms_db is not None and float(tail_rms_db) > -30.0:
            kl06 = False
            kl_violations.append(f"KL06_TAIL_CUT: tail_1s_rms={tail_rms_db:.1f}dB>-30dB")

        # KL07: Vocal completeness & ending tail vocal cutoff protection (when vocal telemetry is provided)
        kl07 = True
        kl07_errs: list[str] = []
        max_gap = mf.get("max_interior_gap_sec")
        active_pct = mf.get("vocal_active_pct")
        tail_buf = mf.get("tail_buffer_sec")
        if max_gap is not None and float(max_gap) >= 20.0:
            kl07_errs.append(f"KL07_SILENCE_GAP: interior_gap={float(max_gap):.1f}s>=20s")
        if active_pct is not None and float(active_pct) < 42.0:
            kl07_errs.append(f"KL07_LOW_VOCAL_ACTIVE: active={float(active_pct):.1f}%<42%")
        if tail_buf is not None and float(tail_buf) < 2.5:
            kl07_errs.append(f"KL07_TAIL_VOCAL_CUTOFF: tail_buf={float(tail_buf):.1f}s<2.5s")
        if kl07_errs:
            kl07 = False
            kl_violations.extend(kl07_errs)

        kl_passed = kl01 and kl02 and kl03 and kl04 and kl05 and kl06 and kl07

        # ==================== DIM 1: PROSODY & PHONETICS (25) ====================
        if is_yue:
            if yue_0243 is not None:
                v = float(yue_0243)
                if v >= 0.82:
                    s11 = 10.0
                elif v >= 0.72:
                    s11 = round(7.0 + 3.0 * (v - 0.72) / 0.10, 2)
                elif v >= 0.60:
                    s11 = round(3.0 + 4.0 * (v - 0.60) / 0.12, 2)
                else:
                    s11 = round(max(0.0, 3.0 * v / 0.60), 2)
            else:
                s11 = 6.0
        else:
            lens = [len(CJK_RE.findall(ln)) if is_cjk else len(re.findall(r"[A-Za-z']+", ln)) for ln in clean_lines]
            lens = [x for x in lens if x > 0]
            cv = (statistics.pstdev(lens) / (sum(lens) / len(lens))) if len(lens) >= 4 else 0.35
            s11 = round(max(4.0, min(10.0, 10.0 - 12.0 * max(0.0, cv - 0.15))), 2)

        if is_cjk:
            clauses = [c for ln in clean_lines for c in re.split(r"[，,。、；;！!？?\s]+", ln) if CJK_RE.search(c)]
            cl_lens = [len(CJK_RE.findall(c)) for c in clauses]
            ln_lens = [len(CJK_RE.findall(ln)) for ln in clean_lines if CJK_RE.search(ln)]
            in_3_10 = sum(1 for x in cl_lens if 3 <= x <= 10) / max(1, len(cl_lens))
            in_4_7 = sum(1 for x in cl_lens if 4 <= x <= 7) / max(1, len(cl_lens))
            avg_ln = sum(ln_lens) / max(1, len(ln_lens))
            max_ln = max(ln_lens, default=0)
            dom_ratio = (max(Counter(ln_lens).values()) / len(ln_lens)) if ln_lens else 1.0
            ln_std = statistics.pstdev(ln_lens) if len(ln_lens) >= 4 else 0.0
            uniq_lens = len(set(ln_lens))
            cell_sc = 2.5 * min(1.0, (0.65 * in_3_10 + 0.35 * min(1.0, in_4_7 / 0.45)))
            bound_sc = 1.5 if avg_ln <= 16 and max_ln <= 20 else (0.8 if avg_ln <= 20 else 0.0)
            if dom_ratio <= 0.50 and ln_std >= 1.20 and uniq_lens >= 4:
                var_sc = 2.0
            elif dom_ratio <= 0.65 and ln_std >= 0.80 and uniq_lens >= 3:
                var_sc = 1.0
            elif dom_ratio > 0.75:
                var_sc = -1.0
            else:
                var_sc = 0.2
            s12 = max(0.0, min(6.0, round(cell_sc + bound_sc + var_sc, 2)))
        else:
            w_lens = [len(re.findall(r"[A-Za-z']+", ln)) for ln in clean_lines]
            avg_w = sum(w_lens) / max(1, len(w_lens))
            s12 = 6.0 if 5 <= avg_w <= 10 else (4.0 if 3 <= avg_w <= 13 else 2.0)

        is_solemn = (mp.get("mode") == "minor") or (mood in ("lament", "solemn", "confession", "march"))
        end_chars = [CJK_RE.findall(ln)[-1] for ln in (chorus_lines or clean_lines) if CJK_RE.search(ln)]
        checked_cnt = 0
        open_ratio = mf.get("open_vowel_rhyme_ratio")
        if is_yue and end_chars:
            jps_end = [self.lex.text_to_jyutping_list(ch)[0][1] for ch in end_chars]
            n_e = len(jps_end)
            open_r = sum(1 for jp in jps_end if OPEN_FINALS_RE.search(re.sub(r"[1-6]", "", jp))) / n_e
            nasal_r = sum(1 for jp in jps_end if NASAL_FINALS_RE.search(re.sub(r"[1-6]", "", jp))) / n_e
            checked_cnt = sum(1 for jp in jps_end if CHECKED_STOP_RE.search(re.sub(r"[1-6]", "", jp)))
            open_ratio = open_r
            s13_rhyme = 4.0 * min(1.0, ((nasal_r + 0.5 * open_r) / 0.70) if is_solemn else (open_r / 0.68))
            s13_stop = 2.0 if checked_cnt == 0 else (1.0 if checked_cnt == 1 else 0.0)
            s13 = s13_rhyme + s13_stop
        elif is_cjk and end_chars:
            if lazy_pinyin is not None and Style is not None:
                pys = [lazy_pinyin(ch, style=Style.NORMAL, errors=lambda x: ["a"])[0] for ch in end_chars]
            else:
                pys = ["a" for _ in end_chars]
            open_r = sum(1 for p in pys if OPEN_FINALS_RE.search(p)) / len(pys)
            nasal_r = sum(1 for p in pys if NASAL_FINALS_RE.search(p)) / len(pys)
            open_ratio = open_r
            s13 = 6.0 * min(1.0, ((nasal_r + 0.5 * open_r) / 0.75) if is_solemn else (open_r / 0.68))
        else:
            s13 = 4.5

        if is_yue:
            slang_hits = sum(1 for w in SPOKEN_CANTONESE_SLANG if w in body)
            s14 = 3.0 if slang_hits == 0 else max(0.0, 3.0 - 1.5 * slang_hits)
        else:
            s14 = 3.0 if kl03 else 1.5
        dim1 = round(s11 + s12 + s13 + s14, 2)

        # ==================== DIM 2: MELODY & SINGABILITY (20) ====================
        if rng_st is not None:
            r_sc = 3.5 if 10 <= rng_st <= 15 else (2.5 if 8 <= rng_st <= 17 else (1.0 if rng_st <= 19 else 0.0))
            p_sc = (
                2.5
                if (max_p is None or max_p <= 74) and (min_p is None or min_p >= 57)
                else (1.8 if (max_p is None or max_p <= 76) and (min_p is None or min_p >= 55) else 0.0)
            )
            s21 = r_sc + p_sc
        else:
            s21 = 3.5

        sw = mf.get("stepwise_ratio")
        lp = mf.get("leap_ratio")
        if sw is not None and lp is not None:
            sw_sc = 3.0 if 0.46 <= sw <= 0.66 else (2.0 if 0.36 <= sw <= 0.74 else 0.8)
            lp_cap = 0.28 if is_yue else 0.34
            lp_sc = 3.0 if lp <= lp_cap else (1.8 if lp <= 0.40 else 0.0)
            s22 = sw_sc + lp_sc
        else:
            s22 = 3.5

        rg = mf.get("avg_rest_gap_sec")
        if rg is not None:
            s23 = 4.0 if 0.40 <= rg <= 1.20 else (2.5 if 0.25 <= rg < 0.40 or 1.20 < rg <= 1.80 else (1.0 if rg >= 0.12 else 0.0))
        else:
            s23 = 2.0

        cp = mf.get("melody_climax_pos_ratio")
        clift = mf.get("chorus_register_lift_st")
        s24_c = (2.0 if 0.60 <= cp <= 0.82 else (1.2 if 0.45 <= cp <= 0.90 else 0.5)) if cp is not None else 1.2
        s24_l = (2.0 if 2.0 <= clift <= 7.5 else (1.2 if 0.5 <= clift < 2.0 else 0.5)) if clift is not None else 1.2
        s24 = s24_c + s24_l
        dim2 = round(s21 + s22 + s23 + s24, 2)

        # ==================== DIM 3: HARMONY & FORM (15) ====================
        roman_s = str(mf.get("roman_progression_summary") or "")
        cad = str(mf.get("cadence_type") or "")
        chord_txt = roman_s + " " + " ".join(chords_list or [])
        uniq_chords = len({c.strip() for c in re.split(r"[\s\-/,|]+", chord_txt) if c.strip()})
        a_chords = int(af.get("audio_uniq_chords") or 0)
        a_hrate = float(af.get("audio_harm_rate_per_bar") or 0.0)
        a_mod = float(af.get("audio_mod_shift") or 0.0)
        a_color = float(af.get("audio_harmonic_color") or 0.0)

        is_static = cad.startswith("Other (I->I)") or (0 < uniq_chords <= 2)
        has_color = bool(re.search(r"sus4|maj7|m7|7|bVII|III|vi|ii", chord_txt))
        if uniq_chords > 0:
            s31 = (0.8 if is_static else 2.5) + (2.5 if has_color and uniq_chords >= 4 else (1.5 if uniq_chords >= 3 else 0.5))
        elif a_chords > 0:
            voc_sc = 3.0 if a_chords >= 10 else (2.4 if a_chords >= 8 else (1.8 if a_chords >= 6 else 1.1))
            col_sc = 2.0 if a_color >= 0.44 else (1.5 if a_color >= 0.40 else (1.0 if a_color >= 0.35 else 0.6))
            s31 = round(voc_sc + col_sc, 2)
        else:
            s31 = 3.0

        bpm = mf.get("bpm_weighted_mean") or mf.get("bpm")
        tchg = mf.get("tempo_change_count", 0)
        syncop = mf.get("syncopation_ratio")
        bpm_rng = mp.get("bpm_range") or [72, 118]
        if bpm is not None:
            bv = float(bpm)
            is_default_120 = abs(bv - 120.0) < 0.5 and int(tchg or 0) == 0 and bpm_rng[1] < 118
            s32_b = 0.5 if is_default_120 else (3.0 if bpm_rng[0] - 8 <= bv <= bpm_rng[1] + 8 else 1.8)
            if syncop is not None:
                ts_cur = str(mf.get("time_sig_primary") or mp.get("time_sig") or "4/4")
                if ts_cur == "3/4":
                    s32_s = 2.0 if syncop <= 0.22 else 1.0
                elif bv <= 98:
                    s32_s = 2.0 if syncop >= 0.30 else 1.0
                else:
                    s32_s = 2.0 if syncop <= 0.45 else 1.0
            else:
                s32_s = 1.2
            s32 = s32_b + s32_s
        else:
            s32 = 3.0

        hr = mf.get("harmonic_rhythm_per_bar")
        if hr is not None or uniq_chords > 0:
            s33_h = (3.0 if 0.50 <= hr <= 1.05 else 1.8) if hr is not None else (2.5 if uniq_chords >= 4 else 1.8)
            s33_c = 2.0 if any(k in cad for k in ("Authentic", "Plagal", "Half", "ii7", "Picardy")) else (1.2 if not is_static else 0.5)
            s33 = s33_h + s33_c
        elif a_chords > 0:
            s33_h = 3.0 if 0.55 <= a_hrate <= 1.52 else (2.2 if 0.35 <= a_hrate <= 1.75 else 1.4)
            s33_m = 2.0 if a_mod >= 0.025 else (1.4 if a_mod >= 0.012 else (0.9 if a_mod >= 0.006 else 0.4))
            s33 = round(s33_h + s33_m, 2)
        else:
            s33 = 3.0
        dim3 = round(s31 + s32 + s33, 2)

        # ==================== DIM 4: ARRANGEMENT & MIX (15) ====================
        vsp = mf.get("velocity_spread")
        lu_sp = af.get("dynamic_lu_spread")
        if lu_sp is not None and lu_sp > 0:
            s41 = 5.0 if lu_sp >= 3.5 else (4.0 if lu_sp >= 2.5 else (2.5 if lu_sp >= 1.5 else 1.2))
        elif vsp is not None:
            s41 = 5.0 if vsp >= 35 else (3.5 if vsp >= 18 else (2.0 if vsp >= 8 else 0.5))
        else:
            s41 = 2.5

        clash = mf.get("vocal_pocket_clash")
        if clash is not None:
            s42 = 5.0 if not clash else 1.8
        elif af:
            s42 = 4.2
        else:
            s42 = 3.0

        n_inst = mf.get("distinct_instrument_count")
        n_trk = mf.get("active_track_count")
        if af:
            s43_ens = 3.0
            out_drop = af.get("outro_drop_db", 0.0)
            s43_tail = (
                2.0
                if (tail_rms_db is not None and tail_rms_db <= -32.0 and out_drop >= 4.0)
                else (1.2 if (tail_rms_db is not None and tail_rms_db <= -30.0) else 0.0)
            )
        elif n_inst is not None:
            s43_ens = 3.0 if n_inst >= 3 else (2.0 if n_inst == 2 else 0.8)
            s43_tail = 2.0 if int(tchg or 0) >= 1 else 0.8
        else:
            s43_ens = 2.0 if (n_trk or 1) >= 2 else 1.0
            s43_tail = 1.0
        s43 = s43_ens + s43_tail
        dim4 = round(s41 + s42 + s43, 2)

        # ==================== DIM 5: LYRIC DEPTH & IMAGERY (15) ====================
        img_hits = sum(
            1
            for w in (CONCRETE_IMAGERY_ZH if is_cjk else CONCRETE_IMAGERY_EN)
            if w in (verse1_text if is_cjk else verse1_text.lower())
        )
        body_img = sum(
            1 for w in (CONCRETE_IMAGERY_ZH if is_cjk else CONCRETE_IMAGERY_EN) if w in (body if is_cjk else body.lower())
        )
        stack_lines = sum(1 for ln in clean_lines if sum(1 for w in ABSTRACT_STACK_ZH if w in ln) >= 3) if is_cjk else 0
        s51 = min(4.0, img_hits * 1.5 + min(1.5, body_img * 0.25)) + (2.0 if stack_lines == 0 else max(0.0, 2.0 - stack_lines))

        has_tension = any(w in (body if is_cjk else body.lower()) for w in (TENSION_ZH if is_cjk else TENSION_EN))
        has_hinge = any(w in (body if is_cjk else body.lower()) for w in (CONCESSIVE_PIVOTS_ZH if is_cjk else CONCESSIVE_PIVOTS_EN))
        has_q = ("？" in body) or ("?" in body)
        s52 = min(5.0, 2.0 + (1.5 if has_tension else 0.5) + (1.0 if has_hinge else 0.3) + (0.5 if has_q else 0.2))

        if is_cjk:
            bs_hits = sum(1 for kws in DEPTH_DOMAINS_ZH.values() if any(w in body for w in kws))
        else:
            low_b = body.lower()
            bs_hits = sum(
                1
                for kws in (
                    ["we ", "our ", "us "],
                    ["justice", "poor", "widow", "orphan"],
                    ["confess", "repent", "forgive"],
                    ["wisdom", "city", "work", "neighbor"],
                    ["creation", "heavens", "earth", "mountain"],
                )
                if any(w in low_b for w in kws)
            )
        s53 = min(4.0, 1.0 + 1.0 * bs_hits)
        dim5 = round(s51 + s52 + s53, 2)

        # ==================== DIM 6: HOOK & STRUCTURE (10) ====================
        heads = Counter((ln[:2] if is_cjk else (ln.split()[0].lower() if ln.split() else "")) for ln in clean_lines if len(ln) >= 2)
        has_anaphora = any(c >= 3 for _, c in heads.items())
        has_tail_mut = False
        for i in range(len(clean_lines)):
            for j in range(i + 1, len(clean_lines)):
                a, b = clean_lines[i], clean_lines[j]
                if a != b and len(a) >= 6 and len(b) >= 6 and a[: max(4, len(a) // 2)] == b[: max(4, len(b) // 2)]:
                    has_tail_mut = True
                    break
            if has_tail_mut:
                break
        s61 = min(4.0, 1.2 + (1.4 if has_tail_mut else 0.0) + (1.0 if has_anaphora else 0.0) + (0.8 if has_q else 0.0) + (0.6 if len(sections) >= 3 else 0.0))

        if is_cjk:
            has_3rd = any(w in body for w in ("祂", "他", "她", "耶和華", "神", "上主", "遠方"))
            has_2nd = any(w in body for w in ("祢", "你"))
        else:
            low_b = body.lower()
            has_3rd = any(w in low_b for w in (" he ", " his ", " she ", " the lord "))
            has_2nd = any(w in low_b for w in (" you ", " your "))
        s62 = 3.0 if (has_3rd and has_2nd) else (2.2 if has_2nd else 1.4)

        n_ln = max(1, len(clean_lines))
        rep_ratio = 1.0 - (len(set(clean_lines)) / n_ln)
        s63 = 3.0 if rep_ratio <= 0.42 else (1.5 if rep_ratio <= 0.55 else 0.0)
        dim6 = round(s61 + s62 + s63, 2)

        total = round(dim1 + dim2 + dim3 + dim4 + dim5 + dim6, 2)
        if not kl_passed or total < 65.0:
            tier, badge = "Reject", "❌ Reject"
        elif total >= 88.0:
            tier, badge = "Ome Song Gold", "🥇 🧬 Ome Song Gold"
        elif total >= 78.0:
            tier, badge = "Ome Song Certified", "🧬 Ome Song Certified"
        else:
            tier, badge = "Needs Polish", "🛠️ Needs Polish"

        sub_pcts = [
            ("1.1", s11 / 10.0), ("1.2", s12 / 6.0), ("1.3", s13 / 6.0), ("1.4", s14 / 3.0),
            ("2.1", s21 / 6.0), ("2.2", s22 / 6.0), ("2.3", s23 / 4.0), ("2.4", s24 / 4.0),
            ("3.1", s31 / 5.0), ("3.2", s32 / 5.0), ("3.3", s33 / 5.0),
            ("4.1", s41 / 5.0), ("4.2", s42 / 5.0), ("4.3", s43 / 5.0),
            ("5.1", s51 / 6.0), ("5.2", s52 / 5.0), ("5.3", s53 / 4.0),
            ("6.1", s61 / 4.0), ("6.2", s62 / 3.0), ("6.3", s63 / 3.0),
        ]
        sub_pcts.sort(key=lambda x: x[1])
        weak_moves: list[str] = []
        for sk, frac in sub_pcts[:4]:
            if frac < 0.80:
                for mid in SUB_TO_DIRECTIVES.get(sk, []):
                    if mid not in weak_moves:
                        weak_moves.append(mid)
        weak_moves = weak_moves[:5]

        return {
            "song_id": song_id,
            "brand": "Ome Song",
            "lang": eff_lang,
            "archetype_id": arch.get("id", ""),
            "kill_lines": {
                "passed": kl_passed,
                "KL01_lyric_anticopy": kl01,
                "KL02_melody_anticopy": kl02,
                "KL03_hygiene": kl03,
                "KL04_vocal_caps": kl04,
                "KL05_cantonese_0243": kl05,
                "KL06_tail_clean": kl06,
                "KL07_vocal_completeness": kl07,
                "violations": kl_violations,
                "anticopy_detail": ac_detail,
            },
            "total_score": total,
            "tier": tier,
            "badge": badge,
            "metrics_snapshot": {
                "yue_0243": round(float(yue_0243), 3) if yue_0243 is not None else None,
                "yue_inversion_ratio": round(float(yue_inv), 3) if yue_inv is not None else None,
                "open_rhyme": round(float(open_ratio), 3) if open_ratio is not None else None,
                "checked_stops_chorus": checked_cnt,
                "range_st": rng_st,
                "max_pitch": max_p,
                "min_pitch": min_p,
                "stepwise": sw,
                "leap": lp,
                "avg_rest_gap_sec": rg,
                "bpm": round(float(bpm), 1) if bpm is not None else None,
                "tail_1s_rms_db": tail_rms_db,
                "tail_1s_peak_db": tail_db,
                "tail_buffer_sec": tail_buf,
                "dynamic_lu_spread": lu_sp,
                "audio_uniq_chords": a_chords,
                "audio_mod_shift": a_mod,
                "repeat_ratio": round(rep_ratio, 3),
            },
            "dimensions": {
                "prosody_phonetics": {"score": dim1, "max": 25, "sub": {"1.1": round(s11, 2), "1.2": round(s12, 2), "1.3": round(s13, 2), "1.4": round(s14, 2)}},
                "melody_singability": {"score": dim2, "max": 20, "sub": {"2.1": round(s21, 2), "2.2": round(s22, 2), "2.3": round(s23, 2), "2.4": round(s24, 2)}},
                "harmony_form": {"score": dim3, "max": 15, "sub": {"3.1": round(s31, 2), "3.2": round(s32, 2), "3.3": round(s33, 2)}},
                "arrangement_mix": {"score": dim4, "max": 15, "sub": {"4.1": round(s41, 2), "4.2": round(s42, 2), "4.3": round(s43, 2)}},
                "lyric_depth_imagery": {"score": dim5, "max": 15, "sub": {"5.1": round(s51, 2), "5.2": round(s52, 2), "5.3": round(s53, 2)}},
                "hook_structure": {"score": dim6, "max": 10, "sub": {"6.1": round(s61, 2), "6.2": round(s62, 2), "6.3": round(s63, 2)}},
            },
            "weakest_moves_to_apply": weak_moves,
        }
