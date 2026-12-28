"""Cantonese Jyutping & HK Cantopop 0243 tone-melody prosody utilities.

Maps the 6 Cantonese Jyutping tones to HK Cantopop 0243 relative melodic pitch ranks:
  Tone 1 (陰平 55): 0243 = 4 (rank 4.0, highest)
  Tone 2 (陰上 25): 0243 = 3 (rank 3.2, high-rising)
  Tone 3 (陰去 33): 0243 = 3 (rank 2.0, mid)
  Tone 5 (陽上 23): 0243 = 2 (rank 1.8, mid-low rising)
  Tone 6 (陽去 22): 0243 = 2 (rank 1.0, low-mid)
  Tone 4 (陽平 21): 0243 = 0 (rank 0.0, lowest)
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

try:
    from pypinyin import Style, lazy_pinyin
except ImportError:
    Style = None
    lazy_pinyin = None

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Classic 4-level HK Cantopop 0243 coarse pitch mapping
JYUTPING_TO_0243: dict[str, int] = {
    "1": 4,
    "2": 3,
    "3": 3,
    "5": 2,
    "6": 2,
    "4": 0,
}

# Fine-grained 6-tone relative melodic pitch rank (used by real-ear 0243 evaluation)
JYUTPING_TO_RANK: dict[int, float] = {
    1: 4.0,
    2: 3.2,
    3: 2.0,
    5: 1.8,
    6: 1.0,
    4: 0.0,
}

OPEN_FINALS_RE = re.compile(r"(aa|a|o|e|i|u|yu|oe|eo|ai|au|ei|eu|oi|ou|ui|ia|ie|ua|uo|ue|ao|v)$", re.I)
NASAL_FINALS_RE = re.compile(r"(ng|n|m)$", re.I)
CHECKED_STOP_RE = re.compile(r"(p|t|k)$", re.I)

# Explicit simplified-only chars guaranteed absent from Hong Kong Traditional Chinese
SIMPLIFIED_ONLY = set(
    "国为这来发欢爱乐应声听经颂赞众灵圣献祷远从让给说请着里关开点动无尽时门问间还过进运选边归义养见观觉识诗诚话语读调谢谦谱护责贤质购贵费赏赐赚赛赠赢车转轮轻载辉输辩达迁迟适遗遥邻酿释鉴钟钢钱铁银锁锋错镜长闪闭闯闲闷闹闻阁阅阔阳阴阵阶际陆险随隐难雾韵页顶顺须顾顿颁预领颇频颗题颜额风飘飞饥饭饮饱馆马驰驱驶驻驾骄验骑鱼鲜鸟鸡鸣麦齐齿龄龙龟"
)

DEFAULT_LEXICON_PATH = Path(__file__).resolve().parent / "data" / "core_cantonese_lexicon.json"


def jyutping_to_mms_roman(jp_syll: str) -> str:
    """Convert a Jyutping syllable (e.g. 'saan1', 'jyut6') to Latin romanization for Meta MMS_FA."""
    s = re.sub(r"[1-6]", "", (jp_syll or "").lower())
    s = s.replace("aa", "a").replace("oe", "o").replace("eo", "o").replace("yu", "u")
    if s.startswith("j"):
        s = "y" + s[1:]
    s = re.sub(r"[^a-z]", "", s)
    return s or "a"


class CantoneseLexicon:
    """Lightweight Cantonese Jyutping & 0243 tone-alignment lexicon."""

    def __init__(self, lexicon_path: str | Path | None = None) -> None:
        self.char_jp: dict[str, str] = {}
        self.phrase_ov: dict[str, str] = {}

        cands: list[Path] = []
        if lexicon_path:
            cands.append(Path(lexicon_path))
        env_p = os.environ.get("OMESONG_CANTONESE_LEXICON")
        if env_p:
            cands.append(Path(env_p))
        cands.append(DEFAULT_LEXICON_PATH)

        for p in cands:
            if p.is_file():
                d = json.loads(p.read_text(encoding="utf-8"))
                self.char_jp.update(d.get("char_jyutping") or {})
                self.char_jp.update(d.get("char_overrides") or {})
                self.phrase_ov.update(d.get("phrase_overrides") or {})
                break

        self.char_jp.setdefault("祢", "nei5")
        self.char_jp.setdefault("祂", "taa1")
        self._sorted_phrases = sorted(self.phrase_ov.keys(), key=len, reverse=True)

    @property
    def known_chars(self) -> set[str]:
        return set(self.char_jp.keys())

    def text_to_jyutping_list(self, text: str) -> list[tuple[str, str]]:
        """Return [(hanzi, jyutping_with_tone), ...] using phrase overrides + char dictionary."""
        chars_only = "".join(CJK_RE.findall(text or ""))
        out: list[tuple[str, str]] = []
        i = 0
        n = len(chars_only)
        while i < n:
            matched = False
            for phr in self._sorted_phrases:
                if chars_only.startswith(phr, i):
                    jps = self.phrase_ov[phr].split()
                    if len(jps) == len(phr):
                        for ch, jp in zip(phr, jps):
                            out.append((ch, jp.lower()))
                        i += len(phr)
                        matched = True
                        break
            if not matched:
                ch = chars_only[i]
                jp = self.char_jp.get(ch, "")
                if not jp:
                    if lazy_pinyin is not None and Style is not None:
                        py = lazy_pinyin(ch, style=Style.NORMAL, errors=lambda x: ["aa"])[0]
                        jp = re.sub(r"[^a-z]", "", py.lower()) + "3"
                    else:
                        jp = "aa3"
                out.append((ch, jp.lower()))
                i += 1
        return out

    def extract_syllables_with_tones(self, lyrics: str) -> list[dict[str, Any]]:
        """Extract ordered Cantonese syllables with jyutping, tone (1..6), and 0243 rank."""
        clean_lines = [
            ln.strip()
            for ln in (lyrics or "").splitlines()
            if ln.strip() and not re.match(r"^\[[^\]]+\]$", ln.strip())
        ]
        result: list[dict[str, Any]] = []
        for li, ln in enumerate(clean_lines):
            for ch, jp in self.text_to_jyutping_list(ln):
                tone = int(jp[-1]) if jp and jp[-1] in "123456" else 3
                result.append({
                    "line_idx": li,
                    "char": ch,
                    "jyutping": jp,
                    "tone": tone,
                    "rank": JYUTPING_TO_RANK.get(tone, 2.0),
                    "tone_0243": JYUTPING_TO_0243.get(str(tone), 2),
                })
        return result

    def line_to_jyutping(self, line: str) -> str:
        return " ".join(jp for _, jp in self.text_to_jyutping_list(line))

    def missing_chars(self, text: str) -> list[str]:
        chars = set(CJK_RE.findall(text or ""))
        if not self.char_jp:
            return []
        return sorted(c for c in chars if c not in self.char_jp)

    def compute_0243_alignment(self, lyrics_text: str, contour_deltas: list[int]) -> float | None:
        """Estimate Cantonese 0243 tone-melody concordance against a melodic pitch-delta sequence."""
        jps = self.text_to_jyutping_list(lyrics_text)
        tones = [JYUTPING_TO_0243.get(jp[-1], 2) for _, jp in jps if jp and jp[-1] in "123456"]
        if len(tones) < 6 or not contour_deltas or len(contour_deltas) < 6:
            return None
        tone_dirs = [tones[i + 1] - tones[i] for i in range(len(tones) - 1)]
        n_cmp = min(len(tone_dirs), len(contour_deltas), 160)
        best = -1.0
        max_off = min(16, max(0, len(contour_deltas) - min(n_cmp, 24)))
        for off in range(0, max_off + 1):
            ms = contour_deltas[off : off + n_cmp]
            L = min(len(tone_dirs), len(ms))
            if L < 5:
                continue
            agree = 0
            neutral = 0
            for td, md in zip(tone_dirs[:L], ms[:L]):
                if (td == 0 and abs(md) <= 2) or (td > 0 and md >= 0) or (td < 0 and md <= 0):
                    agree += 1
                elif not ((td > 0 and md < -2) or (td < 0 and md > 2)):
                    neutral += 1
            sc = (agree + 0.5 * neutral) / L
            if sc > best:
                best = sc
        return round(best, 4) if best >= 0 else None
