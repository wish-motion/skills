#!/usr/bin/env python3
"""实测校准过的 40+ 件公共领域（CC0）真乐器登记表。

用法：
    python3 tools/instruments.py   # 列出全部已登记乐器的采样数、音域、力度层与校准参数
    可通过环境变量 REAL_MUSIC_SAMPLES 指定自定义采样目录（默认 <skill>/samples）。

校准说明：
- octave_fix：文件名音名与实际音高的半音差（VSCO-2-CE 全部与 VCSL 多数键盘/打击乐为 +12，竖琴为 0）；
- attack_db：切开头阈值（敲击/拨奏 -20dB；长音 -40dB；长笛气声 -24dB）；
- nudge：切口后仍偏晚时的起音提前补偿（秒，负数表示提前）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from sampler import NOTE, Inst, configure_stdio

SAMPLES = Path(os.environ.get("REAL_MUSIC_SAMPLES") or (Path(__file__).resolve().parent.parent / "samples"))
VCSL, VSCO = SAMPLES / "VCSL", SAMPLES / "VSCO-2-CE"
STRUCK = "Idiophones/Struck Idiophones"

# 八音盒（BigSoundBank 1865–1879，CC0）：(编号, 实测 MIDI, 实测音分偏差)，降 A 大调音阶 G#4–G#6
MUSICBOX = [
    (1865, 68, 2), (1866, 70, 3), (1867, 72, 1), (1868, 73, 7), (1869, 75, -5),
    (1870, 77, -9), (1871, 79, 9), (1872, 80, 3), (1873, 82, 6), (1874, 84, 12),
    (1875, 85, 8), (1876, 87, 4), (1877, 89, 5), (1878, 91, 12), (1879, 92, 19),
]

# 有音高乐器：(文件夹, 通配符, 力度层正则, 力度层从轻到响, octave_fix, 其他参数)
PITCHED = {
    "钟琴": (VCSL / STRUCK / "Glockenspiel", "*.wav", r"glock_(soft|medium|loud)_", ["soft", "medium", "loud"], 12, {}),
    "马林巴": (VCSL / STRUCK / "Marimba", "Marimba_hit_Outrigger_*.wav", r"_(soft|med|loud)_", ["soft", "med", "loud"], 12, {}),
    "颤音琴": (VCSL / STRUCK / "Vibraphone/Soft Mallets", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {}),
    "木琴": (VCSL / STRUCK / "Xylophone/Hard Mallets", "Xylo_Hard_*.wav", r"_(pp|ff)_", ["pp", "ff"], 12, {}),
    "竖琴": (VCSL / "Chordophones/Composite Chordophones/Concert Harp", "KSHarp_*.wav", r"_(p|mf|f)\d", ["p", "mf", "f"], 0, {"nudge": -0.01}),
    "钢琴": (VCSL / "Chordophones/Zithers/Grand Piano, Kawai/Sustains", "*.wav", r"_(v\d)_", ["v1", "v2", "v3", "v4"], 12, {"release": 0.35}),
    "小提琴拨奏": (VSCO / "Strings/Violin Section/Pizz", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {}),
    "中提琴拨奏": (VSCO / "Strings/Viola Section/pizz", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {}),
    "大提琴拨奏": (VSCO / "Strings/Cello Section/pizzT", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {}),
    "低音提琴": (VSCO / "Strings/Solo Contrabass/Pizz", "*.wav", r"_(v\d)_", ["v1", "v3"], 12, {}),
    "弦乐长音": (VSCO / "Strings/Violin Section/susVib", "*.wav", r"_(v\d)\.wav", ["v1", "v2"], 12, {"release": 0.5, "attack_db": -40}),
    "大提琴长音": (VSCO / "Strings/Cello Section/susvib", "*.wav", r"_(v\d)_", ["v1", "v3"], 12, {"release": 0.5, "attack_db": -40, "nudge": -0.006}),
    "小提琴跳弓": (VSCO / "Strings/Violin Section/Spic", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {"release": 0.1, "nudge": -0.003}),
    "大提琴跳弓": (VSCO / "Strings/Cello Section/spic", "*.wav", r"_(v\d)_", ["v1", "v2"], 12, {"release": 0.1, "nudge": -0.003}),
    "长笛": (VSCO / "Woodwinds/Flute/susNV", "*.wav", r"_(v\d)_", ["v1", "v3"], 12, {"release": 0.25, "attack_db": -24, "nudge": -0.02}),
    "长笛断奏": (VSCO / "Woodwinds/Flute/stac", "*.wav", r"_(v\d)_", ["v1", "v2", "v3"], 12, {}),
    "小号": (VSCO / "Brass/Trumpet/stac", "*.wav", r"_(v\d)_", ["v1", "v2", "v3"], 12, {"nudge": -0.003}),
    "小号长音": (VSCO / "Brass/Trumpet/sus", "*.wav", r"_(v\d)_", ["v1", "v3"], 12, {"release": 0.3, "attack_db": -40, "nudge": -0.006, "track": "小号"}),
    "圆号": (VSCO / "Brass/F Horn/sus", "*.wav", r"_(v\d)_", ["v1", "v2", "v3", "v4"], 12, {"release": 0.4, "attack_db": -40, "nudge": -0.004}),
    "圆号断奏": (VSCO / "Brass/F Horn/stac", "*.wav", r"_(v\d)_", ["v1", "v2", "v3"], 12, {"nudge": -0.003}),
    "长号断奏": (VSCO / "Brass/Tenor Trombone/stac", "*.wav", r"_(v\d)_", ["v1", "v2", "v3", "v4"], 12, {}),
}

# 打击乐器（无固定音高，统一挂 MIDI 60）
PERC = {
    "卡洪低音": (VCSL / STRUCK / "Cajon", "Cajon_hit2_*.wav", r"_(pp|mp|f)_", ["pp", "mp", "f"], {}),
    "卡洪清音": (VCSL / STRUCK / "Cajon", "Cajon_hit1_*.wav", r"_(mp|f|fff)_", ["mp", "f", "fff"], {}),
    "大鼓": (VCSL / "Membranophones/Struck Membranophones/Bass Drum 1", "*.wav", r"_(v\d)_", ["v2", "v3", "v5", "v7"], {}),
    "军鼓": (VCSL / "Membranophones/Struck Membranophones/Snare Drum, Modern 1", "Snare2_HitSN_*.wav", r"_(v\d)_", ["v3", "v5", "v6", "v7", "v9"], {}),
    "拍手": (VCSL / STRUCK / "Claps", "Clap_rr*.wav", None, [None], {}),
    "沙锤↓": (VCSL / STRUCK / "Shaker, Small", "Mid_ShakerHighFaster_Down_*.wav", None, [None], {"track": "沙锤"}),
    "沙锤↑": (VCSL / STRUCK / "Shaker, Small", "Mid_ShakerHighFaster_Up_*.wav", None, [None], {"track": "沙锤"}),
    "铃鼓": (VCSL / STRUCK / "Tambourine 1", "Tamb1_Hit_*.wav", r"_(v\d)_", ["v1", "v2"], {}),
    "铃鼓滚奏": (VCSL / STRUCK / "Tambourine 1", "Tamb1_Roll_v2_*.wav", None, [None], {"track": "铃鼓"}),
    "三角铁": (VCSL / STRUCK / "Triangles", "Triangle1_Hit_v*.wav", r"_(v\d)_", ["v1", "v2"], {}),
    "对镲": (VCSL / STRUCK / "Clash Cymbals 1", "cymbal_crash1_*.wav", r"crash1_(pp|mp|mf|ff)\d", ["pp", "mp", "mf", "ff"], {}),
    "吊镲": (VCSL / STRUCK / "Suspended Cymbal 1", "susCymb1_hit_*1.wav", r"_hit_(pp|mp|f|fff)1\.", ["pp", "mp", "f", "fff"], {}),
    "梆子": (VCSL / STRUCK / "Woodblock", "wood_click_*.wav", r"wood_click_(pp|mp|f|ff)[_.]", ["pp", "mp", "f", "ff"], {}),
    "木鱼高": (VCSL / STRUCK / "Slit Drum", "LogDrumHi_MedM_*.wav", r"_(v\d)_", ["v1", "v2", "v3"], {"track": "木鱼"}),
    "木鱼低": (VCSL / STRUCK / "Slit Drum", "LogDrumLo_MedM_*.wav", r"_(v\d)_", ["v1", "v2", "v3"], {"track": "木鱼"}),
    "锣": (VCSL / STRUCK / "Gong 1", "gong_[fmp]*.wav", r"gong_(p|mf|f|fff)\.wav", ["p", "mf", "f", "fff"], {}),
    "康加高": (VCSL / "Membranophones/Struck Membranophones/Conga", "Quinto_HitN_*.wav", r"_(v\d)_", ["v1", "v2", "v3"], {"track": "康加"}),
    "康加": (VCSL / "Membranophones/Struck Membranophones/Conga", "Conga_HitN_*.wav", r"_(v\d)_", ["v1", "v2", "v3"], {"track": "康加"}),
    "康加低": (VCSL / "Membranophones/Struck Membranophones/Conga", "Tumba_HitN_*.wav", r"_(v\d)_", ["v1", "v2", "v3", "v4"], {"track": "康加"}),
    "邦戈高": (VCSL / "Membranophones/Struck Membranophones/Bongos", "BongoH_Hit1_*.wav", r"_(v\d)_", ["v1", "v2", "v3"], {"track": "邦戈", "nudge": -0.003}),
    "邦戈低": (VCSL / "Membranophones/Struck Membranophones/Bongos", "BongoL_Hit1_*.wav", r"_(v\d)_", ["v1", "v2", "v3"], {"track": "邦戈", "nudge": -0.003}),
    "邦戈闷": (VCSL / "Membranophones/Struck Membranophones/Bongos", "BongoH_HitMuted1_*.wav", r"_(v\d)_", ["v1", "v2", "v3"], {"track": "邦戈"}),
    "风铃": (VCSL / STRUCK / "Mark Trees/Legacy", "windchimes_asc1.wav", None, [None], {}),
}

# English aliases so prompts in English or Chinese work seamlessly
ALIASES = {
    "musicbox": "八音盒", "glockenspiel": "钟琴", "marimba": "马林巴", "vibraphone": "颤音琴",
    "xylophone": "木琴", "harp": "竖琴", "piano": "钢琴",
    "violin_pizz": "小提琴拨奏", "viola_pizz": "中提琴拨奏", "cello_pizz": "大提琴拨奏",
    "contrabass": "低音提琴", "violin_sus": "弦乐长音", "cello_sus": "大提琴长音",
    "violin_spic": "小提琴跳弓", "cello_spic": "大提琴跳弓",
    "flute": "长笛", "flute_stac": "长笛断奏",
    "trumpet": "小号", "trumpet_sus": "小号长音", "horn": "圆号", "horn_stac": "圆号断奏", "trombone": "长号断奏",
    "cajon_bass": "卡洪低音", "cajon_slap": "卡洪清音", "bass_drum": "大鼓", "snare": "军鼓",
    "clap": "拍手", "shaker_down": "沙锤↓", "shaker_up": "沙锤↑", "tambourine": "铃鼓",
    "triangle": "三角铁", "crash": "对镲", "cymbal": "吊镲", "woodblock": "梆子", "gong": "锣", "windchimes": "风铃",
}

_made: dict[str, Inst] = {}


def resolve_name(name: str) -> str:
    return ALIASES.get(name.lower(), name)


def get(name: str) -> Inst:
    cn = resolve_name(name)
    if cn not in _made:
        if cn == "八音盒":
            mb_dir = SAMPLES / "musicbox"
            regions = [(m, "n", str(mb_dir / f"{i}.flac"), c) for i, m, c in MUSICBOX if (mb_dir / f"{i}.flac").exists()]
            if not regions:
                raise SystemExit(f"八音盒采样不存在（{mb_dir}），请先运行 python3 tools/fetch.py 下载")
            _made[cn] = Inst(cn, regions, ["n"], release=0.1)
        elif cn in PITCHED:
            folder, pattern, layer_re, layers, fix, kw = PITCHED[cn]
            _made[cn] = Inst.from_glob(cn, folder, pattern, layer_re, layers, fix, **kw)
        elif cn in PERC:
            folder, pattern, layer_re, layers, kw = PERC[cn]
            _made[cn] = Inst.perc(cn, folder, pattern, layer_re, layers, **kw)
        else:
            raise KeyError(f"未登记乐器「{name}」，可选：{'、'.join(names())}")
    return _made[cn]


def names() -> list[str]:
    return ["八音盒", *PITCHED, *PERC]


def folders() -> dict[str, list[str]]:
    """供 fetch.py 稀疏检出使用：返回每个 GitHub 仓库所需的相对目录列表。"""
    out: dict[str, set[str]] = {}
    for spec in [*PITCHED.values(), *PERC.values()]:
        folder = Path(spec[0])
        lib = folder.relative_to(SAMPLES).parts[0]
        out.setdefault(lib, set()).add(folder.relative_to(SAMPLES / lib).as_posix())
    return {k: sorted(v) for k, v in out.items()}


if __name__ == "__main__":
    configure_stdio()
    pc = {v: k for k, v in NOTE.items() if len(k) == 1 or "#" in k}
    nm = lambda m: f"{pc[m % 12]}{m // 12 - 1}"
    for n in names():
        try:
            inst = get(n)
            rng = f"{nm(inst.keys[0])}–{nm(inst.keys[-1])}" if n not in PERC else "（打击乐）"
            files = sum(len(v) for v in inst.by.values())
            print(f"{n:8s} {files:4d} 条录音  {rng:10s}  力度层 {'/'.join(l for l in inst.layers if l) or '—':16s}  切开头 {inst.attack_db}dB  提前 {max(0.0, -inst.nudge)*1000:.0f}ms")
        except SystemExit:
            print(f"{n:8s} [未下载采样，请先运行 tools/fetch.py]")
