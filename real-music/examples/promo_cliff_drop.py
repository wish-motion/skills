#!/usr/bin/env python3
"""20 秒高节奏宣传片骤停配乐示范（120 BPM · Dadd9 · 悬崖骤停 + 宽声场空气留白 + 柔和闭环）：

声学要点：
- 零前奏直接进入 F#4 -> E5 -> A4 三音动机，套在 4 拍小节内形成跨拍错位律动；
- 同一时刻只留一条在动的线（钢琴主奏，后段同音同拍叠八度加厚，不堆杂乱对位）；
- 底层大提琴长音与低音提琴单向推起持续 D 根音，后段融入克制高八度弦乐长音打开亮度；
- 15.75s 最高峰干声切断，留高通厅堂空气余韵悬停 1.75s；17.50s 温暖 D 低音与初心动机回归并无缝接回第 0 秒。

用法：
    python3 examples/promo_cliff_drop.py out/promo_drop
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from mixdown import finish_promo_drop  # noqa: E402
from patterns import Song  # noqa: E402
from sampler import Mix, configure_stdio  # noqa: E402


def build(out_prefix: str, bpm: float = 120.0) -> dict:
    total_dur = 20.0
    t_drop = 15.75
    t_return = 17.50

    mix_b = Mix(total_dur, seed=17)
    mix_o = Mix(total_dur, seed=29)
    sb = Song(mix_b, bpm=bpm, start=0.0)
    so = Song(mix_o, bpm=bpm, start=0.0)

    motif = [66, 76, 69]  # F#4 -> E5 -> A4
    t, idx = 0.0, 0
    while t < t_drop - 0.03:
        prog = t / t_drop
        m = motif[idx % 3]
        acc = (idx % 3 == 0)
        if t < 4.0:
            step, vel, dur = sb.q, (0.44 if acc else 0.30), 0.48
        elif t < 10.0:
            step, vel, dur = sb.e8, (0.54 if acc else 0.38) + 0.16 * prog, 0.34
        else:
            step, vel, dur = sb.s16, (0.64 if acc else 0.46) + 0.24 * prog, 0.22

        pan = -0.14 if idx % 2 == 0 else 0.14
        sb.play("钢琴", t, m, min(0.92, vel), dur=dur, pan=pan, human=0.002)
        if t >= 6.0 and acc:
            sb.play("钢琴", t, m - 12, min(0.84, vel * 0.85), dur=dur + 0.15, pan=-pan, human=0.003)
        if t >= 10.0 and acc:
            sb.play("颤音琴", t, m + 12, min(0.72, 0.35 + 0.30 * prog), dur=0.45, pan=0.18, human=0.003)
        t += step
        idx += 1

    # 持续 D 根音暗推 + 后段高八度弦乐长音打开亮度
    for b in range(1, 8):
        bt = sb.bar(b)
        if bt >= t_drop - 0.1:
            break
        d_bar = min(sb.beats * sb.q + 0.08, t_drop - bt)
        p = b / 7.0
        sb.play("大提琴长音", bt, 38, 0.22 + 0.68 * p, dur=d_bar, pan=-0.12, human=0.005)
        sb.play("大提琴长音", bt, 45, 0.18 + 0.58 * p, dur=d_bar, pan=0.12, human=0.005)
        if b >= 2:
            sb.play("低音提琴", bt, 38, 0.35 + 0.55 * p, dur=0.8, pan=0.0, human=0.003)
        if b >= 5:
            sb.play("弦乐长音", bt, 81, 0.28 + 0.55 * ((b - 4) / 3.0), dur=d_bar, pan=-0.22, human=0.006)
            sb.play("弦乐长音", bt, 88, 0.22 + 0.52 * ((b - 4) / 3.0), dur=d_bar, pan=0.22, human=0.006)

    # 17.50s 温暖 D 低音落地 + 初心三音动机回眸
    so.play("大提琴长音", t_return, 38, 0.62, dur=2.2, pan=0.0, human=0.002)
    so.play("钢琴", t_return, 38, 0.48, dur=2.1, pan=0.0, human=0.002)
    for k, m in enumerate(motif):
        so.play("钢琴", t_return + 0.12 + k * so.q * 1.15, m, 0.42 - k * 0.04, dur=0.9, pan=-0.08 + k * 0.08, human=0.003)

    cuts = [
        0.000, 1.000, 2.000, 3.000, 4.000, 4.750, 5.500, 6.250, 7.125,
        8.000, 8.750, 9.500, 10.125, 10.750, 11.375, 12.000, 12.750,
        13.500, 14.125, 14.625, 15.000, 15.375, 15.750,
    ]
    return finish_promo_drop(mix_b, mix_o, total_dur=total_dur, t_drop=t_drop, t_return=t_return, out=out_prefix, bpm=bpm, cut_points=cuts)


def main() -> int:
    configure_stdio()
    ap = argparse.ArgumentParser(description="渲染 20 秒高节奏宣传片骤停示范配乐。")
    ap.add_argument("out", nargs="?", default="out/promo_drop", help="输出前缀（不含扩展名）")
    ap.add_argument("--bpm", type=float, default=120.0)
    args = ap.parse_args()
    info = build(args.out, bpm=args.bpm)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
