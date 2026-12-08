#!/usr/bin/env python3
"""分析任意外部配乐（WAV / MP3 / M4A）：测 BPM、拍点、起音、响度曲线与骤停窗口，
并按「前稳后快 → 高潮冲顶 → 骤停落版」规律自动生成推荐切点表 bgm-meta.json。

用法：
    python3 scripts/analyze_bgm.py bgm.wav -o bgm-meta.json [--drop 15.5 --return 17.5]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402


def detect_drop_window(y_mono: np.ndarray, sr: int, duration: float):
    """Heuristic search for a sudden loudness cliff drop in the back half of a promo track."""
    hop = int(0.05 * sr)
    win = int(0.15 * sr)
    rms = librosa.feature.rms(y=y_mono, frame_length=win, hop_length=hop)[0]
    times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
    db = 20.0 * np.log10(rms + 1e-7)

    # Search for sharpest negative drop between 45% and 88% of track duration
    lo = int(len(db) * 0.45)
    hi = int(len(db) * 0.88)
    if hi <= lo + 8:
        return None
    best_drop = (0.0, None)
    for i in range(lo, hi - 6):
        pre = float(np.max(db[max(0, i - 10) : i + 1]))
        post = float(np.min(db[i + 2 : min(len(db), i + 12)]))
        delta = pre - post
        if delta > best_drop[0]:
            best_drop = (delta, i)

    delta_db, idx = best_drop
    if idx is None or delta_db < 12.0:
        return None

    t_drop = float(times[idx])
    # Find when loudness recovers above post_min + 6 dB
    quiet_floor = float(np.min(db[idx + 2 : min(len(db), idx + 20)]))
    t_return = min(duration - 1.0, t_drop + 1.8)
    for j in range(idx + 8, len(db)):
        if db[j] > quiet_floor + 8.0:
            t_return = float(times[j])
            break
    return {
        "t_drop": round(t_drop, 3),
        "t_return": round(t_return, 3),
        "drop_contrast_db": round(delta_db, 1),
    }


def build_accelerating_cuts(bpm: float, t_drop: float, total_dur: float, n_bars_target: int = 8) -> list[dict]:
    """Build an accelerating cut schedule snapped to the beat grid up to t_drop."""
    beat = 60.0 / bpm
    bar = beat * 4.0
    cuts = []
    t = 0.0
    idx = 1

    # Stage 1: calm opening (2 beats per cut, first 25% of pre-drop)
    # Stage 2: medium build (1.5 beats per cut, 25%..60%)
    # Stage 3: accelerating (1 beat per cut, 60%..85%)
    # Stage 4: climax rush (0.5 beat per cut, 85%..100%)
    while t < t_drop - 0.12:
        frac = t / max(0.1, t_drop)
        if frac < 0.25:
            step = beat * 2.0
        elif frac < 0.55:
            step = beat * 1.5
        elif frac < 0.82:
            step = beat * 1.0
        else:
            step = beat * 0.5
        nxt = min(t_drop, t + step)
        if t_drop - nxt < 0.16:
            nxt = t_drop
        cuts.append({
            "id": f"s{idx:02d}",
            "start": round(t, 3),
            "end": round(nxt, 3),
            "duration": round(nxt - t, 3),
        })
        t = nxt
        idx += 1

    cuts.append({
        "id": f"s{idx:02d}",
        "start": round(t_drop, 3),
        "end": round(total_dur, 3),
        "duration": round(total_dur - t_drop, 3),
        "finale": True,
    })
    return cuts


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="分析配乐 BPM、起音点、骤停窗口并导出推荐切点。")
    ap.add_argument("audio", help="输入音频文件（wav / mp3 / m4a）")
    ap.add_argument("-o", "--out", default="bgm-meta.json", help="输出 JSON 路径")
    ap.add_argument("--bpm-hint", type=float, default=None, help="手动指定或纠偏 BPM（如 120）")
    ap.add_argument("--drop", type=float, default=None, help="手动指定高潮骤停时刻（秒）")
    ap.add_argument("--return-time", type=float, default=None, help="手动指定尾奏回归时刻（秒）")
    args = ap.parse_args()

    audio_path = Path(args.audio)
    if not audio_path.exists():
        raise FileNotFoundError(f"找不到音频文件：{audio_path}")

    y_mono, sr = librosa.load(str(audio_path), sr=48000, mono=True)
    duration = len(y_mono) / float(sr)

    # Loudness measurement (pyloudnorm or built-in BS.1770 fallback)
    try:
        y_st, sr_st = sf.read(str(audio_path), dtype="float64", always_2d=True)
        lufs = round(C.measure_lufs(y_st, sr_st), 2)
        peak_db = round(float(20.0 * np.log10(np.max(np.abs(y_st)) + 1e-12)), 2)
    except Exception:
        lufs = round(C.measure_lufs(y_mono.astype("float64"), sr), 2)
        peak_db = round(float(20.0 * np.log10(np.max(np.abs(y_mono)) + 1e-12)), 2)

    tempo_arr, beat_frames = librosa.beat.beat_track(
        y=y_mono, sr=sr, start_bpm=args.bpm_hint or 120.0
    )
    est_bpm = float(np.atleast_1d(tempo_arr)[0])
    bpm = float(args.bpm_hint) if args.bpm_hint else round(est_bpm, 2)
    beat_times = [round(float(t), 3) for t in librosa.frames_to_time(beat_frames, sr=sr)]

    onset_frames = librosa.onset.onset_detect(y=y_mono, sr=sr, backtrack=False)
    onset_times = [round(float(t), 3) for t in librosa.frames_to_time(onset_frames, sr=sr)]

    detected_drop = detect_drop_window(y_mono, sr, duration)
    t_drop = args.drop if args.drop is not None else (detected_drop["t_drop"] if detected_drop else round(duration * 0.78, 3))
    t_return = args.return_time if args.return_time is not None else (
        detected_drop["t_return"] if detected_drop else round(min(duration - 1.5, t_drop + 1.8), 3)
    )

    cuts = build_accelerating_cuts(bpm, t_drop, duration)

    meta = {
        "file": audio_path.name,
        "duration_sec": round(duration, 3),
        "sample_rate": sr,
        "estimated_bpm": round(est_bpm, 2),
        "bpm": bpm,
        "lufs": lufs,
        "peak_dbfs": peak_db,
        "detected_drop": detected_drop,
        "drop_transition_window_sec": [round(t_drop, 3), round(t_return, 3)],
        "beat_times_sec": beat_times,
        "onset_times_sec": onset_times[:200],
        "recommended_cuts": cuts,
        "recommended_cut_points_sec": [c["start"] for c in cuts],
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"分析完成：{audio_path.name} ({duration:.3f}s)")
    print(f"  BPM: {bpm} (实测 {est_bpm:.2f}) | 响度: {lufs} LUFS | 峰值: {peak_db} dBFS")
    if detected_drop:
        print(f"  检测到骤停窗: {detected_drop['t_drop']}s -> {detected_drop['t_return']}s (落差 {detected_drop['drop_contrast_db']} dB)")
    else:
        print(f"  未检测到显著骤停（可用 scripts/slice_drop_bgm.py 手动加工一刀骤停），默认建议骤停点: {t_drop}s -> {t_return}s")
    print(f"  推荐加速分镜数: {len(cuts)} 镜 -> 已保存 {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
