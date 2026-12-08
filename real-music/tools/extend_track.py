#!/usr/bin/env python3
"""将一首现成背景音乐无缝接长到指定目标时长（不改速度、不改音高、不合成新音符）：

原理：
1. 追踪拍点网格并计算每一拍的和声（Chroma）+ 音色（MFCC）+ 响度特征；
2. 仅允许在整小节线上往回跳（优先 16 拍整句），用动态规划找出总代价最小、跳转次数最少的接缝路线；
3. 每个接缝在 ±15ms 内做波形相关性微调并施加 30ms 等功率交叉淡化，最后原样保留曲目收尾；
4. 自动输出每个接缝的客观检查指标（高频咔哒倍数、前后响度差 dB、两边波形相关系数）。

用法：
    python3 tools/extend_track.py input.wav output_ext.wav --target 180 [--plan-only] [--min-loop 16] [--max-reuse 2] [--report report.json]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sampler import configure_stdio, ffmpeg  # noqa: E402

ASR = 22050
HOP = 256


def db(x: float) -> float:
    return 20.0 * np.log10(max(float(x), 1e-9))


def beat_grid(mono: np.ndarray, sr: int):
    import librosa

    ym = librosa.resample(mono, orig_sr=sr, target_sr=ASR)
    oenv = librosa.onset.onset_strength(y=ym, sr=ASR, hop_length=HOP)
    _, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=ASR, hop_length=HOP, units="time", tightness=100)
    k = np.arange(len(beats))
    T, t0 = np.polyfit(k, beats, 1)
    resid = beats - (t0 + k * T)
    spread = float(np.std(resid) * 1000.0)
    dur = len(mono) / float(sr)
    if spread > 25.0:
        return beats, float(np.median(np.diff(beats))), spread, False

    ot = np.arange(len(oenv)) * HOP / float(ASR)

    def score(T_, t0_):
        g = np.arange(t0_ % T_, dur - 0.05, T_)
        return float(np.interp(g, ot, oenv).sum() / max(1, len(g)))

    best = (score(T, t0), T, t0)
    for T_ in T * (1.0 + np.arange(-60, 61) * 0.0001):
        for t0_ in t0 + np.arange(-12, 13) * 0.002:
            s = score(T_, t0_)
            if s > best[0]:
                best = (s, T_, t0_)
    _, T, t0 = best
    return np.arange(t0 % T, dur - 0.02, T), float(T), spread, True


def beat_features(mono: np.ndarray, sr: int, grid: np.ndarray):
    import librosa

    ym = librosa.resample(mono, orig_sr=sr, target_sr=ASR)
    chroma = librosa.feature.chroma_cqt(y=ym, sr=ASR, hop_length=HOP)
    mfcc = librosa.feature.mfcc(y=ym, sr=ASR, hop_length=HOP, n_mfcc=13)[1:]
    rms = librosa.feature.rms(y=ym, hop_length=HOP)[0]
    fr = librosa.time_to_frames(np.append(grid, len(mono) / float(sr)), sr=ASR, hop_length=HOP)
    fr = np.clip(fr, 0, chroma.shape[1] - 1)
    C = librosa.util.sync(chroma, fr, aggregate=np.mean)[:, : len(grid)]
    M = librosa.util.sync(mfcc, fr, aggregate=np.mean)[:, : len(grid)]
    R = librosa.util.sync(rms[None, :], fr, aggregate=np.mean)[0, : len(grid)]
    z = lambda a: (a - a.mean(axis=1, keepdims=True)) / (a.std(axis=1, keepdims=True) + 1e-9)
    F = np.vstack([z(C) * 1.0, z(M) * 0.7]).T
    return F, 20.0 * np.log10(R + 1e-9)


def seam_costs(F: np.ndarray, L: np.ndarray, min_loop: int, ctx: int = 8):
    n = len(F)
    D = np.linalg.norm(F[:, None, :] - F[None, :, :], axis=2)
    nat = float(np.median([D[k, k + 4] for k in range(max(1, n - 4))])) + 1e-9
    out = []
    for i in range(ctx, n - 2):
        for j in range(ctx, i - min_loop + 1):
            if (i - j) % 4:
                continue
            pre = np.mean([D[i - w, j - w] for w in range(1, ctx + 1)])
            post = np.mean([D[i + w, j + w] for w in range(0, min(ctx, n - i))]) if i < n - 1 else pre
            lev = abs(L[i - 1] - L[j - 1]) + abs(L[min(i, n - 1)] - L[j])
            c = (pre + 0.5 * post) / (1.5 * nat) + 0.04 * lev
            c += 0.0 if (i - j) % 16 == 0 else 0.15 if (i - j) % 8 == 0 else 0.4
            out.append((float(c), i, j))
    out.sort()
    return out, nat


def plan(costs, n: int, extra: int, min_run: int = 16, jump_pen: float = 0.6, max_reuse: int = 2, top: int = 400):
    cand = costs[:top]
    path, total = None, 0.0
    for _ in range(8):
        order = sorted(cand, key=lambda x: x[1])
        states_by_m = {0: {0: (0.0, None)}}
        for m in range(0, extra + 1):
            if m not in states_by_m:
                continue
            for b, (c0, _) in list(states_by_m[m].items()):
                for c, i, j in order:
                    if i < b + (min_run if m else 0):
                        continue
                    m2 = m + i - j
                    if m2 > extra:
                        continue
                    c2 = c0 + c + jump_pen
                    slot = states_by_m.setdefault(m2, {})
                    if j not in slot or c2 < slot[j][0]:
                        slot[j] = (c2, (m, b, i, j, c))
        ends = {b: v for b, v in states_by_m.get(extra, {}).items() if b <= n - min_run}
        if not ends:
            return None
        b = min(ends, key=lambda k: ends[k][0])
        total = ends[b][0]
        path, m = [], extra
        while states_by_m[m][b][1] is not None:
            pm, pb, i, j, c = states_by_m[m][b][1]
            path.append((i, j, c))
            m, b = pm, pb
        path.reverse()
        use: dict = {}
        for i, j, _ in path:
            use[(i, j)] = use.get((i, j), 0) + 1
        over = {k for k, v in use.items() if v > max_reuse}
        if not over:
            return path, total
        cand = [((c * 1.6 + 0.3) if (i, j) in over else c, i, j) for c, i, j in cand]
    return (path, total) if path else None


def align(x: np.ndarray, sr: int, si: int, sj: int, search: float = 0.015, win: float = 0.12):
    m = x.mean(axis=1)
    w, s = int(win * sr), int(search * sr)
    a = m[max(0, si - w) : si + w]
    best = (-2.0, 0)
    for d in range(-s, s + 1, 4):
        b = m[max(0, sj + d - w) : sj + d + w]
        k = min(len(a), len(b))
        if k < w:
            continue
        r = float(np.dot(a[:k], b[:k]) / (np.linalg.norm(a[:k]) * np.linalg.norm(b[:k]) + 1e-12))
        if r > best[0]:
            best = (r, d)
    return best[1], best[0]


def render(x: np.ndarray, sr: int, grid: np.ndarray, path, fade: float = 0.03):
    F = int(fade * sr)
    t = np.linspace(0.0, 1.0, F)[:, None]
    out, pos, seams, cur = [], 0, [], 0
    for i, j, c in path:
        si, sj = int(round(grid[i] * sr)), int(round(grid[j] * sr))
        d, r = align(x, sr, si, sj)
        if r < 0.4:
            d = 0
        sj += d
        out.append(x[pos : si - F])
        a, b = x[si - F : si], x[sj - F : sj]
        rr = max(0.0, r)
        out.append((a * (1.0 - t) + b * t) / np.sqrt((1.0 - t) ** 2 + t ** 2 + 2.0 * rr * (1.0 - t) * t))
        cur += si - pos
        seams.append({
            "at": cur / float(sr), "from_beat": i, "to_beat": j,
            "from": si / float(sr), "to": sj / float(sr),
            "shift_ms": d / float(sr) * 1000.0, "corr": r, "cost": c,
        })
        pos = sj
    out.append(x[pos:])
    return np.concatenate(out), seams


def check_seams(y: np.ndarray, x: np.ndarray, sr: int, seams: list[dict], T: float) -> float:
    from scipy.signal import butter, sosfilt

    sos = butter(4, 2000, "hp", fs=sr, output="sos")
    w = int(0.01 * sr)
    env = lambda a: np.sqrt(np.convolve(sosfilt(sos, a.mean(axis=1)) ** 2, np.ones(w) / w, mode="same"))
    e, eo = env(y), env(x)
    jump = lambda s: float(np.max(e[max(0, s - w) : s + 3 * w]) / (np.median(e[max(0, s - 20 * w) : max(1, s - w)]) + 1e-9))
    beat_s = int(T * sr)
    ref = [jump(int(s["at"] * sr) + k * beat_s) for s in seams for k in (-8, -4, 4, 8) if 0 < int(s["at"] * sr) + k * beat_s < len(y) - beat_s]
    ref_med = float(np.median(ref)) if ref else 1.0
    m = y.mean(axis=1)
    for s in seams:
        p, q = int(s["at"] * sr), int(s["to"] * sr)
        s["click_x"] = jump(p) / max(ref_med, 1e-9)
        s["vs_orig"] = float(np.max(e[max(0, p - w) : p + 3 * w]) / (np.max(eo[max(0, q - w) : q + 3 * w]) + 1e-9))
        s["level_db"] = db(np.sqrt(np.mean(m[p : p + beat_s] ** 2))) - db(np.sqrt(np.mean(m[max(0, p - beat_s) : p] ** 2)))
        s["flag"] = bool(s["vs_orig"] > 1.5 or abs(s["level_db"]) > 4.0)
    return ref_med


def load_audio_stereo(src_path: str):
    p = pathlib.Path(src_path)
    try:
        x, sr = sf.read(str(p), always_2d=True, dtype="float64")
    except Exception:
        # Fallback via ffmpeg for mp3/m4a
        raw = subprocess.check_output([ffmpeg(), "-v", "error", "-i", str(p), "-ac", "2", "-ar", "48000", "-f", "f64le", "-acodec", "pcm_f64le", "-"])
        x = np.frombuffer(raw, dtype="float64").reshape((-1, 2)).copy()
        sr = 48000
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    return x[:, :2], sr


def main() -> int:
    configure_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="输入曲目（wav / flac / mp3 / m4a）")
    ap.add_argument("dst", help="输出路径（.wav 或 .mp3）")
    ap.add_argument("--target", type=float, required=True, help="目标总时长（秒）")
    ap.add_argument("--min-loop", type=int, default=16, help="每次往回跳的最少拍数（默认 16 = 4 小节；超长片建议设 160–320）")
    ap.add_argument("--max-reuse", type=int, default=2, help="同一接缝最多复用次数（默认 2）")
    ap.add_argument("--jump-pen", type=float, default=0.3, help="单次跳转惩罚系数（越大跳得越少、每段越长）")
    ap.add_argument("--plan-only", action="store_true", help="仅规划并打印接缝方案，不写音频文件")
    ap.add_argument("--report", default=None, help="可选：保存接缝检查 JSON 报告")
    a = ap.parse_args()

    x, sr = load_audio_stereo(a.src)
    mono, dur = x.mean(axis=1), len(x) / float(sr)
    grid, T, spread, steady = beat_grid(mono, sr)
    n = len(grid)
    print(f"原曲 {dur:.2f}s ({sr}Hz) | 速度 {60.0 / T:.2f} BPM（一拍 {T * 1000:.1f}ms，共 {n} 拍 / {n // 4} 小节，抖动 {spread:.1f}ms）")

    F, L = beat_features(mono, sr, grid)
    blk = [(k, float(np.mean(L[k : k + 16]))) for k in range(0, n, 16)]
    top = max(v for _, v in blk)
    print("每 4 小节相对响度：", "  ".join(f"{grid[k]:.0f}s:{v - top:+.1f}dB" for k, v in blk))

    extra_beats = int(round((a.target - dur) / T / 4.0)) * 4
    if extra_beats <= 0:
        raise SystemExit(f"原曲已有 {dur:.1f}s，不短于目标 {a.target:.1f}s（本脚本仅用于无缝接长）")

    costs, _ = seam_costs(F, L, a.min_loop)
    print(f"候选接缝 {len(costs)} 个，最顺前 5 个：")
    for c, i, j in costs[:5]:
        print(f"  {grid[i]:6.2f}s → {grid[j]:6.2f}s（回跳 {i - j} 拍 / {(i - j) * T:.1f}s） 代价 {c:.2f}")

    res = None
    for e in (extra_beats, extra_beats + 4, extra_beats - 4, extra_beats + 8, extra_beats - 8, extra_beats + 12, extra_beats - 12):
        if e <= 0:
            continue
        res = plan(costs, n, e, jump_pen=a.jump_pen, max_reuse=a.max_reuse)
        if res:
            extra_beats = e
            break
    if not res:
        raise SystemExit("未找到可行接缝方案，请适当调小 --min-loop 或微调 --target")

    path, _ = res
    out_dur = dur + extra_beats * T
    print(f"\n规划完成：净增 {extra_beats} 拍（+{extra_beats * T:.1f}s），输出 {out_dur:.2f}s（目标 {a.target:.1f}s），共跳 {len(path)} 次：")
    pos, t_out, segs = 0.0, 0.0, []
    for i, j, c in path:
        segs.append((t_out, pos, float(grid[i])))
        t_out += float(grid[i]) - pos
        pos = float(grid[j])
    segs.append((t_out, pos, dur))
    for k, (to, a0, a1) in enumerate(segs):
        tail = ""
        if k < len(path):
            i, j, c = path[k]
            tail = f"  ↩ 回跳 {i - j} 拍，代价 {c:.2f}"
        print(f"  成品 {to:6.1f}–{to + a1 - a0:6.1f}s ← 原曲 {a0:6.2f}–{a1:6.2f}s{tail}")
    if a.plan_only:
        return 0

    y, seams = render(x, sr, grid, path)
    check_seams(y, x, sr, seams, T)
    print("\n接缝客观体检：")
    for s in seams:
        flag = "  ← 建议人工复听" if s["flag"] else ""
        print(f"  {s['at']:6.2f}s: {s['from']:.2f}→{s['to']:.2f}s | 微调 {s['shift_ms']:+.1f}ms | 相关 {s['corr']:.2f} | 高频比 {s['vs_orig']:.2f}x | 响度差 {s['level_db']:+.1f}dB{flag}")

    peak = float(np.abs(y).max())
    if peak > 0.999:
        y *= 0.999 / peak
    dst = pathlib.Path(a.dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.suffix.lower() == ".mp3":
        subprocess.run(
            [ffmpeg(), "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-i", "-", "-c:a", "libmp3lame", "-b:a", "320k", str(dst)],
            input=y.astype(np.float32).tobytes(), check=True,
        )
    else:
        sf.write(str(dst), y, sr, subtype="PCM_24")
    print(f"\n已输出 {dst}：{len(y) / sr:.2f}s，峰值 {db(np.abs(y).max()):.1f} dBFS")
    if a.report:
        pathlib.Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(a.report).write_text(
            json.dumps({
                "src": a.src, "dst": str(dst), "duration": len(y) / float(sr),
                "bpm": 60.0 / T, "beat_ms": T * 1000.0, "steady": steady,
                "segments": [{"out": round(to, 2), "src_from": round(a0, 2), "src_to": round(a1, 2)} for to, a0, a1 in segs],
                "seams": seams,
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
