#!/usr/bin/env python3
"""自动校准 AI 生图并输出可视化核验图（同时支持圆弧共切线模式与同心圆模式）。

核心铁律：
- 圆弧模式 (`--mode arc`)：
  检测中央区域的圆弧边界与弧顶切线倾角，仅做「等比例微调 + 平移」，绝不做纵向硬拉伸或压扁；
  自动保留不同镜头的自然弯度差（flat / mid / steep），把弧顶贴齐屏幕正中水平切线 (50%, 50%)，
  并标出正中切线倾角 > 3.0° 的疑似废片提示重画。
- 同心圆模式 (`--mode circle`)：
  自动检测独立圆盘、暗瞳孔或中心暗眼质心，单次 Lanczos 仿射变换将圆心锁死到屏幕正中 (50%, 50%)，
  绝不强把不同大小的圆硬缩成同一直径；可选 `--spin-deg` 直接为对称纹理输出 60fps 顺时针微旋 MP4。

用法：
    python3 scripts/align_shots.py raw_images/ --out aligned/ --mode arc --sheet qa_arc.jpg
    python3 scripts/align_shots.py raw_images/ --out aligned/ --mode circle --sheet qa_circle.jpg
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


def detect_arc_apex(rgb: np.ndarray, target_y_frac: float = 0.50) -> dict:
    """Estimate vertical horizon boundary across central 40% (x in [30%, 70%]) via vertical gradient + parabola fit."""
    h, w = rgb.shape[:2]
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    # Smooth slightly to suppress micro texture while preserving main horizon boundary
    lab_s = cv2.GaussianBlur(lab, (0, 0), sigmaX=4.0, sigmaY=4.0)
    # Multi-channel vertical gradient magnitude
    gy = np.zeros((h, w), dtype=np.float32)
    for c in range(3):
        g = cv2.Sobel(lab_s[:, :, c], cv2.CV_32F, 0, 1, ksize=5)
        gy += g * g
    gy = np.sqrt(gy)

    x0, x1 = int(w * 0.28), int(w * 0.72)
    y0, y1 = int(h * 0.30), int(h * 0.72)

    xs_pts = []
    ys_pts = []
    ws_pts = []
    # Sample every 4px horizontally
    for x in range(x0, x1, 4):
        col = gy[y0:y1, x]
        idx = int(np.argmax(col))
        val = float(col[idx])
        if val > 10.0:
            xs_pts.append(float(x))
            ys_pts.append(float(y0 + idx))
            ws_pts.append(val)

    cx = w / 2.0
    target_y = h * target_y_frac
    if len(xs_pts) < 12:
        return {"ok": False, "apex_y": target_y, "slope_deg": 0.0, "confidence": 0.0}

    xs = np.array(xs_pts, dtype=np.float64) - cx
    ys = np.array(ys_pts, dtype=np.float64)
    ws = np.array(ws_pts, dtype=np.float64)

    # Robust 2-pass weighted quadratic fit: y(dx) = a*dx^2 + b*dx + c (with a >= 0 for convex-upward horizon)
    mask = np.ones(len(xs), dtype=bool)
    coeffs = np.array([0.0, 0.0, target_y])
    for _ in range(3):
        if mask.sum() < 10:
            break
        coeffs = np.polyfit(xs[mask], ys[mask], deg=2, w=ws[mask])
        pred = np.polyval(coeffs, xs)
        resid = np.abs(ys - pred)
        mad = float(np.median(resid[mask])) + 1.0
        mask = resid < max(12.0, 2.8 * mad)

    a, b, c = float(coeffs[0]), float(coeffs[1]), float(coeffs[2])
    slope_deg = math.degrees(math.atan(b))
    inlier_ratio = float(mask.mean())
    return {
        "ok": inlier_ratio >= 0.45 and abs(c - target_y) < h * 0.18,
        "apex_y": c,
        "slope_deg": slope_deg,
        "curvature_a": a,
        "confidence": round(inlier_ratio, 3),
    }


def detect_circle_center(rgb: np.ndarray, method: str = "auto") -> tuple[float, float, str]:
    """Detect geometric circle center (cx, cy) via isolated-disc or central dark-core segmentation."""
    h, w = rgb.shape[:2]
    cx0, cy0 = w / 2.0, h / 2.0
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)

    if method in ("auto", "disc"):
        m = max(20, int(min(w, h) * 0.05))
        corners = np.concatenate([
            rgb[:m, :m].reshape(-1, 3),
            rgb[:m, -m:].reshape(-1, 3),
            rgb[-m:, :m].reshape(-1, 3),
            rgb[-m:, -m:].reshape(-1, 3),
        ], axis=0).astype(np.float32)
        corner_std = float(np.mean(np.std(corners, axis=0)))
        if corner_std < 28.0 or method == "disc":
            bg = np.median(corners, axis=0)
            dist = np.linalg.norm(rgb.astype(np.float32) - bg[None, None, :], axis=2)
            thr = max(18.0, float(np.percentile(dist, 80)) * 0.35)
            mask = (dist > thr).astype(np.uint8)
            num, _, stats, centroids = cv2.connectedComponentsWithStats(mask)
            best = None
            for k in range(1, num):
                area = stats[k, cv2.CC_STAT_AREA]
                ccx, ccy = centroids[k]
                if area > (w * h * 0.01) and abs(ccx - cx0) < w * 0.14 and abs(ccy - cy0) < h * 0.16:
                    if best is None or area > best[0]:
                        best = (area, float(ccx), float(ccy))
            if best:
                return best[1], best[2], "isolated-disc"

    if method in ("auto", "dark-core"):
        rx0, rx1 = int(w * 0.35), int(w * 0.65)
        ry0, ry1 = int(h * 0.25), int(h * 0.75)
        roi = gray[ry0:ry1, rx0:rx1]
        thr = min(65.0, float(np.percentile(roi, 15)) + 15.0)
        mask = (roi < thr).astype(np.uint8)
        num, _, stats, centroids = cv2.connectedComponentsWithStats(mask)
        best = None
        for k in range(1, num):
            area = stats[k, cv2.CC_STAT_AREA]
            ccx, ccy = centroids[k]
            if 500 < area < (roi.size * 0.45):
                d = math.hypot(ccx + rx0 - cx0, ccy + ry0 - cy0)
                if d < min(w, h) * 0.16 and (best is None or area > best[0]):
                    best = (area, float(ccx + rx0), float(ccy + ry0))
        if best:
            return best[1], best[2], "dark-core"

    return cx0, cy0, "guide-locked"


def warp_isotropic_shift(raw_rgb: np.ndarray, out_w: int, out_h: int, shift_x_out: float, shift_y_out: float) -> tuple[np.ndarray, float]:
    """Single-pass Lanczos isotropic scale + translation from native raw image to (out_w, out_h).
    Never stretches or squashes aspect ratio!
    """
    rh, rw = raw_rgb.shape[:2]
    sx = out_w / float(rw)
    sy = out_h / float(rh)
    base_s = max(sx, sy)

    # Extra minimal isotropic zoom so shifting never exposes black borders
    pad_x = (out_w / 2.0 + abs(shift_x_out)) / (out_w / 2.0)
    pad_y = (out_h / 2.0 + abs(shift_y_out)) / (out_h / 2.0)
    zoom = max(1.0, pad_x, pad_y)
    if zoom > 1.15:
        zoom = 1.0  # fallback to border replicate instead of over-cropping
    eff_s = base_s * zoom

    src_cx = rw / 2.0 - shift_x_out / eff_s
    src_cy = rh / 2.0 - shift_y_out / eff_s
    M = np.float32([
        [eff_s, 0.0, out_w / 2.0 - eff_s * src_cx],
        [0.0, eff_s, out_h / 2.0 - eff_s * src_cy],
    ])
    out = cv2.warpAffine(raw_rgb, M, (out_w, out_h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    return out, zoom


def render_spin_mp4(aligned_rgb: np.ndarray, out_mp4: Path, n_frames: int, fps: int, deg_per_sec: float, mask_radius: float, feather: float = 28.0):
    h, w = aligned_rgb.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rr = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    if mask_radius > 0:
        alpha = np.clip((mask_radius + feather - rr) / (feather + 1e-6), 0.0, 1.0)[:, :, None]
        alpha = alpha * alpha * (3.0 - 2.0 * alpha)
    else:
        alpha = np.ones((h, w, 1), dtype=np.float32)
    base_f = aligned_rgb.astype(np.float32)

    ff = C.find_ffmpeg()
    cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "15",
        "-preset", "medium", "-color_range", "tv", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(n_frames):
        ang = -(f / float(fps)) * deg_per_sec  # negative = clockwise in OpenCV
        M = cv2.getRotationMatrix2D((cx, cy), ang, 1.0)
        rot = cv2.warpAffine(aligned_rgb, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        comp = np.clip(rot.astype(np.float32) * alpha + base_f * (1.0 - alpha) + 0.5, 0, 255).astype(np.uint8)
        proc.stdin.write(comp.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg 渲染微旋失败：{out_mp4}")


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="批量对齐圆弧共切线或同心圆 AI 生图，并生成可视化核验接触表。")
    ap.add_argument("input_dir", help="原始生图目录（读取 .png / .jpg / .webp）")
    ap.add_argument("-o", "--out", default="aligned", help="对齐后 1920x1080 图像输出目录")
    ap.add_argument("--mode", choices=["arc", "circle"], default="arc", help="几何模式：arc（圆弧共切线）或 circle（同心圆）")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--max-slope-deg", type=float, default=3.0, help="arc 模式下正中切线倾角告警阈值（度，默认 3.0）")
    ap.add_argument("--centers-json", default=None, help="可选：人工/脚本复核后的圆心或弧顶覆盖 JSON，如 {\"s01\": [960, 520]}")
    ap.add_argument("--sheet", default=None, help="可选：输出带基准十字线/切线的 QA 核验接触表（如 qa_aligned.jpg）")
    ap.add_argument("--spin-out", default=None, help="circle 模式可选：顺便为每张图生成 60fps 顺时针微旋 MP4 到该目录")
    ap.add_argument("--spin-deg", type=float, default=24.0, help="微旋角速度（度/秒，默认 24）")
    ap.add_argument("--spin-frames", type=int, default=45, help="微旋输出帧数（60fps 下默认 45 帧）")
    ap.add_argument("--spin-radius", type=float, default=360.0, help="微旋圆形羽化半径（px，0 表示整幅旋转）")
    args = ap.parse_args()

    in_dir = Path(args.input_dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.spin_out:
        Path(args.spin_out).mkdir(parents=True, exist_ok=True)

    overrides = json.loads(Path(args.centers_json).read_text(encoding="utf-8")) if args.centers_json else {}
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    files = sorted(p for p in in_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)
    if not files:
        raise FileNotFoundError(f"在 {in_dir} 中未找到图片文件")

    w, h = args.width, args.height
    report = {}
    thumbs = []
    flagged = []

    for p in files:
        sid = p.stem
        raw_im = Image.open(p).convert("RGB")
        raw_rgb = np.asarray(raw_im)
        probe_rgb = np.asarray(raw_im.resize((w, h), Image.Resampling.LANCZOS))

        if args.mode == "arc":
            if sid in overrides:
                apex_y = float(overrides[sid][1])
                det = {"ok": True, "apex_y": apex_y, "slope_deg": 0.0, "confidence": 1.0}
            else:
                det = detect_arc_apex(probe_rgb, target_y_frac=0.50)
            dy = (h * 0.50) - det["apex_y"] if det["ok"] else 0.0
            dy = float(np.clip(dy, -h * 0.12, h * 0.12))
            aligned, zoom = warp_isotropic_shift(raw_rgb, w, h, 0.0, dy)
            warn = abs(det["slope_deg"]) > args.max_slope_deg
            if warn:
                flagged.append((sid, det["slope_deg"]))
            report[sid] = {
                "mode": "arc",
                "detected_apex_y": round(det["apex_y"], 1),
                "shift_y_px": round(dy, 1),
                "center_slope_deg": round(det["slope_deg"], 2),
                "zoom": round(zoom, 4),
                "confidence": det["confidence"],
                "flag_redraw": warn,
            }
            tag = " [建议重画:倾角过大]" if warn else ""
            print(f"[ARC] {sid:8s} apex_y={det['apex_y']:5.1f} dy={dy:+5.1f}px slope={det['slope_deg']:+5.2f}° zoom={zoom:.3f}{tag}")
        else:
            if sid in overrides:
                cx, cy = float(overrides[sid][0]), float(overrides[sid][1])
                cmode = "override"
            else:
                cx, cy, cmode = detect_circle_center(probe_rgb)
            dx = (w / 2.0) - cx
            dy = (h / 2.0) - cy
            aligned, zoom = warp_isotropic_shift(raw_rgb, w, h, dx, dy)
            report[sid] = {
                "mode": cmode,
                "raw_center": [round(cx, 1), round(cy, 1)],
                "shift_px": [round(dx, 1), round(dy, 1)],
                "zoom": round(zoom, 4),
            }
            print(f"[CIR] {sid:8s} ({cmode:13s}) center=({cx:6.1f},{cy:6.1f}) shift=({dx:+5.1f},{dy:+5.1f})px zoom={zoom:.3f}")

            if args.spin_out:
                render_spin_mp4(aligned, Path(args.spin_out) / f"{sid}.mp4", args.spin_frames, 60, args.spin_deg, args.spin_radius)

        Image.fromarray(aligned).save(out_dir / f"{sid}.png", optimize=True)

        if args.sheet:
            tw, th = 480, 270
            th_im = Image.fromarray(aligned).resize((tw, th), Image.Resampling.LANCZOS)
            dr = ImageDraw.Draw(th_im)
            if args.mode == "arc":
                # Draw horizontal tangent line at y=50% + center cross
                dr.line([(0, th // 2), (tw, th // 2)], fill=(0, 255, 255), width=1)
                dr.line([(tw // 2, th // 2 - 14), (tw // 2, th // 2 + 14)], fill=(255, 0, 220), width=2)
                lbl = f"{sid} dy={report[sid]['shift_y_px']:+.0f} slp={report[sid]['center_slope_deg']:+.1f}°"
            else:
                dr.line([(tw // 2 - 22, th // 2), (tw // 2 + 22, th // 2)], fill=(0, 255, 255), width=1)
                dr.line([(tw // 2, th // 2 - 22), (tw // 2, th // 2 + 22)], fill=(0, 255, 255), width=1)
                lbl = f"{sid} ({report[sid]['shift_px'][0]:+.0f},{report[sid]['shift_px'][1]:+.0f})"
            dr.rectangle([(0, 0), (210, 22)], fill=(0, 0, 0))
            dr.text((6, 4), lbl, fill=(255, 230, 90))
            thumbs.append(th_im)

    rep_path = out_dir / "align_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.sheet and thumbs:
        cols = 4
        rows = math.ceil(len(thumbs) / cols)
        sheet = Image.new("RGB", (480 * cols, 270 * rows), (14, 14, 16))
        for i, im in enumerate(thumbs):
            r, c = divmod(i, cols)
            sheet.paste(im, (c * 480, r * 270))
        sp = Path(args.sheet)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(sp, quality=92)
        print(f"核验接触表已保存 -> {sp}")

    if flagged:
        print("\n警告：以下镜头正中切线倾角超过阈值，建议重画或人工复核：")
        for sid, slp in flagged:
            print(f"  - {sid}: {slp:+.2f}°")
    print(f"校准报告已写入 -> {rep_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
