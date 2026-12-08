#!/usr/bin/env python3
"""检查 real-music 所需的本地运行环境。只检查、不自动安装。"""
from __future__ import annotations

import importlib.util
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import instruments  # noqa: E402
from sampler import configure_stdio, ffmpeg  # noqa: E402


def main() -> int:
    configure_stdio()
    ok = True

    def check(good: bool, label: str, hint: str = "", optional: bool = False) -> None:
        nonlocal ok
        mark = "✓" if good else ("○" if optional else "✗")
        tag = "（可选）" if optional else ""
        print(f"{mark} {tag}{label}" + (f"    → {hint}" if (not good and hint) else ""))
        if not good and not optional:
            ok = False

    check(sys.version_info >= (3, 9), f"Python {sys.version.split()[0]}（需 3.9+）", "请安装 Python 3.10+")
    try:
        ff = ffmpeg()
        check(True, f"ffmpeg: {ff}")
    except SystemExit:
        check(False, "ffmpeg", "macOS: brew install ffmpeg；Windows: winget install ffmpeg；或设置 FFMPEG_BIN")

    for mod, pkg in [("numpy", "numpy"), ("scipy", "scipy"), ("soundfile", "soundfile"), ("librosa", "librosa")]:
        check(importlib.util.find_spec(mod) is not None, f"Python 库 {mod}", f"pip install {pkg}")

    check(
        importlib.util.find_spec("pyloudnorm") is not None,
        "Python 库 pyloudnorm（精准 EBU R128 响度；未装自动走内置 BS.1770 回退）",
        "pip install pyloudnorm",
        optional=True,
    )
    check(bool(shutil.which("git")), f"git（稀疏拉取 CC0 采样库用）: {shutil.which('git') or '未找到'}", "安装 git", optional=True)

    has_vcsl = (instruments.VCSL).exists()
    has_vsco = (instruments.VSCO).exists()
    check(has_vcsl and has_vsco, f"CC0 真乐器采样库（{instruments.SAMPLES}）", "运行 python3 tools/fetch.py 按需下载", optional=True)

    py = "py -3" if platform.system() == "Windows" else "python3"
    print(f"\n本机推荐命令：{py}")
    print("环境全部就绪！" if ok else "请征得用户同意后安装缺失项：pip install -r requirements.txt")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
