"""Zero-heavy-dependency MIDI parser and FFmpeg+NumPy 12-bin Chroma acoustic analyzer.

Requires only Python stdlib + NumPy (and `ffmpeg` CLI only when scoring MP3/WAV audio).
"""

from __future__ import annotations

import math
import struct
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np


def _read_vlq(data: bytes, pos: int) -> tuple[int, int]:
    val = 0
    while pos < len(data):
        b = data[pos]
        pos += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            break
    return val, pos


def parse_midi_file(midi_path: str | Path) -> dict[str, Any]:
    """Parse any Standard MIDI File (.mid) into melody/harmony/arrangement features (0 dependencies)."""
    raw = Path(midi_path).read_bytes()
    if len(raw) < 14 or raw[:4] != b"MThd":
        raise ValueError(f"Not a valid SMF MIDI: {midi_path}")
    _, hdr_len, _fmt, n_tracks, division = struct.unpack(">4sIHHH", raw[:14])
    tpq = division if not (division & 0x8000) else 480
    pos = 8 + hdr_len

    tempo_events: list[tuple[int, int]] = [(0, 500000)]
    time_sig = "4/4"
    tracks_notes: list[dict[str, Any]] = []

    for ti in range(n_tracks):
        if pos + 8 > len(raw) or raw[pos : pos + 4] != b"MTrk":
            break
        trk_len = struct.unpack(">I", raw[pos + 4 : pos + 8])[0]
        pos += 8
        end = min(len(raw), pos + trk_len)
        tick = 0
        running_status = 0
        active: dict[tuple[int, int], tuple[int, int]] = {}
        notes: list[tuple[int, int, int, int, int]] = []
        prog = 0
        ch_counts: Counter[int] = Counter()

        while pos < end:
            delta, pos = _read_vlq(raw, pos)
            tick += delta
            if pos >= end:
                break
            b = raw[pos]
            if b & 0x80:
                status = b
                pos += 1
                if status < 0xF0:
                    running_status = status
            else:
                status = running_status
            ev_type = status & 0xF0
            ch = status & 0x0F

            if status == 0xFF:
                if pos >= end:
                    break
                meta_t = raw[pos]
                pos += 1
                mlen, pos = _read_vlq(raw, pos)
                mdata = raw[pos : pos + mlen]
                pos += mlen
                if meta_t == 0x51 and len(mdata) == 3:
                    usec = (mdata[0] << 16) | (mdata[1] << 8) | mdata[2]
                    tempo_events.append((tick, max(100000, usec)))
                elif meta_t == 0x58 and len(mdata) >= 2 and tick == 0:
                    time_sig = f"{mdata[0]}/{2 ** mdata[1]}"
            elif status in (0xF0, 0xF7):
                slen, pos = _read_vlq(raw, pos)
                pos += slen
            elif ev_type in (0x80, 0x90):
                if pos + 2 > end:
                    break
                pitch, vel = raw[pos], raw[pos + 1]
                pos += 2
                ch_counts[ch] += 1
                if ev_type == 0x90 and vel > 0:
                    active[(ch, pitch)] = (tick, vel)
                else:
                    st_info = active.pop((ch, pitch), None)
                    if st_info is not None:
                        notes.append((st_info[0], max(tick, st_info[0] + 1), pitch, st_info[1], ch))
            elif ev_type in (0xA0, 0xB0, 0xE0):
                pos += 2
            elif ev_type == 0xC0:
                if pos < end:
                    prog = raw[pos]
                    pos += 1
            elif ev_type == 0xD0:
                pos += 1
            else:
                break

        for (ch, pitch), (st_t, vel) in active.items():
            notes.append((st_t, st_t + tpq // 2, pitch, vel, ch))
        if notes:
            is_drum = 1 if (ch_counts and ch_counts.most_common(1)[0][0] == 9) else 0
            tracks_notes.append({"track_index": ti, "program": prog, "is_drum": is_drum, "notes": sorted(notes)})
        pos = end

    tempo_events.sort()
    dedup_tempo: list[tuple[int, int]] = []
    for tk, us in tempo_events:
        if dedup_tempo and dedup_tempo[-1][0] == tk:
            dedup_tempo[-1] = (tk, us)
        else:
            dedup_tempo.append((tk, us))

    def tick_to_sec(tk: int) -> float:
        sec = 0.0
        prev_tk = 0
        prev_us = dedup_tempo[0][1]
        for t_tk, t_us in dedup_tempo[1:]:
            if tk <= t_tk:
                break
            sec += (t_tk - prev_tk) * (prev_us / 1e6) / tpq
            prev_tk, prev_us = t_tk, t_us
        sec += (tk - prev_tk) * (prev_us / 1e6) / tpq
        return sec

    max_tick = max((n[1] for tr in tracks_notes for n in tr["notes"]), default=tpq * 4)
    duration_sec = max(1.0, tick_to_sec(max_tick))
    bpms = [60e6 / us for _, us in dedup_tempo]
    bpm_weighted = bpms[0] if len(bpms) == 1 else sum(bpms) / len(bpms)
    tempo_change_count = max(0, len({round(b, 1) for b in bpms}) - 1)

    mel_track = None
    best_mel_score = -1e9
    track_summaries: list[dict[str, Any]] = []
    for tr in tracks_notes:
        ns = tr["notes"]
        pitches = [n[2] for n in ns]
        vels = [n[3] for n in ns]
        mean_p = sum(pitches) / len(pitches)
        mean_v = sum(vels) / len(vels)
        ov = sum(1 for i in range(1, len(ns)) if ns[i][0] < ns[i - 1][1] - 5)
        poly = ov / max(1, len(ns) - 1)
        tsum = {
            "track_index": tr["track_index"],
            "program": tr["program"],
            "is_drum": tr["is_drum"],
            "note_count": len(ns),
            "min_pitch": min(pitches),
            "max_pitch": max(pitches),
            "mean_pitch": round(mean_p, 2),
            "mean_velocity": round(mean_v, 1),
            "polyphony_ratio": round(poly, 3),
        }
        track_summaries.append(tsum)
        if not tr["is_drum"]:
            mscore = mean_p - 25.0 * poly + (5.0 if 58 <= mean_p <= 76 else -10.0)
            if mscore > best_mel_score:
                best_mel_score = mscore
                mel_track = tr

    mel_features: dict[str, Any] = {
        "duration_sec": round(duration_sec, 2),
        "bpm_weighted_mean": round(bpm_weighted, 2),
        "tempo_change_count": tempo_change_count,
        "time_sig_primary": time_sig,
        "active_track_count": len(tracks_notes),
        "track_summaries": track_summaries,
        "contour_deltas": [],
        "melody_5grams": [],
    }
    if mel_track:
        by_onset: dict[int, tuple[int, int, int]] = {}
        for st_t, en_t, p, _v, _ch in mel_track["notes"]:
            cur = by_onset.get(st_t)
            if cur is None or p > cur[2]:
                by_onset[st_t] = (st_t, en_t, p)
        mnotes = [by_onset[k] for k in sorted(by_onset.keys())]
        pitches = [x[2] for x in mnotes]
        deltas = [pitches[i + 1] - pitches[i] for i in range(len(pitches) - 1)]
        step_cnt = sum(1 for d in deltas if 1 <= abs(d) <= 2)
        leap_cnt = sum(1 for d in deltas if abs(d) >= 3)
        rep_cnt = sum(1 for d in deltas if d == 0)
        nd = max(1, len(deltas))

        gaps = []
        for i in range(len(mnotes) - 1):
            g = tick_to_sec(mnotes[i + 1][0]) - tick_to_sec(mnotes[i][1])
            if g > 0.08:
                gaps.append(g)
        avg_rest = sum(gaps) / len(gaps) if gaps else 0.0

        max_p = max(pitches)
        climax_idx = max(i for i, p in enumerate(pitches) if p == max_p)
        climax_sec = tick_to_sec(mnotes[climax_idx][0])
        climax_pos = min(1.0, max(0.0, climax_sec / duration_sec))

        n_m = len(pitches)
        v_slice = pitches[: max(1, int(n_m * 0.35))]
        c_slice = pitches[int(n_m * 0.35) : max(int(n_m * 0.35) + 1, int(n_m * 0.75))]
        chorus_lift = (sum(c_slice) / len(c_slice)) - (sum(v_slice) / len(v_slice))

        offbeat = sum(1 for st_t, _, _ in mnotes if (st_t % tpq) > tpq * 0.12 and (st_t % tpq) < tpq * 0.88)
        syncop = offbeat / max(1, len(mnotes))

        def fmt_d(d: int) -> str:
            d = max(-12, min(12, d))
            return f"+{d}" if d > 0 else str(d)

        m5 = [" ".join(fmt_d(x) for x in deltas[i : i + 5]) for i in range(max(0, len(deltas) - 4))]
        vels = [t["mean_velocity"] for t in track_summaries]
        vel_spread = (max(vels) - min(vels)) if len(vels) >= 2 else 0.0
        pocket_clash = any(
            (t["track_index"] != mel_track["track_index"])
            and not t["is_drum"]
            and (57 <= t["mean_pitch"] <= 72)
            and t["mean_velocity"] >= 75
            for t in track_summaries
        )
        uniq_progs = len({t["program"] for t in track_summaries if not t["is_drum"]}) + (
            1 if any(t["is_drum"] for t in track_summaries) else 0
        )

        mel_features.update({
            "melody_min_pitch": min(pitches),
            "melody_max_pitch": max_p,
            "melody_range_semitones": max_p - min(pitches),
            "stepwise_ratio": round(step_cnt / nd, 3),
            "leap_ratio": round(leap_cnt / nd, 3),
            "repeated_note_ratio": round(rep_cnt / nd, 3),
            "avg_rest_gap_sec": round(avg_rest, 3),
            "melody_climax_pos_ratio": round(climax_pos, 3),
            "chorus_register_lift_st": round(chorus_lift, 2),
            "syncopation_ratio": round(syncop, 3),
            "velocity_spread": round(vel_spread, 1),
            "vocal_pocket_clash": pocket_clash,
            "distinct_instrument_count": uniq_progs,
            "contour_deltas": deltas,
            "melody_5grams": m5,
        })
    return mel_features


def analyze_waveform_acoustics(w: np.ndarray, sr: int = 16000) -> dict[str, Any]:
    """Pure-NumPy acoustic & 12-bin Chroma harmony/modulation analyzer (0% GPU)."""
    w = np.asarray(w, dtype=np.float32)
    if len(w) < sr * 2:
        return {
            "duration_sec": round(len(w) / sr, 2),
            "tail_1s_rms_db": -99.0,
            "tail_1s_peak_db": -99.0,
            "dynamic_lu_spread": 0.0,
            "outro_drop_db": 0.0,
            "audio_uniq_chords": 0,
            "audio_harm_rate_per_bar": 0.0,
            "audio_mod_shift": 0.0,
            "audio_harmonic_color": 0.0,
        }

    tail = w[-sr:]
    tail_rms = float(np.sqrt(np.mean(tail * tail))) + 1e-12
    tail_rms_db = 20.0 * math.log10(tail_rms)
    peak = float(np.max(np.abs(w[-sr // 2 :]))) + 1e-12
    tail_db = 20.0 * math.log10(peak)

    win = sr * 2
    rms_dbs = []
    for i in range(0, len(w) - win, sr):
        seg = w[i : i + win]
        r = float(np.sqrt(np.mean(seg * seg))) + 1e-12
        db = 20.0 * math.log10(r)
        if db > -45.0:
            rms_dbs.append(db)
    if len(rms_dbs) >= 6:
        rms_dbs.sort()
        q20 = rms_dbs[int(0.20 * (len(rms_dbs) - 1))]
        q85 = rms_dbs[int(0.85 * (len(rms_dbs) - 1))]
        lu_spread = max(0.0, q85 - q20)
    else:
        lu_spread = 0.0

    body_rms = (
        float(np.sqrt(np.mean(w[sr * 5 : -sr * 5] ** 2))) + 1e-12
        if len(w) > sr * 12
        else float(np.sqrt(np.mean(w * w))) + 1e-12
    )
    tail5_rms = float(np.sqrt(np.mean(w[-sr * 4 :] ** 2))) + 1e-12
    outro_drop_db = 20.0 * math.log10(body_rms / tail5_rms)

    audio_uniq_chords = 0
    audio_harm_rate = 0.0
    audio_mod_shift = 0.0
    audio_non_triad_color = 0.0
    try:
        n_fft = 4096
        freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
        valid = (freqs >= 80.0) & (freqs <= 2000.0)
        f_sub = freqs[valid]
        pc_idx = np.round(69.0 + 12.0 * np.log2(f_sub / 440.0)).astype(int) % 12
        templates = []
        for root in range(12):
            maj = np.zeros(12, dtype=np.float32)
            maj[[root, (root + 4) % 12, (root + 7) % 12]] = [1.0, 0.85, 0.9]
            templates.append(maj / (np.linalg.norm(maj) + 1e-8))
            mn = np.zeros(12, dtype=np.float32)
            mn[[root, (root + 3) % 12, (root + 7) % 12]] = [1.0, 0.85, 0.9]
            templates.append(mn / (np.linalg.norm(mn) + 1e-8))
        T = np.stack(templates, axis=0)

        win_h = sr
        chromas = []
        chord_seq = []
        color_vals = []
        han = np.hanning(n_fft).astype(np.float32)
        start_pos = min(sr * 3, max(0, len(w) - n_fft - 1))
        end_pos = max(start_pos + 1, len(w) - sr * 3 - n_fft)
        for pos in range(start_pos, end_pos, win_h):
            seg = w[pos : pos + n_fft]
            if len(seg) < n_fft:
                break
            if float(np.sqrt(np.mean(seg * seg))) < 0.012:
                continue
            mag = np.abs(np.fft.rfft(seg * han))[valid]
            ch = np.bincount(pc_idx, weights=mag, minlength=12).astype(np.float32)
            norm = float(np.linalg.norm(ch)) + 1e-8
            ch_n = ch / norm
            chromas.append(ch_n)
            sims = T @ ch_n
            best_c = int(np.argmax(sims))
            if float(sims[best_c]) >= 0.68:
                chord_seq.append(best_c)
            top3 = float(np.sort(ch_n)[-3:].sum())
            color_vals.append(max(0.0, 1.0 - top3 / (float(ch_n.sum()) + 1e-8)))

        if chord_seq:
            cnt = Counter(chord_seq)
            audio_uniq_chords = sum(1 for _, c in cnt.items() if c >= 3)
            changes = sum(1 for i in range(1, len(chord_seq)) if chord_seq[i] != chord_seq[i - 1])
            audio_harm_rate = round(changes / max(1.0, len(chord_seq) / 2.0), 3)
        if len(chromas) >= 12:
            C_arr = np.stack(chromas, axis=0)
            n_c = len(C_arr)
            c_early = C_arr[int(n_c * 0.10) : int(n_c * 0.55)].mean(axis=0)
            c_late = C_arr[int(n_c * 0.60) : int(n_c * 0.94)].mean(axis=0)
            c_early /= np.linalg.norm(c_early) + 1e-8
            c_late /= np.linalg.norm(c_late) + 1e-8
            audio_mod_shift = round(float(1.0 - np.dot(c_early, c_late)), 4)
        if color_vals:
            audio_non_triad_color = round(float(np.mean(color_vals)), 3)
    except Exception:
        pass

    return {
        "duration_sec": round(len(w) / sr, 2),
        "tail_1s_rms_db": round(tail_rms_db, 2),
        "tail_1s_peak_db": round(tail_db, 2),
        "dynamic_lu_spread": round(lu_spread, 2),
        "outro_drop_db": round(outro_drop_db, 2),
        "audio_uniq_chords": audio_uniq_chords,
        "audio_harm_rate_per_bar": audio_harm_rate,
        "audio_mod_shift": audio_mod_shift,
        "audio_harmonic_color": audio_non_triad_color,
    }


def analyze_mp3_acoustics(mp3_path: str | Path) -> dict[str, Any]:
    """Fast 0% GPU audio check via FFmpeg -> 16kHz mono float32."""
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(mp3_path),
        "-f", "f32le", "-ac", "1", "-ar", "16000", "pipe:1",
    ]
    res = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    w = np.frombuffer(res.stdout, dtype=np.float32)
    return analyze_waveform_acoustics(w, sr=16000)
