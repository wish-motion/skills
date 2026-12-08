#!/usr/bin/env python3
"""真乐器采样回放引擎：把乐谱里的音符换成 CC0 真乐器录音采样（来源见 NOTICE.md）。

核心机制：
- 每件乐器由一组 (MIDI 音高, 力度层, 文件路径, 音分微调) 构成；
- 放一个音时挑选音高最近的录音重采样变调、按力度匹配对应力度层、同一音高多次录音自动轮播（Round-Robin）消除机械感；
- 录音开头按阈值切到真正敲响位置并支持逐乐器提前量（nudge），确保起音严丝合缝落在拍点上；
- 内置合成厅堂卷积混响（hall_ir）、RBJ 双二阶均衡（biquad）、跨平台 ffmpeg 查找与纯 SciPy BS.1770 响度测量回退。
"""
from __future__ import annotations

import math
import os
import platform
import re
import shutil
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, lfilter, resample_poly, sosfilt

SR = 48000


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass


def ffmpeg() -> str:
    """跨平台查找 ffmpeg：优先 FFMPEG_BIN 环境变量，其次 PATH 与常见系统安装路径。"""
    env_p = os.environ.get("FFMPEG_BIN")
    if env_p and Path(env_p).exists():
        return env_p
    found = shutil.which("ffmpeg")
    if found:
        return found
    candidates = []
    if platform.system() == "Darwin":
        candidates += ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"]
    elif platform.system() == "Windows":
        candidates += [
            Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "ffmpeg/bin/ffmpeg.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/ffmpeg.exe",
        ]
    for c in candidates:
        if Path(c).exists():
            return str(c)
    raise SystemExit("找不到 ffmpeg：请先安装并加入 PATH，或通过环境变量 FFMPEG_BIN 指定可执行文件路径")


def measure_lufs(audio: np.ndarray, sr: int = SR) -> float:
    """测量综合响度（LUFS）。优先使用 pyloudnorm，未安装时自动回退内置 ITU-R BS.1770 K 加权实现。"""
    arr = np.asarray(audio, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr[:, None]
    try:
        import pyloudnorm as pyln  # type: ignore

        return float(pyln.Meter(sr).integrated_loudness(arr))
    except ImportError:
        pass

    f0, g_db, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    a_lin = 10.0 ** (g_db / 40.0)
    w0 = 2.0 * math.pi * f0 / sr
    cw, al = math.cos(w0), math.sin(w0) / (2.0 * q)
    sq = 2.0 * math.sqrt(a_lin) * al
    b = [a_lin * ((a_lin + 1) + (a_lin - 1) * cw + sq), -2 * a_lin * ((a_lin - 1) + (a_lin + 1) * cw), a_lin * ((a_lin + 1) + (a_lin - 1) * cw - sq)]
    a = [(a_lin + 1) - (a_lin - 1) * cw + sq, 2 * ((a_lin - 1) - (a_lin + 1) * cw), (a_lin + 1) - (a_lin - 1) * cw - sq]
    y = lfilter(np.array(b) / a[0], np.array(a) / a[0], arr, axis=0)
    sos = butter(2, 38.13547087602444, "high", fs=sr, output="sos")
    y = sosfilt(sos, y, axis=0)

    blk = max(1, int(round(0.4 * sr)))
    hop = max(1, int(round(0.1 * sr)))
    if len(y) < blk:
        z = float(np.sum(np.mean(y ** 2, axis=0)))
        return -0.691 + 10.0 * math.log10(max(z, 1e-12)) if z > 0 else -np.inf
    powers = []
    for i in range(0, len(y) - blk + 1, hop):
        z = float(np.sum(np.mean(y[i : i + blk] ** 2, axis=0)))
        if z > 0 and (-0.691 + 10.0 * math.log10(z)) > -70.0:
            powers.append(z)
    if not powers:
        return -np.inf
    rel_thr = -0.691 + 10.0 * math.log10(float(np.mean(powers))) - 10.0
    gated = [z for z in powers if (-0.691 + 10.0 * math.log10(z)) > rel_thr]
    mean_z = float(np.mean(gated)) if gated else float(np.mean(powers))
    return -0.691 + 10.0 * math.log10(max(mean_z, 1e-12))


NOTE = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
    "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}
NOTE_RE = re.compile(r"(?<![A-Za-z])([A-G][#b]?)(-?\d)(?![0-9])")


def note_midi(name: str) -> int | None:
    """从采样文件名解析第一个音名 → MIDI 编号（C4 = 60）。"""
    m = NOTE_RE.search(name)
    return 12 * (int(m.group(2)) + 1) + NOTE[m.group(1)] if m else None


_cache: dict = {}


def load(path: str, attack_db: float = -40.0) -> np.ndarray:
    """读取为 48kHz 立体声 float32，切除开头弱于 attack_db（相对峰值）的静默前导，留 2ms 并做 1ms 防咔哒淡入。"""
    key = (path, attack_db)
    if key in _cache:
        return _cache[key]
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
        y[:f] *= np.linspace(0.0, 1.0, f, dtype="float32")[:, None]
    _cache[key] = y
    return y


_shift_cache: dict = {}


def shifted(path: str, cents: float, attack_db: float = -40.0) -> np.ndarray:
    """按 cents 音分高质量重采样变调。"""
    key = (path, round(cents), attack_db)
    if key not in _shift_cache:
        y = load(path, attack_db)
        if abs(cents) < 0.5:
            _shift_cache[key] = y
        else:
            r = Fraction(2.0 ** (cents / 1200.0)).limit_denominator(400)
            _shift_cache[key] = resample_poly(y, r.denominator, r.numerator, axis=0).astype("float32")
    return _shift_cache[key]


class Inst:
    """多音高、多力度层、支持 Round-Robin 轮播的采样乐器对象。"""

    def __init__(self, name, regions, layers, release=0.15, gain=1.0, attack_db=-20, nudge=0.0, track=None):
        self.name, self.layers, self.release, self.gain = name, layers, release, gain
        self.attack_db, self.nudge, self.track = attack_db, nudge, track or name
        self.by: dict = {}
        for midi, layer, path, cents in regions:
            self.by.setdefault((midi, layer), []).append((path, cents))
        self.keys = sorted({m for m, _ in self.by})
        self.rr: dict = {}

    @classmethod
    def from_glob(cls, name, folder, pattern, layer_re, layers, octave_fix=0, **kw):
        regions = []
        for p in sorted(Path(folder).glob(pattern)):
            m, lm = note_midi(p.name), re.search(layer_re, p.name)
            if m is None or not lm:
                continue
            regions.append((m + octave_fix, lm.group(1), str(p), 0.0))
        if not regions:
            raise SystemExit(f"{name}: {folder}/{pattern} 未找到采样文件，请先运行 python3 tools/fetch.py 下载 CC0 采样")
        return cls(name, regions, layers, **kw)

    @classmethod
    def perc(cls, name, folder, pattern, layer_re=None, layers=(None,), **kw):
        regions = []
        for p in sorted(Path(folder).glob(pattern)):
            lm = re.search(layer_re, p.name) if layer_re else None
            regions.append((60, lm.group(1) if lm else None, str(p), 0.0))
        if not regions:
            raise SystemExit(f"{name}: {folder}/{pattern} 未找到打击乐采样，请先运行 python3 tools/fetch.py 下载 CC0 采样")
        return cls(name, regions, list(layers), **kw)

    def pick(self, midi: int, vel: float):
        k = min(self.keys, key=lambda x: (abs(x - midi), x < midi))
        want = self.layers[min(len(self.layers) - 1, int(vel * len(self.layers)))]
        have = [l for l in self.layers if (k, l) in self.by]
        layer = min(have, key=lambda l: abs(self.layers.index(l) - self.layers.index(want)))
        lst = self.by[(k, layer)]
        i = self.rr.get((k, layer), 0)
        self.rr[(k, layer)] = i + 1
        path, cents = lst[i % len(lst)]
        return k, path, cents


class Mix:
    def __init__(self, dur: float, seed: int = 7):
        self.n = int(round(dur * SR))
        self.tracks: dict[str, np.ndarray] = {}
        self.rng = np.random.default_rng(seed)

    def track(self, name: str) -> np.ndarray:
        if name not in self.tracks:
            self.tracks[name] = np.zeros((self.n, 2), dtype="float32")
        return self.tracks[name]

    def play(self, inst: Inst, t: float, midi: int, vel: float = 0.7, dur: float | None = None, pan: float = 0.0, gain: float = 1.0, track: str | None = None, human: float = 0.006):
        k, path, cents = inst.pick(midi, vel)
        y = shifted(path, (midi - k) * 100.0 - cents, inst.attack_db)
        if dur is not None:
            m = min(len(y), int((dur + inst.release) * SR))
            y = y[:m].copy()
            r0 = int(dur * SR)
            if m > r0:
                y[r0:m] *= np.cos(np.linspace(0.0, np.pi / 2.0, m - r0, dtype="float32"))[:, None] ** 2
        t = t + inst.nudge + (float(self.rng.normal(0.0, human)) if human else 0.0)
        vel = float(np.clip(vel + float(self.rng.normal(0.0, 0.03)), 0.05, 1.0))
        amp = inst.gain * gain * (0.35 + 0.65 * vel)
        lr = np.array([min(1.0, 1.0 - pan), min(1.0, 1.0 + pan)], dtype="float32") * amp
        buf = self.track(track or inst.track)
        i0 = max(0, int(round(t * SR)))
        seg = y[: max(0, min(len(y), self.n - i0))]
        if len(seg) > 0:
            buf[i0 : i0 + len(seg)] += seg * lr

    def render(self, levels: dict, sends: dict, rt60: float = 1.7, wet: float = 0.22, free: bool = False) -> np.ndarray:
        """分块就地累加各轨并施加卷积厅堂混响（节省长片内存）与 30Hz 次声波高通滤波。"""
        dry = np.zeros((self.n, 2), dtype="float32")
        bus = np.zeros((self.n, 2), dtype="float32")
        step = 1 << 20
        for name in list(self.tracks):
            buf = self.tracks[name]
            lv, sd = levels.get(name, 1.0), sends.get(name, 0.2)
            for i in range(0, self.n, step):
                chunk = buf[i : i + step] * lv
                dry[i : i + step] += chunk
                bus[i : i + step] += chunk * sd
            if free:
                self.tracks[name] = None
        ir = hall_ir(rt60)
        for c in range(2):
            dry[:, c] += fftconvolve(bus[:, c], ir[:, c])[: self.n] * wet
        sos = butter(2, 30, "high", fs=SR, output="sos")
        for c in range(2):
            dry[:, c] = sosfilt(sos, dry[:, c])
        return dry


def hall_ir(rt60: float = 1.7, pre: float = 0.015, seed: int = 3) -> np.ndarray:
    """合成厅堂脉冲响应：高频衰减更快，带早期反射并做能量归一化。"""
    rng = np.random.default_rng(seed)
    n = int(rt60 * SR * 1.3)
    t = np.arange(n, dtype="float32") / SR
    noise = rng.standard_normal((n, 2)).astype("float32")
    lo = sosfilt(butter(2, 2500, "low", fs=SR, output="sos"), noise, axis=0)
    hi = noise - lo
    ir = lo * np.exp(-6.9 * t / rt60)[:, None] + hi * np.exp(-6.9 * t / (rt60 * 0.4))[:, None]
    ir *= np.minimum(1.0, t / 0.02)[:, None]
    for d, g in ((0.011, 0.5), (0.019, 0.35), (0.027, 0.3), (0.041, 0.2)):
        i = int(d * SR)
        if i + 37 < n:
            ir[i, 0] += g * 8.0
            ir[i + 37, 1] += g * 8.0
    ir = np.concatenate([np.zeros((int(pre * SR), 2), dtype="float32"), ir])
    return (ir / (np.sqrt((ir ** 2).sum() / 2.0) + 1e-9)).astype("float32")


def biquad(x: np.ndarray, kind: str, f: float, gain_db: float = 0.0, q: float = 0.7) -> np.ndarray:
    """RBJ 均衡：kind = 'peak' | 'highshelf' | 'lowshelf'。"""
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
