"""20-Point Literary Pre-Composition Gate (`PoeticsGate`) for Cantonese & Chinese Songwriting.

Evaluates lyrics BEFORE audio synthesis across four 5-point dimensions (Pass >= 15.0 / 20.0):
  1. Scene & Shot Flow (5.0): concrete physical imagery in V1, micro-actions, bookend echo, zero abstract stacking
  2. Rhetoric & Zero-Cliche (5.0): literary particles, contrast/question, cadence variety (std >= 1.25), AI cliche ban
  3. Emotional Arc Fidelity (5.0): perspective shift, honest tension, no cheap sloganizing in reflective/lament arcs
  4. Quotable Epigram Hook (5.0): at least one vivid 6–14 char hook line in Chorus/Outro
Plus Cantonese lexicon coverage & pluggable anti-copy check.
"""

from __future__ import annotations

import re
import statistics
from pathlib import Path
from typing import Any

from .anticopy import AntiCopyBackend, NullAntiCopyBackend
from .cantonese import CJK_RE, CantoneseLexicon
from .router import OpenCraftRouter

CONCRETE_SCENE = set(
    "溪水河泉海浪雨露雲風火煙山嶺谷岩石磐土塵沙地田樹葉果枝根草花麥穗藤柏松林"
    "日月星晨曉夜暗霧影光燈路道徑門牆城殿壇帳幕舟船網杖竿盾弓箭劍冠袍衣襟"
    "淚血手腳眼耳口膝肩頭面懷胸羊鷹雀獅鴿酒餅油鹽瓦器爐窗門檻階梯枕榻鹿蹄霜雪港橋街巷"
)

MICRO_ACTIONS = [
    "低頭", "舉目", "抬頭", "側耳", "傾聽", "擦淚", "流淚", "拭淚", "佇立", "徘徊",
    "守望", "仰望", "俯伏", "跪下", "屈膝", "張開", "伸手", "牽手", "擁抱", "靜坐",
    "安歇", "躺臥", "行過", "踏過", "跨越", "撕裂", "破碎", "傾倒", "澆灌", "點燃",
    "低聲", "呼喊", "嘆息", "靜默", "凝望", "回首", "尋覓", "扣門", "同行", "背起",
    "停步", "回頭", "卸下", "放手", "扎根", "紮根", "伏在", "緊握", "切慕", "吞淚", "垂目", "輕拭",
]

LITERARY_PARTICLES = [
    "竟", "猶", "尚", "豈", "惟", "縱然", "縱使", "即使", "哪怕", "若非",
    "除非", "寧可", "怎能", "何必", "何況", "卻", "仍", "偏", "未曾", "何以",
]

ABSTRACT_STACK = [
    "榮耀", "讚美", "頌讚", "尊貴", "權柄", "哈利路亞", "阿們", "大愛", "恩典",
    "奇蹟", "得勝", "豐盛", "祝福", "萬代", "夢想", "奇蹟", "光芒", "永恆", "奇緣",
]


class PoeticsGate:
    """Deterministic 20-point pre-composition literary gate."""

    def __init__(
        self,
        *,
        router: OpenCraftRouter | None = None,
        lexicon: CantoneseLexicon | None = None,
        anticopy: AntiCopyBackend | None = None,
        pack_dir: str | Path | None = None,
    ) -> None:
        self.router = router or OpenCraftRouter(pack_dir=pack_dir)
        self.lex = lexicon or CantoneseLexicon()
        self.anticopy: AntiCopyBackend = anticopy or NullAntiCopyBackend()
        self.ai_cliches = list(self.router.get_locale("zh-HK").get("ai_cliche_blacklist") or [])

    def close(self) -> None:
        self.anticopy.close()

    def check_lexicon_and_anticopy(self, lyrics: str) -> dict[str, Any]:
        lines = [
            ln.strip()
            for ln in (lyrics or "").splitlines()
            if ln.strip() and not re.match(r"^\[.*\]$", ln.strip())
        ]
        cjk_all = CJK_RE.findall("\n".join(lines))
        miss = self.lex.missing_chars("\n".join(lines))
        l_hits, _, ac_detail = self.anticopy.check(lines, None)
        return {
            "n_chars": len(cjk_all),
            "n_lines": len(lines),
            "missing_lexicon": miss,
            "g5_hits": sorted(set(l_hits)),
            "anticopy_detail": ac_detail,
            "osp1_clean": (len(miss) == 0 and len(l_hits) == 0),
        }

    def audit(
        self,
        lyrics: str,
        *,
        route: dict[str, Any] | None = None,
        mood: str = "trust",
        pass_threshold: float = 15.0,
    ) -> dict[str, Any]:
        """Run the 20-point literary audit and return score, sub-scores, signals, and remediation actions."""
        rt = route or self.router.route(mood=mood, source_text=lyrics)
        sections: list[tuple[str, list[str]]] = []
        cur_sec, cur_ls = "verse", []
        for raw in (lyrics or "").splitlines():
            ln = raw.strip()
            if not ln:
                continue
            m = re.match(r"^\[([^\]]+)\]$", ln)
            if m:
                if cur_ls:
                    sections.append((cur_sec, cur_ls))
                    cur_ls = []
                cur_sec = m.group(1).strip().lower()
            else:
                cur_ls.append(ln)
        if cur_ls:
            sections.append((cur_sec, cur_ls))

        lines = [ln for _, ls in sections for ln in ls]
        body = "\n".join(lines)
        v1_txt = "\n".join(sections[0][1]) if sections else "\n".join(lines[:4])
        outro_txt = "\n".join(sections[-1][1]) if sections else "\n".join(lines[-4:])
        chorus_ls = [ln for sec, ls in sections if "chorus" in sec or "refrain" in sec for ln in ls] or lines[
            len(lines) // 3 : 2 * len(lines) // 3
        ]

        # 1. Scene & Shot Flow (5.0)
        v1_scene = len(set(CJK_RE.findall(v1_txt)) & CONCRETE_SCENE)
        body_scene = len(set(CJK_RE.findall(body)) & CONCRETE_SCENE)
        acts = [a for a in MICRO_ACTIONS if a in body]
        bookend_shared = set(CJK_RE.findall(v1_txt)) & set(CJK_RE.findall(outro_txt)) & CONCRETE_SCENE
        abs_stack = sum(1 for ln in lines if sum(1 for w in ABSTRACT_STACK if w in ln) >= 2)
        s_scene = min(
            5.0,
            (1.6 if v1_scene >= 3 else (1.0 if v1_scene >= 2 else 0.4))
            + (1.2 if len(acts) >= 3 else (0.7 if len(acts) >= 1 else 0.0))
            + (1.0 if body_scene >= 10 else (0.6 if body_scene >= 6 else 0.2))
            + (0.7 if bookend_shared else 0.2)
            + (0.5 if abs_stack == 0 else max(0.0, 0.5 - 0.25 * abs_stack)),
        )

        # 2. Rhetoric Tension & Zero Cliche (5.0)
        parts = [p for p in LITERARY_PARTICLES if p in body]
        has_q = ("？" in body) or ("?" in body)
        has_contrast = any(w in body for w in ("非", "不是", "無", "縱然", "縱使", "即使", "卻", "仍", "惟"))
        c_lens = [len(CJK_RE.findall(ln)) for ln in lines if CJK_RE.search(ln)]
        l_std = statistics.pstdev(c_lens) if len(c_lens) >= 4 else 0.0
        cliches_hit = [c for c in self.ai_cliches if c in body]
        has_redup = bool(re.search(r"([\u4e00-\u9fff])\1", body))
        par_pairs = sum(1 for i in range(len(c_lens) - 1) if c_lens[i] >= 5 and c_lens[i] == c_lens[i + 1])
        s_rhet = min(
            5.0,
            (1.5 if len(parts) >= 3 else (1.0 if len(parts) >= 2 else (0.5 if len(parts) == 1 else 0.0)))
            + (1.0 if has_contrast else 0.3)
            + (0.8 if (has_q or has_redup) else 0.2)
            + (0.9 if par_pairs >= 2 else 0.4)
            + (0.8 if l_std >= 1.25 else 0.3),
        ) - (2.0 if cliches_hit else 0.0)
        s_rhet = max(0.0, s_rhet)

        # 3. Emotional Arc Fidelity (5.0)
        dom = str(rt.get("emotion_domain") or "luminous_hope")
        has_3rd = any(w in body for w in ("祂", "他", "她", "牧者", "遠方", "微風", "城市"))
        has_2nd = any(w in body for w in ("祢", "你"))
        has_1st = any(w in body for w in ("我", "我們"))
        honest_tension = sum(
            1
            for w in ("淚", "暗", "夜", "風", "痛", "困", "疲", "孤", "怕", "谷", "塵", "糠", "渴", "問", "等", "裂", "寒", "霧", "迷", "喘")
            if w in body
        )
        cheap_cheer = (
            sum(body.count(w) for w in ("哈利路亞", "歡呼", "拍掌", "得勝凱歌"))
            if dom in ("lament_honest", "reflective_tension")
            else 0
        )
        s_emo = min(
            5.0,
            (1.5 if (has_2nd and (has_1st or has_3rd)) else (1.0 if (has_1st and has_3rd) else 0.7))
            + (1.5 if honest_tension >= 4 else (1.0 if honest_tension >= 2 else 0.4))
            + (1.0 if len(sections) >= 4 else 0.6)
            + (1.0 if cheap_cheer == 0 else 0.0),
        )

        # 4. Quotable Epigram Hook (5.0)
        best_line, best_lscore = "", 0.0
        for ln in chorus_ls + lines[-4:]:
            cl = len(CJK_RE.findall(ln))
            if cl < 6 or cl > 14:
                continue
            sc_i = len(set(CJK_RE.findall(ln)) & CONCRETE_SCENE)
            pt_i = sum(1 for p in LITERARY_PARTICLES if p in ln)
            ac_i = sum(1 for a in MICRO_ACTIONS if a in ln)
            ab_i = sum(1 for w in ABSTRACT_STACK if w in ln)
            lsc = sc_i * 1.2 + pt_i * 1.3 + ac_i * 1.5 - ab_i * 1.0
            if lsc > best_lscore:
                best_lscore, best_line = lsc, ln
        s_hook = min(5.0, 2.0 + min(3.0, best_lscore * 0.7)) if best_line else 1.5

        total = round(s_scene + s_rhet + s_emo + s_hook, 2)
        osp1 = self.check_lexicon_and_anticopy(lyrics)
        remediations: list[str] = []
        if s_scene < 3.8:
            remediations.append("加強 V1 具體畫面與微動作動詞（至少 3 個實體意象＋首尾鏡頭呼應）")
        if s_rhet < 3.8:
            remediations.append("補入古雅虛詞情感刻度（竟/猶/尚/豈/惟/縱然/卻）與錯落句長反差")
        if cliches_hit:
            remediations.append(f"移除 AI 腔套話：{', '.join(cliches_hit)}")
        if s_emo < 3.8:
            remediations.append("拉開真實張力與人稱轉移，避免廉價口號")
        if s_hook < 3.8:
            remediations.append("副歌或尾句需鍛造 1 句具畫面與動詞張力的可摘錄金句")
        if osp1["g5_hits"]:
            remediations.append(f"避開防抄襲 5-gram 重疊：{', '.join(osp1['g5_hits'][:4])}")

        return {
            "total_20": total,
            "passed": total >= pass_threshold and len(cliches_hit) == 0 and len(osp1["g5_hits"]) == 0,
            "threshold": pass_threshold,
            "sub": {
                "scene_shot_flow": round(s_scene, 2),
                "rhetoric_zero_cliche": round(s_rhet, 2),
                "emotion_arc_fidelity": round(s_emo, 2),
                "quotable_epigram_hook": round(s_hook, 2),
            },
            "signals": {
                "v1_scene_cnt": v1_scene,
                "micro_actions": acts[:6],
                "literary_particles": parts[:6],
                "bookend_imagery": sorted(bookend_shared),
                "line_len_std": round(l_std, 2),
                "cliches_hit": cliches_hit,
                "top_epigram_line": best_line,
            },
            "osp1": osp1,
            "remediations": remediations,
        }
