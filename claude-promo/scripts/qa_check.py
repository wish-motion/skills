#!/usr/bin/env python3
"""成片自动化客观验收工具（解决 Agent 无法肉眼看视频、听声音的盲区）。

检查四项硬指标：
1. 首尾无缝循环 PSNR（对比第 0 帧与最末帧，合格参考 ≥ 38 dB）；
2. 高潮骤停声学落差与整片响度（高潮前 1.5s RMS vs 骤停留白窗 RMS，合格参考落差 ≥ 15 dB；响度约 -14 ± 2 LUFS）；
3. 镜头内静帧体检（检测是否有本该全动态的镜头完全静止不动）；
4. 可选同心圆旋转方向光流体检（`--check-spin`）：测出每个旋转镜头是顺时针 CW 还是逆时针 CCW，
   自动给出需要加入 `hflip_shots` 的镜头 ID 建议；
5. 自动导出逐切点 4×4 可视化核验接触表。

用法：
    python3 scripts/qa_check.py output.mp4 --project project.json --sheet qa_report.jpg [--check-spin]
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402


def extract_frame(video: Path, time_s: float, w: int = 960, h: int = 540) -> np.ndarray:
    ff = C.find_ffmpeg()
    cmd = [
        ff, "-hide_banner", "-loglevel", "error",
        "-ss", f"{max(0.0, time_s):.4f}", "-i", str(video),
        "-frames:v", "1", "-vf", f"scale={w}:{h}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    if len(raw) < w * h * 3:
        raise RuntimeError(f"无法抽取 {time_s:.3f}s 画面")
    return np.frombuffer(raw[: w * h * 3], dtype=np.uint8).reshape((h, w, 3)).copy()


def extract_last_frame(video: Path, w: int = 960, h: int = 540) -> np.ndarray:
    """Reliably extract the exact final decoded video frame regardless of FPS (24/30/60)."""
    ff = C.find_ffmpeg()
    cmd = [
        ff, "-hide_banner", "-loglevel", "error",
        "-sseof", "-0.25", "-i", str(video),
        "-vf", f"scale={w}:{h}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    fb = w * h * 3
    got = len(raw) // fb
    if got == 0:
        raise RuntimeError("无法抽取视频最末帧")
    return np.frombuffer(raw[(got - 1) * fb : got * fb], dtype=np.uint8).reshape((h, w, 3)).copy()


def psnr_rgb(a: np.ndarray, b: np.ndarray) -> float:
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    if mse < 1e-10:
        return 99.9
    return 10.0 * math.log10((255.0 ** 2) / mse)


def extract_audio_stereo(video: Path, sr: int = 48000) -> np.ndarray | None:
    ff = C.find_ffmpeg()
    cmd = [
        ff, "-hide_banner", "-loglevel", "error",
        "-i", str(video), "-vn", "-ac", "2", "-ar", str(sr),
        "-f", "f32le", "-acodec", "pcm_f32le", "-",
    ]
    try:
        raw = subprocess.check_output(cmd)
    except subprocess.CalledProcessError:
        return None
    if not raw:
        return None
    return np.frombuffer(raw, dtype=np.float32).reshape((-1, 2))


def measure_spin_direction(video: Path, t0: float, t1: float) -> float:
    """Estimate angular velocity sign around center using optical flow (+ = CW, - = CCW)."""
    dur = t1 - t0
    if dur < 0.12:
        return 0.0
    f_a = cv2.cvtColor(extract_frame(video, t0 + dur * 0.25, 480, 270), cv2.COLOR_RGB2GRAY)
    f_b = cv2.cvtColor(extract_frame(video, t0 + dur * 0.65, 480, 270), cv2.COLOR_RGB2GRAY)
    flow = cv2.calcOpticalFlowFarneback(f_a, f_b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    h, w = f_a.shape
    cy, cx = h / 2.0, w / 2.0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rx, ry = xx - cx, yy - cy
    rr = np.sqrt(rx * rx + ry * ry) + 1e-6
    mask = (rr > 35.0) & (rr < 120.0)
    # Tangential CW unit vector in top-down screen coords: (-ry/r, rx/r)
    # Wait: in top-down (x right, y down), CW at top (0, -r) moves right (+1, 0) => (-ry/r, +rx/r)
    tx, ty = -ry / rr, rx / rr
    tang = flow[:, :, 0] * tx + flow[:, :, 1] * ty
    mag = np.sqrt(flow[:, :, 0] ** 2 + flow[:, :, 1] ** 2) + 1e-6
    strong = mask & (mag > 0.35)
    if strong.sum() < 40:
        return 0.0
    return float(np.mean(tang[strong] / mag[strong]))


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="圆弧 / 同心圆宣传片成片客观 QA 体检。")
    ap.add_argument("video", help="待体检 MP4 文件")
    ap.add_argument("--project", default=None, help="可选：对应 project.json（用于按镜抽查与骤停窗口对齐）")
    ap.add_argument("--drop", type=float, default=None, help="手动指定骤停时刻（秒）")
    ap.add_argument("--return-time", type=float, default=None, help="手动指定回归时刻（秒）")
    ap.add_argument("--sheet", default="qa_sheet.jpg", help="输出接触表路径")
    ap.add_argument("--check-spin", action="store_true", help="用光流检测各镜头旋向（同心圆模式排查逆时针）")
    args = ap.parse_args()

    vid = Path(args.video)
    if not vid.exists():
        raise FileNotFoundError(f"找不到视频：{vid}")

    fp = C.find_ffprobe()
    probe = json.loads(subprocess.check_output([
        fp, "-v", "error", "-show_entries", "format=duration,size",
        "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt",
        "-of", "json", str(vid),
    ], text=True))
    dur = float(probe["format"]["duration"])
    v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")

    cfg = json.loads(Path(args.project).read_text(encoding="utf-8")) if args.project else {}
    t_drop = args.drop if args.drop is not None else float(cfg.get("drop_time", dur * 0.78))
    t_ret = args.return_time if args.return_time is not None else float(cfg.get("return_time", min(dur - 1.0, t_drop + 1.8)))

    print(f"=== QA 体检报告：{vid.name} ===")
    print(f"规格：{v_stream['width']}x{v_stream['height']} @ {v_stream['r_frame_rate']} fps | {v_stream['pix_fmt']} | 时长 {dur:.3f}s")

    # 1. Loop PSNR
    f_first = extract_frame(vid, 0.0, 960, 540)
    f_last = extract_last_frame(vid, 960, 540)
    loop_psnr = psnr_rgb(f_first, f_last)
    loop_ok = "通过" if loop_psnr >= 38.0 else "偏低（建议尾段加 0.5s 循环渐变回 s01 首帧）"
    print(f"1. 首尾无缝循环 PSNR: {loop_psnr:.2f} dB  [{loop_ok}]")

    # 2. Audio loudness & drop contrast
    audio = extract_audio_stereo(vid, sr=48000)
    if audio is not None:
        sr = 48000
        lufs = C.measure_lufs(audio.astype(np.float64), sr)
        s_d = int(round(t_drop * sr))
        s_r = int(round(t_ret * sr))
        pre = audio[max(0, s_d - int(1.5 * sr)) : min(len(audio), s_d)]
        gap = audio[min(len(audio) - 1, s_d + int(0.30 * sr)) : min(len(audio), s_r - int(0.10 * sr))]
        pre_db = 20.0 * np.log10(np.sqrt(np.mean(pre ** 2)) + 1e-12) if len(pre) > 0 else -90.0
        gap_db = 20.0 * np.log10(np.sqrt(np.mean(gap ** 2)) + 1e-12) if len(gap) > 0 else -90.0
        drop_diff = pre_db - gap_db
        drop_ok = "通过" if drop_diff >= 15.0 else "偏小（骤停反差不够强）"
        print(f"2. 音频响度: {lufs:.2f} LUFS | 高潮 {pre_db:.1f} dBFS -> 留白 {gap_db:.1f} dBFS | 落差 {drop_diff:.1f} dB  [{drop_ok}]")
    else:
        print("2. 音频体检：未检测到音轨")

    # 3. Shot motion & optional spin direction + Contact sheet
    shots = cfg.get("shots") or [
        {"id": f"t{i:02d}", "start": i * (dur / 16.0), "end": (i + 1) * (dur / 16.0)}
        for i in range(16)
    ]
    static_shots = []
    ccw_shots = []
    tiles = []

    for s in shots:
        sid = s["id"]
        t0, t1 = float(s["start"]), float(s["end"])
        tm = 0.5 * (t0 + t1)
        fa = extract_frame(vid, t0 + (t1 - t0) * 0.18, 480, 270)
        fb = extract_frame(vid, t0 + (t1 - t0) * 0.82, 480, 270)
        mae = float(np.mean(np.abs(fa.astype(np.float32) - fb.astype(np.float32))))
        if mae < 0.35 and (t1 - t0) >= 0.35:
            static_shots.append((sid, mae))

        spin_tag = ""
        if args.check_spin:
            score = measure_spin_direction(vid, t0, t1)
            if score < -0.35:
                ccw_shots.append((sid, score))
                spin_tag = f" CCW({score:+.2f})"
            elif score > 0.35:
                spin_tag = f" CW({score:+.2f})"

        im = Image.fromarray(extract_frame(vid, tm, 480, 270))
        dr = ImageDraw.Draw(im)
        dr.rectangle((0, 0, 240, 22), fill=(0, 0, 0))
        dr.text((6, 4), f"{sid} {tm:.2f}s mae={mae:.1f}{spin_tag}", fill=(255, 232, 100))
        tiles.append(im)

    if static_shots:
        print("3. 疑似完全静止镜头（帧差 MAE < 0.35）：", ", ".join(f"{sid}({m:.2f})" for sid, m in static_shots))
    else:
        print("3. 全动态体检：通过（未发现长静帧幻灯片镜头）")

    if args.check_spin:
        if ccw_shots:
            ids = [sid for sid, _ in ccw_shots]
            print(f"4. 旋向体检：检测到逆时针镜头 {ccw_shots} -> 建议加入 project.json 的 hflip_shots: {json.dumps(ids)}")
        else:
            print("4. 旋向体检：通过（未检测到显著逆时针镜头）")

    if args.sheet and tiles:
        # Take up to 24 evenly spaced tiles
        if len(tiles) > 24:
            idxs = np.linspace(0, len(tiles) - 1, 24).round().astype(int)
            tiles = [tiles[i] for i in idxs]
        cols = 4
        rows = math.ceil(len(tiles) / cols)
        sheet = Image.new("RGB", (cols * 480, rows * 270), (14, 14, 16))
        for i, t_im in enumerate(tiles):
            r_i, c_i = divmod(i, cols)
            sheet.paste(t_im, (c_i * 480, r_i * 270))
        sp = Path(args.sheet)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(sp, quality=90)
        print(f"QA 接触表已输出 -> {sp}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
