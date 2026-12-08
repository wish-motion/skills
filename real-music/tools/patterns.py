"""常用原声伴奏型库：按「第几小节 + 和弦」编写乐谱，时间自动跟随 Song 的速度走。

和弦用三元组 (根音, 三音, 五音) 表达（C3–C4 一带，如 C 大三和弦 (48, 52, 55)），tr 为整体半音移调。
支持中文乐器名与英文别名（见 instruments.py）。
"""
from __future__ import annotations

import instruments as I


class Song:
    """bar(b)：第 b 小节起点秒数；q / e8 / s16：四分 / 八分 / 十六分音符秒数。notes 记录主旋律供 checks.py melody 校验。"""

    def __init__(self, mix, bpm: float = 120.0, start: float = 0.0, beats: int = 4):
        self.mix, self.bpm, self.start, self.beats = mix, bpm, start, beats
        self.q = 60.0 / bpm
        self.e8, self.s16 = self.q / 2.0, self.q / 4.0
        self.notes: list[tuple[float, int]] = []

    def bar(self, b: int) -> float:
        return self.start + b * self.beats * self.q

    def play(self, inst, t: float, midi: int, vel: float = 0.7, **kw):
        if isinstance(inst, str):
            inst = I.get(inst)
        self.mix.play(inst, t, midi, vel, **kw)


def accent(slot: int) -> float:
    return 0.08 if slot in (0, 2) else -0.06 if slot in (1, 4) else 0.0


def melody(song: Song, b: int, notes, inst="八音盒", tr=0, oct=0, vel=0.72, legato=None, pan=-0.05, gain=1.0, lead=True):
    """notes: [(第几个八分, MIDI, 持续几个八分)]。legato 用于长音乐器截断音长；lead=True 计入主旋律核验表。"""
    for s, m, ln in notes:
        t = song.bar(b) + s * song.e8
        song.play(inst, t, m + tr + oct, vel + accent(s), dur=ln * song.e8 * legato if legato else None, gain=gain, pan=pan, human=0.004)
        if lead:
            song.notes.append((round(t, 4), m + tr + oct))


def harp_arp(song: Song, b: int, triad, tr=0, vel=0.4, gain=1.0, top=None, inst="竖琴", pan=0.3):
    """八分音符分解和弦。top 用于压低音区避免盖住主旋律。"""
    r, t3, f5 = triad
    for i, m in enumerate((r, f5, r + 12, t3 + 12, f5 + 12, t3 + 12, r + 12, f5)):
        m += 12 + tr
        if top is not None and m > top:
            m -= 12
        song.play(inst, song.bar(b) + i * song.e8, m, vel - (0.08 if i % 2 else 0.0), gain=gain, pan=pan)


def piano_comp(song: Song, b: int, voicing, tr=0, vel=0.35, inst="钢琴"):
    """切分柱式伴奏（第 1 拍与第 2 拍后半各按一下），根音交给低音乐器。"""
    for s, v, d in ((0, vel, 1.8), (3, vel * 0.8, 2.2)):
        for j, m in enumerate(voicing):
            song.play(inst, song.bar(b) + s * song.e8 + j * 0.006, m + tr, v, dur=d * song.q, pan=-0.2 + j * 0.1, human=0.004)


def bass_line(song: Song, b: int, root: int, tr=0, vel=0.6, busy=False, inst="低音提琴"):
    r = root + tr
    pat = ((0, r - 12, 0.9), (3, r + 7, 0.6), (4, r, 0.8), (6, r + 12, 0.6), (7, r + 7, 0.5)) if busy else ((0, r - 12, 0.9), (4, r + 7, 0.7))
    for s, m, a in pat:
        song.play(inst, song.bar(b) + s * song.e8, m, vel * a + 0.2)


def pizz_bounce(song: Song, b: int, triad, tr=0, vel=0.55):
    """弦乐拨奏律动：中提琴在正拍，小提琴在反拍。"""
    r, t3, f5 = triad
    lo, hi = (t3 + 12, f5 + 12), (r + 24, t3 + 24, f5 + 12)
    for i in range(8):
        if i % 2 == 0:
            song.play("中提琴拨奏", song.bar(b) + i * song.e8, lo[(i // 2) % 2] + tr, vel, pan=-0.3)
        else:
            for m in hi:
                song.play("小提琴拨奏", song.bar(b) + i * song.e8, m + tr, vel * 0.85, pan=0.3, human=0.003)


def string_pad(song: Song, b: int, triad, tr=0, vel=0.35, dur=None, inst="弦乐长音", low=55):
    """长音弦乐铺底；低于 low（G3 = 55）的音自动升八度防浑浊。"""
    r, t3, f5 = triad
    for m in (r + 12, t3 + 12, f5 + 12):
        m += tr
        song.play(inst, song.bar(b), m if m >= low else m + 12, vel, dur=dur or song.beats * song.q, human=0.01)


def answer(song: Song, b: int, notes, tr=0, vel=0.5, start=5, inst="马林巴", pan=0.35):
    """在主旋律拖长音的空拍用马林巴等音色接一句对答。"""
    for i, m in enumerate(notes):
        song.play(inst, song.bar(b) + (start + i) * song.e8, m + tr, vel - i * 0.05, pan=pan)


def drums(song: Song, b: int, kick_v=0.5, slap_v=0.45, clap_v=0.0, shaker_v=0.35, tamb_v=0.0, ghost=False):
    """原声不插电打击组：卡洪低音（1/3 拍）+ 卡洪清音/拍手/铃鼓（2/4 拍）+ 十六分上下交替沙锤。"""
    bar, e8 = song.bar(b), song.e8
    for s in (0, 4) + ((7,) if ghost else ()):
        song.play("卡洪低音", bar + s * e8, 60, kick_v * (0.7 if s == 7 else 1.0), human=0.003)
    for s in (2, 6):
        if slap_v:
            song.play("卡洪清音", bar + s * e8, 60, slap_v, human=0.003)
        if clap_v:
            song.play("拍手", bar + s * e8 + 0.004, 60, clap_v, human=0.004, pan=0.1)
        if tamb_v:
            song.play("铃鼓", bar + s * e8 + 0.008, 60, tamb_v, human=0.004, pan=0.35)
    if shaker_v:
        for i in range(16):
            v = shaker_v * (1.0 if i % 4 == 2 else 0.7 if i % 2 == 0 else 0.5)
            song.play("沙锤↓" if i % 2 == 0 else "沙锤↑", bar + i * song.s16, 60, v, human=0.004, pan=-0.35)
