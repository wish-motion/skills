#!/usr/bin/env python3
"""按需下载全部公共领域（CC0-1.0）真乐器录音采样到 samples/（已存在自动跳过，断网可重跑断点续传）。

采样来源（全部 CC0 可商用、免署名）：
- VCSL (https://github.com/sgossner/VCSL) — Git 稀疏检出所需乐器文件夹
- VSCO-2-CE (https://github.com/sgossner/VSCO-2-CE) — Git 稀疏检出所需乐器文件夹
- BigSoundBank 八音盒 15 音 (1865–1879, FLAC) — 可加 --skip-musicbox 跳过

用法：
    python3 tools/fetch.py                                        # 拉取 instruments.py 登记的全部 CC0 采样
    python3 tools/fetch.py --skip-musicbox                        # 仅从 GitHub 拉取 VCSL + VSCO-2-CE
    python3 tools/fetch.py --add VCSL "Idiophones/Struck Idiophones/Xylophone"  # 追加单个新乐器文件夹
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import instruments  # noqa: E402
from sampler import configure_stdio  # noqa: E402

REPOS = {
    "VCSL": "https://github.com/sgossner/VCSL.git",
    "VSCO-2-CE": "https://github.com/sgossner/VSCO-2-CE.git",
}
MUSICBOX_IDS = range(1865, 1880)
GIT = ["git", "-c", "core.longpaths=true", "-c", "core.quotepath=false"]


def git(repo: Path, *args, **kw):
    return subprocess.run([*GIT, "-C", str(repo), *args], check=True, **kw)


def sparse(samples_dir: Path, lib: str, folders: list[str]) -> None:
    repo = samples_dir / lib
    samples_dir.mkdir(parents=True, exist_ok=True)
    if not (repo / ".git").exists():
        subprocess.run([*GIT, "clone", "-q", "--filter=blob:none", "--no-checkout", "--depth", "1", REPOS[lib], str(repo)], check=True)
        git(repo, "config", "core.longpaths", "true")
        git(repo, "sparse-checkout", "init", "--no-cone")
        git(repo, "sparse-checkout", "set", "/LICENSE*", "/README*")
    have = git(repo, "sparse-checkout", "list", capture_output=True, text=True, encoding="utf-8").stdout.split("\n")
    need = [f"/{f}/" for f in folders if f"/{f}/" not in have]
    if need:
        git(repo, "sparse-checkout", "add", *need)
    git(repo, "checkout", "-q")
    print(f"[OK] {lib}：共 {len(folders)} 个乐器目录（本次新增 {len(need)} 个）")


def get_url(url: str, tries: int = 5) -> bytes:
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            return urllib.request.urlopen(req, timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429, 503) or k == tries - 1:
                raise
            time.sleep(10 * (2 ** k))
    raise RuntimeError(f"下载失败：{url}")


def fetch_musicbox(samples_dir: Path) -> None:
    d = samples_dir / "musicbox"
    d.mkdir(parents=True, exist_ok=True)
    n = 0
    for i in MUSICBOX_IDS:
        f = d / f"{i}.flac"
        if not f.exists():
            data = get_url(f"https://bigsoundbank.com/UPLOAD/flac/{i}.flac")
            part = f.with_suffix(".part")
            part.write_bytes(data)
            part.replace(f)
            n += 1
            time.sleep(2)
    print(f"[OK] 八音盒（BigSoundBank CC0）：15 音（本次新增 {n} 个）")


def run_step(label: str, fn, *args) -> bool:
    t0 = time.time()
    try:
        fn(*args)
        print(f"  {label} 完成（{time.time() - t0:.1f}s）")
        return True
    except Exception as e:
        print(f"[ERR] {label} 失败：{type(e).__name__}: {e}（请检查网络后重跑断点续传）", file=sys.stderr)
        return False


def main() -> int:
    configure_stdio()
    ap = argparse.ArgumentParser(description="按需下载 CC0 公共领域真乐器录音采样。")
    ap.add_argument("--samples-dir", default=str(instruments.SAMPLES), help="采样存放目录（默认 <skill>/samples）")
    ap.add_argument("--skip-musicbox", action="store_true", help="跳过 BigSoundBank 八音盒下载，只拉 GitHub VCSL/VSCO")
    ap.add_argument("--add", nargs=2, metavar=("LIB", "FOLDER"), help="追加拉取单个目录，如 --add VCSL 'Idiophones/Struck Idiophones/Xylophone'")
    args = ap.parse_args()

    sdir = Path(args.samples_dir)
    if args.add:
        lib, folder = args.add
        ok = [run_step(lib, sparse, sdir, lib, [folder.replace("\\", "/").strip("/")])]
    else:
        ok = []
        if not args.skip_musicbox:
            ok.append(run_step("八音盒 (BigSoundBank)", fetch_musicbox, sdir))
        for lib, flds in instruments.folders().items():
            ok.append(run_step(lib, sparse, sdir, lib, flds))
    return 0 if all(ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
