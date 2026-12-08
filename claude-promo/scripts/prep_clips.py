#!/usr/bin/env python3
"""将外部视频模型（Seedance / Veo / 可灵等）生成的 4–5 秒 24/30fps 片段，
按清单精确截段、变速、可选水平镜像（统一顺时针），统一转为 60fps 1920×1080 bt709 MP4 放进 shots/。

为什么需要截段 + 变速？
- 视频模型前 0.5–2.0 秒几何最稳，后半段容易自己加多余光斑或飘移弧线；
- 短片单个镜头只有 0.3–1.0 秒，把原片里最稳的 1.5–2.2 秒提速 2–4 倍压缩进 0.5–1.0 秒，动势才够饱满。

用法：
    # 方式 1：读取 project.json 里的 shots[*].prep 配置批量处理
    python3 scripts/prep_clips.py --project project.json --src raw_videos/ --out shots/

    # 方式 2：处理单条片段
    python3 scripts/prep_clips.py --input raw_videos/s01.mp4 --out shots/s01.mp4 --start 0.0 --win 2.0 --slot 1.0 [--hflip]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402


def prep_one(
    in_path: Path,
    out_path: Path,
    start_s: float,
    win_s: float,
    slot_s: float,
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
    hflip: bool = False,
    crf: int = 14,
) -> int:
    ff = C.find_ffmpeg()
    fp = C.find_ffprobe()
    speed = max(0.25, win_s / max(0.05, slot_s))
    n_frames = int(round(slot_s * fps)) + 4  # +4 frames safety margin

    vf_parts = [f"setpts=(PTS-STARTPTS)/{speed:.6f}"]
    if hflip:
        vf_parts.append("hflip")
    vf_parts += [
        f"fps={fps}",
        f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase",
        f"crop={width}:{height}",
        "format=yuv420p",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ff, "-v", "error", "-y",
        "-ss", f"{start_s:.4f}", "-t", f"{win_s:.4f}",
        "-i", str(in_path),
        "-an",
        "-vf", ",".join(vf_parts),
        "-frames:v", str(n_frames),
        "-c:v", "libx264", "-crf", str(crf), "-preset", "medium",
        "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-movflags", "+faststart",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    got_s = subprocess.check_output(
        [fp, "-v", "error", "-count_frames", "-select_streams", "v:0",
         "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(out_path)],
        text=True,
    ).strip()
    got = int(got_s) if got_s.isdigit() else n_frames
    flip_tag = " [HFLIP]" if hflip else ""
    print(f"  [PREP] {in_path.name} -> {out_path.name} | {start_s:.2f}s+{win_s:.2f}s -> {slot_s:.3f}s ({speed:.2f}x, {got}f){flip_tag}")
    return got


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="截段、变速、可选水平镜像，把外部 AI 视频片段统一转为 60fps 1080p。")
    ap.add_argument("--project", default=None, help="project.json 路径（批量模式）")
    ap.add_argument("--src", default="raw_videos", help="批量模式：原始 AI 视频目录")
    ap.add_argument("--out", default="shots", help="输出目录（批量模式）或输出文件路径（单条模式）")
    ap.add_argument("--input", default=None, help="单条模式：输入视频路径")
    ap.add_argument("--start", type=float, default=0.0, help="单条模式：截段起点（秒）")
    ap.add_argument("--win", type=float, default=1.8, help="单条模式：截取长度（秒）")
    ap.add_argument("--slot", type=float, default=0.75, help="单条模式：目标成片槽位时长（秒）")
    ap.add_argument("--hflip", action="store_true", help="单条模式：水平镜像（将逆时针旋转无损翻为顺时针）")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=60)
    args = ap.parse_args()

    if args.input:
        prep_one(Path(args.input), Path(args.out), args.start, args.win, args.slot, args.width, args.height, args.fps, args.hflip)
        return 0

    if not args.project:
        ap.error("请提供 --project project.json（批量）或 --input clip.mp4（单条）")

    cfg = json.loads(Path(args.project).read_text(encoding="utf-8"))
    w = int(cfg.get("width", args.width))
    h = int(cfg.get("height", args.height))
    fps = int(cfg.get("fps", args.fps))
    src_dir = Path(args.src)
    out_dir = Path(args.out)
    hflip_set = set(cfg.get("hflip_shots", []))

    done = 0
    for s in cfg.get("shots", []):
        sid = s["id"]
        in_cand = None
        for ext in (".mp4", ".mov", ".webm", ".mkv"):
            p = src_dir / f"{sid}{ext}"
            if p.exists():
                in_cand = p
                break
        if in_cand is None:
            continue
        slot_s = float(s["end"]) - float(s["start"])
        prep = s.get("prep", {})
        ss = float(prep.get("start", 0.0))
        win = float(prep.get("window", max(slot_s * 2.0, 1.5)))
        do_flip = bool(prep.get("hflip", sid in hflip_set))
        prep_one(in_cand, out_dir / f"{sid}.mp4", ss, win, slot_s, w, h, fps, do_flip)
        done += 1

    print(f"预处理完成：共转换 {done} 条片段 -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
