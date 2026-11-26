#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第四步：把文案、图片、配音组装成剪映草稿。

对应扣子工作流：
  组合结构代码 → create_draft → add_images背景图/火柴人/时间轴 → keyframes
  → add_captions字幕 → add_effects特效 → add_audios配音 → save_draft → 结束

本技能的实现差异（见 references/workflow-mapping.md）：
- 简笔画直接铺满画布，不再抠图叠加背景板；
- 顶部四个板块标签用字幕 + 半透明灰底实现，替代画板生成的背景图；
- 原工作流的“时间轴指针”图是已过期的扣子临时链接，故省略；
- 背景音乐默认不加，可用 --bgm-url 指定。

输出：<workdir>/draft.json、summary.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="把文案、简笔画配图和配音组装成 1440×1080 剪映草稿。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/assemble_draft.py --workdir ./booklist_output/renxing\n"
            "  python3 scripts/assemble_draft.py --workdir ./booklist_output/renxing "
            "--no-effect --ip-name '姬先森'\n"
        ),
    )
    parser.add_argument("--workdir", required=True, help="包含 copy.json / scenes.json / voice.json 的工作目录")
    parser.add_argument("--width", type=int, default=common.DEFAULT_CANVAS_WIDTH, help="画布宽（默认 1440）")
    parser.add_argument("--height", type=int, default=common.DEFAULT_CANVAS_HEIGHT, help="画布高（默认 1080）")
    parser.add_argument("--effect", default=common.DEFAULT_EFFECT, help=f"画面特效名（默认 {common.DEFAULT_EFFECT}）")
    parser.add_argument("--no-effect", action="store_true", help="不添加画面特效")
    parser.add_argument("--no-header", action="store_true", help="不添加顶部四个板块标签")
    parser.add_argument("--ip-name", default="", help="可选：右下角个人 IP 水印（原工作流声明了该字段但未实际使用）")
    parser.add_argument("--bgm-url", default="", help="可选：背景音乐公网 URL（建议时长不短于成片）")
    parser.add_argument("--bgm-volume", type=float, default=0.2, help="背景音乐音量 0～2（默认 0.2）")
    parser.add_argument("--print-payload", action="store_true", help="打印将要提交的主要 JSON，便于排查")
    return parser


def scale_x(value: float, width: int) -> int:
    return int(round(value * width / common.DEFAULT_CANVAS_WIDTH))


def scale_y(value: float, height: int) -> int:
    return int(round(value * height / common.DEFAULT_CANVAS_HEIGHT))


def build_timeline(
    segments: Sequence[str],
    voice_items: Sequence[Dict[str, Any]],
    speed: float,
    warnings: List[str],
) -> Tuple[List[Dict[str, Any]], int]:
    if len(segments) != len(voice_items):
        raise SystemExit(
            f"文案分句 {len(segments)} 段与配音 {len(voice_items)} 条数量不一致，"
            "请检查 copy.json 与 voice.json 是否来自同一批素材。"
        )
    timeline: List[Dict[str, Any]] = []
    cursor = 0
    for index, (segment, item) in enumerate(zip(segments, voice_items)):
        duration = int(item.get("duration_us") or 0)
        if duration <= 0:
            duration = common.estimate_audio_duration_us(segment, speed)
            warnings.append(f"第 {index + 1} 段缺少音频时长，已按字数估算。")
        start = cursor
        end = start + duration
        timeline.append(
            {
                "index": index,
                "text": segment,
                "audio_url": item.get("audio_url"),
                "duration_us": duration,
                "start": start,
                "end": end,
            }
        )
        cursor = end
    return timeline, cursor


def add_images_stage(
    draft_url: str,
    timeline: Sequence[Dict[str, Any]],
    scenes_items: Sequence[Dict[str, Any]],
    width: int,
    height: int,
    warnings: List[str],
) -> Optional[Dict[str, Any]]:
    if len(timeline) != len(scenes_items):
        raise SystemExit(
            f"文案分句 {len(timeline)} 段与配图 {len(scenes_items)} 张数量不一致，"
            "请检查 scenes.json 是否完整。"
        )

    covers: List[float] = []
    image_infos: List[Dict[str, Any]] = []
    for index, (item, scene) in enumerate(zip(timeline, scenes_items)):
        image_url = scene.get("image_url")
        if not isinstance(image_url, str) or not image_url.startswith(("http://", "https://")):
            raise SystemExit(f"第 {index + 1} 段缺少可用图片 URL，请先运行 generate_scenes.py。")
        image_width = int(scene.get("width") or 0)
        image_height = int(scene.get("height") or 0)
        if image_width > 0 and image_height > 0:
            covers.append(max(width / image_width, height / image_height))
            meta_width, meta_height = image_width, image_height
        else:
            warnings.append(f"第 {index + 1} 张图片尺寸未知，按画布尺寸登记。")
            meta_width, meta_height = width, height
        image_infos.append(
            {
                "image_url": image_url,
                "width": meta_width,
                "height": meta_height,
                "start": item["start"],
                "end": item["end"],
                "in_animation": common.IMAGE_ANIMATION,
                "out_animation": "",
                "loop_animation": "",
                "in_animation_duration": common.IMAGE_ANIMATION_DURATION_US,
                "out_animation_duration": common.IMAGE_ANIMATION_DURATION_US,
            }
        )

    cover_scale = max(covers) if covers else 1.0
    cover_scale = max(0.1, min(5.0, cover_scale))
    if covers and abs(cover_scale - 1.0) > 0.02:
        warnings.append(
            f"配图实际尺寸与画布不一致，已整体缩放 {cover_scale:.3f} 倍铺满画布（可能裁切边缘）。"
        )

    payload = {
        "draft_url": draft_url,
        "image_infos": json.dumps(image_infos, ensure_ascii=False),
        "scale_x": round(cover_scale, 6),
        "scale_y": round(cover_scale, 6),
    }
    try:
        return common.capcut_call("add_images", payload, timeout=300)
    except common.ApiError as exc:
        # 动画名或缩放参数不被接受时，降级为无动画重试，保证主体可用
        warnings.append(f"add_images 首次调用失败，已降级重试：{exc}")
        for info in image_infos:
            info.pop("in_animation", None)
            info.pop("in_animation_duration", None)
        payload["image_infos"] = json.dumps(image_infos, ensure_ascii=False)
        return common.capcut_call("add_images", payload, timeout=300)


def add_header_stage(
    draft_url: str,
    sections: Sequence[str],
    total_us: int,
    width: int,
    height: int,
    warnings: List[str],
) -> Optional[Dict[str, Any]]:
    labels = common.finalize_sections(sections)
    # 位置来自原画板：四个标签中心 x ≈ 156 / 523 / 907 / 1264，y ≈ 46。
    # add_captions 的 transform 以「半个画布」为单位，而接口按整幅画布做归一化，
    # 所以传入值 = 目标像素位移 × 2（例如中心偏左 564 px → 传 -1128）。
    centers = [156.3, 522.7, 906.7, 1264.3]
    calls: List[Tuple[str, int]] = []
    for label, center in zip(labels, centers):
        desired_offset_px = (center - common.DEFAULT_CANVAS_WIDTH / 2) * width / common.DEFAULT_CANVAS_WIDTH
        calls.append((label, int(round(desired_offset_px * 2))))

    all_segment_ids: List[str] = []
    last_result: Optional[Dict[str, Any]] = None
    for index, (label, transform_x) in enumerate(calls):
        payload = {
            "draft_url": draft_url,
            "captions": json.dumps(
                [{"start": 0, "end": total_us, "text": label}],
                ensure_ascii=False,
            ),
            "font": "抖音美好体",
            "font_size": common.HEADER_FONT_SIZE,
            "text_color": "#000000",
            "alignment": 1,
            "alpha": 1.0,
            "transform_x": transform_x,
            "transform_y": scale_y(common.HEADER_TRANSFORM_Y, height),
            "line_max_width": 1.0,
            "has_background": True,
            "background_info": {
                "background_color": common.HEADER_BACKGROUND,
                "background_style": 1,
                "background_alpha": 0.9,
                "background_round_radius": 0.25,
                "background_height": 0.55,
                "background_width": 0.35,
            },
        }
        try:
            result = common.capcut_call("add_captions", payload, timeout=120)
        except common.ApiError as exc:
            warnings.append(f"顶部标签使用抖音美好体失败，改用默认字体：{exc}")
            payload.pop("font", None)
            try:
                result = common.capcut_call("add_captions", payload, timeout=120)
            except common.ApiError as exc2:
                warnings.append(f"顶部标签第 {index + 1} 个添加失败，已跳过：{exc2}")
                continue
        last_result = result
        all_segment_ids.extend(result.get("segment_ids") or [])

    if last_result is None:
        return None
    merged = dict(last_result)
    merged["segment_ids"] = all_segment_ids
    return merged


def add_body_captions_stage(
    draft_url: str,
    timeline: Sequence[Dict[str, Any]],
    width: int,
    height: int,
) -> Dict[str, Any]:
    captions = [
        {
            "start": item["start"],
            "end": item["end"],
            "text": item["text"],
        }
        for item in timeline
    ]
    payload = {
        "draft_url": draft_url,
        "captions": json.dumps(captions, ensure_ascii=False),
        "font_size": common.BODY_FONT_SIZE,
        "text_color": "#000000",
        "alignment": 1,
        "alpha": 1.0,
        "transform_x": 0,
        "transform_y": scale_y(common.BODY_TRANSFORM_Y, height),
    }
    return common.capcut_call("add_captions", payload, timeout=300)


def add_ip_stage(
    draft_url: str,
    ip_name: str,
    total_us: int,
    width: int,
    height: int,
    warnings: List[str],
) -> None:
    if not ip_name.strip():
        return
    payload = {
        "draft_url": draft_url,
        "captions": json.dumps(
            [
                {
                    "start": 0,
                    "end": total_us,
                    "text": ip_name.strip()[:12],
                }
            ],
            ensure_ascii=False,
        ),
        "font_size": 7,
        "text_color": "#808080",
        "alignment": 2,
        "alpha": 0.85,
        "transform_x": scale_x(1150, width),
        "transform_y": scale_y(-900, height),
    }
    try:
        common.capcut_call("add_captions", payload, timeout=120)
    except common.ApiError as exc:
        warnings.append(f"IP 水印添加失败，已跳过：{exc}")


def add_effect_stage(
    draft_url: str,
    effect_name: str,
    total_us: int,
    warnings: List[str],
) -> None:
    if not effect_name:
        return
    names: List[str] = []
    try:
        listing = common.capcut_call("get_effects", {"mode": 0}, timeout=60)
        names = [str(item.get("name")) for item in listing.get("effects") or [] if isinstance(item, dict)]
    except Exception as exc:  # noqa: BLE001 - 查询失败时仍尝试直接添加
        warnings.append(f"特效列表查询失败，将直接尝试添加“{effect_name}”：{exc}")
    if names and effect_name not in names:
        warnings.append(f"当前特效清单中没有“{effect_name}”，已跳过画面特效。")
        return
    try:
        common.capcut_call(
            "add_effects",
            {
                "draft_url": draft_url,
                "effect_infos": json.dumps(
                    [{"effect_title": effect_name, "start": 0, "end": total_us}],
                    ensure_ascii=False,
                ),
            },
            timeout=120,
        )
    except common.ApiError as exc:
        warnings.append(f"特效“{effect_name}”添加失败，已跳过：{exc}")


def add_audio_stage(
    draft_url: str,
    timeline: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    audio_infos = []
    for item in timeline:
        audio_url = item.get("audio_url")
        if not isinstance(audio_url, str) or not audio_url.startswith(("http://", "https://")):
            raise SystemExit(f"第 {item['index'] + 1} 段缺少配音 URL，请先运行 generate_voice.py。")
        audio_infos.append(
            {
                "audio_url": audio_url,
                "duration": item["duration_us"],
                "volume": 1.0,
                "start": item["start"],
                "end": item["end"],
            }
        )
    return common.capcut_call(
        "add_audios",
        {
            "draft_url": draft_url,
            "audio_infos": json.dumps(audio_infos, ensure_ascii=False),
        },
        timeout=300,
    )


def add_bgm_stage(
    draft_url: str,
    bgm_url: str,
    total_us: int,
    volume: float,
    warnings: List[str],
) -> None:
    if not bgm_url:
        return
    if not bgm_url.startswith(("http://", "https://")):
        warnings.append("--bgm-url 不是 http/https 地址，已跳过背景音乐。")
        return
    try:
        common.capcut_call(
            "add_audios",
            {
                "draft_url": draft_url,
                "audio_infos": json.dumps(
                    [
                        {
                            "audio_url": bgm_url,
                            "duration": total_us,
                            "volume": max(0.0, min(2.0, volume)),
                            "start": 0,
                            "end": total_us,
                        }
                    ],
                    ensure_ascii=False,
                ),
            },
            timeout=180,
        )
    except common.ApiError as exc:
        warnings.append(f"背景音乐添加失败，已跳过：{exc}")


def main() -> int:
    args = build_parser().parse_args()
    if args.width <= 0 or args.height <= 0:
        raise SystemExit("画布宽高必须为正数")
    workdir = os.path.abspath(args.workdir)
    copy_path = os.path.join(workdir, "copy.json")
    scenes_path = os.path.join(workdir, "scenes.json")
    voice_path = os.path.join(workdir, "voice.json")
    draft_path = os.path.join(workdir, "draft.json")
    summary_path = os.path.join(workdir, "summary.json")

    copy_data = common.load_required_json(copy_path, "请先运行 generate_copy.py。")
    scenes_data = common.load_required_json(scenes_path, "请先运行 generate_scenes.py。")
    voice_data = common.load_required_json(voice_path, "请先运行 generate_voice.py。")

    segments = copy_data.get("segments") or []
    sections = copy_data.get("sections") or []
    scenes_items = scenes_data.get("items") or []
    voice_items = voice_data.get("items") or []
    copy_fingerprint = copy_data.get("fingerprint")
    if not segments:
        raise SystemExit("copy.json 中没有 segments。")
    if (
        copy_fingerprint
        and scenes_data.get("copy_fingerprint")
        and scenes_data.get("copy_fingerprint") != copy_fingerprint
    ):
        raise SystemExit(
            "scenes.json 与当前 copy.json 不是同一批文案，请重新运行 generate_scenes.py。"
        )
    if (
        copy_fingerprint
        and voice_data.get("copy_fingerprint")
        and voice_data.get("copy_fingerprint") != copy_fingerprint
    ):
        raise SystemExit(
            "voice.json 与当前 copy.json 不是同一批文案，请重新运行 generate_voice.py。"
        )
    if len(segments) != len(scenes_items):
        raise SystemExit("scenes.json 不完整：配图数量与分句数量不一致，请重新运行 generate_scenes.py。")
    if len(segments) != len(voice_items):
        raise SystemExit("voice.json 不完整：配音数量与分句数量不一致，请重新运行 generate_voice.py。")
    if any(not item.get("image_url") for item in scenes_items):
        raise SystemExit("还有配图未生成，请重新运行 generate_scenes.py。")
    if any(not item.get("audio_url") for item in voice_items):
        raise SystemExit("还有配音未生成，请重新运行 generate_voice.py。")

    warnings: List[str] = []
    for key in ("warnings",):
        warnings.extend(copy_data.get(key) or [])
        warnings.extend(scenes_data.get(key) or [])
        warnings.extend(voice_data.get(key) or [])

    speed = float(voice_data.get("speed") or common.DEFAULT_SPEED)
    timeline, total_us = build_timeline(segments, voice_items, speed, warnings)
    if total_us <= 0:
        raise SystemExit("时间轴总时长为 0，请检查 voice.json。")

    common.eprint("")
    common.eprint(f"书名：《{copy_data.get('book')}》 作者：{copy_data.get('author')}")
    common.eprint(f"画布：{args.width}×{args.height}；分句：{len(segments)} 段；总时长：{common.format_duration(total_us)}")
    common.eprint(f"板块：{' / '.join(common.finalize_sections(sections))}")
    if args.print_payload:
        preview = {
            "image_infos": [
                {
                    "image_url": (item.get("image_url") or "")[:60] + "……",
                    "start": timeline[index]["start"],
                    "end": timeline[index]["end"],
                    "width": item.get("width"),
                    "height": item.get("height"),
                }
                for index, item in enumerate(scenes_items)
            ],
            "timeline": timeline[:3],
        }
        common.eprint(json.dumps(preview, ensure_ascii=False, indent=2))

    common.eprint("")
    common.eprint("正在创建草稿……")
    draft = common.retry_call(
        lambda: common.capcut_call(
            "create_draft",
            {"width": args.width, "height": args.height},
            timeout=60,
        ),
        attempts=3,
        label="创建草稿",
    )
    draft_url = draft.get("draft_url")
    if not isinstance(draft_url, str) or not draft_url:
        raise SystemExit(f"create_draft 没有返回 draft_url：{draft}")
    common.eprint(f"草稿已创建：{draft_url}")

    common.eprint("正在添加简笔画画面……")
    image_result = add_images_stage(
        draft_url, timeline, scenes_items, args.width, args.height, warnings
    )

    header_result: Optional[Dict[str, Any]] = None
    if not args.no_header:
        common.eprint("正在添加顶部板块标签……")
        header_result = add_header_stage(
            draft_url, sections, total_us, args.width, args.height, warnings
        )

    common.eprint("正在添加逐句字幕……")
    caption_result = add_body_captions_stage(draft_url, timeline, args.width, args.height)

    if args.ip_name:
        common.eprint("正在添加 IP 水印……")
        add_ip_stage(draft_url, args.ip_name, total_us, args.width, args.height, warnings)

    effect_name = "" if args.no_effect else (args.effect or "").strip()
    if effect_name:
        common.eprint(f"正在添加“{effect_name}”特效……")
        add_effect_stage(draft_url, effect_name, total_us, warnings)

    common.eprint("正在添加配音……")
    audio_result = add_audio_stage(draft_url, timeline)

    if args.bgm_url:
        common.eprint("正在添加背景音乐……")
        add_bgm_stage(draft_url, args.bgm_url, total_us, args.bgm_volume, warnings)

    common.eprint("正在保存草稿……")
    saved = common.retry_call(
        lambda: common.capcut_call("save_draft", {"draft_url": draft_url}, timeout=120),
        attempts=3,
        label="保存草稿",
    )
    final_draft_url = saved.get("draft_url") or draft_url

    # 成本汇总
    copy_llm_cost = float(copy_data.get("llm_cost") or 0)
    scenes_usage = scenes_data.get("llm_usage") or {}
    scenes_llm_cost = common.llm_cost(
        int(scenes_usage.get("prompt_tokens") or 0),
        int(scenes_usage.get("completion_tokens") or 0),
    )
    image_cost = float(scenes_data.get("image_cost") or 0)
    tts_cost_value = float(voice_data.get("tts_cost") or 0)
    upload_cost_value = float(voice_data.get("upload_cost") or 0)
    total_cost = copy_llm_cost + scenes_llm_cost + image_cost + tts_cost_value + upload_cost_value

    draft_payload = {
        "schema": 1,
        "kind": "booklist-draft",
        "draft_url": final_draft_url,
        "width": args.width,
        "height": args.height,
        "segment_count": len(timeline),
        "total_duration_us": total_us,
        "sections": common.finalize_sections(sections),
        "image_segment_ids": (image_result or {}).get("segment_ids") or [],
        "header_segment_ids": (header_result or {}).get("segment_ids") or [],
        "caption_segment_ids": (caption_result or {}).get("segment_ids") or [],
        "audio_segment_ids": (audio_result or {}).get("segment_ids") or [],
        "effect": effect_name,
        "bgm_url": args.bgm_url,
        "warnings": warnings,
        "created_at": common.now_iso(),
    }
    summary = {
        "schema": 1,
        "kind": "booklist-summary",
        "book": copy_data.get("book"),
        "author": copy_data.get("author"),
        "draft_url": final_draft_url,
        "width": args.width,
        "height": args.height,
        "segments": len(timeline),
        "duration_us": total_us,
        "duration_s": round(total_us / 1_000_000, 2),
        "sections": common.finalize_sections(sections),
        "models": {
            "llm": common.DEFAULT_LLM_MODEL,
            "image": scenes_data.get("image_model"),
            "tts": voice_data.get("model"),
            "voice": voice_data.get("voice"),
            "speed": voice_data.get("speed"),
        },
        "cost": {
            "copy_llm": round(copy_llm_cost, 6),
            "scenes_llm": round(scenes_llm_cost, 6),
            "images": round(image_cost, 6),
            "tts": round(tts_cost_value, 6),
            "uploads": round(upload_cost_value, 6),
            "total": round(total_cost, 6),
        },
        "files": {
            "copy": copy_path,
            "scenes": scenes_path,
            "voice": voice_path,
            "draft": draft_path,
        },
        "warnings": warnings,
        "created_at": common.now_iso(),
    }
    common.write_json(draft_path, draft_payload)
    common.write_json(summary_path, summary)

    common.eprint("")
    common.eprint("=" * 56)
    common.eprint(f"草稿地址：{final_draft_url}")
    common.eprint(f"时长：{common.format_duration(total_us)}；画面 {len(timeline)} 段；字幕 {len(timeline)} 条；配音 {len(timeline)} 条")
    common.eprint(
        "费用："
        f"文案/描述 LLM {common.format_money(copy_llm_cost + scenes_llm_cost)}，"
        f"图片 {common.format_money(image_cost)}，"
        f"语音 {common.format_money(tts_cost_value)}，"
        f"上传 {common.format_money(upload_cost_value)}，"
        f"合计约 {common.format_money(total_cost)}"
    )
    for warning in warnings:
        common.eprint(f"警告：{warning}")
    common.eprint(f"汇总：{summary_path}")
    common.eprint("下一步：用剪映小助手把草稿下载到本机剪映草稿箱，或在支持的环境里导出成片。")
    common.eprint("=" * 56)
    print(final_draft_url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
