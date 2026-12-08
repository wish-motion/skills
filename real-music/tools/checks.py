#!/usr/bin/env python3
"""配乐的 6 项客观音频检查（解决 Agent 无法用耳朵听的盲区）：

  python3 tools/checks.py calibrate <乐器名…>              校准音高八度与起音延迟
  python3 tools/checks.py timing <分轨.wav…> --bpm 120    检查起音偏离八分音符网格多少毫秒
  python3 tools/checks.py melody <成品.wav> --notes <谱.json> --lo 60 --span 24  核对旋律音在不在
  python3 tools/checks.py sections <成品.wav> --sec 前奏=0-8 副歌=8-20          核对各段落响度对比
  python3 tools/checks.py bands <成品.wav…> [--ref 参照]  频段能量分布与频谱质心
  python3 tools/checks.py mono <成品.wav>                 左右声道相关性与单声道兼容性
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sampler import SR, configure_stdio, ffmpeg, measure_lufs  # noqa: E402


def load_mono(path: str, sr: int = 22050) -> np.ndarray:
    import librosa

    y, _ = librosa.load(path, sr=sr, mono=True)
    return y


def cmd_calibrate(a):
    import librosa
    import instruments
    from sampler import shifted

    ref = None
    for name in ["卡洪低音", *a.names]:
        inst = instruments.get(name)
        diffs, ons = [], []
        items = sorted(((k, l, p) for (k, l), lst in inst.by.items() for p, _ in lst), key=lambda x: x[0])
        mid = [x for x in items if 55 <= x[0] <= 84] or items
        for k, _, path in mid[:: max(1, len(mid) // 8)][:8]:
            y = shifted(path, 0, inst.attack_db).mean(1)
            pad = np.concatenate([np.zeros(SR // 2, dtype=y.dtype), y])
            o = librosa.onset.onset_detect(
                y=librosa.resample(pad, orig_sr=SR, target_sr=22050),
                sr=22050, hop_length=64, units="time", backtrack=False,
            )
            if len(o):
                ons.append((o[0] - 0.5) * 1000.0)
            if instruments.resolve_name(name) in instruments.PERC:
                continue
            f, v, _ = librosa.pyin(y[:SR], fmin=30, fmax=4000, sr=SR, frame_length=4096)
            f = f[v] if v.any() else f[~np.isnan(f)]
            if len(f):
                diffs.append(round(float(69 + 12 * np.log2(np.median(f) / 440.0) - k), 1))
        on = float(np.median(ons)) if ons else float("nan")
        if name == "卡洪低音":
            ref = on
            if "卡洪低音" not in a.names:
                continue
        line = f"{name}：起音在切口后 {on:.0f}ms（卡洪低音 {ref:.0f}ms"
        if name != "卡洪低音":
            line += f"，单音建议 nudge {-(on - ref) / 1000.0:+.3f}s，当前 {inst.nudge:+.3f}s"
        line += "）"
        if diffs:
            line += f"；实测-表里（半音）{diffs} → 八度修正差 {int(round(np.median(diffs) / 12.0)) * 12:+d}"
        print(line)


def cmd_timing(a):
    import librosa

    for path in a.files:
        y = load_mono(path)
        on = librosa.onset.onset_detect(y=y, sr=22050, units="time", hop_length=64, backtrack=False)
        step = 60.0 / a.bpm / 2.0
        dev = ((on - a.start) / step - np.round((on - a.start) / step)) * step * 1000.0
        print(
            f"{path}: {len(on)} 个起音，偏离八分网格 中位 {np.median(np.abs(dev)):.0f}ms，"
            f"90% 在 {np.percentile(np.abs(dev), 90):.0f}ms 内，均值 {np.mean(dev):+.0f}ms（正=偏晚）"
        )


def cmd_melody(a):
    import librosa

    y = load_mono(a.file)
    cqt = np.abs(librosa.cqt(y, sr=22050, hop_length=256, fmin=librosa.midi_to_hz(a.lo), n_bins=a.span))
    t = librosa.times_like(cqt, sr=22050, hop_length=256)
    notes = json.loads(Path(a.notes).read_text(encoding="utf-8"))
    ok = []
    for tn, m in notes:
        w = (t >= tn + 0.02) & (t < tn + 0.20)
        if not w.any():
            continue
        ok.append((a.lo + int(np.argmax(cqt[:, w].mean(1)))) % 12 == m % 12)
    arr = np.array(ok, dtype=bool)
    print(f"{a.file}: 旋律 {len(arr)} 音，{arr.mean() * 100:.0f}% 在音区 MIDI {a.lo}–{a.lo + a.span - 1} 中为主峰音级")
    if a.per:
        for i in range(0, len(arr), a.per):
            s = arr[i : i + a.per].mean()
            print(f"  第 {i + 1:3d}–{min(len(arr), i + a.per):3d} 音  {s:.2f} {'■' * int(round(s * 10))}")


def cmd_sections(a):
    y, sr = sf.read(a.file, always_2d=True, dtype="float64")
    out = []
    for s in a.sec:
        name, rng = s.split("=")
        t0, t1 = map(float, rng.split("-"))
        seg = y[int(t0 * sr) : int(t1 * sr)]
        out.append(f"{name} {measure_lufs(seg, sr):.1f}")
    print("  ".join(out))
    print(f"整首 {measure_lufs(y, sr):.1f} LUFS  峰值 {20.0 * np.log10(np.abs(y).max() + 1e-12):.1f} dBFS")


def cmd_bands(a):
    bands = [(20, 120, "<120"), (120, 500, "120-500"), (500, 2000, "0.5-2k"), (2000, 6000, "2-6k"), (6000, 20000, ">6k")]
    print("文件".ljust(30), " ".join(b[2].rjust(8) for b in bands), "  质心Hz")
    for f in ([a.ref] if a.ref else []) + a.files:
        raw = subprocess.run(
            [ffmpeg(), "-v", "error", "-i", f, "-ac", "1", "-ar", "44100", "-f", "wav", "-"],
            capture_output=True, check=True,
        ).stdout
        y = sf.read(io.BytesIO(raw))[0]
        n = 1 << 16
        acc = np.zeros(n // 2 + 1)
        for i in range(0, max(1, len(y) - n), n // 2):
            seg = y[i : i + n]
            if len(seg) < n:
                seg = np.pad(seg, (0, n - len(seg)))
            acc += np.abs(np.fft.rfft(seg * np.hanning(n))) ** 2
        fr = np.fft.rfftfreq(n, 1.0 / 44100.0)
        tot = acc[fr >= 20].sum() + 1e-12
        pct = [acc[(fr >= lo) & (fr < hi)].sum() / tot * 100.0 for lo, hi, _ in bands]
        tag = "（参照）" if f == a.ref else ""
        print((Path(f).name + tag)[:30].ljust(30), " ".join(f"{p:7.1f}%" for p in pct), f"  {(acc * fr).sum() / (acc.sum() + 1e-12):6.0f}")


def cmd_mono(a):
    y, sr = sf.read(a.file, always_2d=True, dtype="float64")
    if y.shape[1] == 1:
        print("文件已是单声道")
        return
    L, R = y[:, 0], y[:, 1]
    mono = (L + R) / 2.0
    corr = float(np.corrcoef(L, R)[0, 1])
    l_st = measure_lufs(y, sr)
    l_mo = measure_lufs(np.stack([mono, mono], 1), sr)
    print(f"左右相关 {corr:.2f}（>0.5 良好）；单声道 {l_mo:.1f} LUFS vs 立体声 {l_st:.1f} LUFS（跌落 {l_st - l_mo:+.2f} dB）")


def main() -> int:
    configure_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("calibrate"); p.add_argument("names", nargs="+")
    p = sp.add_parser("timing"); p.add_argument("files", nargs="+"); p.add_argument("--bpm", type=float, default=120.0); p.add_argument("--start", type=float, default=0.0)
    p = sp.add_parser("melody"); p.add_argument("file"); p.add_argument("--notes", required=True); p.add_argument("--lo", type=int, default=60); p.add_argument("--span", type=int, default=36); p.add_argument("--per", type=int, default=0)
    p = sp.add_parser("sections"); p.add_argument("file"); p.add_argument("--sec", nargs="+", required=True)
    p = sp.add_parser("bands"); p.add_argument("files", nargs="+"); p.add_argument("--ref")
    p = sp.add_parser("mono"); p.add_argument("file")
    a = ap.parse_args()
    globals()["cmd_" + a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
