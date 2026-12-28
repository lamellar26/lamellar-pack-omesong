"""Deterministic craft pack loader and universal Fuel router (general & OIA-compatible)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

DEFAULT_PACK_DIR = Path(__file__).resolve().parent / "data" / "open_demo_pack"


def normalize_fuel(fuel: dict[str, Any] | str) -> dict[str, Any]:
    """Normalize either a generic songwriting prompt or a Bibleome OIA Fuel JSON into a unified dict."""
    if isinstance(fuel, str):
        return {"topic": fuel.strip(), "mood": "trust", "lang": "zh-HK", "themes": [], "source_text": fuel.strip()}

    data = dict(fuel or {})
    source_parts: list[str] = []
    for k in ("source_text", "scripture_text", "topic", "observation", "interpretation", "application"):
        val = data.get(k)
        if isinstance(val, str) and val.strip():
            source_parts.append(val.strip())
        elif isinstance(val, list):
            source_parts.extend(str(x).strip() for x in val if str(x).strip())

    themes = list(data.get("themes") or [])
    if not themes and isinstance(data.get("keywords"), list):
        themes = [str(x) for x in data["keywords"]]

    return {
        "topic": str(data.get("topic") or data.get("title") or data.get("oia_ref") or "").strip(),
        "mood": str(data.get("mood") or data.get("genre") or "trust").strip().lower(),
        "lang": str(data.get("lang") or "zh-HK").strip(),
        "themes": themes,
        "source_text": "\n".join(source_parts),
        "oia_ref": str(data.get("oia_ref") or data.get("ref") or "").strip(),
    }


class OpenCraftRouter:
    """Loads an Ome Song craft pack (default: bundled 2-archetype open demo pack) and routes Fuel."""

    def __init__(self, pack_dir: str | Path | None = None) -> None:
        self.pack_dir = Path(pack_dir) if pack_dir else DEFAULT_PACK_DIR
        manifest_p = self.pack_dir / "manifest.json"
        self.manifest: dict[str, Any] = (
            json.loads(manifest_p.read_text(encoding="utf-8")) if manifest_p.is_file() else {"pack_id": "custom", "version": "0.1.0"}
        )

        arch_p = self.pack_dir / "archetypes.yaml"
        arch_raw = yaml.safe_load(arch_p.read_text(encoding="utf-8")) if arch_p.is_file() else {"archetypes": []}
        self.archetypes: list[dict[str, Any]] = list(arch_raw.get("archetypes") or [])
        self.archetypes_by_id: dict[str, dict[str, Any]] = {a["id"]: a for a in self.archetypes}

        self.locales: dict[str, dict[str, Any]] = {}
        loc_dir = self.pack_dir / "locales"
        if loc_dir.is_dir():
            for p in loc_dir.glob("*.json"):
                self.locales[p.stem] = json.loads(p.read_text(encoding="utf-8"))

        poetics_p = self.pack_dir / "poetics_demo.yaml"
        if poetics_p.is_file():
            pd = yaml.safe_load(poetics_p.read_text(encoding="utf-8")) or {}
            self.emotion_arcs: list[dict[str, Any]] = list(pd.get("emotion_arcs") or [])
            self.scene_storyboards: list[dict[str, Any]] = list(pd.get("scene_storyboards") or [])
            self.rhetoric_moves: list[dict[str, Any]] = list(pd.get("rhetoric_moves") or [])
        else:
            self.emotion_arcs, self.scene_storyboards, self.rhetoric_moves = [], [], []

    def get_locale(self, lang: str) -> dict[str, Any]:
        if lang in self.locales:
            return self.locales[lang]
        if lang in ("yue", "zh-TW", "zh"):
            return self.locales.get("zh-HK", {})
        return self.locales.get("en", {})

    def route(
        self,
        *,
        genre: str = "trust",
        mood: str = "trust",
        lang: str = "zh-HK",
        archetype_id: str | None = None,
        source_text: str = "",
    ) -> dict[str, Any]:
        """Deterministically pick 1 musical archetype + 1 emotion arc + 1 scene storyboard + 3 rhetoric moves."""
        if archetype_id and archetype_id in self.archetypes_by_id:
            arch = self.archetypes_by_id[archetype_id]
        else:
            key = (mood or genre or "trust").lower()
            arch = next((a for a in self.archetypes if key in [m.lower() for m in (a.get("moods") or [])]), None)
            if arch is None:
                if any(w in source_text for w in ("淚", "夜", "雨", "孤", "痛", "嘆", "谷", "waltz", "lament")):
                    arch = self.archetypes[-1] if self.archetypes else {"id": "open_triple_waltz_acoustic", "musical_profile": {}}
                else:
                    arch = self.archetypes[0] if self.archetypes else {"id": "open_hk_cantopop_ballad", "musical_profile": {}}

        is_tension = (
            mood.lower() in ("lament", "waltz", "intimate", "nostalgic", "confession")
            or any(w in source_text for w in ("淚", "暗", "夜", "雨", "孤", "困", "痛", "谷"))
        )
        domain = "reflective_tension" if is_tension else "luminous_hope"
        arc = next((x for x in self.emotion_arcs if x.get("domain") == domain), self.emotion_arcs[0] if self.emotion_arcs else {})
        scene = next((x for x in self.scene_storyboards if x.get("domain") == domain), self.scene_storyboards[0] if self.scene_storyboards else {})
        moves = self.rhetoric_moves[:3]

        return {
            "lang": lang,
            "emotion_domain": domain,
            "archetype": arch,
            "archetype_id": arch.get("id", ""),
            "emotion_arc": arc,
            "scene_storyboard": scene,
            "rhetoric_moves": moves,
            "prompt_brief": (
                f"Archetype: {arch.get('id')} ({arch.get('name_zh', arch.get('name_en', ''))})\n"
                f"Emotion Arc: {arc.get('id')} — {arc.get('anti_cheap_hope_rule', '')}\n"
                f"Storyboard: {scene.get('id')} — V1: {scene.get('shot_v1_opening', '')} | Outro: {scene.get('shot_outro_callback', '')}\n"
                f"Moves: " + "; ".join(f"{m.get('id')}({m.get('name_zh', '')})" for m in moves)
            ),
        }

    def route_fuel(self, fuel: dict[str, Any] | str, *, lang: str | None = None) -> dict[str, Any]:
        norm = normalize_fuel(fuel)
        eff_lang = lang or norm["lang"] or "zh-HK"
        res = self.route(mood=norm["mood"], lang=eff_lang, source_text=norm["source_text"])
        res["normalized_fuel"] = norm
        return res
