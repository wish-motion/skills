#!/usr/bin/env python3
"""「一刀骤停」BGM 加工脚本：给 Suno / 现成渐强纯音乐精确加上 Claude 宣传片式的高潮悬崖骤停与无缝循环尾奏。

原理：
1. 取原曲从单薄前奏一路推到高潮的段落 [start, start + drop]；
2. 在 drop 时刻将所有干声用 15ms 余弦淡出干净切断；
3. 同时将切点前的谐波送入合成厅堂混响并做 520Hz 高通滤波，在 [drop, return] 留白窗内留下轻柔透明、
   声场宽广的空气泛音余韵（绝非断电死寂），制造强烈「听觉失重感」；
4. 在 return 时刻切回原曲最安静的前奏片段作为温柔单音回眸，叠加极轻低音暖底，末尾平滑收尾接回第 0 秒；
5. 统一标准响度至 -14 LUFS，同步导出 WAV、MP3 与包含推荐切点的 bgm-meta.json。

用法：
    python3 scripts/slice_drop_bgm.py suno_raw.mp3 -o bgm/promo_bgm \
        --start 0.0 --drop 15.5 --return-time 17.5 --duration 20.0 --bpm 118
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, sosfilt

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from analyze_bgm import build_accelerating_cuts  # noqa: E402

SR = 48000


def load_stereo_48k(path: Path) -> np.ndarray:
    """Decode any audio format (wav/mp3/m4a/flac) to 48kHz stereo float32 via ffmpeg."""
    ff = C.find_ffmpeg()
    cmd = [
        ff, "-hide_banner", "-loglevel", "error",
        "-i", str(path),
        "-ac", "2", "-ar", str(SR),
        "-f", "f32le", "-acodec", "pcm_f32le", "-",
    ]
    raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, dtype=np.float32).reshape((-1, 2)).copy()
    if len(arr) == 0:
        raise RuntimeError(f"无法解码音频：{path}")
    return arr


def make_hall_ir(rt60: float = 2.2, pre: float = 0.012, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(rt60 * SR * 1.25)
    t = np.arange(n, dtype=np.float32) / SR
    noise = rng.standard_normal((n, 2)).astype(np.float32)
    lo = sosfilt(butter(2, 2400, "low", fs=SR, output="sos"), noise, axis=0)
    hi = noise - lo
    ir = lo * np.exp(-6.9 * t / rt60)[:, None] + hi * np.exp(-6.9 * t / (rt60 * 0.42))[:, None]
    ir *= np.minimum(1.0, t / 0.02)[:, None]
    ir = np.concatenate([np.zeros((int(pre * SR), 2), dtype=np.float32), ir])
    # Energy-normalized IR (sum of squares, NOT mean) so convolution stays unity-gain!
    return (ir / (np.sqrt(np.sum(ir ** 2) / 2.0) + 1e-9)).astype(np.float32)


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="将任意渐强纯音乐加工为带高潮骤停与无缝循环尾奏的宣传片配乐。")
    ap.add_argument("input_audio", help="输入音频文件（mp3 / wav / m4a）")
    ap.add_argument("-o", "--out-prefix", default="bgm_drop", help="输出文件前缀（生成 .wav / .mp3 / .meta.json）")
    ap.add_argument("--start", type=float, default=0.0, help="从原曲第几秒开始截取（默认 0.0）")
    ap.add_argument("--drop", type=float, default=15.5, help="成片高潮骤停时刻（秒，默认 15.5）")
    ap.add_argument("--return-time", type=float, default=17.5, help="尾奏回归时刻（秒，默认 17.5）")
    ap.add_argument("--duration", type=float, default=20.0, help="目标成片总时长（秒，默认 20.0）")
    ap.add_argument("--outro-src", type=float, default=None, help="尾奏取自原曲第几秒（默认与 --start 相同，实现首尾呼应）")
    ap.add_argument("--bpm", type=float, default=120.0, help="速度 BPM，用于生成推荐切点数组（默认 120）")
    ap.add_argument("--lufs", type=float, default=-14.5, help="目标响度 LUFS（默认 -14.5）")
    ap.add_argument("--air-gain", type=float, default=0.22, help="骤停留白高通余韵强度（默认 0.22，0 为完全静音）")
    args = ap.parse_args()

    src = load_stereo_48k(Path(args.input_audio))
    total_n = int(round(args.duration * SR))
    s_drop = int(round(args.drop * SR))
    s_ret = int(round(args.return_time * SR))
    i_start = int(round(args.start * SR))
    i_outro = int(round((args.outro_src if args.outro_src is not None else args.start) * SR))

    if i_start + s_drop > len(src):
        raise ValueError(f"原曲长度仅 {len(src)/SR:.2f}s，不足以从 {args.start}s 截取到 {args.start + args.drop}s")
    if s_ret <= s_drop + int(0.4 * SR) or s_ret >= total_n - int(0.5 * SR):
        raise ValueError("参数错误：需满足 drop + 0.4s < return_time < duration - 0.5s")

    # 1. Main build segment [0 .. drop]
    build = np.zeros((total_n, 2), dtype=np.float32)
    build[:s_drop] = src[i_start : i_start + s_drop]

    # Gentle progressive swell (+2.5 dB toward drop) for unidirectional momentum
    sw0 = int(round(s_drop * 0.45))
    ramp = np.linspace(0.0, 1.0, s_drop - sw0, dtype=np.float32) ** 1.5
    build[sw0:s_drop] *= (10.0 ** ((2.5 * ramp) / 20.0))[:, None]

    # 2. High-passed reverb air bridge fed by last 2 seconds before drop
    air = np.zeros((total_n, 2), dtype=np.float32)
    if args.air_gain > 0:
        ir = make_hall_ir(rt60=2.3)
        feed = np.zeros((total_n, 2), dtype=np.float32)
        f_lo = max(0, s_drop - int(2.5 * SR))
        feed[f_lo:s_drop] = build[f_lo:s_drop]
        sos_hp = butter(2, 520, "high", fs=SR, output="sos")
        for c in range(2):
            wet = fftconvolve(feed[:, c], ir[:, c])[:total_n]
            air[:, c] = sosfilt(sos_hp, wet)
        # Widen stereo slightly during the silent drop window (matches reference wide air floor)
        mid = 0.5 * (air[:, 0] + air[:, 1])
        side = 0.5 * (air[:, 0] - air[:, 1]) * 1.35
        air[:, 0], air[:, 1] = mid + side, mid - side
        air[:s_drop] = 0.0
        # Smooth fade out across return boundary
        fade_end = min(total_n, s_ret + int(0.45 * SR))
        if fade_end > s_ret:
            air[s_ret:fade_end] *= np.cos(np.linspace(0, np.pi / 2, fade_end - s_ret, dtype=np.float32))[:, None] ** 2
        air[fade_end:] = 0.0
        # Calibrate air bridge level relative to pre-drop climax RMS so drop contrast stays ~22-26 dB
        pre_rms = float(np.sqrt(np.mean(build[max(0, s_drop - int(1.5 * SR)) : s_drop] ** 2))) + 1e-9
        gap_a = air[min(total_n - 1, s_drop + int(0.30 * SR)) : min(total_n, s_ret - int(0.15 * SR))]
        air_rms = float(np.sqrt(np.mean(gap_a ** 2))) + 1e-9 if len(gap_a) > 0 else 1.0
        target_air_rms = pre_rms * (10.0 ** (-24.0 / 20.0)) * (float(args.air_gain) / 0.22)
        air *= min(2.0, target_air_rms / air_rms)

    # Crisp 15ms cosine dry cut at s_drop
    fade_n = int(0.015 * SR)
    c0 = max(0, s_drop - int(0.004 * SR))
    c1 = min(total_n, c0 + fade_n)
    build[c0:c1] *= np.cos(np.linspace(0, np.pi / 2, c1 - c0, dtype=np.float32))[:, None] ** 2
    build[c1:] = 0.0

    # 3. Outro return segment [return .. duration] — softer, darker echo of intro
    outro = np.zeros((total_n, 2), dtype=np.float32)
    out_len = total_n - s_ret
    seg = src[i_outro : i_outro + out_len].copy()
    if len(seg) < out_len:
        seg = np.vstack([seg, np.zeros((out_len - len(seg), 2), dtype=np.float32)])
    # Darken slightly (low-pass 2.8kHz) and lower by 4.5 dB for intimate landing contrast
    sos_lp = butter(2, 2800, "low", fs=SR, output="sos")
    for c in range(2):
        seg[:, c] = sosfilt(sos_lp, seg[:, c])
    seg *= 10.0 ** (-4.5 / 20.0)
    # 25ms fade-in and 300ms fade-out for clean seamless loop
    in_n = min(int(0.025 * SR), len(seg))
    seg[:in_n] *= np.linspace(0.0, 1.0, in_n, dtype=np.float32)[:, None]
    end_n = min(int(0.30 * SR), len(seg))
    seg[-end_n:] *= np.linspace(1.0, 0.0, end_n, dtype=np.float32)[:, None]
    outro[s_ret : s_ret + len(seg)] = seg

    # 4. Combine & normalize loudness
    y = build + air + outro
    cur_lufs = C.measure_lufs(y.astype(np.float64), SR)
    if np.isfinite(cur_lufs):
        y *= 10.0 ** ((args.lufs - cur_lufs) / 20.0)

    out_prefix = Path(args.out_prefix)
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    tmp_wav = out_prefix.with_suffix(".pre.wav")
    wav_out = out_prefix.with_suffix(".wav")
    mp3_out = out_prefix.with_suffix(".mp3")

    sf.write(tmp_wav, y, SR, subtype="FLOAT")
    ff = C.find_ffmpeg()
    subprocess.run(
        [ff, "-v", "error", "-y", "-i", str(tmp_wav),
         "-af", "alimiter=limit=0.92:level=0:attack=2:release=50",
         "-c:a", "pcm_s24le", str(wav_out)],
        check=True,
    )
    subprocess.run([ff, "-v", "error", "-y", "-i", str(wav_out), "-b:a", "320k", str(mp3_out)], check=True)
    tmp_wav.unlink(missing_ok=True)

    # Measure final stats
    z, _ = sf.read(wav_out)
    pre_rms = 20.0 * np.log10(np.sqrt(np.mean(z[max(0, s_drop - int(1.5 * SR)) : s_drop] ** 2)) + 1e-12)
    win_a = z[min(len(z) - 1, s_drop + int(0.35 * SR)) : min(len(z), s_ret - int(0.15 * SR))]
    gap_rms = 20.0 * np.log10(np.sqrt(np.mean(win_a ** 2)) + 1e-12) if len(win_a) > 0 else -90.0
    cuts = build_accelerating_cuts(args.bpm, args.drop, args.duration)

    meta = {
        "file": wav_out.name,
        "duration_sec": round(len(z) / SR, 3),
        "bpm": args.bpm,
        "lufs": round(C.measure_lufs(z, SR), 2),
        "peak_dbfs": round(float(20.0 * np.log10(np.max(np.abs(z)) + 1e-12)), 2),
        "drop_transition_window_sec": [args.drop, args.return_time],
        "climax_rms_dbfs": round(float(pre_rms), 2),
        "air_bridge_rms_dbfs": round(float(gap_rms), 2),
        "drop_contrast_db": round(float(pre_rms - gap_rms), 1),
        "recommended_cuts": cuts,
        "recommended_cut_points_sec": [c["start"] for c in cuts],
    }
    meta_out = out_prefix.with_suffix(".meta.json")
    meta_out.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"完成：{wav_out} ({meta['duration_sec']}s, {meta['lufs']} LUFS)")
    print(f"  骤停对比：高潮 {meta['climax_rms_dbfs']} dBFS -> 留白 {meta['air_bridge_rms_dbfs']} dBFS（落差 {meta['drop_contrast_db']} dB）")
    print(f"  元数据与切点表：{meta_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
