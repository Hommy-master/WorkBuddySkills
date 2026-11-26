#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段三：逐句语音合成、上传并计算时间线。

对应扣子工作流：

- 141751 批处理-音频生成 → 190569 语音合成（逐句 TTS）
- 159177 获取音频时间线（audio_timelines）
- 163300 今天要分享的是，语音合成（只用于测量开场白时长）
- 978021 今天要分享的是时间线（audio_timelines）
- 127963 时间线切割代码
- 111477 8 张图片 offsets

语音合成走 capcut-mate-skill 的语音网关 `POST /v1/audio/speech`；
合成结果是二进制音频，先落盘，再用 `upload_file` 换取公网 URL，
最后交给 `audio_timelines` 计算微秒级时间线。

输出：<workdir>/voice.json
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="逐句合成配音、上传并计算时间线（爆款书单视频·高级版）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/generate_voice.py --workdir ./shudan_advanced_output/huozhe "
            "--api-key '<uuid>' --dry-run\n"
            "  python3 scripts/generate_voice.py --workdir ./shudan_advanced_output/huozhe "
            "--api-key '<uuid>' --yes\n"
        ),
    )
    parser.add_argument("--workdir", required=True, help="阶段一/二生成的工作目录")
    parser.add_argument("--api-key", help="简创 AIGC apiKey（也可用 JCAIGC_API_KEY）")
    parser.add_argument(
        "--tts-model", default=common.DEFAULT_TTS_MODEL, help="合成模型，默认 seed-tts-2.0"
    )
    parser.add_argument("--voice", default=common.DEFAULT_VOICE, help="音色 ID")
    parser.add_argument("--speed", type=float, default=common.DEFAULT_SPEED, help="语速 0.5-2.0")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划与费用")
    parser.add_argument("--yes", action="store_true", help="确认计费并执行")
    parser.add_argument("--force", action="store_true", help="忽略已有音频与 voice.json 重新生成")
    return parser


def load_lines(workdir: str) -> Dict[str, Any]:
    path = os.path.join(workdir, "copy.json")
    return common.load_required_json(
        path, "请先运行 scripts/generate_copy.py 生成 copy.json。"
    )


def audio_cache_key(model: str, voice: str, speed: float, text: str) -> str:
    return common.sha256_text(
        f"{model}|{voice}|{speed:.2f}|{text}"
    )[:16]


def existing_audio_map(voice_path: str) -> Dict[str, str]:
    """按 hash 索引旧结果，续跑时复用已经上传过的 URL。"""
    payload = common.read_json(voice_path)
    if not payload:
        return {}
    mapping: Dict[str, str] = {}
    for item in payload.get("items") or []:
        if isinstance(item, dict) and item.get("hash") and item.get("url"):
            file_path = item.get("file")
            if isinstance(file_path, str) and os.path.isfile(file_path):
                mapping[str(item["hash"])] = str(item["url"])
    intro = payload.get("intro")
    if isinstance(intro, dict) and intro.get("hash") and intro.get("url"):
        file_path = intro.get("file")
        if isinstance(file_path, str) and os.path.isfile(file_path):
            mapping[str(intro["hash"])] = str(intro["url"])
    return mapping


def write_partial(
    voice_path: str,
    fingerprint: str,
    items: List[Dict[str, Any]],
    intro: Optional[Dict[str, Any]],
) -> None:
    """每合成一段就落盘，失败后重跑可以复用已上传的音频。"""
    common.write_json(
        voice_path,
        {
            "items": items,
            "intro": intro,
            "fingerprint": fingerprint,
            "timelines": [],
            "complete": False,
            "created_at": common.now_iso(),
        },
    )


def synthesize(
    text: str,
    index_label: str,
    audio_dir: str,
    api_key: str,
    model: str,
    voice: str,
    speed: float,
    cache: Dict[str, str],
    force: bool,
    cost: Dict[str, float],
) -> Dict[str, Any]:
    key = audio_cache_key(model, voice, speed, text)
    file_path = os.path.join(audio_dir, f"{index_label}-{key}.mp3")

    if not force and key in cache and os.path.isfile(file_path):
        common.eprint(f"{index_label}：复用已上传音频")
        return {
            "text": text,
            "hash": key,
            "file": file_path,
            "url": cache[key],
        }

    common.eprint(f"{index_label}：合成中（{len(text)} 字）……")
    data = common.retry_call(
        lambda: common.text_to_speech(
            api_key, text, model=model, voice=voice, speed=speed
        ),
        attempts=3,
        label=f"{index_label} 语音合成",
    )
    common.ensure_dir(audio_dir)
    with open(file_path, "wb") as handle:
        handle.write(data)
    cost["tts"] += common.tts_cost(model, len(text)) or 0.0

    common.eprint(f"{index_label}：上传中（{os.path.getsize(file_path)} 字节）……")
    upload = common.retry_call(
        lambda: common.capcut_upload(file_path, api_key),
        attempts=3,
        label=f"{index_label} 上传音频",
    )
    url = str(upload["url"])
    upload_fee = upload.get("cost")
    cost["upload"] += (
        float(upload_fee)
        if isinstance(upload_fee, (int, float)) and float(upload_fee) > 0
        else common.upload_cost(os.path.getsize(file_path))
    )
    return {
        "text": text,
        "hash": key,
        "file": file_path,
        "url": url,
    }


def main() -> int:
    args = build_parser().parse_args()
    workdir = os.path.abspath(args.workdir)
    copy_payload = load_lines(workdir)
    lines: List[str] = [str(item) for item in copy_payload.get("lines") or []]
    if not lines:
        raise SystemExit("copy.json 里没有 lines。")

    voice_problem = common.validate_tts_voice(args.tts_model, args.voice)
    if voice_problem:
        raise SystemExit(voice_problem)

    voice_path = os.path.join(workdir, "voice.json")
    audio_dir = common.ensure_dir(os.path.join(workdir, "audio"))
    total_chars = sum(len(line) for line in lines) + len(common.INTRO_TEXT)
    file_count = len(lines) + 1

    fingerprint = common.stage_fingerprint(
        {
            "stage": "voice",
            "lines": lines,
            "model": args.tts_model,
            "voice": args.voice,
            "speed": round(args.speed, 2),
            "intro": common.INTRO_TEXT,
        }
    )
    existing = common.read_json(voice_path)
    if (
        existing
        and existing.get("fingerprint") == fingerprint
        and existing.get("timelines")
        and not args.force
    ):
        if common.is_older_than(existing.get("created_at"), 6):
            common.eprint(
                "提示：voice.json 已超过 6 天，上传的音频 URL 可能已过期；"
                "组装失败时加 --force 重新合成。"
            )
        common.eprint(f"已有同一输入的结果，直接复用：{voice_path}")
        print(voice_path)
        return 0

    tts_total = common.tts_cost(args.tts_model, total_chars)
    estimate_lines = [
        f"句数：{len(lines)} 句（另加开场白 1 段）",
        f"合计字符：{total_chars} 字",
        f"合成模型：{args.tts_model}（{common.TTS_PRICES.get(args.tts_model, 0)} 元/万字符）",
        f"音色：{args.voice}　语速：{args.speed}",
        (
            f"语音合成：{common.format_money(tts_total)}"
            if tts_total is not None
            else "语音合成：模型不在价目表里，无法预估"
        ),
        f"音频上传：{file_count} 个文件，最低 {common.format_money(0.002 * file_count)}（0.005 元/MB）",
    ]
    if not common.stage_gate(args.dry_run, args.yes, "阶段三：配音与时间线", estimate_lines):
        return 0

    api_key = common.get_api_key(args.api_key, required=True)
    assert api_key is not None
    cache = existing_audio_map(voice_path)
    cost = {"tts": 0.0, "upload": 0.0}
    items: List[Dict[str, Any]] = []

    try:
        for index, line in enumerate(lines):
            item = synthesize(
                line,
                f"{index:02d}",
                audio_dir,
                api_key,
                args.tts_model,
                args.voice,
                args.speed,
                cache,
                args.force,
                cost,
            )
            item["index"] = index
            items.append(item)
            write_partial(voice_path, fingerprint, items, None)

        intro = synthesize(
            common.INTRO_TEXT,
            "intro",
            audio_dir,
            api_key,
            args.tts_model,
            args.voice,
            args.speed,
            cache,
            args.force,
            cost,
        )
        write_partial(voice_path, fingerprint, items, intro)
    except common.ApiError as exc:
        common.eprint(f"配音阶段中断：{exc}")
        common.eprint("已完成的音频已保存，修复后重跑会复用。")
        raise SystemExit(1)

    common.eprint("正在计算配音时间线……")
    timeline_result = common.retry_call(
        lambda: common.audio_timelines([item["url"] for item in items]),
        attempts=3,
        label="配音时间线",
    )
    timelines = timeline_result.get("timelines") or []
    all_timelines = timeline_result.get("all_timelines") or []
    if len(timelines) != len(items):
        raise SystemExit(
            f"audio_timelines 返回 {len(timelines)} 段时间线，但配音有 {len(items)} 段；请检查音频 URL。"
        )
    for item, timeline in zip(items, timelines):
        item["duration_us"] = int(timeline["end"]) - int(timeline["start"])

    intro_links = common.str_to_list(str(intro["url"]))
    intro_result = common.retry_call(
        lambda: common.audio_timelines(intro_links),
        attempts=3,
        label="开场白时间线",
    )
    intro_all = intro_result.get("all_timelines") or []
    intro_end_us = int(intro_all[0]["end"]) if intro_all else 1_560_000
    intro["duration_us"] = intro_end_us

    split = common.make_timelines(timelines, intro_end_us)
    warnings: List[str] = []
    if not split["timeline2"]:
        warnings.append("只有一段配音，主封面/标题/边框动画会跳过。")
    if not split["timeline4"]:
        warnings.append("开场白时长不小于第一句，封面放大与水波纹动画会跳过。")

    payload = {
        "items": items,
        "intro": intro,
        "timelines": timelines,
        "all_timelines": all_timelines,
        "intro_end_us": intro_end_us,
        "timeline1": split["timeline1"],
        "timeline2": split["timeline2"],
        "timeline3": split["timeline3"],
        "timeline4": split["timeline4"],
        "cover_offsets": common.cover_offsets(
            int(split["timeline1"][0]["end"]) if split["timeline1"] else 0,
            intro_end_us,
        ),
        "fingerprint": fingerprint,
        "complete": True,
        "models": {"tts": args.tts_model, "voice": args.voice, "speed": args.speed},
        "cost": {
            "tts": round(cost["tts"], 6),
            "upload": round(cost["upload"], 6),
            "total": round(cost["tts"] + cost["upload"], 6),
        },
        "warnings": warnings,
        "created_at": common.now_iso(),
    }
    common.write_json(voice_path, payload)
    common.eprint(
        f"完成：{voice_path}（总时长 "
        f"{common.format_duration(int(all_timelines[-1]['end']) if all_timelines else 0)}，"
        f"费用 {common.format_money(cost['tts'] + cost['upload'])}）"
    )
    print(voice_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
