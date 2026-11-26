#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第三步：逐句语音合成、上传并获取精确时长。

对应扣子工作流：
  画面内容（语音合成 speech_synthesis + get_audio_duration）
  → 组合结构代码（audios / texts / images / effect_infos / bg_mp3 / totalTimeline）

本步骤会同时产生两笔费用：
  1. 语音合成：seed-tts-2.0 默认 2.8 元/万字符；
  2. upload_file：0.005 元/MB，单次最低 0.002 元。

输出：
  <workdir>/voice.json
  <workdir>/audio/001.mp3 ...
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="逐句合成配音、上传并获取时长（语音合成与上传均计费）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/generate_voice.py --workdir ./booklist_output/renxing --dry-run\n"
            "  python3 scripts/generate_voice.py --workdir ./booklist_output/renxing "
            "--api-key <uuid> --yes --voice zh_female_vv_uranus_bigtts\n"
        ),
    )
    parser.add_argument("--workdir", required=True, help="工作目录（generate_copy.py 的输出目录）")
    parser.add_argument("--api-key", help="jcaigc 网关 apiKey；也可用 JCAIGC_API_KEY")
    parser.add_argument(
        "--tts-model",
        default=common.DEFAULT_TTS_MODEL,
        help=f"语音合成模型（默认 {common.DEFAULT_TTS_MODEL}，2.8 元/万字符）",
    )
    parser.add_argument(
        "--voice",
        help=f"音色 ID（默认 {common.DEFAULT_VOICE}，Vivi）",
    )
    parser.add_argument("--speed", type=float, default=common.DEFAULT_SPEED, help="语速 0.5～2.0（默认 1.2）")
    parser.add_argument("--format", choices=["mp3", "wav"], default="mp3", help="音频格式（默认 mp3）")
    parser.add_argument("--concurrency", type=int, default=3, help="并发合成数（默认 3）")
    parser.add_argument("--force", action="store_true", help="全部重新合成")
    parser.add_argument("--dry-run", action="store_true", help="只打印费用预估")
    parser.add_argument("--yes", action="store_true", help="确认计费并执行")
    return parser


def save_audio(workdir: str, index: int, data: bytes, audio_format: str) -> str:
    directory = os.path.join(workdir, "audio")
    common.ensure_dir(directory)
    path = os.path.join(directory, f"{index + 1:03d}.{audio_format}")
    tmp_path = path + ".tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)
    return path


def estimate_upload_cost(size_bytes: int) -> float:
    size_mb = size_bytes / (1024.0 * 1024.0)
    return max(0.002, size_mb * 0.005)


def synthesize_one(
    api_key: str,
    workdir: str,
    index: int,
    text: str,
    model: str,
    voice: str,
    speed: float,
    audio_format: str,
) -> Dict[str, Any]:
    data = common.retry_call(
        lambda: common.text_to_speech(
            api_key,
            text,
            model=model,
            voice=voice,
            speed=speed,
            response_format=audio_format,
        ),
        attempts=3,
        base_delay=2.0,
        label=f"第 {index + 1} 段语音合成",
    )
    audio_path = save_audio(workdir, index, data, audio_format)
    upload = common.retry_call(
        lambda: common.capcut_upload(audio_path, api_key),
        attempts=3,
        base_delay=2.0,
        label=f"第 {index + 1} 段音频上传",
    )
    audio_url = upload["url"]
    upload_cost = float(upload.get("cost") or estimate_upload_cost(len(data)))

    duration_us = 0
    duration_source = "api"
    try:
        duration_us = int(
            common.retry_call(
                lambda: common.capcut_call("get_audio_duration", {"mp3_url": audio_url}, timeout=120),
                attempts=2,
                base_delay=2.0,
                label=f"第 {index + 1} 段时长获取",
            ).get("duration")
            or 0
        )
    except Exception as exc:  # noqa: BLE001 - 时长可估算
        common.eprint(f"[{index + 1}] 获取音频时长失败，改用估算：{exc}")
    if duration_us <= 0:
        duration_us = common.estimate_audio_duration_us(text, speed)
        duration_source = "estimated"

    return {
        "index": index,
        "audio_file": audio_path,
        "audio_url": audio_url,
        "duration_us": duration_us,
        "duration_source": duration_source,
        "bytes": len(data),
        "upload_cost": round(upload_cost, 6),
    }


def refresh_durations(
    items: List[Dict[str, Any]],
    pending: List[int],
    state: Dict[str, Any],
    state_path: str,
    lock: threading.Lock,
    concurrency: int,
) -> int:
    """对已有 audio_url 但时长是估算值的条目，免费重新调用 get_audio_duration。"""
    failures = 0

    def work(index: int) -> Tuple[int, int]:
        audio_url = items[index]["audio_url"]
        result = common.retry_call(
            lambda: common.capcut_call(
                "get_audio_duration", {"mp3_url": audio_url}, timeout=120
            ),
            attempts=2,
            base_delay=2.0,
            label=f"第 {index + 1} 段时长校正",
        )
        duration = int(result.get("duration") or 0)
        if duration <= 0:
            raise common.ApiError("时长接口返回 0")
        return index, duration

    done = 0
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {pool.submit(work, index): index for index in pending}
        for future in as_completed(futures):
            index = futures[future]
            try:
                index, duration = future.result()
            except Exception as exc:  # noqa: BLE001 - 保持估算值
                failures += 1
                with lock:
                    warning = f"第 {index + 1} 段时长校正失败，继续使用估算值：{exc}"
                    if warning not in state["warnings"]:
                        state["warnings"].append(warning)
                    common.write_json(state_path, state)
                common.eprint(f"[{index + 1}/{len(items)}] 时长校正失败：{exc}")
                continue
            with lock:
                items[index]["duration_us"] = duration
                items[index]["duration_source"] = "api"
                common.drop_warnings(state, [f"第 {index + 1} 段时长校正失败"])
                common.write_json(state_path, state)
            done += 1
            common.eprint(f"[{done}/{len(pending)}] 时长已校正：第 {index + 1} 段")
    return failures


def main() -> int:
    args = build_parser().parse_args()
    workdir = os.path.abspath(args.workdir)
    copy_path = os.path.join(workdir, "copy.json")
    voice_path = os.path.join(workdir, "voice.json")

    copy_data = common.load_required_json(
        copy_path,
        "请先运行 generate_copy.py 生成文案，或检查 --workdir 是否正确。",
    )
    segments = copy_data.get("segments") or []
    if not segments or not all(isinstance(seg, str) and seg.strip() for seg in segments):
        raise SystemExit("copy.json 中没有有效的 segments，请重新运行 generate_copy.py。")

    model = args.tts_model
    voice = args.voice or common.default_voice_for_model(model)
    if not voice:
        raise SystemExit(
            f"{model} 没有系统音色，需要用声音复刻创建音色后通过 --voice 指定。"
        )
    pairing_error = common.validate_tts_voice(model, voice)
    if pairing_error:
        raise SystemExit(pairing_error)

    speed = float(args.speed)
    if not 0.5 <= speed <= 2.0:
        clamped = max(0.5, min(2.0, speed))
        common.eprint(f"语速 {speed} 超出 0.5～2.0，已夹到 {clamped}。")
        speed = clamped
    if model == "qwen3-tts-flash" and speed != 1.0:
        common.eprint("提示：qwen3-tts-flash 不支持语速参数，speed 会被网关忽略。")

    copy_fingerprint = copy_data.get("fingerprint") or common.stage_fingerprint(
        {"book": copy_data.get("book"), "segments": segments}
    )
    fingerprint = common.stage_fingerprint(
        {
            "kind": "voice-v1",
            "copy_fingerprint": copy_fingerprint,
            "model": model,
            "voice": voice,
            "speed": round(speed, 3),
            "format": args.format,
        }
    )

    existing = common.read_json(voice_path) or {}
    reuse = (
        existing.get("fingerprint") == fingerprint
        and isinstance(existing.get("items"), list)
        and len(existing.get("items") or []) == len(segments)
        and not args.force
    )
    if reuse:
        items = existing["items"]
        for index, segment in enumerate(segments):
            item = items[index]
            item["index"] = index
            item["segment"] = segment
            item.setdefault("audio_file", "")
            item.setdefault("audio_url", "")
            item.setdefault("duration_us", 0)
            item.setdefault("duration_source", "")
            item.setdefault("bytes", 0)
            item.setdefault("upload_cost", 0)
        warnings = list(existing.get("warnings") or [])
        created_at = existing.get("created_at") or common.now_iso()
    else:
        items = [
            {
                "index": index,
                "segment": segment,
                "audio_file": "",
                "audio_url": "",
                "duration_us": 0,
                "duration_source": "",
                "bytes": 0,
                "upload_cost": 0,
            }
            for index, segment in enumerate(segments)
        ]
        warnings = []
        created_at = common.now_iso()

    pending = [item["index"] for item in items if not item.get("audio_url")]
    pending_durations = [
        item["index"]
        for item in items
        if item.get("audio_url") and item.get("duration_source") != "api"
    ]
    total_chars = sum(len(item["segment"]) for item in items)
    tts_total = common.tts_cost(model, total_chars) or 0.0
    upload_min = 0.002 * len(pending)
    plan_lines = [
        f"待合成：{len(pending)} 条；本次字符数约 {sum(len(items[i]['segment']) for i in pending)}",
        f"待校正时长：{len(pending_durations)} 条（免费，调用 get_audio_duration）",
        f"语音模型：{model}；音色：{voice}；语速：{speed}",
        f"语音合成：{common.TTS_PRICES.get(model)} 元/万字符 × {total_chars} 字符 ≈ {common.format_money(tts_total)}",
        f"音频上传：{len(pending)} 次，单次最低 0.002 元，预计 ≥ {common.format_money(upload_min)}（按实际体积 0.005 元/MB）",
        f"合计预计 ≥ {common.format_money(tts_total + upload_min)}",
    ]

    if args.dry_run:
        common.stage_gate(True, args.yes, "逐句配音（计费）", plan_lines)
        return 0

    state: Dict[str, Any] = {
        "schema": 1,
        "kind": "booklist-voice",
        "copy_fingerprint": copy_fingerprint,
        "fingerprint": fingerprint,
        "book": copy_data.get("book"),
        "author": copy_data.get("author"),
        "model": model,
        "voice": voice,
        "speed": speed,
        "format": args.format,
        "items": items,
        "tts_chars": total_chars,
        "tts_cost": round(tts_total, 6),
        "upload_cost": round(
            sum(float(item.get("upload_cost") or 0) for item in items), 6
        ),
        "warnings": warnings,
        "created_at": created_at,
        "updated_at": common.now_iso(),
    }
    lock = threading.Lock()

    if pending:
        if not common.stage_gate(False, args.yes, "逐句配音（计费）", plan_lines):
            return 0
        api_key = common.get_api_key(args.api_key, required=True)
        assert api_key is not None

        def work(index: int) -> Dict[str, Any]:
            return synthesize_one(
                api_key,
                workdir,
                index,
                items[index]["segment"],
                model,
                voice,
                speed,
                args.format,
            )

        common.eprint("")
        common.eprint(f"开始合成 {len(pending)} 段配音……")
        failures = 0
        done = 0
        with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
            futures = {pool.submit(work, index): index for index in pending}
            for future in as_completed(futures):
                index = futures[future]
                try:
                    result = future.result()
                except Exception as exc:  # noqa: BLE001 - 记录失败，允许续跑
                    failures += 1
                    with lock:
                        warning = f"第 {index + 1} 段配音失败：{exc}"
                        if warning not in state["warnings"]:
                            state["warnings"].append(warning)
                        common.write_json(voice_path, state)
                    common.eprint(f"[{index + 1}/{len(items)}] 配音失败：{exc}")
                    continue
                with lock:
                    items[index].update(result)
                    state["upload_cost"] = round(
                        sum(float(item.get("upload_cost") or 0) for item in items), 6
                    )
                    common.drop_warnings(
                        state,
                        [f"第 {index + 1} 段配音失败", f"第 {index + 1} 段时长校正失败"],
                    )
                    common.write_json(voice_path, state)
                done += 1
                common.eprint(
                    f"[{done}/{len(pending)}] 配音完成：{result['duration_us'] / 1e6:.2f} 秒"
                    f"（{result['duration_source']}）"
                )
    else:
        common.eprint("没有新的配音需要合成。")

    pending_durations = [
        item["index"]
        for item in items
        if item.get("audio_url") and item.get("duration_source") != "api"
    ]
    if pending_durations:
        common.eprint("")
        common.eprint(f"开始校正 {len(pending_durations)} 条配音时长（免费）……")
        refresh_durations(
            items,
            pending_durations,
            state,
            voice_path,
            lock,
            args.concurrency,
        )

    missing = [item["index"] for item in items if not item.get("audio_url")]
    # 已经恢复健康的条目，清掉历史失败警告
    for item in items:
        if item.get("audio_url") and item.get("duration_source") == "api":
            common.drop_warnings(
                state,
                [f"第 {item['index'] + 1} 段配音失败", f"第 {item['index'] + 1} 段时长校正失败"],
            )
    state["upload_cost"] = round(sum(float(item.get("upload_cost") or 0) for item in items), 6)
    state["updated_at"] = common.now_iso()
    common.write_json(voice_path, state)

    common.eprint("")
    common.eprint(f"配音：{len(items) - len(missing)}/{len(items)} 条")
    common.eprint(f"合计时长：{common.format_duration(sum(int(item.get('duration_us') or 0) for item in items))}")
    common.eprint(f"语音合成费用约：{common.format_money(tts_total)}（按全部字符计）")
    common.eprint(f"上传费用：{common.format_money(state['upload_cost'])}")
    estimated_count = sum(1 for item in items if item.get("duration_source") == "estimated")
    if estimated_count:
        common.eprint(
            f"警告：还有 {estimated_count} 条音频时长是估算值；"
            "重新运行本脚本会免费再尝试校正。"
        )
    common.eprint(f"已保存：{voice_path}")

    if missing:
        preview = "、".join(str(index + 1) for index in missing[:10])
        common.eprint(
            f"警告：还有 {len(missing)} 段配音未完成（第 {preview} 段……）。"
            "状态已保存，重新运行本脚本会从失败处继续。"
        )
        return 1
    print(voice_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
