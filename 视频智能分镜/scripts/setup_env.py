#!/usr/bin/env python3
"""视频智能分镜的一次性依赖准备与环境检查。

运行时的场景检测/切分完全本地、离线完成；只有运行 `--install` 安装
PySceneDetect、OpenCV 时需要联网下载一次依赖。

用法：
    python3 scripts/setup_env.py --check     # 只检查（默认）
    python3 scripts/setup_env.py --install   # 创建 .venv 并安装依赖
    python3 scripts/setup_env.py --install --force
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

try:
    from scene_split import (
        SceneSplitError,
        find_ffmpeg,
        find_ffprobe,
        find_scenedetect,
        get_scenedetect_version,
        get_tool_version,
        skill_root,
    )
except ImportError:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from scene_split import (  # type: ignore
        SceneSplitError,
        find_ffmpeg,
        find_ffprobe,
        find_scenedetect,
        get_scenedetect_version,
        get_tool_version,
        skill_root,
    )


MIN_PYTHON = (3, 9)
REQUIREMENTS_FILE = "requirements.txt"
VENV_DIRNAME = ".venv"


def _print_header() -> None:
    print("视频智能分镜 · 环境检查")
    print("-" * 56)


def _run_capture(command: List[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def python_version(python: str) -> Optional[Tuple[int, int, int]]:
    try:
        completed = _run_capture([
            python,
            "-c",
            "import sys; print('%d.%d.%d' % sys.version_info[:3])",
        ], timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    try:
        return tuple(int(part) for part in completed.stdout.strip().split("."))  # type: ignore[return-value]
    except ValueError:
        return None


def venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def ffmpeg_install_hint() -> str:
    if sys.platform == "darwin":
        return "brew install ffmpeg"
    if sys.platform.startswith("win"):
        return "winget install Gyan.FFmpeg  （或 choco install ffmpeg）"
    return "sudo apt-get install ffmpeg  （Fedora: sudo dnf install ffmpeg；Arch: sudo pacman -S ffmpeg）"


def check_environment() -> bool:
    """打印检查结果；返回是否全部就绪。"""
    _print_header()

    print(f"Python      {sys.version.split()[0]}  ({sys.executable})")

    try:
        ffmpeg = find_ffmpeg()
    except SceneSplitError as exc:
        print(f"ffmpeg      ❌ {exc}")
        ffmpeg = None
    if ffmpeg:
        version = get_tool_version([ffmpeg])
        print(f"ffmpeg      ✅ {ffmpeg}")
        if version:
            print(f"            {version}")
    else:
        print("ffmpeg      ❌ 未找到")
        print(f"            安装方法：{ffmpeg_install_hint()}")

    try:
        ffprobe = find_ffprobe()
    except SceneSplitError as exc:
        print(f"ffprobe     ⚠️  {exc}")
        ffprobe = None
    if ffprobe:
        print(f"ffprobe     ✅ {ffprobe}（可选，用于读取视频规格）")
    else:
        print("ffprobe     ⚠️  未找到（可选；不影响分镜，只影响规格信息展示）")

    try:
        scenedetect_cmd = find_scenedetect()
    except SceneSplitError as exc:
        print(f"scenedetect ❌ {exc}")
        scenedetect_cmd = None
    scenedetect_version = ""
    if scenedetect_cmd:
        scenedetect_version = get_scenedetect_version(scenedetect_cmd)
    if scenedetect_cmd and scenedetect_version:
        display = " ".join(scenedetect_cmd)
        print(f"scenedetect ✅ {display}")
        print(f"            {scenedetect_version}")
    else:
        print("scenedetect ❌ 未找到或无法运行")
        print("            安装方法：python3 scripts/setup_env.py --install")
        print("            若已安装仍报错，Linux 可能需要 libgl1/libglib2.0-0；"
              "详见 references/troubleshooting.md")

    ready = bool(ffmpeg) and bool(scenedetect_cmd) and bool(scenedetect_version)
    print("-" * 56)
    if ready:
        print("状态：✅ 环境就绪，可以开始分镜。")
        if not ffprobe:
            print("提示：ffprobe 缺失只会少显示分辨率/帧率信息，不影响镜头切分。")
    else:
        print("状态：❌ 环境未就绪，请按上面的提示补齐依赖。")
    return ready


def _choose_python(explicit_python: Optional[str]) -> str:
    if explicit_python:
        candidate = explicit_python
    else:
        # 优先使用启动本脚本的 Python；若版本过低，尝试 python3。
        candidate = sys.executable
        version = python_version(candidate)
        if version is None or version[:2] < MIN_PYTHON:
            fallback = shutil.which("python3")
            if fallback:
                candidate = fallback
    version = python_version(candidate)
    if version is None:
        raise RuntimeError(f"无法运行所选的 Python：{candidate}")
    if version[:2] < MIN_PYTHON:
        raise RuntimeError(
            f"需要 Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} 或更高版本，"
            f"当前 {candidate} 是 {'.'.join(map(str, version))}。"
        )
    return candidate


def _create_venv(python: str, venv_dir: Path, force: bool) -> None:
    if force and venv_dir.exists():
        shutil.rmtree(venv_dir)
    if venv_dir.exists():
        return

    uv = shutil.which("uv")
    if uv:
        print(f"→ 使用 uv 创建虚拟环境：{venv_dir}")
        completed = subprocess.run(
            [uv, "venv", "-p", python, str(venv_dir)],
            check=False,
        )
        if completed.returncode == 0:
            return
        print("uv 创建虚拟环境失败，改用 python -m venv……")

    print(f"→ 创建虚拟环境：{venv_dir}")
    completed = subprocess.run(
        [python, "-m", "venv", str(venv_dir)],
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "创建虚拟环境失败。Debian/Ubuntu 可能需要先安装："
            "sudo apt-get install python3-venv"
        )


def _install_requirements(python: str, venv_dir: Path) -> None:
    requirements = skill_root() / REQUIREMENTS_FILE
    if not requirements.is_file():
        raise RuntimeError(f"找不到依赖清单：{requirements}")

    py = str(venv_python(venv_dir))
    if not Path(py).is_file():
        raise RuntimeError(f"虚拟环境不完整，找不到：{py}")

    uv = shutil.which("uv")
    if uv:
        print("→ 使用 uv 安装 PySceneDetect + OpenCV（首次需要联网）……")
        command = [uv, "pip", "install", "--python", py, "-r", str(requirements)]
    else:
        print("→ 使用 pip 安装 PySceneDetect + OpenCV（首次需要联网）……")
        command = [py, "-m", "pip", "install", "--disable-pip-version-check", "-r", str(requirements)]

    completed = subprocess.run(command, check=False)
    if completed.returncode != 0 and uv:
        print("uv 安装失败，改用 pip 重试……")
        completed = subprocess.run(
            [py, "-m", "pip", "install", "--disable-pip-version-check", "-r", str(requirements)],
            check=False,
        )
    if completed.returncode != 0:
        raise RuntimeError(
            "依赖安装失败。请检查网络后重试；也可以手动执行：\n"
            f"  {py} -m pip install -r {requirements}"
        )


def install_environment(explicit_python: Optional[str], force: bool) -> bool:
    python = _choose_python(explicit_python)
    version = python_version(python)
    assert version is not None
    print("视频智能分镜 · 一次性依赖安装")
    print("-" * 56)
    print(f"Python：{python}（{'.'.join(map(str, version))}）")
    print("说明：安装依赖需要联网；安装完成后，分镜全过程完全离线。")

    root = skill_root()
    venv_dir = root / VENV_DIRNAME

    print("→ 检查 ffmpeg……")
    try:
        ffmpeg = find_ffmpeg()
    except SceneSplitError as exc:
        print(f"  ❌ {exc}")
        return False
    if ffmpeg:
        print(f"  ✅ {ffmpeg}")
    else:
        print("  ❌ 未找到 ffmpeg（PySceneDetect 切分视频必须用到）。")
        print(f"  请先安装：{ffmpeg_install_hint()}")
        print("  安装完成后重新运行本脚本。")
        return False

    try:
        _create_venv(python, venv_dir, force=force)
        _install_requirements(python, venv_dir)
    except (RuntimeError, OSError) as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return False

    print()
    ready = check_environment()
    if ready:
        print()
        print("安装完成。现在可以运行：")
        print("  python3 scripts/detect_scenes.py <视频文件>")
    return ready


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="检查或安装视频智能分镜的本地依赖（PySceneDetect + FFmpeg）。"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="只检查环境（默认行为）",
    )
    parser.add_argument(
        "--install",
        action="store_true",
        help="创建技能目录下的 .venv 并安装 PySceneDetect + OpenCV（需要联网）",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="与 --install 一起使用，删除并重建 .venv",
    )
    parser.add_argument(
        "--python",
        help="指定用于创建 .venv 的 Python 解释器路径（默认自动选择 3.9+）",
    )
    args = parser.parse_args(argv)

    try:
        if args.install:
            return 0 if install_environment(args.python, args.force) else 1
        return 0 if check_environment() else 1
    except (RuntimeError, OSError, SceneSplitError) as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
