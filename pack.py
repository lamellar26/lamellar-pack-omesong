"""Lamellar 0.2.12 pack entry point for lamellar-pack-omesong.

Registers four deterministic 0% GPU tools into Lamellar:
  - omesong_inspect_pack
  - omesong_route
  - omesong_poetics_gate
  - omesong_score
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from omesong_pack import OmeSongScorer, OpenCraftRouter, PoeticsGate, __version__


def _opts(cfg: dict[str, Any] | None) -> dict[str, Any]:
    raw = (cfg or {}).get("omesong") or {}
    return {
        "pack_dir": raw.get("pack_dir") or os.environ.get("LAMELLAR_OMESONG_PACK") or None,
        "anticopy_db": raw.get("anticopy_db") or os.environ.get("LAMELLAR_OMESONG_ANTICOPY_DB") or None,
    }


OMESONG_INSPECT_SPEC = {
    "type": "function",
    "function": {
        "name": "omesong_inspect_pack",
        "description": "Inspect the loaded Ome Song armor plate (version, archetypes, Poetics Gate thresholds, KL01-KL07).",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

OMESONG_ROUTE_SPEC = {
    "type": "function",
    "function": {
        "name": "omesong_route",
        "description": "Deterministically route songwriting Fuel JSON (generic prompt or Bibleome OIA Fuel) to 1 Musical Archetype + Emotion Arc + Storyboard + Rhetoric Moves.",
        "parameters": {
            "type": "object",
            "properties": {
                "fuel_json": {"type": "string", "description": "JSON string or plain text songwriting fuel"},
                "lang": {"type": "string", "description": "Target language (zh-HK, zh, en)"},
            },
            "required": ["fuel_json"],
        },
    },
}

OMESONG_POETICS_SPEC = {
    "type": "function",
    "function": {
        "name": "omesong_poetics_gate",
        "description": "Run the 20-point pre-composition literary Poetics Gate on draft lyrics and return score, signals, and bounce remediations.",
        "parameters": {
            "type": "object",
            "properties": {
                "lyrics": {"type": "string"},
                "mood": {"type": "string"},
            },
            "required": ["lyrics"],
        },
    },
}

OMESONG_SCORE_SPEC = {
    "type": "function",
    "function": {
        "name": "omesong_score",
        "description": "Run the 100-point 6-Dimension Song Scorer and KL01-KL07 hard kill-lines on lyrics + optional MIDI/MP3/precomputed telemetry.",
        "parameters": {
            "type": "object",
            "properties": {
                "song_id": {"type": "string"},
                "lyrics": {"type": "string"},
                "lang": {"type": "string"},
                "mood": {"type": "string"},
                "archetype_id": {"type": "string"},
                "midi_path": {"type": "string"},
                "mp3_path": {"type": "string"},
                "precomputed_json": {"type": "string"},
            },
            "required": ["song_id", "lyrics"],
        },
    },
}


def tool_inspect(_args: dict[str, Any], ctx: dict[str, Any] | None = None) -> str:
    opts = _opts((ctx or {}).get("cfg"))
    rt = OpenCraftRouter(pack_dir=opts["pack_dir"])
    return json.dumps({
        "pack": "lamellar-pack-omesong",
        "version": __version__,
        "craft_pack_id": rt.manifest.get("pack_id"),
        "archetypes": [a["id"] for a in rt.archetypes],
        "poetics_threshold": 15.0,
        "kill_lines": ["KL01", "KL02", "KL03", "KL04", "KL05", "KL06", "KL07"],
    }, ensure_ascii=False, indent=2)


def tool_route(args: dict[str, Any], ctx: dict[str, Any] | None = None) -> str:
    opts = _opts((ctx or {}).get("cfg"))
    rt = OpenCraftRouter(pack_dir=opts["pack_dir"])
    raw = args.get("fuel_json", "")
    try:
        fuel = json.loads(raw) if isinstance(raw, str) and raw.strip().startswith("{") else raw
    except json.JSONDecodeError:
        fuel = raw
    res = rt.route_fuel(fuel, lang=args.get("lang") or None)
    return json.dumps(res, ensure_ascii=False, indent=2)


def tool_poetics_gate(args: dict[str, Any], ctx: dict[str, Any] | None = None) -> str:
    opts = _opts((ctx or {}).get("cfg"))
    gate = PoeticsGate(pack_dir=opts["pack_dir"])
    try:
        res = gate.audit(args.get("lyrics", ""), mood=args.get("mood") or "trust")
        return json.dumps(res, ensure_ascii=False, indent=2)
    finally:
        gate.close()


def tool_score(args: dict[str, Any], ctx: dict[str, Any] | None = None) -> str:
    opts = _opts((ctx or {}).get("cfg"))
    scorer = OmeSongScorer(pack_dir=opts["pack_dir"], anticopy_db=opts["anticopy_db"])
    try:
        pre = None
        if args.get("precomputed_json"):
            pre = json.loads(args["precomputed_json"])
        res = scorer.score_song(
            song_id=args.get("song_id", "custom"),
            lyrics=args.get("lyrics", ""),
            lang=args.get("lang") or "zh-HK",
            mood=args.get("mood") or "trust",
            archetype_id=args.get("archetype_id") or None,
            midi_path=args.get("midi_path") or None,
            mp3_path=args.get("mp3_path") or None,
            precomputed=pre,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)
    finally:
        scorer.close()


def command(args: list[str], cfg: dict[str, Any] | None = None) -> int:
    if not args or args[0] in ("-h", "--help", "help"):
        print(
            "Usage:\n"
            "  lamellar omesong inspect\n"
            "  lamellar omesong route <fuel.json>\n"
            "  lamellar omesong poetics <lyrics.txt> [--mood <mood>]\n"
            "  lamellar omesong score <lyrics.txt> [--song-id <id>] [--midi <file>] [--mp3 <file>]"
        )
        return 0
    sub = args[0]
    ctx = {"cfg": cfg or {}}
    if sub == "inspect":
        print(tool_inspect({}, ctx))
        return 0
    if sub == "route" and len(args) >= 2:
        fuel_txt = Path(args[1]).read_text(encoding="utf-8") if Path(args[1]).is_file() else args[1]
        print(tool_route({"fuel_json": fuel_txt}, ctx))
        return 0
    if sub == "poetics" and len(args) >= 2:
        ly = Path(args[1]).read_text(encoding="utf-8")
        mood = args[args.index("--mood") + 1] if "--mood" in args and args.index("--mood") + 1 < len(args) else "trust"
        out = json.loads(tool_poetics_gate({"lyrics": ly, "mood": mood}, ctx))
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out["passed"] else 1
    if sub == "score" and len(args) >= 2:
        ly = Path(args[1]).read_text(encoding="utf-8")
        def _flag(name: str, default: str = "") -> str:
            if name in args and args.index(name) + 1 < len(args):
                return args[args.index(name) + 1]
            return default
        out = json.loads(tool_score({
            "song_id": _flag("--song-id", Path(args[1]).stem),
            "lyrics": ly,
            "lang": _flag("--lang", "zh-HK"),
            "mood": _flag("--mood", "trust"),
            "midi_path": _flag("--midi", ""),
            "mp3_path": _flag("--mp3", ""),
        }, ctx))
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out["kill_lines"]["passed"] else 1
    print(f"Unknown or incomplete subcommand: {' '.join(args)}", file=sys.stderr)
    return 2


def register(api: Any) -> None:
    """Register Ome Song deterministic tools & CLI subcommand with Lamellar Core."""
    api.add_tool(OMESONG_INSPECT_SPEC, tool_inspect)
    api.add_tool(OMESONG_ROUTE_SPEC, tool_route)
    api.add_tool(OMESONG_POETICS_SPEC, tool_poetics_gate)
    api.add_tool(OMESONG_SCORE_SPEC, tool_score)
    api.add_command("omesong", command, "Ome Song Cantonese/Multilingual Music Quality & Poetics Gate: inspect, route, poetics, score")
