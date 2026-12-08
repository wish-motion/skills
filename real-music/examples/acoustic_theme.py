#!/usr/bin/env python3
"""原创温暖原声主题示范曲（32 秒 · 120 BPM · F 大调）：
结构：前奏（2 小节）→ 主题 A（4 小节，钢琴+竖琴）→ 加编制 B（4 小节，拨奏弦乐+低音提琴+轻卡洪）→ 副歌 C（4 小节，钟琴叠八度+马林巴对答+全组）→ 尾声（2 小节）。

用法：
    python3 examples/acoustic_theme.py out/acoustic_demo [--stems]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from mixdown import finish  # noqa: E402
from patterns import Song, answer, bass_line, drums, harp_arp, melody, piano_comp, pizz_bounce, string_pad  # noqa: E402
from sampler import Mix, configure_stdio  # noqa: E402


def build(out_prefix: str, stems: bool = False) -> dict:
    mix = Mix(36.0, seed=11)
    song = Song(mix, bpm=120.0, start=0.25)

    # F - C - Dm - Bb 和声进行
    chords = [
        ((53, 57, 60), 53, (57, 60, 64)),  # F
        ((48, 52, 55), 48, (52, 55, 59)),  # C
        ((50, 53, 57), 50, (53, 57, 60)),  # Dm
        ((46, 50, 53), 46, (50, 53, 57)),  # Bb
    ]

    # 4 小节温暖好哼的主旋律（F5 / A5 音区）
    theme_bars = [
        [(0, 69, 2), (2, 72, 2), (4, 74, 3), (7, 72, 1)],
        [(0, 72, 2), (2, 69, 2), (4, 67, 4)],
        [(0, 65, 2), (2, 69, 2), (4, 72, 2), (6, 74, 2)],
        [(0, 72, 3), (3, 69, 1), (4, 67, 4)],
    ]

    # 1. 前奏（Bar 0-1）：干净竖琴分解 + 钢琴呼吸
    for b in range(2):
        triad, root, voicing = chords[b % 4]
        harp_arp(song, b, triad, vel=0.38, top=68)
        piano_comp(song, b, voicing, vel=0.28)

    # 2. 主题 A（Bar 2-5）：钢琴主旋律 + 竖琴 + 轻低音
    for i in range(4):
        b = 2 + i
        triad, root, voicing = chords[i]
        melody(song, b, theme_bars[i], inst="钢琴", vel=0.72, legato=0.95)
        harp_arp(song, b, triad, vel=0.36, top=64)
        bass_line(song, b, root, vel=0.50, busy=False)

    # 3. 加编制 B（Bar 6-9）：加入拨奏弦乐 + 卡洪原声律动
    for i in range(4):
        b = 6 + i
        triad, root, voicing = chords[i]
        melody(song, b, theme_bars[i], inst="钢琴", vel=0.78, legato=0.95)
        pizz_bounce(song, b, triad, vel=0.52)
        bass_line(song, b, root, vel=0.60, busy=False)
        drums(song, b, kick_v=0.45, slap_v=0.40, shaker_v=0.30)

    # 4. 副歌 C（Bar 10-13）：钟琴高八度叠唱 + 暖弦乐长音 + 马林巴对答 + 活跃贝斯与鼓组
    for i in range(4):
        b = 10 + i
        triad, root, voicing = chords[i]
        melody(song, b, theme_bars[i], inst="钢琴", vel=0.84, legato=0.95)
        melody(song, b, theme_bars[i], inst="钟琴", oct=12, vel=0.48, lead=False)
        harp_arp(song, b, triad, vel=0.42, top=64)
        string_pad(song, b, triad, vel=0.38)
        bass_line(song, b, root, vel=0.72, busy=True)
        drums(song, b, kick_v=0.58, slap_v=0.52, clap_v=0.32, shaker_v=0.38, tamb_v=0.28, ghost=(i % 2 == 1))
        if i in (1, 3):
            answer(song, b, [72, 74, 77], vel=0.46, start=5)

    # 5. 温柔收尾（Bar 14-15）
    triad, root, _ = chords[0]
    harp_arp(song, 14, triad, vel=0.35, top=68)
    song.play("低音提琴", song.bar(14), root - 12, 0.55)
    for j, m in enumerate((53, 60, 65, 69, 77)):
        song.play("竖琴", song.bar(15) + j * 0.045, m, 0.45)
    song.play("钟琴", song.bar(15) + 0.25, 89, 0.35)

    return finish(
        mix,
        out_prefix,
        lufs=-15.0,
        stems=stems,
        notes=song.notes,
        targets={"钢琴": 0.0, "竖琴": -10.5, "小提琴拨奏": -11.5, "中提琴拨奏": -12.5, "钟琴": -9.5},
    )


def main() -> int:
    configure_stdio()
    ap = argparse.ArgumentParser(description="渲染 32 秒原创温暖原声主题示范曲。")
    ap.add_argument("out", nargs="?", default="out/acoustic_theme", help="输出前缀（不含扩展名）")
    ap.add_argument("--stems", action="store_true", help="同时导出各乐器分轨 WAV")
    args = ap.parse_args()
    info = build(args.out, stems=args.stems)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
