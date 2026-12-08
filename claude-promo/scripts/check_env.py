#!/usr/bin/env python3
"""检查制作圆弧 / 同心圆宣传片所需的本地环境。只检查、不自动安装。

用法：
    python3 scripts/check_env.py
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402


def main() -> int:
    C.configure_stdio()
    ok = True

    def check(good: bool, label: str, hint: str = "", optional: bool = False) -> None:
        nonlocal ok
        prefix = "✓" if good else ("○" if optional else "✗")
        tag = "（可选）" if optional else ""
        msg = f"{prefix} {tag}{label}"
        if not good and hint:
            msg += f"    → {hint}"
        print(msg)
        if not good and not optional:
            ok = False

    check(sys.version_info >= (3, 9), f"Python {sys.version.split()[0]}（需 3.9+）", "安装 Python 3.10 或更高版本")

    for tool, env_var, hint in [
        ("ffmpeg", "FFMPEG_BIN", "macOS: brew install ffmpeg；Windows: winget install ffmpeg；Linux: apt install ffmpeg"),
        ("ffprobe", "FFPROBE_BIN", "随 ffmpeg 一起安装"),
    ]:
        try:
            p = C.find_bin(tool, env_var)
            check(True, f"{tool}: {p}")
        except FileNotFoundError:
            check(False, tool, hint)

    req_mods = [
        ("numpy", "numpy"),
        ("PIL", "Pillow"),
        ("cv2", "opencv-python-headless"),
        ("scipy", "scipy"),
        ("soundfile", "soundfile"),
        ("librosa", "librosa"),
    ]
    for mod, pkg in req_mods:
        check(importlib.util.find_spec(mod) is not None, f"Python 库 {mod}", f"pip install {pkg}")

    # Optional tools
    check(
        importlib.util.find_spec("pyloudnorm") is not None,
        "Python 库 pyloudnorm（精准 EBU R128 响度；未装时自动走内置 BS.1770 回退）",
        "pip install pyloudnorm",
        optional=True,
    )
    git_bin = shutil.which("git")
    check(bool(git_bin), f"git（拉取 CC0 真乐器采样用）: {git_bin or '未找到'}", "如需内置真乐器配乐引擎请安装 git", optional=True)

    try:
        bl = C.find_bin("blender", "BLENDER_BIN")
        ver = ""
        try:
            out = subprocess.run([bl, "--version"], capture_output=True, text=True, timeout=5).stdout.splitlines()
            if out:
                ver = f" ({out[0].strip()})"
        except Exception:
            pass
        check(True, f"Blender 3D{ver}: {bl}", optional=True)
    except FileNotFoundError:
        check(
            False,
            "Blender 3D（实体器物 3D 渲染通道）",
            "可选安装 Blender 4.2+/5.x（也可通过 Blender MCP 连接另一台电脑的 Blender）",
            optional=True,
        )

    cjk_font = C.find_serif_font(prefer_ascii_italic=False)
    en_font = C.find_serif_font(prefer_ascii_italic=True)
    check(bool(cjk_font), f"中文/通用衬线字体: {cjk_font or '未找到'}", "推荐下载免费商用 Noto Serif SC 放入 fonts/ 目录", optional=True)
    check(bool(en_font), f"英文艺术斜体衬线字体: {en_font or '未找到'}", "推荐下载免费商用 Cormorant Garamond Italic 放入 fonts/ 目录", optional=True)

    print(f"\n本机推荐 Python 命令：{C.py_cmd()}")
    print("环境全部就绪！" if ok else "存在必选缺失项（✗），请先征得用户同意后再安装：pip install -r requirements.txt")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
