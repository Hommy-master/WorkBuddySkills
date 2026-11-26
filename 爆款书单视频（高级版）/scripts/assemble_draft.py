#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段四：组装 1920×1080 剪映草稿。

逐节点对应扣子工作流（节点 ID 见 references/workflow-mapping.md）：

148842 create_draft → 109304 add_videos（背景视频）
151678/175235/122738 add_images + imgs_infos（8 张封面）
153503/150084 add_keyframes（8 张封面位移动画）
501522 add_images（开场边框）→ 698662/731224/823721/639486 缩放与透明度关键帧
557577 add_images（本次分享封面，翻书入场）
555014/692446 add_images + 879478/332417 add_keyframes（两圈旋转边框）
166620/483916 add_images + 174572/217444/293522/961933/848424 add_keyframes（封面放大+旋转）
828956 add_images + 364046/357526/872905 add_keyframes（旋转放大边框）
115694/195389 add_audios（配音）
176505/190819 add_audios（背景音乐）
560114/108008、194069/916607、461500/698411、836647/733411 add_audios（音效）
132095/175877 add_captions（中英字幕）
105139/273408 add_captions（书名 + 作者）
197270/194484 add_effects（水波纹）
146360/113974 add_effects（金粉闪闪）
113449 save_draft → 132868 gen_video（可选）

组装步骤全部调用剪映小助手免费接口；只有生成边框 PNG 后的
upload_file（0.005 元/MB，最低 0.002 元）和可选的 gen_video 计费。

输出：<workdir>/draft.json、<workdir>/summary.json
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common
import make_frame

# 工作流里固定的时间线与关键帧参数
BORDER_SCALE_OFFSETS = "0|60|100"
BORDER_SCALE_VALUES = "1|0.45|0.45"
BORDER_ALPHA_OFFSETS = "0|36|60"
BORDER_ALPHA_VALUES = "0.3|1|1"
BORDER_ROTATION_OFFSETS = "0|25|50|75|100"
BORDER_ROTATION_VALUES_A = "0|180|360|180|0"
BORDER_ROTATION_VALUES_B = "360|180|0|180|360"
ZOOM_OFFSETS = "0|100"
ZOOM_SCALE_COVER = "0.4|0.8"
ZOOM_SCALE_FRAME = "0.5|0.8"
ZOOM_ROTATION = "0|30"
SFX_WINDOW_US = 1_416_000  # 原工作流 1560000 → 2976000


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="组装爆款书单视频（高级版）剪映草稿。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/assemble_draft.py --workdir ./shudan_advanced_output/huozhe\n"
            "  python3 scripts/assemble_draft.py --workdir ./shudan_advanced_output/huozhe "
            "--no-border --no-effects\n"
            "  python3 scripts/assemble_draft.py --workdir ./shudan_advanced_output/huozhe "
            "--api-key '<uuid>' --export --yes\n"
        ),
    )
    parser.add_argument("--workdir", required=True, help="阶段一至三的工作目录")
    parser.add_argument("--api-key", help="上传边框 / gen_video 需要的 apiKey")
    parser.add_argument("--bgm-url", default=common.DEFAULT_BGM_URL, help="背景音乐 URL")
    parser.add_argument("--no-bgm", action="store_true", help="不加背景音乐")
    parser.add_argument(
        "--bg-video-url", default=common.DEFAULT_BG_VIDEO_URL, help="背景视频 URL"
    )
    parser.add_argument("--no-bg-video", action="store_true", help="不加背景视频")
    parser.add_argument("--border-image-url", help="自定义边框图片 URL（默认本地金色圆环）")
    parser.add_argument("--no-border", action="store_true", help="不加边框图片及其关键帧")
    parser.add_argument("--no-effects", action="store_true", help="不加金粉闪闪/水波纹特效")
    parser.add_argument("--export", action="store_true", help="组装后调用 gen_video 导出（收费）")
    parser.add_argument("--yes", action="store_true", help="确认导出费用")
    parser.add_argument("--poll-timeout", type=float, default=900.0, help="导出轮询超时秒数")
    parser.add_argument("--dry-run", action="store_true", help="只打印组装计划，不创建草稿")
    return parser


def load_inputs(workdir: str) -> Dict[str, Dict[str, Any]]:
    return {
        "books": common.load_required_json(
            os.path.join(workdir, "books.json"),
            "请先运行 scripts/generate_books.py。",
        ),
        "copy": common.load_required_json(
            os.path.join(workdir, "copy.json"),
            "请先运行 scripts/generate_copy.py。",
        ),
        "voice": common.load_required_json(
            os.path.join(workdir, "voice.json"),
            "请先运行 scripts/generate_voice.py。",
        ),
    }


def _add_image(
    draft_url: str,
    image_infos: str,
    scale: float,
    transform_x: Optional[float] = None,
    transform_y: Optional[float] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "draft_url": draft_url,
        "image_infos": image_infos,
        "scale_x": scale,
        "scale_y": scale,
    }
    if transform_x is not None:
        payload["transform_x"] = transform_x
    if transform_y is not None:
        payload["transform_y"] = transform_y
    return common.capcut_call("add_images", payload, timeout=180.0)


def _add_keyframes(draft_url: str, keyframes: str) -> Dict[str, Any]:
    return common.capcut_call(
        "add_keyframes", {"draft_url": draft_url, "keyframes": keyframes}, timeout=180.0
    )


def _add_audios(draft_url: str, audio_infos: str) -> Dict[str, Any]:
    return common.capcut_call(
        "add_audios", {"draft_url": draft_url, "audio_infos": audio_infos}, timeout=180.0
    )


def _add_captions(
    draft_url: str,
    captions: str,
    font: str,
    font_size: int,
    text_color: str,
    border_color: str,
    transform_x: float,
    transform_y: float,
    line_spacing: Optional[float] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "draft_url": draft_url,
        "captions": captions,
        "font": font,
        "font_size": font_size,
        "text_color": text_color,
        "border_color": border_color,
        "alignment": 1,
        "transform_x": transform_x,
        "transform_y": transform_y,
    }
    if line_spacing is not None:
        payload["line_spacing"] = line_spacing
    return common.capcut_call("add_captions", payload, timeout=180.0)


def _add_effects(draft_url: str, effect_infos: str) -> Dict[str, Any]:
    return common.capcut_call(
        "add_effects", {"draft_url": draft_url, "effect_infos": effect_infos}, timeout=180.0
    )


def _add_videos(draft_url: str, video_infos: str) -> Dict[str, Any]:
    return common.capcut_call(
        "add_videos", {"draft_url": draft_url, "video_infos": video_infos}, timeout=180.0
    )


def _segment_of(result: Dict[str, Any], label: str) -> Dict[str, Any]:
    infos = result.get("segment_infos")
    if not isinstance(infos, list) or not infos or not isinstance(infos[0], dict):
        raise SystemExit(f"{label} 没有返回 segment_infos，无法继续添加关键帧。")
    return infos[0]


def ensure_frame_url(
    workdir: str,
    api_key: Optional[str],
    border_image_url: Optional[str],
    no_border: bool,
    steps: List[Dict[str, str]],
    cost: Dict[str, float],
) -> Optional[str]:
    if no_border:
        return None
    if border_image_url:
        common.eprint("边框：使用 --border-image-url")
        return border_image_url

    assets_dir = common.ensure_dir(os.path.join(workdir, "assets"))
    frame_path = os.path.join(assets_dir, "frame.png")
    if not os.path.isfile(frame_path):
        common.eprint("边框：正在生成金色圆环 PNG……")
        make_frame.build_frame(frame_path)
    with open(frame_path, "rb") as handle:
        frame_hash = hashlib.sha256(handle.read()).hexdigest()[:16]

    cache_path = os.path.join(assets_dir, "frame.json")
    cached = common.read_json(cache_path) or {}
    cached_url = cached.get("url")
    if (
        cached.get("hash") == frame_hash
        and isinstance(cached_url, str)
        and cached_url.startswith(("http://", "https://"))
        and _fresh_enough(cached.get("uploaded_at"))
    ):
        common.eprint("边框：复用已上传的 URL")
        return cached_url

    if not api_key:
        raise SystemExit(
            "上传边框 PNG 需要 --api-key（upload_file 最低 0.002 元）。\n"
            "也可以改用 --border-image-url 传公网图片，或加 --no-border 跳过边框。"
        )
    common.eprint("边框：上传 PNG（约 0.002 元）……")
    upload = common.capcut_upload(frame_path, api_key)
    fee = upload.get("cost")
    cost["frame_upload"] = (
        float(fee)
        if isinstance(fee, (int, float)) and float(fee) > 0
        else common.upload_cost(os.path.getsize(frame_path))
    )
    common.write_json(
        cache_path,
        {
            "hash": frame_hash,
            "url": upload["url"],
            "size": os.path.getsize(frame_path),
            "cost": cost["frame_upload"],
            "uploaded_at": common.now_iso(),
        },
    )
    steps.append({"endpoint": "upload_file", "label": "上传金色圆环边框"})
    return str(upload["url"])


def _fresh_enough(uploaded_at: Any, days: int = 6) -> bool:
    if not isinstance(uploaded_at, str):
        return False
    try:
        value = datetime.fromisoformat(uploaded_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - value).days < days


def build_plan(
    books: Dict[str, Any],
    copy_payload: Dict[str, Any],
    border: bool,
    bgm: bool,
    bg_video: bool,
    effects: bool,
) -> List[str]:
    covers = [url for url in books.get("covers") or [] if url]
    lines = copy_payload.get("lines") or []
    captions = [text for text in copy_payload.get("caption_texts") or [] if text]
    plan = ["create_draft 1920×1080"]
    if bg_video:
        plan.append("add_videos：背景视频（铺满全片，音量 0）")
    if covers:
        plan.append(f"add_images + add_keyframes：{min(len(covers), 8)} 张封面扇形滑入")
    if border:
        plan.append("add_images + add_keyframes：开场/旋转/放大金色圆环边框")
    if covers:
        plan.append("add_images + add_keyframes：主封面翻书入场、放大与旋转")
    plan.append(f"add_audios：配音 {len(lines)} 段")
    if bgm:
        plan.append("add_audios：背景音乐（音量 0.3）")
    plan.append("add_audios：发条 ×2、水滴回音、翻书音效")
    if captions:
        plan.append(f"add_captions：中英双语字幕 {len(captions)} 条 + 书名作者 1 条")
    if effects:
        plan.append("add_effects：水波纹（开场封面）+ 金粉闪闪（全片）")
    plan.append("save_draft")
    return plan


def run(args: argparse.Namespace) -> int:
    workdir = os.path.abspath(args.workdir)
    inputs = load_inputs(workdir)
    books, copy_payload, voice = inputs["books"], inputs["copy"], inputs["voice"]

    book = str(books.get("book") or "")
    author = str(books.get("author") or "")
    covers = [str(url) for url in books.get("covers") or []]
    selected_index = int(books.get("selected_index") or 2)
    main_cover = covers[selected_index] if len(covers) > selected_index else ""
    lines = [str(item) for item in copy_payload.get("lines") or []]
    caption_texts = [str(item) for item in copy_payload.get("caption_texts") or []]
    items = voice.get("items") or []
    timelines = voice.get("timelines") or []
    all_timelines = voice.get("all_timelines") or []
    timeline1 = voice.get("timeline1") or []
    timeline2 = voice.get("timeline2") or []
    timeline3 = voice.get("timeline3") or []
    timeline4 = voice.get("timeline4") or []
    intro_end_us = int(voice.get("intro_end_us") or 0)
    cover_offsets = str(voice.get("cover_offsets") or "0|0|0")
    total_end_us = int(all_timelines[-1]["end"]) if all_timelines else 0

    if not items or not timelines:
        raise SystemExit("voice.json 里没有配音时间线，请先运行 scripts/generate_voice.py。")

    want_border = not args.no_border
    plan = build_plan(
        books,
        copy_payload,
        border=want_border,
        bgm=not args.no_bgm,
        bg_video=not args.no_bg_video,
        effects=not args.no_effects,
    )
    estimated_frame = 0.002 if want_border and not args.border_image_url else 0.0
    estimated_export = 0.0
    if args.export and total_end_us:
        estimated_export = total_end_us / 1_000_000 / 60.0 * 0.3

    common.eprint("")
    common.eprint("== 阶段四：组装草稿 ==")
    for line in plan:
        common.eprint(f"- {line}")
    common.eprint(f"成片时长：约 {common.format_duration(total_end_us)}")
    common.eprint(
        f"预计费用：草稿接口免费；边框上传约 {common.format_money(estimated_frame)}"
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
    else:
        api_key = common.get_api_key(args.api_key, required=False)

    cost = {"frame_upload": 0.0, "export": 0.0}
    steps: List[Dict[str, str]] = []
    warnings: List[str] = list(books.get("warnings") or [])
    warnings.extend(copy_payload.get("warnings") or [])
    warnings.extend(voice.get("warnings") or [])

    frame_url = ensure_frame_url(
        workdir,
        api_key,
        args.border_image_url,
        args.no_border,
        steps,
        cost,
    )

    common.eprint("创建草稿……")
    created = common.capcut_call("create_draft", {"width": 1920, "height": 1080})
    draft_url = str(created["draft_url"])
    steps.append({"endpoint": "create_draft", "label": "创建 1920×1080 草稿"})
    common.eprint(f"draft_url = {draft_url}")

    # 1. 背景视频：最先添加，保证在最底层
    if not args.no_bg_video and args.bg_video_url:
        video_list = common.str_to_list(args.bg_video_url)
        infos = common.video_infos(
            video_list,
            all_timelines,
            width=1920,
            height=1080,
            volume=0,
        )
        _add_videos(draft_url, infos)
        steps.append({"endpoint": "add_videos", "label": "背景视频"})

    # 2. 8 张封面扇形滑入
    usable_covers = [url for url in covers if url]
    segment_covers = usable_covers[: len(common.COVER_POSITIONS)]
    for index, cover in enumerate(segment_covers):
        infos = common.imgs_infos(
            [cover], timeline1, height=2160, width=1400
        )
        added = _add_image(
            draft_url,
            infos,
            scale=0.4,
            transform_x=common.COVER_POSITIONS[index],
        )
        segment = _segment_of(added, f"第 {index + 1} 张封面")
        keyframes = common.keyframes_infos(
            "KFTypePositionX",
            cover_offsets,
            common.COVER_MOVES[index],
            [segment],
            width=1920,
            height=1080,
        )
        _add_keyframes(draft_url, keyframes)
        steps.append(
            {"endpoint": "add_images/add_keyframes", "label": f"封面 {index + 1}"}
        )
    if len(segment_covers) < 8:
        warnings.append(f"可用封面只有 {len(segment_covers)} 张，8 张扇形封面已按实际数量添加。")

    # 3. 开场边框：只在开场白时长内出现，缩放并淡入
    if frame_url and intro_end_us > 0:
        intro_all = [{"start": 0, "end": intro_end_us}]
        infos = common.imgs_infos([frame_url], intro_all)
        added = _add_image(draft_url, infos, scale=0.6)
        segment = _segment_of(added, "开场边框")
        _add_keyframes(
            draft_url,
            common.keyframes_infos(
                "UNIFORM_SCALE",
                BORDER_SCALE_OFFSETS,
                BORDER_SCALE_VALUES,
                [segment],
                width=1920,
                height=1080,
            ),
        )
        _add_keyframes(
            draft_url,
            common.keyframes_infos(
                "KFTypeAlpha",
                BORDER_ALPHA_OFFSETS,
                BORDER_ALPHA_VALUES,
                [segment],
                width=1920,
                height=1080,
            ),
        )
        steps.append(
            {"endpoint": "add_images/add_keyframes", "label": "开场边框缩放+淡入"}
        )

    # 4. 主封面（本次分享的书）：翻书入场，左下角
    if main_cover and timeline2:
        infos = common.imgs_infos(
            common.str_to_list(main_cover),
            timeline2,
            height=2160,
            width=1400,
            in_animation="翻书",
            in_animation_duration=1_300_000,
        )
        _add_image(
            draft_url,
            infos,
            scale=0.33,
            transform_x=-1400,
            transform_y=600,
        )
        steps.append(
            {"endpoint": "add_images", "label": "主封面（翻书入场）"}
        )

        # 5. 两圈反向旋转的边框
        if frame_url:
            infos = common.imgs_infos([frame_url], timeline2)
            added = _add_image(
                draft_url, infos, scale=0.38, transform_x=-1400, transform_y=600
            )
            _add_keyframes(
                draft_url,
                common.keyframes_infos(
                    "KFTypeRotation",
                    BORDER_ROTATION_OFFSETS,
                    BORDER_ROTATION_VALUES_A,
                    [_segment_of(added, "旋转边框 1")],
                    width=1920,
                    height=1080,
                ),
            )
            added = _add_image(
                draft_url, infos, scale=0.38, transform_x=-1400, transform_y=600
            )
            _add_keyframes(
                draft_url,
                common.keyframes_infos(
                    "KFTypeRotation",
                    BORDER_ROTATION_OFFSETS,
                    BORDER_ROTATION_VALUES_B,
                    [_segment_of(added, "旋转边框 2")],
                    width=1920,
                    height=1080,
                ),
            )
            steps.append(
                {"endpoint": "add_images/add_keyframes", "label": "两圈旋转边框"}
            )

    # 6. 第一句后半段：主封面放大 + 旋转，边框放大
    if main_cover and timeline4:
        infos = common.imgs_infos(
            common.str_to_list(main_cover), timeline4, height=2160, width=1400
        )
        added = _add_image(draft_url, infos, scale=0.4)
        _add_keyframes(
            draft_url,
            common.keyframes_infos(
                "UNIFORM_SCALE",
                ZOOM_OFFSETS,
                ZOOM_SCALE_COVER,
                [_segment_of(added, "放大封面 1")],
            ),
        )
        added = _add_image(draft_url, infos, scale=0.4)
        segment = _segment_of(added, "放大封面 2")
        _add_keyframes(
            draft_url,
            common.keyframes_infos(
                "UNIFORM_SCALE", ZOOM_OFFSETS, ZOOM_SCALE_COVER, [segment]
            ),
        )
        _add_keyframes(
            draft_url,
            common.keyframes_infos(
                "KFTypeRotation", ZOOM_OFFSETS, ZOOM_ROTATION, [segment]
            ),
        )
        steps.append(
            {"endpoint": "add_images/add_keyframes", "label": "封面放大+旋转"}
        )

        if frame_url:
            infos = common.imgs_infos([frame_url], timeline4)
            added = _add_image(
                draft_url, infos, scale=0.5, transform_x=0, transform_y=0
            )
            segment = _segment_of(added, "旋转放大边框")
            _add_keyframes(
                draft_url,
                common.keyframes_infos(
                    "UNIFORM_SCALE", ZOOM_OFFSETS, ZOOM_SCALE_FRAME, [segment]
                ),
            )
            _add_keyframes(
                draft_url,
                common.keyframes_infos(
                    "KFTypeRotation", ZOOM_OFFSETS, ZOOM_ROTATION, [segment]
                ),
            )
            steps.append(
                {"endpoint": "add_images/add_keyframes", "label": "边框放大+旋转"}
            )

    # 7. 配音
    voice_urls = [str(item["url"]) for item in items]
    infos = common.audio_infos(voice_urls, timelines)
    _add_audios(draft_url, infos)
    steps.append({"endpoint": "add_audios", "label": f"配音 {len(voice_urls)} 段"})

    # 8. 背景音乐
    if not args.no_bgm and args.bgm_url:
        bgm_list = common.str_to_list(args.bgm_url)
        infos = common.audio_infos(bgm_list, all_timelines, volume=0.3)
        _add_audios(draft_url, infos)
        steps.append({"endpoint": "add_audios", "label": "背景音乐"})

    # 9. 音效：发条 ×2、水滴回音、翻书
    if timeline1:
        infos = common.audio_infos(
            common.str_to_list(common.SFX_FATIAO_URL), timeline1, volume=1
        )
        _add_audios(draft_url, infos)
        steps.append({"endpoint": "add_audios", "label": "发条音效 1"})

    sfx_window = [{"start": intro_end_us, "end": intro_end_us + SFX_WINDOW_US}]
    if intro_end_us > 0:
        infos = common.audio_infos(
            common.str_to_list(common.SFX_FATIAO_URL), sfx_window, volume=0.3
        )
        _add_audios(draft_url, infos)
        steps.append({"endpoint": "add_audios", "label": "发条音效 2"})

        infos = common.audio_infos(
            common.str_to_list(common.SFX_SHUIDI_URL),
            sfx_window,
            volume=common.clamp_volume(3),
        )
        _add_audios(draft_url, infos)
        steps.append({"endpoint": "add_audios", "label": "水滴回音"})

    if timeline3:
        infos = common.audio_infos(
            common.str_to_list(common.SFX_FANSHU_URL),
            timeline3,
            volume=common.clamp_volume(3),
        )
        _add_audios(draft_url, infos)
        steps.append({"endpoint": "add_audios", "label": "翻书音效"})

    # 10. 中英双语字幕：第一句为空，跳过空文本
    body_texts: List[str] = []
    body_timelines: List[Dict[str, int]] = []
    for index, text in enumerate(caption_texts):
        if index == 0 or not text.strip() or index >= len(timelines):
            continue
        body_texts.append(text)
        body_timelines.append(timelines[index])
    if body_texts:
        captions = common.caption_infos(body_texts, body_timelines)
        _add_captions(
            draft_url,
            captions,
            font=common.FONT_BODY,
            font_size=6,
            text_color="#ffffff",
            border_color="#000000",
            transform_x=450,
            transform_y=300,
            line_spacing=5,
        )
        steps.append(
            {"endpoint": "add_captions", "label": f"中英字幕 {len(body_texts)} 条"}
        )

    # 11. 书名 + 作者
    if timeline2:
        title_text = f"《{book}》 {author}".strip()
        title_list = common.str_to_list(title_text)
        captions = common.caption_infos(title_list, timeline2)
        _add_captions(
            draft_url,
            captions,
            font=common.FONT_TITLE,
            font_size=8,
            text_color="#000000",
            border_color="#ffffff",
            transform_x=350,
            transform_y=-750,
        )
        steps.append({"endpoint": "add_captions", "label": "书名+作者"})

    # 12. 特效
    if not args.no_effects:
        if timeline4:
            effect_infos = common.effect_infos([common.EFFECT_RIPPLE], timeline4)
            _add_effects(draft_url, effect_infos)
            steps.append({"endpoint": "add_effects", "label": "水波纹"})
        effect_list = common.str_to_list(common.EFFECT_SPARKLE)
        effect_infos = common.effect_infos(effect_list, all_timelines)
        _add_effects(draft_url, effect_infos)
        steps.append({"endpoint": "add_effects", "label": "金粉闪闪"})

    # 13. 保存
    common.eprint("保存草稿……")
    saved = common.capcut_call("save_draft", {"draft_url": draft_url})
    draft_url = str(saved.get("draft_url") or draft_url)
    steps.append({"endpoint": "save_draft", "label": "保存草稿"})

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
        "book": book,
        "author": author,
        "draft_url": draft_url,
        "video_url": video_url,
        "steps": steps,
        "warnings": warnings,
        "created_at": common.now_iso(),
    }
    common.write_json(os.path.join(workdir, "draft.json"), draft_payload)

    cost_books = float((books.get("cost") or {}).get("total") or 0)
    cost_copy = float((copy_payload.get("cost") or {}).get("total") or 0)
    cost_voice = float((voice.get("cost") or {}).get("total") or 0)
    total_cost = (
        cost_books + cost_copy + cost_voice + cost["frame_upload"] + cost["export"]
    )
    summary = {
        "book": book,
        "author": author,
        "draft_url": draft_url,
        "video_url": video_url,
        "duration_us": total_end_us,
        "counts": {
            "lines": len(lines),
            "covers": len([url for url in covers if url]),
            "audio": len(items),
            "captions": len([text for text in caption_texts if text]),
        },
        "models": {
            "llm": common.DEFAULT_LLM_MODEL,
            "image": (books.get("models") or {}).get("image"),
            "tts": (voice.get("models") or {}).get("tts"),
            "voice": (voice.get("models") or {}).get("voice"),
            "speed": (voice.get("models") or {}).get("speed"),
        },
        "cost": {
            "books": round(cost_books, 6),
            "copy": round(cost_copy, 6),
            "voice": round(cost_voice, 6),
            "frame_upload": round(cost["frame_upload"], 6),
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
        f"（书名/封面 {common.format_money(cost_books)}，文案 {common.format_money(cost_copy)}，"
        f"配音 {common.format_money(cost_voice)}，边框上传 {common.format_money(cost['frame_upload'])}，"
        f"导出 {common.format_money(cost['export'])}）"
    )
    for warning in warnings:
        common.eprint(f"警告：{warning}")
    print(draft_url)
    return 1 if export_error else 0


def main() -> int:
    args = build_parser().parse_args()
    try:
        return run(args)
    except common.ApiError as exc:
        common.eprint(f"组装中断：{exc}")
        common.eprint("重跑组装会新建一个免费草稿；已生成/上传的素材 URL 可以直接复用。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
