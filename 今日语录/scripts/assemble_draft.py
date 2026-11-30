#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段三：组装 1920×1080 今日语录剪映草稿。

逐节点对应扣子工作流（节点 ID 见 references/workflow-mapping.md）：

191539 create_draft
162860 add_videos（背景视频，alpha 0.5）
116495 add_audios（背景音乐）
1611172 add_audios（口播文案）
113974 add_effects（大雪纷飞）
118941 画板_背景大字 + 161447 cutout + 163142 add_images + 200446/1219276 关键帧
  → 默认改为「红色半透明大字字幕」；也可传 --bg-text-image-url/file 还原图片方案
130518 循环（195958 caption_infos + 163288 add_captions）
  → 按字幕位置分组，每人一组 add_captions，保留每句随机入场动画
137494 save_draft
900001 结束（返回 draft_url）

组装步骤全部调用剪映小助手免费接口；只有可选的
背景大字图片上传（upload_file）和 --export 导出（gen_video）计费。

输出：<workdir>/draft.json、<workdir>/summary.json
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="组装今日语录剪映草稿。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/assemble_draft.py --workdir ./jinriyulu_output/jiehun\n"
            "  python3 scripts/assemble_draft.py --workdir ./jinriyulu_output/jiehun "
            "--bg-text-image-url 'https://.../topic.png'\n"
            "  python3 scripts/assemble_draft.py --workdir ./jinriyulu_output/jiehun "
            "--api-key '<uuid>' --export --yes\n"
        ),
    )
    parser.add_argument("--workdir", required=True, help="阶段一/二的工作目录")
    parser.add_argument("--api-key", help="上传背景大字图片 / gen_video 需要的 apiKey")
    parser.add_argument(
        "--bgm-url", default=common.DEFAULT_BGM_URL, help="背景音乐 URL"
    )
    parser.add_argument("--no-bgm", action="store_true", help="不加背景音乐")
    parser.add_argument(
        "--bgm-volume", type=float, default=common.DEFAULT_BGM_VOLUME, help="背景音乐音量 0-2（默认 0.3）"
    )
    parser.add_argument(
        "--voice-volume", type=float, default=common.DEFAULT_VOICE_VOLUME, help="口播音量 0-2（默认 1.0）"
    )
    parser.add_argument(
        "--bg-video-url", default=common.DEFAULT_BG_VIDEO_URL, help="背景视频 URL"
    )
    parser.add_argument("--no-bg-video", action="store_true", help="不加背景视频")
    parser.add_argument(
        "--bg-video-alpha",
        type=float,
        default=common.DEFAULT_BG_VIDEO_ALPHA,
        help="背景视频透明度 0-1（默认 0.5，与原工作流一致）",
    )
    parser.add_argument(
        "--effect", default=common.DEFAULT_EFFECT, help="画面特效名，默认「大雪纷飞」"
    )
    parser.add_argument("--no-effect", action="store_true", help="不加画面特效")
    parser.add_argument(
        "--bg-text-image-url",
        help="自定义背景大字透明 PNG 的 URL；传了就用图片方案（还原原工作流）",
    )
    parser.add_argument(
        "--bg-text-image-file",
        help="自定义背景大字透明 PNG 的本地路径；会先上传（0.002 元起）",
    )
    parser.add_argument("--no-bg-text", action="store_true", help="不加背景大字")
    parser.add_argument(
        "--bg-text-font", default=common.FONT_BG_TEXT, help="背景大字的字体（字幕方案）"
    )
    parser.add_argument(
        "--bg-text-font-size",
        type=int,
        default=0,
        help="背景大字字号；0 表示按主题词长度自动选择",
    )
    parser.add_argument(
        "--bg-text-color", default=common.BG_TEXT_COLOR, help="背景大字颜色（字幕方案）"
    )
    parser.add_argument(
        "--bg-text-alpha",
        type=float,
        default=common.BG_TEXT_ALPHA,
        help="背景大字透明度 0-1（默认 0.3，与原工作流一致）",
    )
    parser.add_argument(
        "--bg-text-animation",
        default=common.BG_TEXT_LOOP_ANIMATION,
        help="背景大字循环动画（字幕方案），默认「漂浮」；none 表示不加",
    )
    parser.add_argument("--seed", type=int, help="随机动画种子；不传则每次随机")
    parser.add_argument("--export", action="store_true", help="组装后调用 gen_video 导出（收费）")
    parser.add_argument("--yes", action="store_true", help="确认导出费用")
    parser.add_argument("--poll-timeout", type=float, default=900.0, help="导出轮询超时秒数")
    parser.add_argument("--dry-run", action="store_true", help="只打印组装计划，不创建草稿")
    return parser


def load_inputs(workdir: str) -> Dict[str, Dict[str, Any]]:
    return {
        "copy": common.load_required_json(
            os.path.join(workdir, "copy.json"),
            "请先运行 scripts/generate_copy.py。",
        ),
        "voice": common.load_required_json(
            os.path.join(workdir, "voice.json"),
            "请先运行 scripts/generate_voice.py。",
        ),
    }


def _add_videos(
    draft_url: str, video_infos: str, alpha: float
) -> Dict[str, Any]:
    return common.capcut_call(
        "add_videos",
        {
            "draft_url": draft_url,
            "video_infos": video_infos,
            "alpha": common.clamp(alpha, 0.0, 1.0),
        },
        timeout=180.0,
    )


def _add_audios(draft_url: str, audio_infos: str) -> Dict[str, Any]:
    return common.capcut_call(
        "add_audios",
        {"draft_url": draft_url, "audio_infos": audio_infos},
        timeout=180.0,
    )


def _add_effects(draft_url: str, effect_infos: str) -> Dict[str, Any]:
    return common.capcut_call(
        "add_effects",
        {"draft_url": draft_url, "effect_infos": effect_infos},
        timeout=180.0,
    )


def _add_images(
    draft_url: str,
    image_infos: str,
    scale: float,
    alpha: float,
    transform_x: float = 0.0,
    transform_y: float = 0.0,
) -> Dict[str, Any]:
    return common.capcut_call(
        "add_images",
        {
            "draft_url": draft_url,
            "image_infos": image_infos,
            "scale_x": scale,
            "scale_y": scale,
            "alpha": common.clamp(alpha, 0.0, 1.0),
            "transform_x": transform_x,
            "transform_y": transform_y,
        },
        timeout=180.0,
    )


def _add_captions(
    draft_url: str,
    captions: str,
    font: str,
    font_size: int,
    text_color: str,
    border_color: Optional[str],
    alignment: int,
    alpha: float = 1.0,
    transform_x: float = 0.0,
    transform_y: float = 0.0,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "draft_url": draft_url,
        "captions": captions,
        "font": font,
        "font_size": int(font_size),
        "text_color": text_color,
        "alignment": int(alignment),
        "alpha": common.clamp(alpha, 0.0, 1.0),
        "transform_x": transform_x,
        "transform_y": transform_y,
    }
    if border_color:
        payload["border_color"] = border_color
    return common.capcut_call("add_captions", payload, timeout=180.0)


def ensure_bg_text_image_url(
    workdir: str,
    api_key: Optional[str],
    image_url: Optional[str],
    image_file: Optional[str],
    steps: List[Dict[str, str]],
    cost: Dict[str, float],
) -> Optional[str]:
    if image_url:
        common.eprint("背景大字：使用 --bg-text-image-url")
        return image_url.strip()
    if not image_file:
        return None
    if not os.path.isfile(image_file):
        raise SystemExit(f"找不到背景大字图片：{image_file}")

    assets_dir = common.ensure_dir(os.path.join(workdir, "assets"))
    digest = common.sha256_file(image_file)[:16]
    cache_path = os.path.join(assets_dir, "bg_text_image.json")
    cached = common.read_json(cache_path) or {}
    cached_url = cached.get("url")
    if (
        cached.get("hash") == digest
        and isinstance(cached_url, str)
        and cached_url.startswith(("http://", "https://"))
        and not common.is_older_than(cached.get("uploaded_at"), 6)
    ):
        common.eprint("背景大字：复用已上传的图片 URL")
        return cached_url

    if not api_key:
        raise SystemExit(
            "上传背景大字图片需要 --api-key（upload_file 最低 0.002 元）。\n"
            "也可以改用 --bg-text-image-url 传公网图片，或去掉 --bg-text-image-file。"
        )
    common.eprint("背景大字：上传透明 PNG……")
    upload = common.retry_call(
        lambda: common.capcut_upload(image_file, api_key),
        attempts=3,
        label="上传背景大字",
    )
    fee = upload.get("cost")
    cost["bg_text_upload"] = (
        float(fee)
        if isinstance(fee, (int, float)) and float(fee) > 0
        else common.upload_cost(os.path.getsize(image_file))
    )
    common.write_json(
        cache_path,
        {
            "hash": digest,
            "url": upload["url"],
            "size": os.path.getsize(image_file),
            "cost": cost["bg_text_upload"],
            "uploaded_at": common.now_iso(),
        },
    )
    steps.append({"endpoint": "upload_file", "label": "上传背景大字图片"})
    return str(upload["url"])


def build_plan(
    topic: str,
    caption_groups: Dict[Tuple[int, int], List[Dict[str, Any]]],
    bgm: bool,
    bg_video: bool,
    effect: bool,
    bg_text_mode: str,
    export: bool,
) -> List[str]:
    plan = ["create_draft 1920×1080"]
    if bg_video:
        plan.append("add_videos：背景视频（alpha 0.5，铺满全片）")
    if bgm:
        plan.append("add_audios：背景音乐")
    plan.append("add_audios：口播配音（逐句顺序排布）")
    if effect:
        plan.append("add_effects：大雪纷飞（全片）")
    if bg_text_mode == "image":
        plan.append("add_images：背景大字透明 PNG（scale 0.66，alpha 0.3，Kira游动）")
    elif bg_text_mode == "caption":
        plan.append(f"add_captions：背景大字「{topic}」（红色，alpha 0.3，漂浮）")
    if caption_groups:
        plan.append(
            f"add_captions：口播字幕 {sum(len(v) for v in caption_groups.values())} 条"
            f"（按 {len(caption_groups)} 个位置分组）"
        )
    plan.append("save_draft")
    if export:
        plan.append("gen_video：导出成片（收费）")
    return plan


def run(args: argparse.Namespace) -> int:
    workdir = os.path.abspath(args.workdir)
    inputs = load_inputs(workdir)
    copy_payload, voice = inputs["copy"], inputs["voice"]

    topic = str(copy_payload.get("topic") or "").strip()
    lines = [str(item) for item in copy_payload.get("lines") or []]
    items = [item for item in (voice.get("items") or []) if isinstance(item, dict)]
    timelines = voice.get("timelines") or []
    total_end_us = int(voice.get("total_end_us") or 0)
    if not topic:
        raise SystemExit("copy.json 缺少 topic 字段。")
    if not lines or len(lines) != len(items):
        raise SystemExit("copy.json 的 lines 与 voice.json 的 items 数量不一致；请重跑阶段二。")
    if len(timelines) != len(items) or total_end_us <= 0:
        raise SystemExit("voice.json 缺少有效时间线，请先运行 scripts/generate_voice.py。")

    durations = [
        int(timeline["end"]) - int(timeline["start"]) for timeline in timelines
    ]
    rng = random.Random(args.seed) if args.seed is not None else random.Random()
    segments, captions_end_us = common.build_caption_segments(lines, durations, rng)
    if not segments:
        raise SystemExit("没有生成任何字幕片段。")
    if captions_end_us != total_end_us:
        raise SystemExit(
            f"字幕总时长 {captions_end_us} 与配音总时长 {total_end_us} 不一致，请重跑阶段二。"
        )
    caption_groups = common.group_captions(segments)

    bg_text_mode = "none"
    if not args.no_bg_text:
        bg_text_mode = (
            "image"
            if (args.bg_text_image_url or args.bg_text_image_file)
            else "caption"
        )
    bg_text_size = common.bg_text_font_size(topic, args.bg_text_font_size)
    bg_text_color = common.normalize_hex_color(args.bg_text_color)

    estimated_upload = (
        common.upload_cost(os.path.getsize(args.bg_text_image_file))
        if args.bg_text_image_file and os.path.isfile(args.bg_text_image_file)
        else 0.0
    )
    estimated_export = common.export_cost(total_end_us) if args.export else 0.0
    plan = build_plan(
        topic,
        caption_groups,
        bgm=not args.no_bgm,
        bg_video=not args.no_bg_video,
        effect=not args.no_effect,
        bg_text_mode=bg_text_mode,
        export=args.export,
    )

    common.eprint("")
    common.eprint("== 阶段三：组装草稿 ==")
    for line in plan:
        common.eprint(f"- {line}")
    common.eprint(f"主题词：{topic}　成片时长：约 {common.format_duration(total_end_us)}")
    common.eprint(
        f"字幕：{len(segments)} 条（{len(lines)} 句）；背景大字：{bg_text_mode}"
        + (f"，字号 {bg_text_size}" if bg_text_mode == "caption" else "")
    )
    common.eprint(
        f"预计费用：草稿接口免费；背景大字上传约 {common.format_money(estimated_upload)}"
        + (
            f"；导出约 {common.format_money(estimated_export)}（0.3 元/分钟）"
            if args.export
            else "；不导出（加 --export 可导出成片）"
        )
    )
    common.eprint("")
    if args.dry_run:
        common.eprint("已按 --dry-run 停止，未创建草稿。")
        return 0

    if args.export:
        if not args.yes:
            raise SystemExit(
                "导出是收费步骤（0.3 元/分钟），确认后追加 --yes；只想出草稿就不要加 --export。"
            )
        api_key = common.get_api_key(args.api_key, required=True)
    elif args.bg_text_image_file:
        api_key = common.get_api_key(args.api_key, required=True)
    else:
        api_key = common.get_api_key(args.api_key, required=False)

    cost = {
        "bg_text_upload": 0.0,
        "export": 0.0,
    }
    steps: List[Dict[str, str]] = []
    warnings: List[str] = list(copy_payload.get("warnings") or [])
    warnings.extend(voice.get("warnings") or [])
    if bg_text_mode == "caption":
        warnings.append(
            "原工作流的背景大字是「画板 + 抠图」生成的透明 PNG；"
            "本技能默认改用红色半透明字幕还原，传 --bg-text-image-url/file 可切回图片方案。"
        )

    bg_text_url = ensure_bg_text_image_url(
        workdir,
        api_key,
        args.bg_text_image_url if bg_text_mode == "image" else None,
        args.bg_text_image_file if bg_text_mode == "image" else None,
        steps,
        cost,
    )

    common.eprint("创建草稿……")
    created = common.capcut_call("create_draft", {"width": 1920, "height": 1080})
    draft_url = str(created["draft_url"])
    steps.append({"endpoint": "create_draft", "label": "创建 1920×1080 草稿"})
    common.eprint(f"draft_url = {draft_url}")

    end_timeline = common.full_timeline(total_end_us)

    # 1. 背景视频：最先添加，保证在最底层
    if not args.no_bg_video and args.bg_video_url:
        video_list = common.str_to_list(args.bg_video_url)
        infos = common.video_infos(
            video_list,
            end_timeline,
            width=1920,
            height=1080,
            volume=common.DEFAULT_BG_VIDEO_VOLUME,
        )
        _add_videos(draft_url, infos, args.bg_video_alpha)
        steps.append({"endpoint": "add_videos", "label": "背景视频"})

    # 2. 背景音乐
    if not args.no_bgm and args.bgm_url:
        bgm_list = common.str_to_list(args.bgm_url)
        infos = common.audio_infos(
            bgm_list, end_timeline, volume=args.bgm_volume
        )
        _add_audios(draft_url, infos)
        steps.append({"endpoint": "add_audios", "label": "背景音乐"})

    # 3. 口播配音
    voice_urls = [str(item["url"]) for item in items]
    infos = common.audio_infos(
        voice_urls, timelines, volume=args.voice_volume
    )
    _add_audios(draft_url, infos)
    steps.append({"endpoint": "add_audios", "label": f"口播 {len(voice_urls)} 段"})

    # 4. 大雪纷飞
    if not args.no_effect and args.effect:
        effect_list = common.str_to_list(args.effect)
        infos = common.effect_infos(effect_list, end_timeline)
        _add_effects(draft_url, infos)
        steps.append({"endpoint": "add_effects", "label": args.effect})

    # 5. 背景大字：图片方案或字幕方案
    if bg_text_mode == "image" and bg_text_url:
        infos = common.imgs_infos(
            [bg_text_url],
            end_timeline,
            in_animation=common.BG_TEXT_IMAGE_ANIMATION,
        )
        _add_images(
            draft_url,
            infos,
            scale=common.BG_TEXT_SCALE,
            alpha=args.bg_text_alpha,
        )
        steps.append(
            {
                "endpoint": "add_images",
                "label": f"背景大字图片（{common.BG_TEXT_IMAGE_ANIMATION}）",
            }
        )
    elif bg_text_mode == "caption":
        bg_caption: Dict[str, Any] = {
            "start": 0,
            "end": total_end_us,
            "text": topic,
            "font_size": bg_text_size,
        }
        if args.bg_text_animation and args.bg_text_animation.lower() != "none":
            bg_caption["loop_animation"] = args.bg_text_animation
        captions = json.dumps([bg_caption], ensure_ascii=False)
        _add_captions(
            draft_url,
            captions,
            font=args.bg_text_font,
            font_size=bg_text_size,
            text_color=bg_text_color,
            border_color=None,
            alignment=1,
            alpha=args.bg_text_alpha,
        )
        steps.append(
            {
                "endpoint": "add_captions",
                "label": f"背景大字（{args.bg_text_font} {bg_text_size}）",
            }
        )

    # 6. 口播字幕：按位置分组，保留每句随机入场动画
    for (x, y), group in caption_groups.items():
        caption_items = [common.caption_item(segment) for segment in group]
        captions = json.dumps(caption_items, ensure_ascii=False)
        _add_captions(
            draft_url,
            captions,
            font=common.FONT_CAPTION,
            font_size=common.CAPTION_FONT_SIZE,
            text_color=common.CAPTION_TEXT_COLOR,
            border_color=common.CAPTION_BORDER_COLOR,
            alignment=1,
            transform_x=x,
            transform_y=y,
        )
        steps.append(
            {
                "endpoint": "add_captions",
                "label": f"口播字幕 {len(group)} 条 @({x},{y})",
            }
        )

    # 7. 保存
    common.eprint("保存草稿……")
    saved = common.capcut_call("save_draft", {"draft_url": draft_url})
    draft_url = str(saved.get("draft_url") or draft_url)
    steps.append({"endpoint": "save_draft", "label": "保存草稿"})

    # 8. 可选导出
    video_url = None
    export_error: Optional[str] = None
    if args.export:
        assert api_key is not None
        common.eprint(
            f"提交导出（预计 {common.format_money(estimated_export)}，0.3 元/分钟）……"
        )
        try:
            common.gen_video(draft_url, api_key)
            result = common.poll_gen_video(draft_url, timeout=args.poll_timeout)
            video_url = result.get("video_url")
            cost["export"] = estimated_export
            steps.append({"endpoint": "gen_video", "label": "导出成片"})
            common.eprint(f"video_url = {video_url}")
        except common.ApiError as exc:
            export_error = str(exc)
            warnings.append(f"导出失败：{exc}")
            common.eprint(f"导出失败：{exc}")
            common.eprint(f"草稿仍然可用：{draft_url}")

    draft_payload = {
        "topic": topic,
        "draft_url": draft_url,
        "video_url": video_url,
        "big_text_mode": bg_text_mode,
        "steps": steps,
        "warnings": warnings,
        "created_at": common.now_iso(),
    }
    common.write_json(os.path.join(workdir, "draft.json"), draft_payload)

    cost_copy = float((copy_payload.get("cost") or {}).get("total") or 0)
    cost_voice = float((voice.get("cost") or {}).get("total") or 0)
    total_cost = cost_copy + cost_voice + cost["bg_text_upload"] + cost["export"]
    summary = {
        "topic": topic,
        "draft_url": draft_url,
        "video_url": video_url,
        "duration_us": total_end_us,
        "counts": {
            "lines": len(lines),
            "captions": len(segments),
            "audio": len(items),
            "caption_groups": len(caption_groups),
        },
        "big_text_mode": bg_text_mode,
        "models": {
            "llm": (copy_payload.get("models") or {}).get("llm"),
            "tts": (voice.get("models") or {}).get("tts"),
            "voice": (voice.get("models") or {}).get("voice"),
            "speed": (voice.get("models") or {}).get("speed"),
        },
        "cost": {
            "copy": round(cost_copy, 6),
            "voice": round(cost_voice, 6),
            "bg_text_upload": round(cost["bg_text_upload"], 6),
            "export": round(cost["export"], 6),
            "total": round(total_cost, 6),
        },
        "warnings": warnings,
        "workdir": workdir,
        "created_at": common.now_iso(),
    }
    common.write_json(os.path.join(workdir, "summary.json"), summary)

    common.eprint("")
    common.eprint("== 完成 ==")
    common.eprint(f"草稿：{draft_url}")
    if video_url:
        common.eprint(f"成片：{video_url}")
    common.eprint(f"时长：{common.format_duration(total_end_us)}")
    common.eprint(
        f"费用合计：{common.format_money(total_cost)}"
        f"（文案 {common.format_money(cost_copy)}，配音 {common.format_money(cost_voice)}，"
        f"大字上传 {common.format_money(cost['bg_text_upload'])}，"
        f"导出 {common.format_money(cost['export'])}）"
    )
    for warning in warnings:
        common.eprint(f"警告：{warning}")
    print(draft_url)
    return 1 if export_error else 0


def main() -> int:
    args = build_parser().parse_args()
    if args.bg_text_image_url and args.bg_text_image_file:
        raise SystemExit("--bg-text-image-url 与 --bg-text-image-file 不能同时使用。")
    try:
        return run(args)
    except common.ApiError as exc:
        common.eprint(f"组装中断：{exc}")
        common.eprint("重跑组装会新建一个免费草稿；已上传的素材 URL 可以直接复用。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
