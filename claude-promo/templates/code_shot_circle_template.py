#!/usr/bin/env python3
"""Code-to-Video 同心圆镜头 60fps 模板（示例：北极星同心星轨，圆心严格锁在屏幕正中 (50%, 50%)）。

用法：
    python3 templates/code_shot_circle_template.py --check-only --out shots/s19.mp4
    python3 templates/code_shot_circle_template.py --out shots/s19.mp4 --frames 30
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


def build_stars(w: int, h: int, count: int = 160, seed: int = 19):
    rng = np.random.default_rng(seed)
    max_r = math.hypot(w / 2.0, h / 2.0) * 1.02
    radii = rng.uniform(h * 0.04, max_r, count)
    ang0 = rng.uniform(0.0, 2.0 * math.pi, count)
    arc_len = rng.uniform(0.35, 1.15, count)
    thickness = rng.choice([1, 1, 2], count)
    # Realistic star color temperatures: icy blue-white, pure white, warm gold
    palette = [(165, 205, 255), (235, 242, 255), (255, 226, 175)]
    colors = [palette[int(i)] for i in rng.integers(0, len(palette), count)]
    return list(zip(radii, ang0, arc_len, thickness, colors))


def render_frame(f: int, fps: int, w: int, h: int, stars: list, bg: np.ndarray, deg_per_sec: float = 28.0) -> np.ndarray:
    cx, cy = w / 2.0, h / 2.0
    fr = bg.copy()
    # Clockwise rotation in top-down pixel coords = increasing angle
    rot = math.radians((f / float(fps)) * deg_per_sec)

    for r, a0, alen, thk, col in stars:
        start_deg = math.degrees(a0 + rot)
        end_deg = math.degrees(a0 + rot + alen)
        cv2.ellipse(fr, (int(cx), int(cy)), (int(r), int(r)), 0.0, start_deg, end_deg, col, int(thk), cv2.LINE_AA)

    # Soft optical bloom on stars + bright Polaris core strictly at (cx, cy)
    bloom = cv2.GaussianBlur(fr, (0, 0), sigmaX=4.5, sigmaY=4.5)
    comp = np.clip(fr.astype(np.float32) + bloom.astype(np.float32) * 0.35, 0, 255).astype(np.uint8)
    cv2.circle(comp, (int(cx), int(cy)), 5, (255, 250, 240), -1, cv2.LINE_AA)
    return comp


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="Code-to-Video 同心圆 60fps 镜头模板。")
    ap.add_argument("--out", default="shots/s19.mp4")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--frames", type=int, default=30)
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    w, h = args.width, args.height
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rr = np.sqrt((xx - w / 2.0) ** 2 + (yy - h / 2.0) ** 2) / (h * 0.85)
    bg = np.zeros((h, w, 3), dtype=np.uint8)
    bg[:, :, 0] = np.clip(6 + 10 * np.exp(-rr * rr * 1.8), 0, 255).astype(np.uint8)
    bg[:, :, 1] = np.clip(10 + 18 * np.exp(-rr * rr * 1.8), 0, 255).astype(np.uint8)
    bg[:, :, 2] = np.clip(22 + 34 * np.exp(-rr * rr * 1.8), 0, 255).astype(np.uint8)
    stars = build_stars(w, h)

    out_mp4 = Path(args.out)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    chk_png = out_mp4.with_name(f"{out_mp4.stem}_check.png")

    if args.check_only:
        fr = render_frame(args.frames // 2, args.fps, w, h, stars, bg)
        im = Image.fromarray(fr)
        dr = ImageDraw.Draw(im)
        cx, cy = w // 2, h // 2
        dr.line([(cx - 30, cy), (cx + 30, cy)], fill=(0, 255, 255), width=2)
        dr.line([(cx, cy - 30), (cx, cy + 30)], fill=(0, 255, 255), width=2)
        im.save(chk_png)
        print(f"校验图已保存：{chk_png}")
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
        fr = render_frame(f, args.fps, w, h, stars, bg)
        if f == args.frames // 2:
            Image.fromarray(fr).save(chk_png)
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("FFmpeg 编码失败")
    print(f"[OK] {out_mp4} ({args.frames} frames @ {args.fps}fps)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
