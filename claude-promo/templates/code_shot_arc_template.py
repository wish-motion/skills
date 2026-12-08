#!/usr/bin/env python3
"""Code-to-Video 圆弧镜头 60fps 模板（示例：普鲁士蓝古典天体轨道蓝图，零像素误差锁死标准圆弧）。

特性：
- 严格遵循 _common.arc_geometry()，弧顶锁在 (50%, 50%)，支持 flat / mid / steep 切换；
- 第 0 帧即处于顺畅运动中，尾部自动多渲染 12 帧余量；
- 支持 `--check-only` 先输出单帧校验图与叠加品红基准弧线的核验图，确认零偏差再跑全帧。

用法：
    python3 templates/code_shot_arc_template.py --check-only --out shots/s08.mp4
    python3 templates/code_shot_arc_template.py --out shots/s08.mp4 --frames 65
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
import _common as C  # noqa: E402


def make_paper_base(w: int, h: int, base_rgb=(18, 53, 91), seed: int = 8) -> np.ndarray:
    rng = np.random.default_rng(seed)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0], base[:, :, 1], base[:, :, 2] = base_rgb
    cloud = cv2.resize(rng.normal(0.0, 1.0, (24, 42)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    tooth = cv2.resize(rng.normal(0.0, 2.2, (h // 2, w // 2)).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    base += (cloud * 5.0 + tooth)[:, :, None]
    # Subtle lens vignette keeping center bright
    y = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    vig = 1.0 - 0.16 * np.clip((np.sqrt(x * x + y * y) - 0.35) / 1.05, 0.0, 1.0) ** 2.0
    return np.clip(base * vig[:, :, None], 0, 255).astype(np.float32)


def render_frame(f: int, total_frames: int, w: int, h: int, g: dict, base_bg: np.ndarray, r_arc: np.ndarray, theta: np.ndarray) -> np.ndarray:
    fr = base_bg.copy()
    u = f / float(max(1, total_frames - 1))

    # Crisp white technical blueprint grid below arc (upper sky stays clean for text!)
    below = r_arc <= 0.0
    main_arc = np.exp(-((r_arc) / 1.6) ** 2)
    sub_arc1 = np.exp(-((r_arc + 88.0) / 1.0) ** 2) * 0.45
    sub_arc2 = np.exp(-((r_arc + 190.0) / 1.0) ** 2) * 0.30
    rad_ticks = ((np.abs(np.sin(theta * 36.0)) < 0.03) & (r_arc < 0.0) & (r_arc > -42.0)).astype(np.float32) * 0.55

    # Active golden orbital marker gliding smoothly clockwise (already moving at frame 0!)
    th_orb = -g["half_angle"] * 0.72 + u * (g["half_angle"] * 1.48)
    d_th = theta - th_orb
    # Luminous trailing wake behind marker along the exact arc
    wake = np.exp(-((r_arc) / 2.6) ** 2) * np.exp(-np.clip(-d_th, 0.0, 1.0) * 14.0) * (d_th <= 0.0) * 0.85

    line_alpha = np.clip(main_arc * 0.92 + sub_arc1 + sub_arc2 + rad_ticks, 0.0, 1.0)
    white = np.array([232.0, 242.0, 252.0], dtype=np.float32)
    gold = np.array([252.0, 206.0, 118.0], dtype=np.float32)
    fr = fr * (1.0 - line_alpha[:, :, None]) + white[None, None, :] * line_alpha[:, :, None]
    fr = fr * (1.0 - wake[:, :, None]) + gold[None, None, :] * wake[:, :, None]

    # Subtle shaded fill below main arc
    fr[below] *= 0.92
    out = np.clip(fr + 0.5, 0, 255).astype(np.uint8)

    # Crisp celestial ring indicator right on the exact arc
    ox = int(round(g["cx"] + g["radius"] * math.sin(th_orb)))
    oy = int(round(g["cy"] - g["radius"] * math.cos(th_orb)))
    cv2.circle(out, (ox, oy), 18, (252, 206, 118), 2, cv2.LINE_AA)
    cv2.circle(out, (ox, oy), 6, (255, 246, 220), -1, cv2.LINE_AA)
    return out


def save_verify(frame_rgb: np.ndarray, g: dict, out_png: Path) -> None:
    ov = frame_rgb.copy()
    h, w = ov.shape[:2]
    xs = np.arange(w, dtype=np.float64)
    ys = g["cy"] - np.sqrt(np.maximum(0.0, g["radius"] ** 2 - (xs - g["cx"]) ** 2))
    for x in range(w):
        yc = int(round(ys[x]))
        if 1 <= yc < h - 1:
            ov[yc - 1 : yc + 2, x] = (ov[yc - 1 : yc + 2, x] * 0.35 + np.array([255, 0, 220]) * 0.65).astype(np.uint8)
    im = Image.fromarray(ov)
    dr = ImageDraw.Draw(im)
    cx, ay = int(round(g["cx"])), int(round(g["apex_y"]))
    dr.line([(cx - 28, ay), (cx + 28, ay)], fill=(0, 255, 255), width=2)
    dr.line([(cx, ay - 28), (cx, ay + 28)], fill=(0, 255, 255), width=2)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png)


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="Code-to-Video 圆弧 60fps 镜头模板。")
    ap.add_argument("--out", default="shots/s08.mp4")
    ap.add_argument("--profile", choices=["flat", "mid", "steep"], default="mid")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--frames", type=int, default=65, help="总帧数（建议净时长帧数 + 12 帧余量）")
    ap.add_argument("--check-only", action="store_true", help="仅渲染中间校验帧与参考弧叠加图")
    args = ap.parse_args()

    w, h = args.width, args.height
    g = C.arc_geometry(w, h, profile=args.profile)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = xx - np.float32(g["cx"])
    dy = np.float32(g["cy"]) - yy
    r_arc = np.sqrt(dx * dx + dy * dy) - np.float32(g["radius"])
    theta = np.arctan2(dx, dy)
    base_bg = make_paper_base(w, h)

    out_mp4 = Path(args.out)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    chk_png = out_mp4.with_name(f"{out_mp4.stem}_check.png")
    ov_png = out_mp4.with_name(f"{out_mp4.stem}_overlay.png")

    if args.check_only:
        fr = render_frame(args.frames // 2, args.frames, w, h, g, base_bg, r_arc, theta)
        Image.fromarray(fr).save(chk_png)
        save_verify(fr, g, ov_png)
        print(f"校验图已保存：{chk_png} / {ov_png}")
        return 0

    ff = C.find_ffmpeg()
    cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{w}x{h}", "-r", str(args.fps), "-i", "-",
        "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "medium",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(args.frames):
        fr = render_frame(f, args.frames, w, h, g, base_bg, r_arc, theta)
        if f == args.frames // 2:
            Image.fromarray(fr).save(chk_png)
            save_verify(fr, g, ov_png)
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("FFmpeg 编码失败")
    print(f"[OK] {out_mp4} ({args.frames} frames @ {args.fps}fps)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
