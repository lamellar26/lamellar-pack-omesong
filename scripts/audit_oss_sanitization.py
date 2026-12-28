#!/usr/bin/env python3
"""Automated Pre-Push & CI Sanitization Audit for Ome Song Open-Core Repositories.

Verifies zero leakage of:
  1. Internal LAN/VPN IP addresses, private hostnames, or local absolute paths
  2. Credentials, GitHub tokens, DB passwords, or private key headers
  3. Private commercial assets (`packs_private`, archival DBs, proprietary LoRA names)
  4. Prohibited dependencies (`faster_whisper` / `faster-whisper`)
  5. Oversized binaries or model weight artifacts (*.safetensors, *.pt, *.ckpt, *.sqlite)
  6. Optional local G5 5-gram copyright overlap check (when `--anticopy-db` is provided)

Exit code: 0 on clean pass, 1 on any violation.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path
from typing import Iterable

TEXT_EXTENSIONS = {
    ".py", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".cfg", ".ini",
    ".sh", ".html", ".css", ".js", ".ts", ".ly", ".gitignore", ".env",
}

FORBIDDEN_BIN_EXTS = {
    ".safetensors", ".pt", ".pth", ".ckpt", ".bin", ".gguf", ".sqlite", ".db", ".pem", ".key",
}

# Patterns that must NEVER appear in public open-source code, docs, or configs.
# Note: This audit script itself is skipped when scanning literal regex definitions.
FORBIDDEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("internal_lan_ip", re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b")),
    ("internal_vpn_ip", re.compile(r"\b10\.0\.0\.\d{1,3}\b")),
    ("local_home_ching", re.compile(r"/home/ching/")),
    ("local_home_paul", re.compile(r"/home/paul/")),
    ("local_nas_mount", re.compile(r"/mnt/nas\b")),
    ("github_token", re.compile(r"\b(?:ghp_|github_pat_|gho_)[A-Za-z0-9_]{12,}\b")),
    ("private_key_pem", re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY")),
    ("internal_db_pass", re.compile(r"12345Ab12#")),
    ("faster_whisper_ban", re.compile(r"\bfaster[_-]whisper\b", re.IGNORECASE)),
    ("private_archive_ref", re.compile(r"\bchristianstudy_archive\b", re.IGNORECASE)),
    ("private_sqlite_ref", re.compile(r"\bhymn_anti_copy_index\.sqlite\b", re.IGNORECASE)),
    ("private_pack_dir_ref", re.compile(r"\bpacks_private/music-craft\b")),
    ("private_lora_ref", re.compile(r"\b(?:dit_yue_max_vD|lm_yue_jyutping)\b")),
]

# Files allowed to mention private boundary names strictly as documentation/exclusion rules
DOC_BOUNDARY_ALLOWLIST = {
    "docs/ome_song_open_source_blueprint.md",
    "scripts/audit_oss_sanitization.py",
}

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "dist", "build", ".eggs", "node_modules"}
MAX_FILE_MB = 15.0
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def iter_repo_files(root: Path) -> Iterable[Path]:
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS or part.endswith(".egg-info") for part in p.parts):
            continue
        if p.is_file():
            yield p


def check_local_g5_anticopy(root: Path, db_path: Path) -> list[str]:
    """Optional local-only check: verify example lyrics have 0 rare 5-gram collisions against private archive DB."""
    violations: list[str] = []
    if not db_path.is_file():
        return violations
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    cur = conn.cursor()
    try:
        for p in iter_repo_files(root):
            rel = p.relative_to(root).as_posix()
            if not (rel.startswith("examples/") and p.suffix.lower() in {".txt", ".md", ".json"}):
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            cjk_5g: set[str] = set()
            for ln in txt.splitlines():
                comp = "".join(CJK_RE.findall(ln))
                for i in range(max(0, len(comp) - 4)):
                    cjk_5g.add(comp[i : i + 5])
            if not cjk_5g:
                continue
            song_hits: dict[int, set[str]] = {}
            glist = sorted(cjk_5g)
            for i in range(0, len(glist), 350):
                chunk = glist[i : i + 350]
                q = f"SELECT ngram, song_id FROM lyric_ngrams WHERE ngram IN ({','.join('?' * len(chunk))})"
                by_ng: dict[str, set[int]] = {}
                for ng, sid in cur.execute(q, chunk).fetchall():
                    by_ng.setdefault(ng, set()).add(int(sid))
                for ng, sids in by_ng.items():
                    if len(sids) <= 10:
                        for sid in sids:
                            song_hits.setdefault(sid, set()).add(ng)
            if song_hits:
                top_sid, top_grams = max(song_hits.items(), key=lambda kv: len(kv[1]))
                if len(top_grams) >= 3:
                    violations.append(
                        f"[G5_LYRIC_OVERLAP] {rel}: {len(top_grams)} rare 5-grams overlap song_id={top_sid}: {sorted(top_grams)[:4]}"
                    )
    finally:
        conn.close()
    return violations


def audit_directory(root: Path, anticopy_db: Path | None = None) -> tuple[int, list[str]]:
    root = root.resolve()
    violations: list[str] = []
    scanned = 0

    for p in iter_repo_files(root):
        scanned += 1
        rel = p.relative_to(root).as_posix()

        # 1. Forbidden binary/weight extensions
        if p.suffix.lower() in FORBIDDEN_BIN_EXTS:
            violations.append(f"[FORBIDDEN_EXT] {rel}: binary/weight/DB extension {p.suffix} is disallowed")
            continue

        # 2. Max file size guard
        size_mb = p.stat().st_size / (1024 * 1024)
        if size_mb > MAX_FILE_MB:
            violations.append(f"[OVERSIZED_FILE] {rel}: {size_mb:.2f}MB exceeds {MAX_FILE_MB}MB limit")

        # 3. Text pattern scan
        if p.suffix.lower() not in TEXT_EXTENSIONS and p.name not in {"LICENSE", "NOTICE", "Makefile", "Dockerfile"}:
            continue
        if rel == "scripts/audit_oss_sanitization.py":
            continue

        try:
            content = p.read_text(encoding="utf-8", errors="ignore")
        except Exception as exc:
            violations.append(f"[READ_ERROR] {rel}: {exc}")
            continue

        is_boundary_doc = rel in DOC_BOUNDARY_ALLOWLIST
        for rule_name, pat in FORBIDDEN_PATTERNS:
            if is_boundary_doc and rule_name in {
                "private_archive_ref",
                "private_sqlite_ref",
                "private_pack_dir_ref",
                "private_lora_ref",
                "faster_whisper_ban",
            }:
                continue
            for lineno, line in enumerate(content.splitlines(), 1):
                if pat.search(line):
                    violations.append(f"[{rule_name}] {rel}:{lineno}: {line.strip()[:120]}")

    if anticopy_db is not None:
        violations.extend(check_local_g5_anticopy(root, anticopy_db))

    return scanned, violations


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit Ome Song open-source repository for sanitization & IP compliance.")
    ap.add_argument("target", nargs="?", default=".", help="Path to repository root to audit")
    ap.add_argument("--anticopy-db", default="", help="Optional local-only SQLite anti-copy DB for G5 example check")
    args = ap.parse_args()

    target = Path(args.target)
    if not target.is_dir():
        print(f"ERROR: target directory does not exist: {target}", file=sys.stderr)
        return 2

    db_path = Path(args.anticopy_db) if args.anticopy_db else None
    scanned, violations = audit_directory(target, anticopy_db=db_path)

    if violations:
        print(f"AUDIT FAILED ({len(violations)} violations across {scanned} files in {target}):", file=sys.stderr)
        for v in violations:
            print("  -", v, file=sys.stderr)
        return 1

    print(f"AUDIT PASSED: 0 violations across {scanned} files in {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
