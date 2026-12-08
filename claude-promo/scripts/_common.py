#!/usr/bin/env python3
"""Shared cross-platform utilities for the claude-promo skill."""
from __future__ import annotations

import math
import os
import platform
import shutil
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent

# Standard 16:9 guide geometry (all three arcs share the exact top horizontal tangent at x=50%, y=50%)
# edge_y_frac = y-coordinate (fraction of frame height) where the arc exits x=0 and x=W.
ARC_PROFILES = {
    "flat": {
        "edge_y_frac": 0.56,
        "label": "平缓大圆弧（远景：太空地球、海平面、宽广沙丘）",
        "filename": "arc-flat-2048x1152.png",
    },
    "mid": {
        "edge_y_frac": 0.65,
        "label": "标准中圆弧（中景：山脊、砖窑拱顶、表盘旋钮、陶坯）",
        "filename": "arc-mid-2048x1152.png",
    },
    "steep": {
        "edge_y_frac": 0.78,
        "label": "陡峭小圆弧（微距：水果表皮、蛋壳、绒毛球、显微细胞）",
        "filename": "arc-steep-2048x1152.png",
    },
}

# Concentric circle profiles (all share exact center at x=50%, y=50%, diameter varies naturally)
CIRCLE_PROFILES = {
    "small": {
        "diam_h_frac": 0.382,
        "label": "小圆（约 38% 屏高：瞳孔、台风眼、露珠）",
        "filename": "circle-small-38pct.png",
    },
    "mid": {
        "diam_h_frac": 0.580,
        "label": "中圆（约 58% 屏高：花蕊、蜂巢、球类、满月）",
        "filename": "circle-mid-58pct.png",
    },
    "ripples": {
        "diam_h_frac": 1.000,
        "label": "满屏同心环（水波涟漪、古树年轮、蛛网、星轨）",
        "filename": "circle-full-ripples.png",
    },
}


def py_cmd() -> str:
    """Return a clean platform-appropriate Python command hint."""
    return "py -3" if platform.system() == "Windows" else "python3"


def find_bin(name: str, env_var: str | None = None) -> str:
    """Locate ffmpeg / ffprobe / blender cross-platform via env var, PATH, or common install dirs."""
    if env_var and os.environ.get(env_var):
        p = Path(os.environ[env_var])
        if p.exists():
            return str(p)
    found = shutil.which(name)
    if found:
        return found
    candidates = []
    if platform.system() == "Darwin":
        candidates += [f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}"]
        if name == "blender":
            candidates.append("/Applications/Blender.app/Contents/MacOS/Blender")
    elif platform.system() == "Windows":
        exe = f"{name}.exe"
        candidates += [
            Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "ffmpeg/bin" / exe,
            Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links" / exe,
        ]
    for c in candidates:
        cp = Path(c)
        if cp.exists():
            return str(cp)
    raise FileNotFoundError(
        f"找不到 {name}。请先安装并加入 PATH，或通过环境变量 {env_var or name.upper() + '_BIN'} 指定路径。"
    )


def find_ffmpeg() -> str:
    return find_bin("ffmpeg", "FFMPEG_BIN")


def find_ffprobe() -> str:
    return find_bin("ffprobe", "FFPROBE_BIN")


def arc_geometry(width: int = 1920, height: int = 1080, profile: str = "mid", apex_y_frac: float = 0.50):
    """Compute exact circle center (cx, cy), radius R, and half-angle (rad) for a co-tangent horizon arc.

    Apex is strictly locked at (width / 2, height * apex_y_frac), and the arc exits the left/right edges
    at y = height * edge_y_frac.
    """
    if profile not in ARC_PROFILES:
        raise ValueError(f"Unknown arc profile '{profile}'. Expected one of: {list(ARC_PROFILES)}")
    edge_y_frac = ARC_PROFILES[profile]["edge_y_frac"]
    cx = width / 2.0
    apex_y = height * apex_y_frac
    edge_y = height * edge_y_frac
    sagitta = edge_y - apex_y
    if sagitta <= 0:
        raise ValueError("edge_y_frac must be greater than apex_y_frac")
    half_w = width / 2.0
    radius = (half_w * half_w + sagitta * sagitta) / (2.0 * sagitta)
    cy = apex_y + radius
    half_angle = math.asin(min(1.0, half_w / radius))
    return {
        "cx": cx,
        "cy": cy,
        "radius": radius,
        "apex_y": apex_y,
        "edge_y": edge_y,
        "sagitta": sagitta,
        "half_angle": half_angle,
        "diam_over_width": (2.0 * radius) / float(width),
    }


def blender_arc_geometry(profile: str = "mid", ortho_scale: float = 16.0, aspect: float = 16.0 / 9.0):
    """Compute exact Blender world coordinates for an orthographic camera facing +Y.

    Camera at (0, -D, 0), Rotation (pi/2, 0, 0), Orthographic Scale = ortho_scale (HORIZONTAL).
    Visible X in [-ortho_scale/2, +ortho_scale/2], Z in [-H_world/2, +H_world/2].
    Apex is strictly locked at world (0, 0, 0).
    """
    edge_y_frac = ARC_PROFILES[profile]["edge_y_frac"]
    half_w = ortho_scale / 2.0
    world_h = ortho_scale / aspect
    sagitta = (edge_y_frac - 0.50) * world_h
    radius = (half_w * half_w + sagitta * sagitta) / (2.0 * sagitta)
    return {
        "center": (0.0, 0.0, -radius),
        "radius": radius,
        "apex": (0.0, 0.0, 0.0),
        "edge_z": -sagitta,
        "half_w": half_w,
        "half_h": world_h / 2.0,
        "half_angle": math.asin(min(1.0, half_w / radius)),
    }


def hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rel_luminance(rgb: tuple[float, float, float]) -> float:
    vals = []
    for c in rgb:
        v = c / 255.0
        vals.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]


def contrast_ratio(rgb1: tuple[float, float, float], rgb2: tuple[float, float, float]) -> float:
    l1, l2 = sorted([rel_luminance(rgb1), rel_luminance(rgb2)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def find_serif_font(explicit_path: str | Path | None = None, prefer_ascii_italic: bool = False, search_dirs: list[Path] | None = None) -> Path | None:
    """Find a serif font cross-platform without hardcoding private machine paths."""
    if explicit_path:
        p = Path(explicit_path)
        if p.exists():
            return p

    local_dirs = [Path.cwd() / "fonts", SKILL_ROOT / "fonts"]
    if search_dirs:
        local_dirs = [Path(d) for d in search_dirs] + local_dirs

    if prefer_ascii_italic:
        local_names = [
            "CormorantGaramond-Italic.ttf",
            "CormorantGaramond-Italic-VF.ttf",
            "InstrumentSerif-Italic.ttf",
            "PlayfairDisplay-Italic-VF.ttf",
            "PlayfairDisplay-Italic.ttf",
        ]
    else:
        local_names = [
            "NotoSerifSC-VF.ttf",
            "NotoSerifSC-Regular.ttf",
            "NotoSerifSC-SemiBold.otf",
            "SourceHanSerifSC-Regular.otf",
        ]

    for d in local_dirs:
        if not d.is_dir():
            continue
        for name in local_names:
            cand = d / name
            if cand.exists():
                return cand

    sys_candidates: list[str] = []
    system = platform.system()
    if system == "Windows":
        wf = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        if prefer_ascii_italic:
            sys_candidates += [str(wf / f) for f in ("georgiai.ttf", "timesi.ttf", "palai.ttf", "georgia.ttf")]
        else:
            sys_candidates += [str(wf / f) for f in ("simsun.ttc", "STSONG.TTF", "msyh.ttc", "georgia.ttf")]
    elif system == "Darwin":
        if prefer_ascii_italic:
            sys_candidates += [
                "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
                "/System/Library/Fonts/Supplemental/Baskerville.ttc",
                "/System/Library/Fonts/Times.ttc",
            ]
        else:
            sys_candidates += [
                "/System/Library/Fonts/Songti.ttc",
                "/System/Library/Fonts/STHeiti Light.ttc",
                "/System/Library/Fonts/Supplemental/Songti.ttc",
                "/System/Library/Fonts/PingFang.ttc",
            ]
    else:
        if prefer_ascii_italic:
            sys_candidates += [
                "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSerifItalic.ttf",
            ]
        else:
            sys_candidates += [
                "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
                "/usr/share/fonts/truetype/noto/NotoSerifSC-Regular.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            ]

    for c in sys_candidates:
        if Path(c).exists():
            return Path(c)
    return None


def measure_lufs(audio, sr: int = 48000) -> float:
    """Measure integrated loudness in LUFS. Uses pyloudnorm if installed, else ITU-R BS.1770 K-weighted fallback."""
    import numpy as np

    arr = np.asarray(audio, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr[:, None]
    try:
        import pyloudnorm as pyln  # type: ignore

        meter = pyln.Meter(sr)
        return float(meter.integrated_loudness(arr))
    except ImportError:
        pass

    # Pure-SciPy ITU-R BS.1770-4 K-weighting approximation (high-shelf +1.5kHz & highpass 38Hz)
    from scipy.signal import butter, lfilter, sosfilt

    # Stage 1: +4 dB high-shelf around 1681 Hz
    f0 = 1681.974450955533
    g_db = 3.999843853973347
    q = 0.7071752369554196
    a_lin = 10.0 ** (g_db / 40.0)
    w0 = 2.0 * math.pi * f0 / sr
    cw, al = math.cos(w0), math.sin(w0) / (2.0 * q)
    sq = 2.0 * math.sqrt(a_lin) * al
    b = [a_lin * ((a_lin + 1) + (a_lin - 1) * cw + sq), -2 * a_lin * ((a_lin - 1) + (a_lin + 1) * cw), a_lin * ((a_lin + 1) + (a_lin - 1) * cw - sq)]
    a = [(a_lin + 1) - (a_lin - 1) * cw + sq, 2 * ((a_lin - 1) - (a_lin + 1) * cw), (a_lin + 1) - (a_lin - 1) * cw - sq]
    y = lfilter(np.array(b) / a[0], np.array(a) / a[0], arr, axis=0)
    # Stage 2: 2nd-order RLB high-pass at 38 Hz
    sos = butter(2, 38.13547087602444, "high", fs=sr, output="sos")
    y = sosfilt(sos, y, axis=0)
    # 400ms overlapping blocks with -70 LUFS absolute gate
    blk = max(1, int(round(0.4 * sr)))
    hop = max(1, int(round(0.1 * sr)))
    powers = []
    for i in range(0, max(1, len(y) - blk + 1), hop):
        seg = y[i : i + blk]
        z = float(np.sum(np.mean(seg ** 2, axis=0)))
        if z > 0 and (-0.691 + 10.0 * math.log10(z)) > -70.0:
            powers.append(z)
    if not powers:
        return -70.0
    rel_thr = -0.691 + 10.0 * math.log10(float(np.mean(powers))) - 10.0
    gated = [z for z in powers if (-0.691 + 10.0 * math.log10(z)) > rel_thr]
    mean_z = float(np.mean(gated)) if gated else float(np.mean(powers))
    return -0.691 + 10.0 * math.log10(max(mean_z, 1e-12))


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass
