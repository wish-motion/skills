#!/usr/bin/env python3
"""一键生成全套 6 张 2048×1152（16:9，两边均为 16 的倍数）标准几何参考底图：
- 圆弧模式（三张共水平顶切线，弧顶全部严格锁死在正中 x=50%, y=50%）：
    * arc-flat-2048x1152.png   (两端 56%，远景：太空地球、海面、沙丘)
    * arc-mid-2048x1152.png    (两端 65%，中景：山脊、砖窑拱顶、旋钮、陶坯)
    * arc-steep-2048x1152.png  (两端 78%，微距：水果表皮、蛋壳、绒毛球、细胞)
- 同心圆模式（三张同圆心，圆心全部严格锁死在正中 x=50%, y=50%）：
    * circle-small-38pct.png   (直径 38.2% 屏高：瞳孔、台风眼、露珠)
    * circle-mid-58pct.png     (直径 58.0% 屏高：花蕊、蜂巢、球类、满月)
    * circle-full-ripples.png  (满屏同心环：涟漪、年轮、蛛网、星轨)

用法：
    python3 scripts/make_guides.py --out guides/
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

LIGHT_GRAY = (216, 216, 216)  # #D8D8D8
DARK_GRAY = (72, 72, 72)      # #484848


def render_arc_guide(width: int, height: int, profile: str) -> Image.Image:
    g = C.arc_geometry(width, height, profile=profile, apex_y_frac=0.50)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
    dist = np.sqrt((xx - g["cx"]) ** 2 + (yy - g["cy"]) ** 2)
    # Anti-aliased 1.5px transition along exact radius
    below = np.clip((g["radius"] - dist + 0.75) / 1.5, 0.0, 1.0)
    img = np.empty((height, width, 3), dtype=np.uint8)
    for c in range(3):
        val = LIGHT_GRAY[c] * (1.0 - below) + DARK_GRAY[c] * below
        img[:, :, c] = np.clip(val + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(img, mode="RGB")


def render_circle_guide(width: int, height: int, diam_h_frac: float) -> Image.Image:
    cx, cy = width / 2.0, height / 2.0
    radius = (height * diam_h_frac) / 2.0
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    inside = np.clip((radius - dist + 0.75) / 1.5, 0.0, 1.0)
    img = np.empty((height, width, 3), dtype=np.uint8)
    for c in range(3):
        val = LIGHT_GRAY[c] * (1.0 - inside) + DARK_GRAY[c] * inside
        img[:, :, c] = np.clip(val + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(img, mode="RGB")


def render_ripples_guide(width: int, height: int) -> Image.Image:
    im = Image.new("RGB", (width, height), LIGHT_GRAY)
    dr = ImageDraw.Draw(im)
    cx, cy = width // 2, height // 2
    scale = height / 1152.0
    line_w = max(2, int(round(14 * scale)))
    for r0 in (960, 780, 610, 455, 315, 195, 95):
        r = int(round(r0 * scale))
        col = (140, 140, 140) if r0 > 315 else DARK_GRAY
        dr.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=line_w)
    r_core = max(6, int(round(28 * scale)))
    dr.ellipse((cx - r_core, cy - r_core, cx + r_core, cy + r_core), fill=(50, 50, 50))
    return im


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="生成圆弧共切线（3 档）与同心圆（3 档）标准参考底图。")
    ap.add_argument("--out", type=str, default=str(C.SKILL_ROOT / "guides"), help="输出目录（默认 guides/）")
    ap.add_argument("--width", type=int, default=2048, help="画幅宽（推荐 2048，16 的倍数）")
    ap.add_argument("--height", type=int, default=1152, help="画幅高（推荐 1152，16 的倍数）")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = args.width, args.height

    for key, spec in C.ARC_PROFILES.items():
        g = C.arc_geometry(w, h, profile=key)
        im = render_arc_guide(w, h, key)
        fn = spec["filename"] if (w, h) == (2048, 1152) else f"arc-{key}-{w}x{h}.png"
        out_p = out_dir / fn
        im.save(out_p, optimize=True)
        print(f"[ARC:{key:5s}] {out_p.name:28s} | D={g['diam_over_width']:.2f}W | apex=(50%,50%) | edge_y={spec['edge_y_frac']*100:.0f}%")

    for key, spec in C.CIRCLE_PROFILES.items():
        if key == "ripples":
            im = render_ripples_guide(w, h)
        else:
            im = render_circle_guide(w, h, spec["diam_h_frac"])
        out_p = out_dir / spec["filename"]
        im.save(out_p, optimize=True)
        print(f"[CIR:{key:7s}] {out_p.name:28s} | center=(50%,50%) | D={spec['diam_h_frac']*100:.1f}%H")

    print(f"\n已生成全部 6 张参考底图 -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
