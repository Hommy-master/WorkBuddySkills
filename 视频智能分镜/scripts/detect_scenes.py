#!/usr/bin/env python3
"""视频智能分镜命令行入口。

用法：
    python3 scripts/detect_scenes.py <视频文件>
    python3 scripts/detect_scenes.py <视频文件> --threshold 18
    python3 scripts/detect_scenes.py <视频文件> --json

完全本地运行，不需要 API Key、不联网、不收费。真正的检测与切分由
PySceneDetect + FFmpeg 完成，参数与参考仓库
https://github.com/Hommy-master/SceneDetect 保持一致。
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

# 直接以脚本方式运行时，scripts/ 会在 sys.path 中；作为模块导入时补上。
try:
    from scene_split import (
        CODE_INTERNAL_SERVER_ERROR,
        CODE_PARAM_VALIDATION_FAILED,
        CODE_UNKNOWN_ERROR,
        DEFAULT_OUTPUT_ROOT,
        DEFAULT_THRESHOLD,
        MAX_THRESHOLD,
        MIN_SCENE_LEN,
        MIN_THRESHOLD,
        SCENE_CSV_NAME,
        SCENE_JSON_NAME,
        SKILL_VERSION,
        SUMMARY_JSON_NAME,
        SceneSplitError,
        build_scene_records,
        build_sensitivity_info,
        find_ffprobe,
        find_scenedetect,
        format_seconds,
        parse_scene_csv,
        probe_video,
        split_scenes,
        validate_threshold,
    )
except ImportError:  # pragma: no cover - 仅用于非常规导入场景
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from scene_split import (  # type: ignore
        CODE_INTERNAL_SERVER_ERROR,
        CODE_PARAM_VALIDATION_FAILED,
        CODE_UNKNOWN_ERROR,
        DEFAULT_OUTPUT_ROOT,
        DEFAULT_THRESHOLD,
        MAX_THRESHOLD,
        MIN_SCENE_LEN,
        MIN_THRESHOLD,
        SCENE_CSV_NAME,
        SCENE_JSON_NAME,
        SKILL_VERSION,
        SUMMARY_JSON_NAME,
        SceneSplitError,
        build_scene_records,
        build_sensitivity_info,
        find_ffprobe,
        find_scenedetect,
        format_seconds,
        parse_scene_csv,
        probe_video,
        split_scenes,
        validate_threshold,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="detect_scenes.py",
        description=(
            "视频智能分镜：按镜头检测并切分短视频。"
            "完全本地、免费、无需 API Key。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/detect_scenes.py ./video.mp4\n"
            "  python3 scripts/detect_scenes.py ./video.mp4 --threshold 18\n"
            "  python3 scripts/detect_scenes.py ./video.mp4 --json\n"
            "\n"
            "threshold 越小越灵敏（默认 27，范围 1～254）。\n"
            "首次使用请先运行 python3 scripts/setup_env.py --check。"
        ),
    )
    parser.add_argument(
        "video",
        help="需要分镜的本地视频文件路径（支持 mp4/mov/mkv/avi/webm 等 FFmpeg 可解码格式）",
    )
    parser.add_argument(
        "-t", "--threshold", "--sensitivity",
        dest="threshold",
        type=int,
        default=DEFAULT_THRESHOLD,
        metavar="1-254",
        help=(
            f"场景检测灵敏度阈值，默认 {DEFAULT_THRESHOLD}，范围 {MIN_THRESHOLD}～{MAX_THRESHOLD}。"
            "值越小越灵敏（切点更多），值越大越迟钝（切点更少）"
        ),
    )
    parser.add_argument(
        "-o", "--output",
        help=(
            "输出目录；默认 ./"
            f"{DEFAULT_OUTPUT_ROOT}/<视频文件名>"
        ),
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        metavar="秒",
        help="处理超时秒数，默认 180（与参考服务一致）；0 表示不限制",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="以 JSON 输出（字段 code/message/data，与参考服务响应格式一致）",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"视频智能分镜 {SKILL_VERSION}",
    )
    return parser


def _log(message: str) -> None:
    """进度信息统一写到 stderr，保证 --json 时 stdout 只有 JSON。"""
    print(message, file=sys.stderr, flush=True)


def _looks_like_url(value: str) -> bool:
    lowered = value.lower()
    return lowered.startswith(("http://", "https://", "ftp://", "file://"))


def resolve_video_path(value: str) -> Path:
    if value.lower().startswith("file://"):
        raise SceneSplitError(
            CODE_PARAM_VALIDATION_FAILED,
            "参数校验失败",
            "请去掉 file:// 前缀，直接传本地文件路径。",
        )
    if _looks_like_url(value):
        raise SceneSplitError(
            CODE_PARAM_VALIDATION_FAILED,
            "参数校验失败",
            "本技能完全在本地运行，不接受视频 URL；"
            "请先把视频下载到本地，再把本地路径传给脚本。",
        )
    path = Path(value).expanduser()
    try:
        path = path.resolve()
    except OSError:
        path = path.absolute()
    if not path.exists():
        raise SceneSplitError(
            CODE_PARAM_VALIDATION_FAILED,
            "参数校验失败",
            f"视频文件不存在：{path}",
        )
    if not path.is_file():
        raise SceneSplitError(
            CODE_PARAM_VALIDATION_FAILED,
            "参数校验失败",
            f"该路径不是文件：{path}",
        )
    try:
        if path.stat().st_size == 0:
            raise SceneSplitError(
                CODE_PARAM_VALIDATION_FAILED,
                "参数校验失败",
                f"视频文件为空：{path}",
            )
    except OSError as exc:
        raise SceneSplitError(
            CODE_PARAM_VALIDATION_FAILED,
            "参数校验失败",
            f"无法读取视频文件：{path}（{exc}）",
        )
    return path


def resolve_output_dir(video_path: Path, output_value: Optional[str]) -> Path:
    if output_value:
        path = Path(output_value).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        return path.resolve()
    return (Path.cwd() / DEFAULT_OUTPUT_ROOT / video_path.stem).resolve()


def write_json_file(path: Path, payload: Dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _display_width(text: str) -> int:
    """按终端显示宽度计算（中日韩字符占 2 列）。"""
    return sum(
        2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        for char in text
    )


def _pad(text: str, width: int) -> str:
    return text + " " * max(0, width - _display_width(text))


def _pad_left(text: str, width: int) -> str:
    return " " * max(0, width - _display_width(text)) + text


def _safe_ffprobe_path() -> Optional[str]:
    try:
        return find_ffprobe()
    except SceneSplitError:
        return None


def _video_description(video_info: Dict[str, Any]) -> str:
    parts: List[str] = []
    duration = video_info.get("duration")
    if duration is not None:
        parts.append(f"{duration:.3f} 秒")
    width = video_info.get("width")
    height = video_info.get("height")
    if width and height:
        parts.append(f"{width}×{height}")
    fps = video_info.get("fps")
    if fps is not None:
        parts.append(f"{fps:g} fps")
    return "，".join(parts)


def print_human_report(result: Dict[str, Any]) -> None:
    records = result["records"]
    files = result["files"]
    video_info = result["video"]

    sensitivity = result["sensitivity"]
    print(
        f"✅ 分镜完成：{len(files)} 个镜头，用时 "
        f"{result['elapsed_seconds']:.2f} 秒"
    )
    print(sensitivity["summary"])
    print()

    description = _video_description(video_info)
    suffix = f"（{description}）" if description else ""
    print(f"输入视频：{result['video_path']}{suffix}")
    print(
        f"检测参数：detect-content，"
        f"min-scene-len={MIN_SCENE_LEN} 帧（与参考命令一致）"
    )
    print(f"输出目录：{result['output_dir']}")
    print()

    if records:
        name_width = max(
            _display_width(str(record.get("file_name") or "-"))
            for record in records
        )
        name_width = max(name_width, _display_width("文件"))
        header = (
            f"  {'#':>3}  {_pad('文件', name_width)}  "
            f"{_pad_left('起始', 12)}  {_pad_left('结束', 12)}  {_pad_left('时长', 10)}"
        )
        print(header)
        for record in records:
            file_name = str(record.get("file_name") or "-")
            duration = record.get("duration")
            duration_text = f"{duration:.3f} 秒" if duration is not None else "-"
            print(
                f"  {record['scene_number']:>3}  {_pad(file_name, name_width)}  "
                f"{format_seconds(record.get('start_time')):>12}  "
                f"{format_seconds(record.get('end_time')):>12}  "
                f"{_pad_left(duration_text, 10)}"
            )
        cut_points = [
            format_seconds(record.get("start_time"))
            for record in records[1:]
            if record.get("start_time") is not None
        ]
        if cut_points:
            print()
            print(f"镜头切点：{'、'.join(cut_points)}")
    else:
        print("（没有可展示的镜头记录）")

    print()
    if result["scenes_csv"]:
        print(f"场景清单：{result['scenes_csv']}")
    print(f"结构化结果：{result['scenes_json']}")
    print(f"汇总文件：{result['summary_json']}")

    if result["warnings"]:
        print()
        for warning in result["warnings"]:
            print(f"⚠️  {warning}")

    print()
    print("💡 切分不准确时，可调整灵敏度后重新运行：")
    more_sensitive = sensitivity.get("more_sensitive_threshold")
    less_sensitive = sensitivity.get("less_sensitive_threshold")
    if more_sensitive is not None:
        print(
            "   切点太少（镜头被合并）→ 调小 threshold，"
            f"例如 --threshold {more_sensitive}"
        )
    if less_sensitive is not None:
        print(
            "   切点太碎（误切太多）→ 调大 threshold，"
            f"例如 --threshold {less_sensitive}"
        )
    if more_sensitive is None and less_sensitive is None:
        print("   当前 threshold 已在可选范围边界。")
    print("   修改 --threshold 后重新运行同一命令即可。")


def _error_summary(
    output_dir: Optional[Path],
    video_path: Optional[Path],
    threshold: int,
    error: SceneSplitError,
) -> None:
    if output_dir is None or not output_dir.is_dir():
        return
    payload = {
        "code": error.code,
        "message": error.as_dict()["message"],
        "input": str(video_path) if video_path else None,
        "output_dir": str(output_dir),
        "threshold": threshold,
        "warnings": [error.detail] if error.detail else [],
    }
    try:
        write_json_file(output_dir / SUMMARY_JSON_NAME, payload)
    except OSError:
        pass


def run(args: argparse.Namespace) -> Dict[str, Any]:
    video_path = resolve_video_path(args.video)
    validate_threshold(args.threshold)
    sensitivity = build_sensitivity_info(args.threshold)
    if args.timeout < 0:
        raise SceneSplitError(
            CODE_PARAM_VALIDATION_FAILED,
            "参数校验失败",
            f"--timeout 不能为负数（当前 {args.timeout}）；0 表示不限制。",
        )
    output_dir = resolve_output_dir(video_path, args.output)

    _log(f"[视频智能分镜] 输入：{video_path}")
    _log(
        f"[视频智能分镜] 参数：threshold={args.threshold}"
        f"（越小越灵敏），min-scene-len={MIN_SCENE_LEN} 帧（与参考命令一致）"
    )
    _log(f"[视频智能分镜] 输出：{output_dir}")

    scenedetect_cmd = find_scenedetect()
    if not scenedetect_cmd:
        raise SceneSplitError(
            CODE_INTERNAL_SERVER_ERROR,
            "系统内部错误",
            "未找到 PySceneDetect（scenedetect）。请先在技能目录运行 "
            "`python3 scripts/setup_env.py --install` 完成一次性安装。",
        )

    warnings: List[str] = []
    video_info = probe_video(video_path)
    if not video_info:
        if _safe_ffprobe_path():
            warnings.append("ffprobe 未能解析视频信息，已跳过分辨率/帧率/时长展示。")
        else:
            warnings.append("未找到 ffprobe，已跳过分辨率/帧率/时长展示（不影响分镜）。")

    duration = video_info.get("duration")
    if (
        duration is not None
        and args.timeout > 0
        and duration > args.timeout
    ):
        warnings.append(
            f"视频时长约 {duration:.1f} 秒，已超过 {args.timeout} 秒处理超时；"
            "若处理中断，请增大 --timeout（0 表示不限制）。"
        )

    _log("[视频智能分镜] 正在检测镜头并切分，请稍候……")
    split_result = split_scenes(
        video_path=video_path,
        threshold=args.threshold,
        output_dir=output_dir,
        timeout=args.timeout,
    )

    csv_path = output_dir / SCENE_CSV_NAME
    csv_scenes = parse_scene_csv(csv_path) if csv_path.is_file() else []

    records, record_warnings = build_scene_records(
        csv_scenes, split_result["files"]
    )
    warnings.extend(record_warnings)

    if len(split_result["files"]) == 1:
        suggestion = sensitivity.get("more_sensitive_threshold")
        if suggestion is not None:
            warnings.append(
                "只检测到 1 个镜头。若视频中确实存在镜头切换，"
                f"可调小 --threshold（例如 {suggestion}）后重试。"
            )
        else:
            warnings.append(
                "只检测到 1 个镜头，且 threshold 已是可选范围最灵敏的 1。"
                "视频可能本身没有明显镜头切换。"
            )

    durations = [
        record["duration"]
        for record in records
        if record.get("duration") is not None
    ]
    if len(durations) >= 3:
        average_duration = sum(durations) / len(durations)
        less_sensitive = sensitivity.get("less_sensitive_threshold")
        if average_duration < 0.5 and less_sensitive is not None:
            warnings.append(
                f"平均每个镜头约 {average_duration:.2f} 秒，切分可能偏碎；"
                f"如不需要这么细，可调大 --threshold（例如 {less_sensitive}）。"
            )

    scenes_json_path = output_dir / SCENE_JSON_NAME
    summary_json_path = output_dir / SUMMARY_JSON_NAME

    scenes_document = {
        "input": str(video_path),
        "detector": "detect-content",
        "threshold": args.threshold,
        "min_scene_len_frames": int(MIN_SCENE_LEN),
        "sensitivity": sensitivity,
        "scene_count": len(records),
        "video": video_info,
        "scenes": records,
    }
    write_json_file(scenes_json_path, scenes_document)

    summary_document = {
        "code": 0,
        "message": "success",
        "skill_version": SKILL_VERSION,
        "input": str(video_path),
        "output_dir": str(output_dir),
        "detector": "detect-content",
        "threshold": args.threshold,
        "min_scene_len_frames": int(MIN_SCENE_LEN),
        "sensitivity": sensitivity,
        "scene_count": len(records),
        "scene_list": [str(path) for path in split_result["files"]],
        "scenes_csv": str(csv_path) if csv_path.is_file() else None,
        "scenes_json": str(scenes_json_path),
        "summary_json": str(summary_json_path),
        "command": split_result["command"],
        "elapsed_seconds": split_result["elapsed_seconds"],
        "scenedetect_version": split_result["scenedetect_version"],
        "ffmpeg": split_result["ffmpeg"],
        "ffprobe": _safe_ffprobe_path(),
        "video": video_info,
        "warnings": warnings,
    }
    write_json_file(summary_json_path, summary_document)

    return {
        "records": records,
        "files": split_result["files"],
        "video": video_info,
        "video_path": video_path,
        "output_dir": output_dir,
        "threshold": args.threshold,
        "sensitivity": sensitivity,
        "elapsed_seconds": split_result["elapsed_seconds"],
        "scenes_csv": str(csv_path) if csv_path.is_file() else None,
        "scenes_json": str(scenes_json_path),
        "summary_json": str(summary_json_path),
        "warnings": warnings,
        "summary": summary_document,
    }


def run_json(args: argparse.Namespace) -> Dict[str, Any]:
    result = run(args)
    return {
        "code": 0,
        "message": "success",
        "data": {
            "scene_list": [str(path) for path in result["files"]],
            "scene_count": len(result["files"]),
            "output_dir": str(result["output_dir"]),
            "threshold": result["threshold"],
            "min_scene_len_frames": int(MIN_SCENE_LEN),
            "sensitivity": result["sensitivity"],
            "scenes": result["records"],
            "scenes_csv": result["scenes_csv"],
            "scenes_json": result["scenes_json"],
            "summary_json": result["summary_json"],
            "warnings": result["warnings"],
        },
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    output_dir: Optional[Path] = None
    video_path: Optional[Path] = None
    try:
        video_path = resolve_video_path(args.video)
        output_dir = resolve_output_dir(video_path, args.output)
        if args.json:
            payload = run_json(args)
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            result = run(args)
            print_human_report(result)
        return 0
    except SceneSplitError as exc:
        _error_summary(output_dir, video_path, args.threshold, exc)
        if args.json:
            print(json.dumps(exc.as_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"❌ 分镜失败（code={exc.code}）：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("已取消。", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - 顶层兜底，保证 JSON 模式也有结构化输出
        error = SceneSplitError(
            CODE_UNKNOWN_ERROR,
            "未知异常",
            f"{type(exc).__name__}: {exc}",
        )
        _error_summary(output_dir, video_path, args.threshold, error)
        if args.json:
            print(json.dumps(error.as_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"❌ 分镜失败（code={error.code}）：{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
