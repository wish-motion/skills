"""混音与母带输出模块：
1. `finish()`：常规整首配乐混音（按响时第 95 百分位配平 → 卷积厅堂混响 → 总线均衡 → LUFS 标准化 → 限幅 → 24bit WAV + 320k MP3）；
2. `finish_promo_drop()`：短片高潮骤停混音（在 t_drop 处 15ms 切断干声节奏与低音，保留 >520Hz 高通宽声场空气泛音余韵悬停至 t_return，再切入柔和尾奏落地）。
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, sosfilt

from sampler import SR, biquad, ffmpeg, hall_ir, measure_lufs

# 默认各轨响时相对目标电平（dB，主旋律为 0 dB）
TARGETS = {
    "八音盒": 0, "长笛": -1, "钟琴": -9, "竖琴": -8, "钢琴": -6, "马林巴": -6, "颤音琴": -8, "木琴": -8,
    "小提琴拨奏": -8, "中提琴拨奏": -9, "大提琴拨奏": -8, "低音提琴": -4,
    "弦乐长音": -11, "大提琴长音": -9, "小提琴跳弓": -6, "大提琴跳弓": -8, "长笛断奏": -6,
    "小号": -10, "圆号": -9, "圆号断奏": -10, "长号断奏": -10,
    "卡洪低音": -6, "卡洪清音": -11, "大鼓": -8, "军鼓": -10, "拍手": -11,
    "沙锤": -16, "铃鼓": -15, "三角铁": -14, "对镲": -13, "吊镲": -13,
    "梆子": -14, "木鱼": -12, "锣": -12, "康加": -11, "邦戈": -11, "风铃": -15,
}

SENDS = {
    "八音盒": 0.25, "长笛": 0.30, "钟琴": 0.32, "竖琴": 0.30, "钢琴": 0.25, "马林巴": 0.20, "颤音琴": 0.35, "木琴": 0.20,
    "小提琴拨奏": 0.25, "中提琴拨奏": 0.25, "大提琴拨奏": 0.20, "低音提琴": 0.08,
    "弦乐长音": 0.42, "大提琴长音": 0.40, "小提琴跳弓": 0.20, "大提琴跳弓": 0.18, "长笛断奏": 0.25,
    "小号": 0.32, "圆号": 0.40, "圆号断奏": 0.28, "长号断奏": 0.28,
    "卡洪低音": 0.05, "卡洪清音": 0.15, "大鼓": 0.20, "军鼓": 0.12, "拍手": 0.20,
    "沙锤": 0.10, "铃鼓": 0.15, "三角铁": 0.35, "对镲": 0.40, "吊镲": 0.45,
    "梆子": 0.08, "木鱼": 0.14, "锣": 0.45, "康加": 0.14, "邦戈": 0.14, "风铃": 0.35,
}

# 默认温和总线 EQ：清理 250Hz 浑浊，保留自然临场感
EQ = (("peak", 250, -2.0, 1.0), ("peak", 3000, 1.5, 0.8))


def playing_loudness(buf: np.ndarray) -> float:
    """按 0.4s 活动窗口响度取第 95 百分位（避免偶发点缀乐器如三角铁按全曲均值被过度推高）。"""
    w, h = int(0.4 * SR), int(0.2 * SR)
    if len(buf) < w:
        return -np.inf
    vals = []
    for i in range(0, len(buf) - w + 1, h):
        seg = buf[i : i + w]
        if float(np.max(np.abs(seg))) < 1e-4:
            continue
        l_db = measure_lufs(seg, SR)
        if np.isfinite(l_db) and l_db > -70.0:
            vals.append(l_db)
    return float(np.percentile(vals, 95)) if vals else -np.inf


def _encode_master(y: np.ndarray, out: Path, limit: float = 0.90) -> tuple[Path, Path]:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".pre.wav")
    wav_out = out.with_suffix(".wav")
    mp3_out = out.with_suffix(".mp3")
    sf.write(tmp, y, SR, subtype="FLOAT")
    ff = ffmpeg()
    subprocess.run(
        [ff, "-v", "error", "-y", "-i", str(tmp),
         "-af", f"alimiter=limit={limit}:level=0:attack=2:release=55",
         "-c:a", "pcm_s24le", str(wav_out)],
        check=True,
    )
    subprocess.run([ff, "-v", "error", "-y", "-i", str(wav_out), "-b:a", "320k", str(mp3_out)], check=True)
    tmp.unlink(missing_ok=True)
    return wav_out, mp3_out


def finish(mix, out, targets=None, sends=None, lufs: float = -15.0, rt60: float = 1.8, wet: float = 0.26, eq=EQ, stems: bool = False, notes=None) -> dict:
    """混音输出整首曲目（out 不带扩展名，同时生成 .wav 和 .mp3）。"""
    out = Path(out)
    targets = {**TARGETS, **(targets or {})}
    sends = {**SENDS, **(sends or {})}
    loud = {name: playing_loudness(buf) for name, buf in mix.tracks.items()}
    levels = {name: 10.0 ** ((targets.get(name, -8.0) - l) / 20.0) if np.isfinite(l) else 0.0 for name, l in loud.items()}

    y = mix.render(levels, sends, rt60=rt60, wet=wet, free=not stems)
    if not stems:
        mix.tracks.clear()
    for kind, f, g, q in eq:
        y = biquad(y, kind, f, g, q)

    nz = np.nonzero(np.abs(y).max(1) > 1e-4)[0]
    if len(nz) > 0:
        y = y[: min(len(y), nz[-1] + int(0.35 * SR))]
    fade_n = min(len(y), int(0.30 * SR))
    if fade_n > 0:
        y[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype="float32")[:, None]

    cur = measure_lufs(y, SR)
    if np.isfinite(cur):
        y *= 10.0 ** ((lufs - cur) / 20.0)

    wav_out, _ = _encode_master(y, out)
    if stems:
        d = out.parent / f"{out.name}-stems"
        d.mkdir(exist_ok=True)
        for name, buf in mix.tracks.items():
            if buf is not None:
                sf.write(d / f"{name}.wav", buf[: len(y)] * levels[name], SR, subtype="PCM_24")
    if notes is not None:
        out.with_suffix(".notes.json").write_text(json.dumps(notes), encoding="utf-8")

    z, _ = sf.read(wav_out)
    return {
        "file": wav_out.name,
        "duration_sec": round(len(z) / SR, 3),
        "lufs": round(measure_lufs(z, SR), 2),
        "peak_dbfs": round(float(20.0 * np.log10(np.max(np.abs(z)) + 1e-12)), 2),
        "track_gains_db": {k: round(float(20.0 * np.log10(v)), 1) for k, v in levels.items() if v > 0},
    }


def finish_promo_drop(
    mix_build,
    mix_outro,
    total_dur: float,
    t_drop: float,
    t_return: float,
    out,
    bpm: float = 120.0,
    targets=None,
    sends=None,
    lufs: float = -14.5,
    swell_start: float = 6.0,
    swell_db: float = 4.0,
    cut_points: list[float] | None = None,
) -> dict:
    """宣传片专用悬崖骤停混音：t_drop 干声一刀切断 + >520Hz 宽声场厅堂空气留白 + t_return 柔和尾奏落地。"""
    out = Path(out)
    targets = {**TARGETS, **(targets or {})}
    sends = {**SENDS, **(sends or {})}
    n_total = int(round(total_dur * SR))
    s_sw0 = int(round(swell_start * SR))
    s_drop = int(round(t_drop * SR))
    s_ret = int(round(t_return * SR))

    dry_b = np.zeros((n_total, 2), dtype="float32")
    bus_b = np.zeros((n_total, 2), dtype="float32")
    perc_skip = {"卡洪低音", "卡洪清音", "大鼓", "军鼓", "沙锤", "梆子", "低音提琴"}
    for name, buf in mix_build.tracks.items():
        l_db = playing_loudness(buf)
        lv = 10.0 ** ((targets.get(name, -6.0) - l_db) / 20.0) if np.isfinite(l_db) else 0.0
        sig = buf[:n_total] * lv
        dry_b += sig
        if name not in perc_skip:
            bus_b += sig * (sends.get(name, 0.25) * 0.85)

    if s_drop > s_sw0:
        curve = np.ones(n_total, dtype="float32")
        ramp = np.linspace(0.0, 1.0, s_drop - s_sw0, dtype="float32") ** 1.6
        curve[s_sw0:s_drop] = 10.0 ** ((ramp * swell_db) / 20.0)
        dry_b *= curve[:, None]
        bus_b *= curve[:, None]

    fn = int(0.015 * SR)
    f0 = max(0, s_drop - int(0.003 * SR))
    f1 = min(n_total, f0 + fn)
    dry_b[f0:f1] *= np.cos(np.linspace(0.0, np.pi / 2.0, f1 - f0, dtype="float32"))[:, None] ** 2
    dry_b[f1:] = 0.0
    bus_b[f1:] = 0.0

    ir = hall_ir(rt60=2.3, pre=0.012, seed=5)
    wet = np.zeros((n_total, 2), dtype="float32")
    for c in range(2):
        wet[:, c] = fftconvolve(bus_b[:, c], ir[:, c])[:n_total]
    sos_hp = butter(2, 520, "high", fs=SR, output="sos")
    wet_hp = np.zeros_like(wet)
    for c in range(2):
        wet_hp[:, c] = sosfilt(sos_hp, wet[:, c])

    yb = dry_b.copy()
    yb[:s_drop] += wet[:s_drop] * 0.20
    tail_end = min(n_total, s_ret + int(0.40 * SR))
    tail_seg = wet_hp[s_drop:tail_end].copy() * 0.34
    mid = 0.5 * (tail_seg[:, 0] + tail_seg[:, 1])
    side = 0.5 * (tail_seg[:, 0] - tail_seg[:, 1]) * 1.30
    tail_seg[:, 0], tail_seg[:, 1] = mid + side, mid - side
    yb[s_drop:tail_end] += tail_seg

    dry_o = np.zeros((n_total, 2), dtype="float32")
    bus_o = np.zeros((n_total, 2), dtype="float32")
    for name, buf in mix_outro.tracks.items():
        l_db = playing_loudness(buf)
        lv = 10.0 ** (((targets.get(name, -6.0) - 3.5) - l_db) / 20.0) if np.isfinite(l_db) else 0.0
        sig = buf[:n_total] * lv
        dry_o += sig
        bus_o += sig * (sends.get(name, 0.25) * 0.65)
    ir_o = hall_ir(rt60=1.2, pre=0.012, seed=9)
    yo = dry_o.copy()
    for c in range(2):
        yo[:, c] += fftconvolve(bus_o[:, c], ir_o[:, c])[:n_total] * 0.18
    yo[: max(0, s_ret - int(0.02 * SR))] = 0.0

    y = yb + yo
    y = biquad(y, "lowshelf", 130, -2.0, 0.7)
    y = biquad(y, "highshelf", 6500, -1.8, 0.7)

    cur = measure_lufs(y, SR)
    if np.isfinite(cur):
        y *= 10.0 ** ((lufs - cur) / 20.0)
    end_f = int(0.28 * SR)
    y[-end_f:] *= np.linspace(1.0, 0.0, end_f, dtype="float32")[:, None]

    wav_out, _ = _encode_master(y, out, limit=0.91)
    z, _ = sf.read(wav_out)
    pre_rms = 20.0 * np.log10(np.sqrt(np.mean(z[max(0, s_drop - int(1.5 * SR)) : s_drop] ** 2)) + 1e-12)
    gap_sl = z[min(len(z) - 1, s_drop + int(0.35 * SR)) : min(len(z), s_ret - int(0.15 * SR))]
    gap_rms = 20.0 * np.log10(np.sqrt(np.mean(gap_sl ** 2)) + 1e-12) if len(gap_sl) > 0 else -90.0

    meta = {
        "file": wav_out.name,
        "duration_sec": round(len(z) / SR, 3),
        "bpm": bpm,
        "lufs": round(measure_lufs(z, SR), 2),
        "peak_dbfs": round(float(20.0 * np.log10(np.max(np.abs(z)) + 1e-12)), 2),
        "drop_transition_window_sec": [t_drop, t_return],
        "climax_rms_dbfs": round(float(pre_rms), 2),
        "air_bridge_rms_dbfs": round(float(gap_rms), 2),
        "drop_contrast_db": round(float(pre_rms - gap_rms), 1),
        "recommended_cut_points_sec": [round(x, 3) for x in (cut_points or [])],
    }
    out.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta
