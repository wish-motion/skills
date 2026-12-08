#!/usr/bin/env python3
"""CC0 真乐器宣传片配乐模板（20.00s · 120 BPM · Dadd9 · 悬崖骤停 + 单音回眸闭环）。

声学设计（遵循 references/02-music-design.md 全部法则）：
- 零前奏直接进入 F# -> 高处 E -> A 三音动机，在 4 拍小节内错位循环；
- 同一时刻只留一条在动的旋律线（钢琴主奏，后段同音同拍叠八度加厚，绝不堆杂乱对位）；
- 底层大提琴长音与低音提琴单向推起持续 D 根音，后段融入克制高八度弦乐长音打开亮度；
- 15.75s 最高峰 15ms 干声切断，留高通宽声场空气余韵悬停 1.75s；
- 17.50s 落一声低暗温暖 D2 低音，钢琴轻奏初心三音动机并停在 A，完美接回第 0 秒 F# 循环。

首次运行前需先拉取 CC0 采样：
    python3 scripts/music_engine.py --fetch
运行本模板：
    python3 templates/score_template.py --out bgm/promo_bgm
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import _common as C  # noqa: E402
import music_engine as ME  # noqa: E402


def compose(out_prefix: Path, samples_dir: Path | None = None, bpm: float = 120.0) -> dict:
    bank = ME.InstrumentBank(samples_dir)
    piano = bank.get("piano")
    cello_sus = bank.get("cello_sus")
    violin_sus = bank.get("violin_sus")
    contrabass = bank.get("contrabass")
    vibe = bank.get("vibraphone")

    total_dur = 20.0
    t_drop = 15.75
    t_return = 17.50
    beat = 60.0 / bpm
    s8 = beat / 2.0
    s16 = beat / 4.0

    mix_b = ME.Mix(total_dur, seed=17)
    mix_o = ME.Mix(total_dur, seed=29)

    # Core 3-note polymetric motif: F#4 (66) -> E5 (76) -> A4 (69)
    motif = [66, 76, 69]

    # Build phase: 0.00s -> 15.75s (single active moving line; density steps up progressively)
    t = 0.0
    idx = 0
    while t < t_drop - 0.03:
        prog = t / t_drop
        m = motif[idx % 3]
        accent = (idx % 3 == 0)

        # Density progression: 0-4s quarter notes -> 4-10s eighth notes -> 10-15.75s sixteenth notes
        if t < 4.0:
            step = beat
            vel = 0.42 if accent else 0.30
            dur = 0.48
        elif t < 10.0:
            step = s8
            vel = (0.54 if accent else 0.38) + 0.16 * prog
            dur = 0.34
        else:
            step = s16
            vel = (0.64 if accent else 0.46) + 0.24 * prog
            dur = 0.22

        pan = -0.14 if (idx % 2 == 0) else 0.14
        mix_b.play(piano, t, m, min(0.92, vel), dur=dur, pan=pan, human=0.002)

        # Unison octave doubling on accents only (thickens without cluttering)
        if t >= 6.0 and accent:
            mix_b.play(piano, t, m - 12, min(0.84, vel * 0.85), dur=dur + 0.15, pan=-pan, human=0.003)
        if t >= 10.0 and accent:
            mix_b.play(vibe, t, m + 12, min(0.72, 0.35 + 0.30 * prog), dur=0.45, pan=0.18, human=0.003)

        t += step
        idx += 1

    # Rising sustained D pedal root (pressure swell) + high string shimmer after 10s
    for bar_i in range(1, 8):
        bt = bar_i * 4.0 * beat
        if bt >= t_drop - 0.1:
            break
        dur_bar = min(4.0 * beat + 0.08, t_drop - bt)
        p = bar_i / 7.0
        mix_b.play(cello_sus, bt, 38, 0.22 + 0.68 * p, dur=dur_bar, pan=-0.12, human=0.005)  # D2
        mix_b.play(cello_sus, bt, 45, 0.18 + 0.58 * p, dur=dur_bar, pan=0.12, human=0.005)   # A2
        if bar_i >= 2:
            mix_b.play(contrabass, bt, 38, 0.35 + 0.55 * p, dur=0.8, pan=0.0, human=0.003)
        if bar_i >= 5:
            # High Dmaj9 brightness opening (A5, E6)
            mix_b.play(violin_sus, bt, 81, 0.28 + 0.55 * ((bar_i - 4) / 3.0), dur=dur_bar, pan=-0.22, human=0.006)
            mix_b.play(violin_sus, bt, 88, 0.22 + 0.52 * ((bar_i - 4) / 3.0), dur=dur_bar, pan=0.22, human=0.006)

    # Outro return at t_return (17.50s): warm low D root + intimate 3-note motif ending on A -> loops cleanly to F#
    mix_o.play(cello_sus, t_return, 38, 0.62, dur=2.2, pan=0.0, human=0.002)
    mix_o.play(piano, t_return, 38, 0.48, dur=2.1, pan=0.0, human=0.002)
    for k, m in enumerate(motif):
        mix_o.play(piano, t_return + 0.12 + k * beat * 1.15, m, 0.42 - k * 0.04, dur=0.9, pan=-0.08 + k * 0.08, human=0.003)

    # Matching 23-shot accelerating cut grid
    cut_points = [
        0.000, 1.000, 2.000, 3.000, 4.000, 4.750, 5.500, 6.250, 7.125,
        8.000, 8.750, 9.500, 10.125, 10.750, 11.375, 12.000, 12.750,
        13.500, 14.125, 14.625, 15.000, 15.375, 15.750,
    ]
    return ME.render_balanced_drop(
        mix_b, mix_o, total_dur=total_dur, t_drop=t_drop, t_return=t_return,
        out_prefix=out_prefix, bpm=bpm, cut_points=cut_points,
    )


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="渲染 20s CC0 真乐器宣传片示范配乐。")
    ap.add_argument("--out", default="bgm/promo_bgm", help="输出前缀（生成 .wav / .mp3 / .meta.json）")
    ap.add_argument("--samples-dir", default=None, help="CC0 采样库目录（默认 <skill>/samples）")
    ap.add_argument("--bpm", type=float, default=120.0)
    args = ap.parse_args()

    meta = compose(Path(args.out), Path(args.samples_dir) if args.samples_dir else None, bpm=args.bpm)
    print("配乐渲染完成：", json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
