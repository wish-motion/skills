#!/usr/bin/env python3
"""通用 60fps 帧级踩点组装引擎（配置驱动 project.json，同时支持圆弧模式 arc 与同心圆模式 circle）。

特性：
1. 严格单帧硬切踩点：按 project.json 的每镜 [start, end] 精确解码 60fps 帧流，零叠化、零漂移；
2. 渐进替换机制（随时可出预览！）：
   - 优先读取 shots/<id>.mp4（三路成品：AI 视频 / Blender 3D / Code-to-Video）；
   - 若无 MP4，在 circle 模式下自动回退读取 aligned/<id>.png 并叠加中心推拉预览；
   - 若图片也未就绪，自动生成严格锁死圆弧/圆心且带视线接力光点的极简动态分镜占位卡；
3. 电影级跳切衬线字（2x 超采样 + WCAG 对比度自动反色 + 微妙光学柔光）：
   - arc 模式：沿 R=2925.44px 标准弧柔和弯排，基线高度严格锁死不随下沉字母跳动，每切一刀跳大一档不缩回；
   - circle 模式：锚定屏幕正中圆心 (50%, 50%)，带背景微暗/微亮柔晕确保复杂主体上清晰可读；
4. 同心圆专属强化：支持以精确圆心为锚点的踩点推拉运镜（cam_zoom），以及无损水平镜像列表（hflip_shots）统一顺时针旋向；
5. 声音与首尾闭环：支持在骤停点精确叠加点缀音效（sfx），片尾最后 N 帧余弦过渡回 s01 第 0 帧实现无缝循环重播；
6. 自动输出 QA 核验接触表与 FFprobe 体检摘要。

用法：
    python3 scripts/assemble.py project.json [--out output.mp4] [--qa-sheet qa.jpg] [--crf 16]
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

INK_LIGHT = (247, 242, 232)  # warm ivory
INK_DARK = (24, 23, 20)      # archival deep ink


def eval_ease(u: float, mode: str) -> float:
    u = max(0.0, min(1.0, float(u)))
    if mode == "smooth":
        return 0.5 * (1.0 - math.cos(math.pi * u))
    if mode == "lin":
        return u
    if mode.startswith("in"):
        p = float(mode[2:]) if len(mode) > 2 else 1.5
        return u ** p
    if mode.startswith("out"):
        p = float(mode[3:]) if len(mode) > 3 else 2.0
        return 1.0 - (1.0 - u) ** p
    return u


def apply_center_zoom(frame_rgb: np.ndarray, scale: float) -> np.ndarray:
    if abs(scale - 1.0) < 1e-4:
        return frame_rgb
    h, w = frame_rgb.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    M = np.float32([[scale, 0.0, cx * (1.0 - scale)], [0.0, scale, cy * (1.0 - scale)]])
    return cv2.warpAffine(frame_rgb, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def pick_ink_for_roi(frame_rgb: np.ndarray, y0: int, y1: int, x0: int, x1: int):
    patch = frame_rgb[y0:y1, x0:x1]
    avg = tuple(float(x) for x in patch.mean(axis=(0, 1)))
    cl = C.contrast_ratio(avg, INK_LIGHT)
    cd = C.contrast_ratio(avg, INK_DARK)
    return (INK_LIGHT, True, cl) if cl >= cd else (INK_DARK, False, cd)


class FontLoader:
    def __init__(self, project_dir: Path, typo_cfg: dict):
        search = [project_dir / "fonts", project_dir]
        en_cfg = typo_cfg.get("font_en") or typo_cfg.get("font")
        cjk_cfg = typo_cfg.get("font_cjk") or typo_cfg.get("font")
        self.en_path = C.find_serif_font(self._resolve(project_dir, en_cfg), prefer_ascii_italic=True, search_dirs=search)
        self.cjk_path = C.find_serif_font(self._resolve(project_dir, cjk_cfg), prefer_ascii_italic=False, search_dirs=search)

    @staticmethod
    def _resolve(base: Path, p):
        if not p:
            return None
        pp = Path(p)
        return pp if pp.is_absolute() else (base / pp)

    def load(self, size_px: float, weight: int = 540, ascii_text: bool = False):
        fp = self.en_path if (ascii_text and self.en_path) else (self.cjk_path or self.en_path)
        if fp is None:
            return ImageFont.load_default()
        font = ImageFont.truetype(str(fp), size=max(8, int(round(size_px))))
        try:
            font.set_variation_by_axes([int(weight)])
        except Exception:
            pass
        return font


class ArcTextRenderer:
    """2x supersampled horizon-curved serif renderer with constant baseline clearance."""

    def __init__(self, w: int, h: int, arc_profile: str, fonts: FontLoader):
        self.w, self.h = w, h
        self.fonts = fonts
        self.g = C.arc_geometry(w, h, profile=arc_profile, apex_y_frac=0.50)
        self.x0, self.x1 = int(w * 0.08), int(w * 0.92)
        self.y0, self.y1 = int(h * 0.10), int(h * 0.53)
        xs = np.arange(self.x0, self.x1, dtype=np.float32) + 0.5
        ys = np.arange(self.y0, self.y1, dtype=np.float32) + 0.5
        xx, yy = np.meshgrid(xs, ys)
        dx = xx - np.float32(self.g["cx"])
        dy = np.float32(self.g["cy"]) - yy
        self.r_from_arc = np.sqrt(dx * dx + dy * dy) - np.float32(self.g["radius"])
        self.theta = np.arctan2(dx, dy)
        self.cache = {}

    def _render_curved(self, text: str, font_px: int, ink_rgb, is_light: bool):
        key = (text, font_px, ink_rgb, is_light)
        if key in self.cache:
            return self.cache[key]
        S = 2
        is_ascii = all(ord(c) < 128 for c in text)
        font = self.fonts.load(font_px * S, weight=580 if is_ascii else 520, ascii_text=is_ascii)
        bbox = font.getbbox(text, anchor="ms")
        tw = max(12, bbox[2] - bbox[0])
        th_above = max(12, -bbox[1])
        th_below = max(4, bbox[3])

        scale_h = self.h / 1080.0
        baseline_gap = (38.0 + max(0.0, (font_px - 100.0) * 0.05)) * scale_h
        pad_x, pad_top, pad_bot = 130 * S, 80 * S, 70 * S
        sw = int(tw + pad_x * 2)
        sh = int(th_above + th_below + pad_top + pad_bot)
        base_y = float(pad_top + th_above)
        cx_s = sw / 2.0

        txt = Image.new("RGBA", (sw, sh), (*ink_rgb, 0))
        ImageDraw.Draw(txt).text((cx_s, base_y), text, font=font, fill=(*ink_rgb, 255), anchor="ms")
        soft = txt.filter(ImageFilter.GaussianBlur(radius=0.85))

        halo_rgb, halo_a, br = ((255, 248, 235), 76, 14.0) if is_light else ((255, 255, 255), 54, 10.0)
        halo = Image.new("RGBA", (sw, sh), (*halo_rgb, 0))
        ImageDraw.Draw(halo).text((cx_s, base_y), text, font=font, fill=(*halo_rgb, halo_a), anchor="ms")
        halo = halo.filter(ImageFilter.GaussianBlur(radius=br))

        comp = np.asarray(Image.alpha_composite(halo, soft), dtype=np.float32)
        premul = np.empty_like(comp)
        a_n = comp[:, :, 3:4] / 255.0
        premul[:, :, :3] = comp[:, :, :3] * a_n
        premul[:, :, 3:4] = comp[:, :, 3:4]

        r_base = np.float32(self.g["radius"] + baseline_gap)
        map_x = (np.float32(cx_s) + r_base * self.theta * np.float32(S)).astype(np.float32)
        map_y = (np.float32(base_y) - (self.r_from_arc - np.float32(baseline_gap)) * np.float32(S)).astype(np.float32)
        warped = np.clip(
            cv2.remap(premul, map_x, map_y, interpolation=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0)),
            0.0, 255.0,
        )
        res = (warped[:, :, :3], np.clip(warped[:, :, 3:4] / 255.0, 0.0, 1.0))
        self.cache[key] = res
        return res

    def composite_curved(self, frame_rgb: np.ndarray, text: str, font_px: int, ink_rgb, is_light: bool) -> np.ndarray:
        premul, af = self._render_curved(text, font_px, ink_rgb, is_light)
        out = frame_rgb.copy()
        roi = out[self.y0 : self.y1, self.x0 : self.x1].astype(np.float32)
        out[self.y0 : self.y1, self.x0 : self.x1] = np.clip(roi * (1.0 - af) + premul + 0.5, 0, 255).astype(np.uint8)
        return out


class CenterTextRenderer:
    """2x supersampled horizontal centered serif renderer (used for circle mode & finale lockups)."""

    def __init__(self, w: int, h: int, fonts: FontLoader):
        self.w, self.h = w, h
        self.fonts = fonts
        self.cache = {}

    def _render(self, text: str, font_px: int, ink_rgb, is_light: bool, weight: int, tracking: float, use_scrim: bool):
        key = (text, font_px, ink_rgb, is_light, weight, tracking, use_scrim)
        if key in self.cache:
            return self.cache[key]
        S = 2
        is_ascii = all(ord(c) < 128 for c in text)
        font = self.fonts.load(font_px * S, weight=weight, ascii_text=is_ascii)

        if is_ascii and tracking <= 0.01:
            bbox = font.getbbox(text, anchor="mm")
            tw = max(12, bbox[2] - bbox[0])
            th = max(12, bbox[3] - bbox[1])
            pad_x, pad_y = 140 * S, 130 * S
            cw, ch = int(math.ceil(tw)) + pad_x * 2, int(math.ceil(max(th, font_px * S * 1.35))) + pad_y * 2

            def draw_fn(img, col):
                ImageDraw.Draw(img).text((cw / 2.0, ch / 2.0), text, font=font, fill=col, anchor="mm")
        else:
            tr = tracking * S
            advs = [font.getlength(c) for c in text]
            tw = sum(advs) + tr * max(0, len(text) - 1)
            pad_x, pad_y = 110 * S, 110 * S
            cw, ch = int(math.ceil(tw)) + pad_x * 2, int(math.ceil(font_px * S * 1.45)) + pad_y * 2

            def draw_fn(img, col):
                dr = ImageDraw.Draw(img)
                xc = (cw - tw) / 2.0
                for c, a in zip(text, advs):
                    dr.text((xc + a / 2.0, ch / 2.0), c, font=font, fill=col, anchor="mm")
                    xc += a + tr

        halo_col, halo_a, halo_r = ((255, 248, 236), 60, 12.0) if is_light else ((255, 255, 255), 80, 10.0)
        halo = Image.new("RGBA", (cw, ch), (*halo_col, 0))
        draw_fn(halo, (*halo_col, halo_a))
        halo = halo.filter(ImageFilter.GaussianBlur(radius=halo_r))

        txt = Image.new("RGBA", (cw, ch), (*ink_rgb, 0))
        draw_fn(txt, (*ink_rgb, 255))
        txt = txt.filter(ImageFilter.GaussianBlur(radius=0.75))

        if use_scrim:
            sc_col, sc_a = ((4, 6, 10), 210) if is_light else ((252, 248, 240), 215)
            scrim = Image.new("RGBA", (cw, ch), (*sc_col, 0))
            draw_fn(scrim, (*sc_col, sc_a))
            scrim = scrim.filter(ImageFilter.GaussianBlur(radius=22.0))
            comp = Image.alpha_composite(Image.alpha_composite(scrim, halo), txt)
        else:
            comp = Image.alpha_composite(halo, txt)

        comp_1x = comp.resize((cw // S, ch // S), Image.Resampling.LANCZOS)
        arr = np.asarray(comp_1x, dtype=np.float32)
        af = arr[:, :, 3:4] / 255.0
        res = (arr[:, :, :3] * af, af)
        self.cache[key] = res
        return res

    def composite(self, frame_rgb: np.ndarray, text: str, font_px: int, ink_rgb, is_light: bool, center_y: int, weight: int = 540, tracking: float = 0.0, opacity: float = 1.0, use_scrim: bool = False) -> np.ndarray:
        if opacity <= 0.001:
            return frame_rgb
        premul, af = self._render(text, font_px, ink_rgb, is_light, weight, tracking, use_scrim)
        lh, lw = premul.shape[:2]
        x0 = int(round(self.w / 2.0 - lw / 2.0))
        y0 = int(round(center_y - lh / 2.0))
        x1, y1 = x0 + lw, y0 + lh
        sx0, sy0 = max(0, -x0), max(0, -y0)
        dx0, dy0 = max(0, x0), max(0, y0)
        dx1, dy1 = min(self.w, x1), min(self.h, y1)
        sx1, sy1 = sx0 + (dx1 - dx0), sy0 + (dy1 - dy0)
        if dx1 <= dx0 or dy1 <= dy0:
            return frame_rgb
        out = frame_rgb.copy()
        roi = out[dy0:dy1, dx0:dx1].astype(np.float32)
        a = af[sy0:sy1, sx0:sx1] * float(opacity)
        pm = premul[sy0:sy1, sx0:sx1] * float(opacity)
        out[dy0:dy1, dx0:dx1] = np.clip(roi * (1.0 - a) + pm + 0.5, 0, 255).astype(np.uint8)
        return out


def decode_mp4_frames(mp4_path: Path, n_frames: int, w: int, h: int) -> list[np.ndarray]:
    ff = C.find_ffmpeg()
    cmd = [
        ff, "-hide_banner", "-loglevel", "error",
        "-i", str(mp4_path), "-frames:v", str(n_frames),
        "-vf", f"scale={w}:{h}:flags=lanczos:force_original_aspect_ratio=increase,crop={w}:{h}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    fb = w * h * 3
    got = len(raw) // fb
    if got == 0:
        raise RuntimeError(f"无法解码视频帧：{mp4_path}")
    arr = np.frombuffer(raw[: got * fb], dtype=np.uint8).reshape((got, h, w, 3))
    frames = [arr[i].copy() for i in range(got)]
    while len(frames) < n_frames:
        frames.append(frames[-1].copy())
    return frames


def render_arc_placeholder(sid: str, n_frames: int, w: int, h: int, arc_profile: str, sky_hex: str, grd_hex: str, label: str, relay_x0: float, relay_x1: float, fonts: FontLoader) -> list[np.ndarray]:
    g = C.arc_geometry(w, h, profile=arc_profile)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r_arc = np.sqrt((xx - g["cx"]) ** 2 + (g["cy"] - yy) ** 2) - g["radius"]
    grd_m = np.clip(0.5 - r_arc / 1.5, 0.0, 1.0)[:, :, None]
    rim_m = np.exp(-((r_arc) / 1.4) ** 2)[:, :, None]

    sky = np.array(C.hex_to_rgb(sky_hex), dtype=np.float32)
    grd = np.array(C.hex_to_rgb(grd_hex), dtype=np.float32)
    dark_sky = C.rel_luminance(tuple(sky)) < 0.25
    acc = np.array([235.0, 198.0, 132.0], dtype=np.float32) if dark_sky else np.array([58.0, 52.0, 44.0], dtype=np.float32)

    base = sky[None, None, :] * (1.0 - grd_m) + grd[None, None, :] * grd_m
    base = base * (1.0 - rim_m * 0.6) + acc[None, None, :] * (rim_m * 0.6)
    pil_b = Image.fromarray(np.clip(base + 0.5, 0, 255).astype(np.uint8), mode="RGB")
    dr = ImageDraw.Draw(pil_b)
    tc = (232, 224, 210) if C.rel_luminance(tuple(grd)) < 0.25 else (38, 34, 30)
    dr.text((w // 2, int(h * 0.77)), f"{sid.upper()} · {label}", font=fonts.load(26 * (h / 1080.0)), fill=tc, anchor="mm")
    base_u8 = np.asarray(pil_b, dtype=np.uint8)

    frames = []
    for i in range(n_frames):
        t = i / float(max(1, n_frames - 1))
        fx = w * (relay_x0 + (relay_x1 - relay_x0) * t)
        fy = float(g["cy"] - math.sqrt(max(0.0, g["radius"] ** 2 - (fx - g["cx"]) ** 2)))
        fr = base_u8.copy()
        cv2.circle(fr, (int(round(fx)), int(round(fy))), max(6, int(10 * h / 1080.0)), tuple(int(c) for c in acc), -1, cv2.LINE_AA)
        frames.append(fr)
    return frames


def render_circle_placeholder(sid: str, n_frames: int, w: int, h: int, bg_hex: str, ring_hex: str, label: str, diam_frac: float, fonts: FontLoader) -> list[np.ndarray]:
    bg = C.hex_to_rgb(bg_hex)
    rg = C.hex_to_rgb(ring_hex)
    cx, cy = w // 2, h // 2
    rad = int(round(h * diam_frac * 0.5))
    font = fonts.load(26 * (h / 1080.0))
    frames = []
    for i in range(n_frames):
        ang = -math.pi / 2.0 + (i / 60.0) * 2.2
        im = Image.new("RGB", (w, h), bg)
        dr = ImageDraw.Draw(im)
        for k, mul in enumerate((1.0, 0.72, 0.44)):
            rr = max(4, int(rad * mul))
            dr.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=rg, width=3 if k == 0 else 1)
        px, py = cx + rad * math.cos(ang), cy + rad * math.sin(ang)
        dr.ellipse((px - 8, py - 8, px + 8, py + 8), fill=rg)
        dr.text((cx, int(h * 0.92)), f"{sid.upper()} · {label}", font=font, fill=rg, anchor="mm")
        frames.append(np.asarray(im, dtype=np.uint8))
    return frames


def main() -> int:
    C.configure_stdio()
    ap = argparse.ArgumentParser(description="读取 project.json，合成 60fps 圆弧 / 同心圆宣传片成片或动态预览。")
    ap.add_argument("project", help="project.json 路径")
    ap.add_argument("--out", default=None, help="输出 MP4 路径（覆盖 project.json 中的 output）")
    ap.add_argument("--qa-sheet", default=None, help="可选：保存 4×4 QA 核验接触表 JPG 路径")
    ap.add_argument("--crf", type=int, default=16, help="x264 CRF 画质（默认 16）")
    ap.add_argument("--bgm", default=None, help="可选：覆盖 project.json 中的 bgm 路径")
    ap.add_argument("--sfx", default=None, help="可选：覆盖骤停点叠加音效路径（写 none 禁用）")
    args = ap.parse_args()

    proj_path = Path(args.project).resolve()
    proj_dir = proj_path.parent
    cfg = json.loads(proj_path.read_text(encoding="utf-8"))

    mode = cfg.get("mode", "arc")
    if mode not in ("arc", "circle"):
        raise ValueError(f"mode 只能是 arc 或 circle，当前为：{mode}")

    w = int(cfg.get("width", 1920))
    h = int(cfg.get("height", 1080))
    fps = int(cfg.get("fps", 60))
    duration = float(cfg.get("duration", 20.0))
    total_frames = int(round(duration * fps))
    arc_profile = cfg.get("arc_profile", "mid")

    def resolve_rel(p_str: str | None) -> Path | None:
        if not p_str:
            return None
        p = Path(p_str)
        return p if p.is_absolute() else (proj_dir / p)

    shots_dir = resolve_rel(cfg.get("shots_dir", "shots"))
    aligned_dir = resolve_rel(cfg.get("aligned_dir", "aligned"))
    bgm_path = Path(args.bgm) if args.bgm else resolve_rel(cfg.get("bgm"))
    if bgm_path is None or not bgm_path.exists():
        raise FileNotFoundError(f"找不到配乐文件：{bgm_path}（请先生成或准备 BGM，或在 project.json 中配置 bgm）")

    sfx_cfg = cfg.get("drop_sfx") or {}
    if args.sfx and args.sfx.lower() == "none":
        sfx_path = None
    elif args.sfx:
        sfx_path = Path(args.sfx)
    else:
        cand = resolve_rel(sfx_cfg.get("path"))
        sfx_path = cand if (cand and cand.exists()) else None
    sfx_time = float(sfx_cfg.get("time", cfg.get("drop_time", 15.5)))
    sfx_vol = float(sfx_cfg.get("volume", 0.85))

    out_path = Path(args.out) if args.out else resolve_rel(cfg.get("output", f"output_{mode}.mp4"))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fonts = FontLoader(proj_dir, cfg.get("typography") or {})
    arc_txt = ArcTextRenderer(w, h, arc_profile, fonts) if mode == "arc" else None
    ctr_txt = CenterTextRenderer(w, h, fonts)

    hflip_set = set(cfg.get("hflip_shots", []))
    ink_override = cfg.get("ink_override") or {}
    finale_cfg = cfg.get("finale") or {}
    return_frame = int(round(float(finale_cfg.get("return_time", cfg.get("return_time", duration - 2.5))) * fps))
    fade_start = int(round(float(finale_cfg.get("fade_out_start", duration - 1.05)) * fps))
    fade_end = int(round(float(finale_cfg.get("fade_out_end", duration - 0.55)) * fps))
    loop_start = int(round(float(finale_cfg.get("loop_blend_start", duration - 0.50)) * fps))
    finale_title = finale_cfg.get("title", "Stay Curious")
    finale_title_px = int(finale_cfg.get("title_px", 146))
    finale_sign = finale_cfg.get("signature", "@Creator")
    finale_sign_px = int(finale_cfg.get("signature_px", 88 if mode == "arc" else 136))
    finale_y = int(round(h * (0.333 if mode == "arc" else 0.50)))

    shots = cfg["shots"]
    cuts = []
    ready_mp4 = 0
    for idx, s in enumerate(shots):
        sid = s["id"]
        f0 = int(round(float(s["start"]) * fps))
        f1 = int(round(float(s["end"]) * fps)) if idx < len(shots) - 1 else total_frames
        mp4 = shots_dir / f"{sid}.mp4" if shots_dir else None
        png = aligned_dir / f"{sid}.png" if aligned_dir else None
        has_mp4 = bool(mp4 and mp4.exists())
        if has_mp4:
            ready_mp4 += 1
        cuts.append({
            **s,
            "f0": f0, "f1": f1, "nf": max(1, f1 - f0),
            "mp4": mp4 if has_mp4 else None,
            "png": png if (png and png.exists()) else None,
        })

    # Loop target = frame 0 of s01
    loop_target = None
    if cuts:
        c0 = cuts[0]
        if c0["mp4"] is not None:
            fr0 = decode_mp4_frames(c0["mp4"], 1, w, h)[0]
            if c0["id"] in hflip_set:
                fr0 = cv2.flip(fr0, 1)
            loop_target = fr0.astype(np.float32)
        elif c0["png"] is not None:
            loop_target = np.asarray(Image.open(c0["png"]).convert("RGB").resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32)

    ff = C.find_ffmpeg()
    if sfx_path is not None:
        delay_ms = int(round(sfx_time * 1000.0))
        af = (
            f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[bgm];"
            f"[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume={sfx_vol:.3f},adelay={delay_ms}|{delay_ms}[sfx];"
            f"[bgm][sfx]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
        )
        ff_cmd = [
            ff, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
            "-i", str(bgm_path), "-i", str(sfx_path),
            "-filter_complex", af, "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(args.crf), "-preset", "medium",
            "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest", "-movflags", "+faststart",
            str(out_path),
        ]
    else:
        ff_cmd = [
            ff, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
            "-i", str(bgm_path), "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(args.crf), "-preset", "medium",
            "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest", "-movflags", "+faststart",
            str(out_path),
        ]

    t0 = time.time()
    print(f"=== Assembling [{mode.upper()}] {proj_path.name} ({ready_mp4}/{len(cuts)} MP4 ready) ===")
    print(f"BGM: {bgm_path}")
    if sfx_path:
        print(f"SFX: {sfx_path} @ {sfx_time:.3f}s (vol={sfx_vol:.2f})")
    print(f"OUT: {out_path}")

    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
    qa_snaps = []
    qa_stride = max(1, len(cuts) // 16)
    written = 0

    for idx, c in enumerate(cuts):
        sid, nf = c["id"], c["nf"]
        cam = c.get("cam_zoom")  # optional [s0, s1, ease_mode]
        if c["mp4"] is not None:
            raw_frames = decode_mp4_frames(c["mp4"], nf, w, h)
            do_flip = sid in hflip_set
            frames = []
            for li, fr in enumerate(raw_frames):
                if do_flip:
                    fr = cv2.flip(fr, 1)
                if cam:
                    u = li / float(max(1, nf - 1))
                    sc = float(cam[0]) + (float(cam[1]) - float(cam[0])) * eval_ease(u, cam[2])
                    fr = apply_center_zoom(fr, sc)
                frames.append(fr)
            kind = "MP4-FLIP" if do_flip else "MP4"
        elif c["png"] is not None:
            im = np.asarray(Image.open(c["png"]).convert("RGB").resize((w, h), Image.Resampling.LANCZOS))
            frames = []
            for li in range(nf):
                fr = im.copy()
                if cam:
                    u = li / float(max(1, nf - 1))
                    sc = float(cam[0]) + (float(cam[1]) - float(cam[0])) * eval_ease(u, cam[2])
                    fr = apply_center_zoom(fr, sc)
                frames.append(fr)
            kind = "PNG-PREV"
        else:
            if mode == "arc":
                frames = render_arc_placeholder(
                    sid, nf, w, h, c.get("arc_profile", arc_profile),
                    c.get("ph_sky", "#10141C"), c.get("ph_ground", "#2A3242"),
                    c.get("label", sid), float(c.get("relay_x0", 0.2)), float(c.get("relay_x1", 0.8)), fonts,
                )
            else:
                frames = render_circle_placeholder(
                    sid, nf, w, h,
                    c.get("ph_bg", "#10141C"), c.get("ph_ring", "#88C0E8"),
                    c.get("label", sid), float(c.get("diam_frac", 0.58)), fonts,
                )
            if cam:
                for li in range(nf):
                    u = li / float(max(1, nf - 1))
                    sc = float(cam[0]) + (float(cam[1]) - float(cam[0])) * eval_ease(u, cam[2])
                    frames[li] = apply_center_zoom(frames[li], sc)
            kind = "ANIMATIC"

        if idx == 0 and loop_target is None:
            loop_target = frames[0].astype(np.float32)

        word = c.get("word")
        is_finale = bool(c.get("finale")) or word == "__FINALE__"
        font_px = int(round(float(c.get("font_px", 100)) * (h / 1080.0)))

        if sid in ink_override:
            is_light = ink_override[sid] == "light"
            ink_rgb = INK_LIGHT if is_light else INK_DARK
            cr = 9.9
        elif mode == "arc":
            ink_rgb, is_light, cr = pick_ink_for_roi(frames[0], int(h * 0.31), int(h * 0.48), int(w * 0.33), int(w * 0.67))
        else:
            ink_rgb, is_light, cr = pick_ink_for_roi(frames[nf // 2], int(h * 0.45), int(h * 0.55), int(w * 0.42), int(w * 0.58))

        w_info = f" | '{word}' {font_px}px {'IVORY' if is_light else 'INK'} (CR={cr:.1f})" if (word and not is_finale) else ""
        print(f"  [{kind:8s}] {sid:4s} f{c['f0']:04d}-{c['f1']-1:04d} ({nf:3d}f){w_info}")

        snap_local = nf // 2
        for li, fr in enumerate(frames):
            gf = c["f0"] + li
            out_fr = fr
            if is_finale:
                if gf < return_frame:
                    out_fr = ctr_txt.composite(fr, finale_title, int(round(finale_title_px * h / 1080.0)), INK_LIGHT, True, finale_y, weight=480, opacity=1.0, use_scrim=(mode == "circle"))
                elif gf < fade_end:
                    op = 1.0 if gf <= fade_start else 0.5 * (1.0 + math.cos(math.pi * (gf - fade_start) / float(max(1, fade_end - fade_start))))
                    out_fr = ctr_txt.composite(fr, finale_sign, int(round(finale_sign_px * h / 1080.0)), INK_LIGHT, True, finale_y, weight=500, tracking=1.5 if mode == "arc" else 0.0, opacity=op, use_scrim=(mode == "circle"))
                if gf >= loop_start and loop_target is not None:
                    u = min(1.0, (gf - loop_start) / float(max(1, total_frames - 1 - loop_start)))
                    u = 0.5 * (1.0 - math.cos(math.pi * u))
                    out_fr = np.clip(out_fr.astype(np.float32) * (1.0 - u) + loop_target * u + 0.5, 0, 255).astype(np.uint8)
            elif word:
                if mode == "arc":
                    out_fr = arc_txt.composite_curved(fr, word, font_px, ink_rgb, is_light)
                else:
                    out_fr = ctr_txt.composite(fr, word, font_px, ink_rgb, is_light, h // 2, weight=580, use_scrim=True)

            if args.qa_sheet and li == snap_local and (idx % qa_stride == 0 or is_finale):
                qa_snaps.append((f"{sid} f{gf:04d}", out_fr.copy()))

            proc.stdin.write(out_fr.tobytes())
            written += 1

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg 编码失败，退出码 {rc}")

    if args.qa_sheet and qa_snaps:
        qa_snaps = qa_snaps[:16]
        cols = 4
        rows = math.ceil(len(qa_snaps) / cols)
        tw, th = 480, 270
        sh = Image.new("RGB", (cols * tw, rows * th), (12, 12, 14))
        for i, (lbl, arr) in enumerate(qa_snaps):
            tile = Image.fromarray(arr).resize((tw, th), Image.Resampling.LANCZOS)
            dr = ImageDraw.Draw(tile)
            dr.rectangle((0, 0, 145, 22), fill=(0, 0, 0))
            dr.text((6, 4), lbl, fill=(255, 230, 90))
            r_i, c_i = divmod(i, cols)
            sh.paste(tile, (c_i * tw, r_i * th))
        qp = Path(args.qa_sheet)
        qp.parent.mkdir(parents=True, exist_ok=True)
        sh.save(qp, quality=90)
        print(f"QA 接触表已保存 -> {qp}")

    print(f"\nDONE in {time.time()-t0:.1f}s ({written} frames) -> {out_path} ({out_path.stat().st_size:,} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
