#!/usr/bin/env python3
"""轻量自包含 CC0 真乐器采样回放 + 悬崖骤停混音引擎（无私有依赖，跨平台可运行）。

支持两种模式：
1. CC0 真乐器实录采样模式（推荐）：
   运行 `python3 scripts/music_engine.py --fetch` 自动从 GitHub 稀疏检出 VCSL & VSCO-2-CE（均为 CC0-1.0 公共领域）
   所需的核心宣传片乐器（Kawai 三角钢琴、竖琴、马林巴、颤音琴、钟琴、大提琴拨奏/长音、低音提琴、弦乐长音、小提琴拨奏、吊镲），
   按时间轴乐谱毫秒级回放、高通余韵骤停混音、标准响度出片。
2. 零采样快速草稿模式（fallback）：
   尚未下载采样库时，也可调用 `render_sketch_demo()` 用柔和滤波脉冲快速生成时间轴试听与 `meta.json`，
   方便先验证 20 秒剪辑节奏与骤停点，之后再切回真乐器或外部配乐。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, lfilter, resample_poly, sosfilt

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

SR = 48000
DEFAULT_SAMPLES_DIR = C.SKILL_ROOT / "samples"
REPOS = {
    "VCSL": "https://github.com/sgossner/VCSL.git",
    "VSCO-2-CE": "https://github.com/sgossner/VSCO-2-CE.git",
}

NOTE = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
    "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}
NOTE_RE = re.compile(r"(?<![A-Za-z])([A-G][#b]?)(-?\d)(?![0-9])")

# Curated promo-focused CC0 instruments (all verified CC0-1.0 with calibrated octave_fix & attack_db)
INSTRUMENT_SPECS = {
    "piano": ("VCSL", "Chordophones/Zithers/Grand Piano, Kawai/Sustains", "*.wav", r"_(v\d)_", ["v1", "v2", "v3", "v4"], 12, {"release": 0.35, "attack_db": -20}),
    "harp": ("VCSL", "Chordophones/Composite Chordophones/Concert Harp", "KSHarp_*.wav", r"_(p|mf|f)\d", ["p", "mf", "f"], 0, {"nudge": -0.01, "attack_db": -20}),
    "marimba": ("VCSL", "Idiophones/Struck Idiophones/Marimba", "Marimba_hit_Outrigger_*.wav", r"_(soft|med|loud)_", ["soft", "med", "loud"], 12, {"attack_db": -20}),
    "vibraphone": ("VCSL", "Idiophones/Struck Idiophones/Vibraphone/Soft Mallets", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {"attack_db": -20}),
    "glockenspiel": ("VCSL", "Idiophones/Struck Idiophones/Glockenspiel", "*.wav", r"glock_(soft|medium|loud)_", ["soft", "medium", "loud"], 12, {"attack_db": -20}),
    "violin_pizz": ("VSCO-2-CE", "Strings/Violin Section/Pizz", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {"attack_db": -20}),
    "cello_pizz": ("VSCO-2-CE", "Strings/Cello Section/pizzT", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {"attack_db": -20}),
    "contrabass": ("VSCO-2-CE", "Strings/Solo Contrabass/Pizz", "*.wav", r"_(v\d)_", ["v1", "v3"], 12, {"attack_db": -20}),
    "violin_sus": ("VSCO-2-CE", "Strings/Violin Section/susVib", "*.wav", r"_(v\d)\.wav", ["v1", "v2"], 12, {"release": 0.5, "attack_db": -40}),
    "cello_sus": ("VSCO-2-CE", "Strings/Cello Section/susvib", "*.wav", r"_(v\d)_", ["v1", "v3"], 12, {"release": 0.5, "attack_db": -40, "nudge": -0.006}),
    "cymbal": ("VCSL", "Idiophones/Struck Idiophones/Suspended Cymbal 1", "susCymb1_hit_*1.wav", r"_hit_(pp|mp|f|fff)1\.", ["pp", "mp", "f", "fff"], None, {"attack_db": -35}),
}

DEFAULT_TARGETS = {
    "piano": -3.0,
    "harp": -5.0,
    "marimba": -3.5,
    "vibraphone": -7.5,
    "glockenspiel": -11.0,
    "violin_pizz": -5.0,
    "cello_pizz": -6.5,
    "contrabass": -5.0,
    "violin_sus": -8.5,
    "cello_sus": -8.0,
    "cymbal": -13.0,
}

DEFAULT_SENDS = {
    "piano": 0.24,
    "harp": 0.30,
    "marimba": 0.18,
    "vibraphone": 0.42,
    "glockenspiel": 0.36,
    "violin_pizz": 0.22,
    "cello_pizz": 0.20,
    "contrabass": 0.12,
    "violin_sus": 0.45,
    "cello_sus": 0.42,
    "cymbal": 0.45,
}

_SAMPLE_CACHE: dict = {}
_SHIFT_CACHE: dict = {}


def note_midi(name: str) -> int | None:
    m = NOTE_RE.search(name)
    return 12 * (int(m.group(2)) + 1) + NOTE[m.group(1)] if m else None


def load_sample(path: str, attack_db: float = -20.0) -> np.ndarray:
    key = (path, attack_db)
    if key in _SAMPLE_CACHE:
        return _SAMPLE_CACHE[key]
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    y = y[:, :2]
    if sr != SR:
        fr = Fraction(SR, sr).limit_denominator(1000)
        y = resample_poly(y, fr.numerator, fr.denominator, axis=0).astype("float32")
    pk = float(np.abs(y).max()) + 1e-9
    on = int(np.argmax(np.abs(y).max(1) > pk * (10.0 ** (attack_db / 20.0))))
    y = y[max(0, on - int(0.002 * SR)) :].copy()
    f = min(len(y), int(0.001 * SR))
    if f > 0:
        y[:f] *= np.linspace(0.0, 1.0, f, dtype=np.float32)[:, None]
    _SAMPLE_CACHE[key] = y
    return y


def shifted_sample(path: str, cents: float, attack_db: float = -20.0) -> np.ndarray:
    key = (path, round(cents), attack_db)
    if key not in _SHIFT_CACHE:
        y = load_sample(path, attack_db)
        if abs(cents) < 0.5:
            _SHIFT_CACHE[key] = y
        else:
            r = Fraction(2.0 ** (cents / 1200.0)).limit_denominator(400)
            _SHIFT_CACHE[key] = resample_poly(y, r.denominator, r.numerator, axis=0).astype("float32")
    return _SHIFT_CACHE[key]


class Instrument:
    def __init__(self, name: str, regions: list, layers: list, release: float = 0.15, gain: float = 1.0, attack_db: float = -20.0, nudge: float = 0.0):
        self.name = name
        self.layers = layers
        self.release = release
        self.gain = gain
        self.attack_db = attack_db
        self.nudge = nudge
        self.by: dict = {}
        for midi, layer, path in regions:
            self.by.setdefault((midi, layer), []).append(path)
        self.keys = sorted({m for m, _ in self.by})
        self.rr: dict = {}

    def pick(self, midi: int, vel: float) -> tuple[int, str]:
        k = min(self.keys, key=lambda x: (abs(x - midi), x < midi))
        want = self.layers[min(len(self.layers) - 1, int(vel * len(self.layers)))]
        have = [l for l in self.layers if (k, l) in self.by]
        layer = min(have, key=lambda l: abs(self.layers.index(l) - self.layers.index(want)))
        lst = self.by[(k, layer)]
        i = self.rr.get((k, layer), 0)
        self.rr[(k, layer)] = i + 1
        return k, lst[i % len(lst)]


class InstrumentBank:
    def __init__(self, samples_dir: Path | str | None = None):
        self.samples_dir = Path(samples_dir) if samples_dir else DEFAULT_SAMPLES_DIR
        self._loaded: dict[str, Instrument] = {}

    def get(self, name: str) -> Instrument:
        if name in self._loaded:
            return self._loaded[name]
        if name not in INSTRUMENT_SPECS:
            raise KeyError(f"未知乐器 '{name}'，可选：{list(INSTRUMENT_SPECS)}")
        repo, rel_folder, glob_pat, layer_re, layers, oct_fix, kw = INSTRUMENT_SPECS[name]
        folder = self.samples_dir / repo / rel_folder
        regions = []
        for p in sorted(folder.glob(glob_pat)):
            lm = re.search(layer_re, p.name) if layer_re else None
            if layer_re and not lm:
                continue
            layer = lm.group(1) if lm else None
            if oct_fix is None:
                regions.append((60, layer, str(p)))
            else:
                m = note_midi(p.name)
                if m is not None:
                    regions.append((m + oct_fix, layer, str(p)))
        if not regions:
            raise FileNotFoundError(
                f"找不到乐器 '{name}' 的 CC0 采样（目录：{folder}）。"
                f"请先运行：python3 scripts/music_engine.py --fetch"
            )
        inst = Instrument(name, regions, layers, **kw)
        self._loaded[name] = inst
        return inst


class Mix:
    def __init__(self, dur: float, seed: int = 7):
        self.n = int(round(dur * SR))
        self.tracks: dict[str, np.ndarray] = {}
        self.rng = np.random.default_rng(seed)

    def track(self, name: str) -> np.ndarray:
        if name not in self.tracks:
            self.tracks[name] = np.zeros((self.n, 2), dtype="float32")
        return self.tracks[name]

    def play(self, inst: Instrument, t: float, midi: int, vel: float = 0.7, dur: float | None = None, pan: float = 0.0, gain: float = 1.0, human: float = 0.003):
        k, path = inst.pick(midi, vel)
        y = shifted_sample(path, (midi - k) * 100.0, inst.attack_db)
        if dur is not None:
            m = min(len(y), int((dur + inst.release) * SR))
            y = y[:m].copy()
            r0 = int(dur * SR)
            if m > r0:
                y[r0:m] *= np.cos(np.linspace(0.0, np.pi / 2.0, m - r0, dtype=np.float32))[:, None] ** 2
        t = t + inst.nudge + (float(self.rng.normal(0.0, human)) if human else 0.0)
        vel = float(np.clip(vel + float(self.rng.normal(0.0, 0.025)), 0.05, 1.0))
        amp = inst.gain * gain * (0.35 + 0.65 * vel)
        lr = np.array([min(1.0, 1.0 - pan), min(1.0, 1.0 + pan)], dtype="float32") * amp
        buf = self.track(inst.name)
        i0 = max(0, int(round(t * SR)))
        seg = y[: max(0, min(len(y), self.n - i0))]
        if len(seg) > 0:
            buf[i0 : i0 + len(seg)] += seg * lr


def playing_loudness(buf: np.ndarray) -> float:
    w = int(0.4 * SR)
    if len(buf) < w:
        return -np.inf
    frames = buf[: (len(buf) // w) * w].reshape(-1, w, 2)
    rms = np.sqrt(np.mean(frames ** 2, axis=(1, 2)))
    active = rms[rms > 1e-4]
    if len(active) == 0:
        return -np.inf
    return float(20.0 * np.log10(np.percentile(active, 95) + 1e-12))


def hall_ir(rt60: float = 2.1, pre: float = 0.012, seed: int = 5) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(rt60 * SR * 1.3)
    t = np.arange(n, dtype="float32") / SR
    noise = rng.standard_normal((n, 2)).astype("float32")
    lo = sosfilt(butter(2, 2500, "low", fs=SR, output="sos"), noise, axis=0)
    hi = noise - lo
    ir = lo * np.exp(-6.9 * t / rt60)[:, None] + hi * np.exp(-6.9 * t / (rt60 * 0.4))[:, None]
    ir *= np.minimum(1.0, t / 0.02)[:, None]
    ir = np.concatenate([np.zeros((int(pre * SR), 2), dtype="float32"), ir])
    return (ir / (np.sqrt((ir ** 2).sum() / 2.0) + 1e-9)).astype("float32")


def biquad(x: np.ndarray, kind: str, f: float, gain_db: float = 0.0, q: float = 0.7) -> np.ndarray:
    a_lin = 10.0 ** (gain_db / 40.0)
    w = 2.0 * np.pi * f / SR
    cw, al = np.cos(w), np.sin(w) / (2.0 * q)
    if kind == "peak":
        b = [1 + al * a_lin, -2 * cw, 1 - al * a_lin]
        a = [1 + al / a_lin, -2 * cw, 1 - al / a_lin]
    else:
        sq = 2.0 * np.sqrt(a_lin) * al
        sgn = 1.0 if kind == "lowshelf" else -1.0
        b = [a_lin * ((a_lin + 1) - sgn * (a_lin - 1) * cw + sq), sgn * 2 * a_lin * ((a_lin - 1) - sgn * (a_lin + 1) * cw), a_lin * ((a_lin + 1) - sgn * (a_lin - 1) * cw - sq)]
        a = [(a_lin + 1) + sgn * (a_lin - 1) * cw + sq, -sgn * 2 * ((a_lin - 1) + sgn * (a_lin + 1) * cw), (a_lin + 1) + sgn * (a_lin - 1) * cw - sq]
    return lfilter(np.array(b) / a[0], np.array(a) / a[0], x, axis=0).astype("float32")


def render_balanced_drop(
    mix_build: Mix,
    mix_outro: Mix,
    total_dur: float,
    t_drop: float,
    t_return: float,
    out_prefix: Path | str,
    bpm: float = 120.0,
    targets: dict | None = None,
    sends: dict | None = None,
    lufs: float = -14.5,
    swell_start: float = 6.0,
    swell_db: float = 4.0,
    cut_points: list[float] | None = None,
) -> dict:
    """混音输出带「干声一刀骤停 + 高通空气泛音留白 + 柔和尾奏落地」的 24bit WAV + 320k MP3 + meta.json。"""
    targets = {**DEFAULT_TARGETS, **(targets or {})}
    sends = {**DEFAULT_SENDS, **(sends or {})}
    n_total = int(round(total_dur * SR))
    s_sw0 = int(round(swell_start * SR))
    s_drop = int(round(t_drop * SR))
    s_ret = int(round(t_return * SR))

    # 1. Build bus
    dry_b = np.zeros((n_total, 2), dtype="float32")
    bus_b = np.zeros((n_total, 2), dtype="float32")
    for name, buf in mix_build.tracks.items():
        l_db = playing_loudness(buf)
        lv = 10.0 ** ((targets.get(name, -6.0) - l_db) / 20.0) if np.isfinite(l_db) else 0.0
        sig = buf[:n_total] * lv
        dry_b += sig
        if name not in ("contrabass",):
            bus_b += sig * sends.get(name, 0.25)

    if s_drop > s_sw0:
        curve = np.ones(n_total, dtype="float32")
        ramp = np.linspace(0.0, 1.0, s_drop - s_sw0, dtype="float32") ** 1.6
        curve[s_sw0:s_drop] = 10.0 ** ((ramp * swell_db) / 20.0)
        dry_b *= curve[:, None]
        bus_b *= curve[:, None]

    # 15ms cosine dry cut at t_drop
    fade_n = int(0.015 * SR)
    f0 = max(0, s_drop - int(0.003 * SR))
    f1 = min(n_total, f0 + fade_n)
    dry_b[f0:f1] *= np.cos(np.linspace(0.0, np.pi / 2.0, f1 - f0, dtype=np.float32))[:, None] ** 2
    dry_b[f1:] = 0.0
    bus_b[f1:] = 0.0

    # Hall reverb + >520Hz air bridge during [t_drop, t_return]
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
    tail_end = min(n_total, s_ret + int(0.4 * SR))
    tail_seg = wet_hp[s_drop:tail_end].copy() * 0.32
    # Widen stereo slightly in the airy pause
    mid = 0.5 * (tail_seg[:, 0] + tail_seg[:, 1])
    side = 0.5 * (tail_seg[:, 0] - tail_seg[:, 1]) * 1.30
    tail_seg[:, 0], tail_seg[:, 1] = mid + side, mid - side
    yb[s_drop:tail_end] += tail_seg

    # 2. Outro bus (softer, intimate landing)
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

    # 3. Master EQ (avoid harsh >6kHz hiss, keep warm clarity) & LUFS normalization
    y = yb + yo
    y = biquad(y, "lowshelf", 120, -2.0, 0.7)
    y = biquad(y, "highshelf", 6500, -1.8, 0.7)

    cur_lufs = C.measure_lufs(y.astype("float64"), SR)
    if np.isfinite(cur_lufs):
        y *= 10.0 ** ((lufs - cur_lufs) / 20.0)

    end_fade = int(0.28 * SR)
    y[-end_fade:] *= np.linspace(1.0, 0.0, end_fade, dtype="float32")[:, None]

    out_prefix = Path(out_prefix)
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_prefix.with_suffix(".pre.wav")
    wav_out = out_prefix.with_suffix(".wav")
    mp3_out = out_prefix.with_suffix(".mp3")

    sf.write(tmp, y, SR, subtype="FLOAT")
    ff = C.find_ffmpeg()
    subprocess.run(
        [ff, "-v", "error", "-y", "-i", str(tmp),
         "-af", "alimiter=limit=0.91:level=0:attack=2:release=50",
         "-c:a", "pcm_s24le", str(wav_out)],
        check=True,
    )
    subprocess.run([ff, "-v", "error", "-y", "-i", str(wav_out), "-b:a", "320k", str(mp3_out)], check=True)
    tmp.unlink(missing_ok=True)

    z, _ = sf.read(wav_out)
    pre_rms = 20.0 * np.log10(np.sqrt(np.mean(z[max(0, s_drop - int(1.5 * SR)) : s_drop] ** 2)) + 1e-12)
    gap_slice = z[min(len(z) - 1, s_drop + int(0.35 * SR)) : min(len(z), s_ret - int(0.15 * SR))]
    gap_rms = 20.0 * np.log10(np.sqrt(np.mean(gap_slice ** 2)) + 1e-12) if len(gap_slice) > 0 else -90.0

    meta = {
        "file": wav_out.name,
        "duration_sec": round(len(z) / SR, 3),
        "bpm": bpm,
        "lufs": round(C.measure_lufs(z, SR), 2),
        "peak_dbfs": round(float(20.0 * np.log10(np.max(np.abs(z)) + 1e-12)), 2),
        "drop_transition_window_sec": [t_drop, t_return],
        "climax_rms_dbfs": round(float(pre_rms), 2),
        "air_bridge_rms_dbfs": round(float(gap_rms), 2),
        "drop_contrast_db": round(float(pre_rms - gap_rms), 1),
        "recommended_cut_points_sec": [round(x, 3) for x in (cut_points or [])],
    }
    out_prefix.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def fetch_cc0_samples(samples_dir: Path) -> int:
    """Sparse-checkout only the needed CC0 folders from VCSL and VSCO-2-CE on GitHub."""
    by_repo: dict[str, set[str]] = {}
    for repo, folder, *_ in INSTRUMENT_SPECS.values():
        by_repo.setdefault(repo, set()).add(folder.strip("/"))

    git_base = ["git", "-c", "core.longpaths=true", "-c", "core.quotepath=false"]
    samples_dir.mkdir(parents=True, exist_ok=True)
    ok = True
    for repo_name, folders in by_repo.items():
        t0 = time.time()
        repo_path = samples_dir / repo_name
        try:
            if not (repo_path / ".git").exists():
                subprocess.run(
                    [*git_base, "clone", "-q", "--filter=blob:none", "--no-checkout", "--depth", "1", REPOS[repo_name], str(repo_path)],
                    check=True,
                )
                subprocess.run([*git_base, "-C", str(repo_path), "config", "core.longpaths", "true"], check=True)
                subprocess.run([*git_base, "-C", str(repo_path), "sparse-checkout", "init", "--no-cone"], check=True)
                subprocess.run([*git_base, "-C", str(repo_path), "sparse-checkout", "set", "/LICENSE*", "/README*"], check=True)
            patterns = [f"/{f}/" for f in sorted(folders)]
            subprocess.run([*git_base, "-C", str(repo_path), "sparse-checkout", "add", *patterns], check=True)
            subprocess.run([*git_base, "-C", str(repo_path), "checkout", "-q"], check=True)
            print(f"[OK] {repo_name} ({len(patterns)} 个 CC0 乐器目录，用时 {time.time()-t0:.1f}s) -> {repo_path}")
        except Exception as e:
            print(f"[ERR] 拉取 {repo_name} 失败：{e}", file=sys.stderr)
            ok = False
    return 0 if ok else 1


def render_sketch_demo(out_prefix: Path | str, bpm: float = 120.0, duration: float = 20.0, t_drop: float = 15.75, t_return: float = 17.50) -> dict:
    """零采样轻量脉冲草稿音轨（仅用于还没下载 CC0 采样或未放 Suno 音乐时的节拍/骤停预演）。"""
    n = int(round(duration * SR))
    t = np.arange(n, dtype="float32") / SR
    y = np.zeros((n, 2), dtype="float32")

    # 3-note motif F#4 -> E5 -> A4 over 4/4 grid (3 against 4 polymetric pulse) + steady D1/D2 root
    motif_hz = [369.99, 659.25, 440.00]
    beat = 60.0 / bpm
    step = beat / 2.0  # 8th notes
    idx = 0
    tt = 0.0
    while tt < t_drop - 0.05:
        prog = tt / t_drop
        freq = motif_hz[idx % 3]
        i0 = int(round(tt * SR))
        dur_s = min(0.35, t_drop - tt)
        ln = int(round(dur_s * SR))
        if ln > 0 and i0 + ln <= n:
            lt = np.arange(ln, dtype="float32") / SR
            env = np.exp(-lt * (7.5 - 2.5 * prog)) * np.minimum(1.0, lt / 0.006)
            tone = (0.72 * np.sin(2 * np.pi * freq * lt) + 0.22 * np.sin(4 * np.pi * freq * lt) + 0.06 * np.sin(6 * np.pi * freq * lt))
            amp = (0.14 + 0.14 * prog) * (1.2 if idx % 3 == 0 else 0.85)
            pan = -0.18 if idx % 2 == 0 else 0.18
            y[i0 : i0 + ln, 0] += tone * env * amp * (1.0 - pan)
            y[i0 : i0 + ln, 1] += tone * env * amp * (1.0 + pan)
        tt += step if prog > 0.25 else beat
        idx += 1

    # Subtle rising D2 (73.42 Hz) + D1 (36.71 Hz) pedal drone before drop
    s_drop = int(round(t_drop * SR))
    s_ret = int(round(t_return * SR))
    td = t[:s_drop]
    drone_env = np.clip((td - 2.0) / (t_drop - 2.0), 0.0, 1.0) ** 1.8
    drone = (0.18 * np.sin(2 * np.pi * 73.42 * td) + 0.10 * np.sin(2 * np.pi * 146.83 * td) + 0.07 * np.sin(2 * np.pi * 36.71 * td)) * drone_env
    y[:s_drop, 0] += drone
    y[:s_drop, 1] += drone

    # Clean 15ms cut + subtle airy pad tail
    fn = int(0.015 * SR)
    y[s_drop - fn : s_drop] *= np.cos(np.linspace(0, np.pi / 2, fn, dtype="float32"))[:, None] ** 2
    gap_n = s_ret - s_drop
    if gap_n > 0:
        gt = np.arange(gap_n, dtype="float32") / SR
        air = 0.008 * np.sin(2 * np.pi * 880.0 * gt) * np.exp(-gt * 1.4)
        y[s_drop:s_ret, 0] += air
        y[s_drop:s_ret, 1] += air * 0.9

    # Intimate outro landing at t_return: warm D2 root + gentle 3-note motif
    out_n = n - s_ret
    if out_n > 0:
        ot = np.arange(out_n, dtype="float32") / SR
        root_out = 0.16 * np.sin(2 * np.pi * 73.42 * ot) * np.exp(-ot * 0.7) * np.minimum(1.0, ot / 0.03)
        y[s_ret:, 0] += root_out
        y[s_ret:, 1] += root_out
        for k, f_hz in enumerate(motif_hz):
            i0 = s_ret + int(round((0.15 + k * beat * 1.1) * SR))
            ln = min(n - i0, int(0.8 * SR))
            if ln > 0:
                lt = np.arange(ln, dtype="float32") / SR
                env = np.exp(-lt * 3.8) * np.minimum(1.0, lt / 0.01)
                tone = 0.14 * np.sin(2 * np.pi * f_hz * lt) * env
                y[i0 : i0 + ln, 0] += tone
                y[i0 : i0 + ln, 1] += tone

    end_f = int(0.25 * SR)
    y[-end_f:] *= np.linspace(1.0, 0.0, end_f, dtype="float32")[:, None]

    cur_lufs = C.measure_lufs(y.astype("float64"), SR)
    if np.isfinite(cur_lufs):
        y *= 10.0 ** ((-15.0 - cur_lufs) / 20.0)

    out_prefix = Path(out_prefix)
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    wav_out = out_prefix.with_suffix(".wav")
    sf.write(wav_out, np.clip(y, -0.95, 0.95), SR, subtype="PCM_24")
    meta = {
        "file": wav_out.name,
        "mode": "sketch_pulse_demo",
        "duration_sec": duration,
        "bpm": bpm,
        "drop_transition_window_sec": [t_drop, t_return],
    }
    out_prefix.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="CC0 真乐器采样拉取与宣传片配乐引擎。")
    ap.add_argument("--fetch", action="store_true", help="从 GitHub 稀疏拉取 CC0 真乐器采样（VCSL + VSCO-2-CE）")
    ap.add_argument("--samples-dir", default=str(DEFAULT_SAMPLES_DIR), help="采样存放目录（默认 <skill>/samples）")
    ap.add_argument("--list", action="store_true", help="列出支持的 CC0 乐器清单")
    ap.add_argument("--sketch-demo", default=None, help="零采样快速输出一条 20s 节拍/骤停预演 WAV 前缀")
    ap.add_argument("--bpm", type=float, default=120.0)
    ap.add_argument("--drop", type=float, default=15.75)
    ap.add_argument("--return-time", type=float, default=17.50)
    args = ap.parse_args()

    if args.list:
        for k, v in INSTRUMENT_SPECS.items():
            print(f"  {k:14s} <- {v[0]}/{v[1]}")
        return 0
    if args.fetch:
        return fetch_cc0_samples(Path(args.samples_dir))
    if args.sketch_demo:
        meta = render_sketch_demo(args.sketch_demo, bpm=args.bpm, t_drop=args.drop, t_return=args.return_time)
        print("已生成零采样节拍预演：", json.dumps(meta, ensure_ascii=False))
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
