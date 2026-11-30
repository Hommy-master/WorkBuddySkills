#!/usr/bin/env python3
"""视频智能分镜的核心实现。

对应参考仓库 https://github.com/Hommy-master/SceneDetect 的 service.py：

    原仓库 _execute_scene_detection() 的核心命令是：
        scenedetect -i <video> detect-content --threshold <threshold> \
            --min-scene-len 2 split-video -o <output_dir> -q

本模块完全沿用这条命令与参数（threshold 默认 27、min-scene-len 固定为 2、
split-video 默认输出 $VIDEO_NAME-Scene-$SCENE_NUMBER.mp4）。注意：
PySceneDetect 里纯整数 `2` 表示 2 **帧**（不是 2 秒），参考仓库就是这种写法。
只做了三处与“本地技能”相关的适配：

1. 输入从视频 URL 改为本地文件路径（不再联网下载）；
2. 去掉 apiKey、积分校验、COS 上传，改为输出本地文件路径；
3. 在命令链里额外加一个 list-scenes，把精确的镜头边界保存为 scenes.csv，
   检测与切分参数保持不变。

脚本只使用 Python 标准库；真正的场景检测与切分由 PySceneDetect + FFmpeg
在本地完成。
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 与参考仓库保持一致的常量
# ---------------------------------------------------------------------------

# service.py: PRICE_PER_SECOND / EXEC_TIMEOUT
DEFAULT_THRESHOLD = 27          # schemas.py: threshold 默认 27
MIN_THRESHOLD = 1               # schemas.py: ge=1
MAX_THRESHOLD = 254             # schemas.py: le=254
MIN_SCENE_LEN = "2"             # service.py: --min-scene-len 2（PySceneDetect 纯整数 = 2 帧）
DEFAULT_TIMEOUT = 180           # service.py: EXEC_TIMEOUT = 180
DEFAULT_OUTPUT_ROOT = "video_scene_split_output"
SCENE_CSV_NAME = "scenes.csv"
SCENE_JSON_NAME = "scenes.json"
SUMMARY_JSON_NAME = "summary.json"

# exceptions.py: 保留原服务的错误码与文案
CODE_SUCCESS = 0
CODE_PARAM_VALIDATION_FAILED = 1001
CODE_VIDEO_SCENE_SPLIT_TIMEOUT = 1002
CODE_VIDEO_SCENE_SPLIT_FAILED = 2001
CODE_INTERNAL_SERVER_ERROR = 9998
CODE_UNKNOWN_ERROR = 9999

SKILL_VERSION = "1.1.0"


class SceneSplitError(Exception):
    """带错误码的业务异常，对应原仓库的 exceptions.CustomException。"""

    def __init__(self, code: int, message: str, detail: str = ""):
        self.code = code
        self.message = message
        self.detail = detail
        full = f"{message}: {detail}" if detail else message
        super().__init__(full)

    def as_dict(self) -> Dict[str, Any]:
        message = f"{self.message}: {self.detail}" if self.detail else self.message
        return {"code": self.code, "message": message}


# ---------------------------------------------------------------------------
# 路径与工具定位
# ---------------------------------------------------------------------------

def skill_root() -> Path:
    """技能根目录（scripts/ 的上一级）。"""
    return Path(__file__).resolve().parent.parent


def _resolve_env_executable(env_var: str) -> Optional[str]:
    """读取环境变量里的可执行文件路径；支持绝对路径或 PATH 中的命令名。"""
    value = os.environ.get(env_var)
    if not value:
        return None
    path = Path(value).expanduser()
    if path.is_file():
        return str(path)
    found = shutil.which(value)
    if found:
        return found
    raise SceneSplitError(
        CODE_INTERNAL_SERVER_ERROR,
        "系统内部错误",
        f"环境变量 {env_var} 指向的程序不存在：{value}",
    )


def find_ffmpeg() -> Optional[str]:
    """定位 ffmpeg。优先 FFMPEG_BIN，其次 PATH。"""
    return _resolve_env_executable("FFMPEG_BIN") or shutil.which("ffmpeg")


def find_ffprobe() -> Optional[str]:
    """定位 ffprobe。它只用于读取视频规格，缺失时不影响分镜。"""
    return _resolve_env_executable("FFPROBE_BIN") or shutil.which("ffprobe")


def find_scenedetect() -> Optional[List[str]]:
    """返回调用 PySceneDetect 的命令前缀。

    查找顺序：
    1. 环境变量 SCENEDETECT_BIN；
    2. 技能目录下的 .venv（setup_env.py --install 创建）；
    3. PATH 中的 scenedetect；
    4. 当前 Python 已安装 scenedetect 时，用 `python -m scenedetect`。
    """
    env_path = _resolve_env_executable("SCENEDETECT_BIN")
    if env_path:
        return [env_path]

    root = skill_root()
    candidates = [
        root / ".venv" / "bin" / "scenedetect",
        root / ".venv" / "Scripts" / "scenedetect.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return [str(candidate)]

    found = shutil.which("scenedetect")
    if found:
        return [found]

    try:
        if importlib.util.find_spec("scenedetect") is not None:
            return [sys.executable, "-m", "scenedetect"]
    except (ImportError, ValueError):
        pass
    return None


def _run(
    command: List[str],
    timeout: Optional[int],
    env: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess:
    """执行外部命令；超时与找不到程序时转换为带错误码的异常。"""
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout if timeout and timeout > 0 else None,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        stderr = _decode_timeout_output(exc.stderr)
        detail = f"超过 {timeout} 秒"
        if stderr:
            detail += f"；stderr: {_tail(stderr)}"
        raise SceneSplitError(
            CODE_VIDEO_SCENE_SPLIT_TIMEOUT,
            "视频场景分割超时",
            detail + "。可用 --timeout 0 关闭超时，或换更短的视频。",
        )
    except FileNotFoundError as exc:
        raise SceneSplitError(
            CODE_INTERNAL_SERVER_ERROR,
            "系统内部错误",
            f"找不到可执行文件：{command[0]}（{exc}）",
        )
    except OSError as exc:
        raise SceneSplitError(
            CODE_INTERNAL_SERVER_ERROR,
            "系统内部错误",
            f"无法执行 {command[0]}：{exc}",
        )


def _decode_timeout_output(value: Any) -> str:
    if not value:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _tail(text: str, limit: int = 1500) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return "..." + text[-limit:]


def get_tool_version(command: List[str], version_arg: str = "-version") -> str:
    """读取工具版本；失败时返回空字符串。"""
    try:
        completed = _run(command + [version_arg], timeout=30)
    except SceneSplitError:
        return ""
    if completed.returncode != 0:
        return ""
    lines = [line.strip() for line in (completed.stdout or "").splitlines() if line.strip()]
    return lines[0] if lines else ""


def get_scenedetect_version(command: List[str]) -> str:
    """读取 PySceneDetect 版本（scenedetect version / python -m scenedetect version）。"""
    for args in (["version"], ["--version"]):
        try:
            completed = _run(command + args, timeout=30)
        except SceneSplitError:
            continue
        if completed.returncode == 0:
            lines = [
                line.strip()
                for line in (completed.stdout or "").splitlines()
                if line.strip()
            ]
            for line in lines:
                if "PySceneDetect" in line:
                    return line.replace("[PySceneDetect]", "").strip()
            if lines:
                return lines[0]
    return ""


# ---------------------------------------------------------------------------
# 视频探测
# ---------------------------------------------------------------------------

def _parse_fraction(value: str) -> Optional[float]:
    """把 ffprobe 的 `30000/1001` 形式转成浮点数。"""
    if not value:
        return None
    try:
        if "/" in value:
            numerator, denominator = value.split("/", 1)
            denominator_value = float(denominator)
            if denominator_value == 0:
                return None
            return float(numerator) / denominator_value
        return float(value)
    except (ValueError, ZeroDivisionError):
        return None


def probe_video(video_path: Path) -> Dict[str, Any]:
    """用 ffprobe 读取视频规格；ffprobe 不可用或解析失败时返回空字典。"""
    try:
        ffprobe = find_ffprobe()
    except SceneSplitError:
        return {}
    if not ffprobe:
        return {}
    command = [
        ffprobe,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    try:
        completed = _run(command, timeout=60)
    except SceneSplitError:
        return {}
    if completed.returncode != 0:
        return {}
    try:
        data = json.loads(completed.stdout or "{}")
    except (ValueError, TypeError):
        return {}

    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    video_stream = next(
        (s for s in streams if s.get("codec_type") == "video"), {}
    )
    audio_stream = next(
        (s for s in streams if s.get("codec_type") == "audio"), {}
    )

    duration = None
    for source in (fmt.get("duration"), video_stream.get("duration")):
        try:
            if source not in (None, ""):
                duration = float(source)
                break
        except (TypeError, ValueError):
            continue

    result: Dict[str, Any] = {}
    if duration is not None:
        result["duration"] = round(duration, 6)
    if video_stream:
        width = video_stream.get("width")
        height = video_stream.get("height")
        if isinstance(width, int) and isinstance(height, int):
            result["width"] = width
            result["height"] = height
        fps = _parse_fraction(str(video_stream.get("avg_frame_rate") or ""))
        if fps is None:
            fps = _parse_fraction(str(video_stream.get("r_frame_rate") or ""))
        if fps is not None:
            result["fps"] = round(fps, 3)
        if video_stream.get("codec_name"):
            result["video_codec"] = video_stream["codec_name"]
        if video_stream.get("pix_fmt"):
            result["pix_fmt"] = video_stream["pix_fmt"]
    if audio_stream:
        result["has_audio"] = True
        if audio_stream.get("codec_name"):
            result["audio_codec"] = audio_stream["codec_name"]
    else:
        result["has_audio"] = False
    try:
        result["size_bytes"] = video_path.stat().st_size
    except OSError:
        pass
    return result


# ---------------------------------------------------------------------------
# 输出文件管理
# ---------------------------------------------------------------------------

def _scene_file_pattern(stem: str) -> "re.Pattern[str]":
    return re.compile(r"^" + re.escape(stem) + r"-Scene-(\d+)\.mp4$")


def clean_outputs(output_dir: Path, stem: str) -> None:
    """清理同一视频上一次生成的片段与清单，避免旧结果混入。

    只删除本技能会生成的文件：
    `<视频名>-Scene-NNN.mp4`、scenes.csv、scenes.json、summary.json。
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    pattern = _scene_file_pattern(stem)
    stale_names = {SCENE_CSV_NAME, SCENE_JSON_NAME, SUMMARY_JSON_NAME}
    for child in output_dir.iterdir():
        if not child.is_file():
            continue
        if child.name in stale_names or pattern.match(child.name):
            try:
                child.unlink()
            except OSError:
                pass


def collect_scene_files(output_dir: Path, stem: str) -> List[Path]:
    """收集输出片段，按场景编号数值排序（参考实现按字符串排序）。"""
    pattern = _scene_file_pattern(stem)
    found: List[Tuple[int, Path]] = []
    for child in output_dir.iterdir():
        match = pattern.match(child.name) if child.is_file() else None
        if match:
            found.append((int(match.group(1)), child))
    found.sort(key=lambda item: item[0])
    return [path for _, path in found]


# ---------------------------------------------------------------------------
# 场景检测与切分（参考实现的核心）
# ---------------------------------------------------------------------------

def build_scenedetect_command(
    scenedetect_cmd: List[str],
    video_path: Path,
    threshold: int,
    output_dir: Path,
) -> List[str]:
    """构造与参考仓库一致的命令链。

    参考仓库：
        scenedetect -i video detect-content --threshold 27 --min-scene-len 2 \
            split-video -o output -q

    本技能额外加入：
        list-scenes -o output -f scenes.csv -q
    用于保存精确的镜头边界，不改变检测与切分结果。
    """
    return list(scenedetect_cmd) + [
        "-i", str(video_path),
        "detect-content",
        "--threshold", str(threshold),
        "--min-scene-len", MIN_SCENE_LEN,
        "list-scenes",
        "-o", str(output_dir),
        "-f", SCENE_CSV_NAME,
        "-q",
        "split-video",
        "-o", str(output_dir),
        "-q",
    ]


def _subprocess_env() -> Optional[Dict[str, str]]:
    """让 PySceneDetect 能找到 FFMPEG_BIN 指定的 ffmpeg。

    PySceneDetect 内部固定调用 PATH 中的 `ffmpeg`，所以把自定义
    ffmpeg 的所在目录放到 PATH 最前面。自定义文件应命名为 ffmpeg。
    """
    custom = os.environ.get("FFMPEG_BIN")
    if not custom:
        return None
    ffmpeg_path = Path(custom).expanduser()
    if not ffmpeg_path.is_file():
        return None
    env = os.environ.copy()
    env["PATH"] = str(ffmpeg_path.parent) + os.pathsep + env.get("PATH", "")
    return env


def validate_threshold(threshold: int) -> None:
    if not isinstance(threshold, int) or not (MIN_THRESHOLD <= threshold <= MAX_THRESHOLD):
        raise SceneSplitError(
            CODE_PARAM_VALIDATION_FAILED,
            "参数校验失败",
            f"threshold 必须是 {MIN_THRESHOLD}～{MAX_THRESHOLD} 之间的整数"
            f"（默认 {DEFAULT_THRESHOLD}，值越小越灵敏），当前为 {threshold!r}",
        )


def build_sensitivity_info(threshold: int) -> Dict[str, Any]:
    """返回本次使用的灵敏度参数与调整建议，供报告和 JSON 使用。"""
    more_sensitive = (
        max(MIN_THRESHOLD, threshold - 9) if threshold > MIN_THRESHOLD else None
    )
    less_sensitive = (
        min(MAX_THRESHOLD, threshold + 8) if threshold < MAX_THRESHOLD else None
    )
    source = "默认值" if threshold == DEFAULT_THRESHOLD else "自定义"
    return {
        "threshold": threshold,
        "default": DEFAULT_THRESHOLD,
        "is_default": threshold == DEFAULT_THRESHOLD,
        "range": [MIN_THRESHOLD, MAX_THRESHOLD],
        "lower_is_more_sensitive": True,
        "more_sensitive_threshold": more_sensitive,
        "less_sensitive_threshold": less_sensitive,
        "summary": (
            f"当前灵敏度：threshold={threshold}"
            f"（{source}；值越小越灵敏）"
        ),
        "hint": (
            "切点太少（镜头被合并）时调小 threshold；"
            "切点太碎（误切太多）时调大 threshold。"
        ),
    }


def split_scenes(
    video_path: Path,
    threshold: int,
    output_dir: Path,
    timeout: int = DEFAULT_TIMEOUT,
) -> Dict[str, Any]:
    """执行参考实现的核心流程：检测镜头 → 切分为多个 MP4。

    Returns:
        {
            "files": [Path, ...],
            "command": [str, ...],
            "stdout": str,
            "stderr": str,
            "elapsed_seconds": float,
            "scenedetect_version": str,
        }
    """
    validate_threshold(threshold)

    scenedetect_cmd = find_scenedetect()
    if not scenedetect_cmd:
        raise SceneSplitError(
            CODE_INTERNAL_SERVER_ERROR,
            "系统内部错误",
            "未找到 PySceneDetect（scenedetect）。"
            "请先在技能目录运行 `python3 scripts/setup_env.py --install`。",
        )

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise SceneSplitError(
            CODE_INTERNAL_SERVER_ERROR,
            "系统内部错误",
            "未找到 ffmpeg。请先安装 FFmpeg（macOS: brew install ffmpeg；"
            "Debian/Ubuntu: sudo apt-get install ffmpeg），装好后重新运行。",
        )

    stem = video_path.stem
    clean_outputs(output_dir, stem)
    command = build_scenedetect_command(scenedetect_cmd, video_path, threshold, output_dir)

    started = time.time()
    try:
        completed = _run(command, timeout=timeout, env=_subprocess_env())
    except SceneSplitError as exc:
        if exc.code == CODE_VIDEO_SCENE_SPLIT_TIMEOUT:
            # 超时后子进程可能已写出部分片段，清理掉避免被误认为完整结果。
            clean_outputs(output_dir, stem)
        raise
    elapsed = time.time() - started

    if completed.returncode != 0:
        # 失败时清掉本轮已经写出的片段，避免把不完整结果当成分镜结果。
        clean_outputs(output_dir, stem)
        raise SceneSplitError(
            CODE_VIDEO_SCENE_SPLIT_FAILED,
            "视频场景分割失败",
            "PySceneDetect 返回码 "
            f"{completed.returncode}；stderr: {_tail(completed.stderr or '')}",
        )

    files = collect_scene_files(output_dir, stem)
    if not files:
        clean_outputs(output_dir, stem)
        raise SceneSplitError(
            CODE_VIDEO_SCENE_SPLIT_FAILED,
            "视频场景分割失败",
            "命令执行成功，但没有生成任何 `<视频名>-Scene-NNN.mp4` 片段。"
            f"stderr: {_tail(completed.stderr or '')}",
        )

    return {
        "files": files,
        "command": command,
        "stdout": completed.stdout or "",
        "stderr": completed.stderr or "",
        "elapsed_seconds": round(elapsed, 3),
        "scenedetect_version": get_scenedetect_version(scenedetect_cmd),
        "ffmpeg": ffmpeg,
    }


# ---------------------------------------------------------------------------
# scenes.csv 解析
# ---------------------------------------------------------------------------

def timecode_to_seconds(timecode: str) -> Optional[float]:
    """把 `HH:MM:SS.mmm` 转成秒；解析失败返回 None。"""
    if not timecode:
        return None
    parts = timecode.strip().split(":")
    try:
        if len(parts) == 3:
            hours, minutes, seconds = parts
            return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        if len(parts) == 2:
            minutes, seconds = parts
            return int(minutes) * 60 + float(seconds)
        return float(timecode)
    except (TypeError, ValueError):
        return None


def _first_int(value: str) -> Optional[int]:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _first_float(value: str) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_scene_csv(csv_path: Path) -> List[Dict[str, Any]]:
    """解析 PySceneDetect list-scenes 生成的 CSV。

    返回每条镜头的 start/end 时间、帧号与时长；解析失败返回空列表。
    """
    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
    except OSError:
        return []

    header_index = None
    headers: List[str] = []
    for index, row in enumerate(rows):
        if row and row[0].strip() == "Scene Number":
            header_index = index
            headers = [cell.strip() for cell in row]
            break
    if header_index is None:
        return []

    def column(row: List[str], name: str) -> str:
        if name not in headers:
            return ""
        position = headers.index(name)
        return row[position].strip() if position < len(row) else ""

    scenes: List[Dict[str, Any]] = []
    for row in rows[header_index + 1:]:
        if not row or not row[0].strip():
            continue
        scene_number = _first_int(row[0])
        if scene_number is None:
            continue

        start_time = _first_float(column(row, "Start Time (seconds)"))
        if start_time is None:
            start_time = timecode_to_seconds(column(row, "Start Timecode"))
        end_time = _first_float(column(row, "End Time (seconds)"))
        if end_time is None:
            end_time = timecode_to_seconds(column(row, "End Timecode"))
        duration = _first_float(column(row, "Length (seconds)"))
        if duration is None and start_time is not None and end_time is not None:
            duration = end_time - start_time

        scenes.append({
            "scene_number": scene_number,
            "start_frame": _first_int(column(row, "Start Frame")),
            "start_time": round(start_time, 6) if start_time is not None else None,
            "end_frame": _first_int(column(row, "End Frame")),
            "end_time": round(end_time, 6) if end_time is not None else None,
            "duration": round(duration, 6) if duration is not None else None,
            "length_frames": _first_int(column(row, "Length (frames)")),
        })
    return scenes


def _scene_duration_by_ffprobe(file_path: Path) -> Optional[float]:
    try:
        ffprobe = find_ffprobe()
    except SceneSplitError:
        return None
    if not ffprobe:
        return None
    try:
        completed = _run([
            ffprobe,
            "-v", "quiet",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(file_path),
        ], timeout=30)
    except SceneSplitError:
        return None
    if completed.returncode != 0:
        return None
    return _first_float((completed.stdout or "").strip())


def build_scene_records(
    csv_scenes: List[Dict[str, Any]],
    files: List[Path],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """把 CSV 场景边界与输出文件合并成结构化镜头记录。"""
    warnings: List[str] = []
    files_by_number = {index + 1: path for index, path in enumerate(files)}

    records: List[Dict[str, Any]] = []
    if csv_scenes:
        for scene in csv_scenes:
            scene_number = scene["scene_number"]
            file_path = files_by_number.get(scene_number)
            record = dict(scene)
            record["file"] = str(file_path) if file_path else None
            record["file_name"] = file_path.name if file_path else None
            record["file_size_bytes"] = file_path.stat().st_size if file_path else None
            records.append(record)
            if file_path is None:
                warnings.append(f"场景 {scene_number} 没有对应的输出文件。")
        if len(files) != len(csv_scenes):
            warnings.append(
                f"CSV 记录 {len(csv_scenes)} 个场景，但输出文件有 {len(files)} 个。"
            )
        return records, warnings

    # 兜底：CSV 缺失或被改动时，至少按输出文件生成记录。
    warnings.append("未能解析 scenes.csv，镜头时间轴改为按输出文件顺序估算。")
    cursor = 0.0
    for index, file_path in enumerate(files):
        duration = _scene_duration_by_ffprobe(file_path)
        record = {
            "scene_number": index + 1,
            "start_frame": None,
            "start_time": round(cursor, 6) if duration is not None else None,
            "end_frame": None,
            "end_time": round(cursor + duration, 6) if duration is not None else None,
            "duration": round(duration, 6) if duration is not None else None,
            "length_frames": None,
            "file": str(file_path),
            "file_name": file_path.name,
            "file_size_bytes": file_path.stat().st_size,
        }
        if duration is not None:
            cursor += duration
        records.append(record)
    return records, warnings


def format_seconds(seconds: Optional[float]) -> str:
    """把秒格式化成 HH:MM:SS.mmm，便于人类阅读。"""
    if seconds is None:
        return "-"
    milliseconds = int(round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3600 * 1000)
    minutes, remainder = divmod(remainder, 60 * 1000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"
