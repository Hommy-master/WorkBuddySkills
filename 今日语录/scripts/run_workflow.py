#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键跑完今日语录视频。

三个阶段：
  generate_copy.py → generate_voice.py → assemble_draft.py

建议流程：
  1. 先加 --dry-run 看完整费用预估；
  2. 向用户确认费用后，加 --yes 正式生成；
  3. 拿到 draft_url 后，用剪映小助手把草稿下载到本机草稿箱。

计费：文案 LLM、逐句 TTS、音频上传；传 --bg-text-image-file 还有图片上传；
加 --export 还会产生 gen_video 导出费用。详见 references/billing.md。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from typing import Dict, List

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import _common as common


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="一键生成今日语录剪映草稿。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  # 只看费用预估\n"
            "  python3 scripts/run_workflow.py --topic '结婚' --dry-run\n\n"
            "  # 确认后正式生成\n"
            "  python3 scripts/run_workflow.py --topic '结婚' --api-key '<uuid>' --yes\n\n"
            "  # 用自己写的文案\n"
            "  python3 scripts/run_workflow.py --topic '孤独' --content-file ./copy.txt "
            "--api-key '<uuid>' --yes\n\n"
            "  # 组装完再导出成片（0.3 元/分钟）\n"
            "  python3 scripts/run_workflow.py --topic '结婚' --api-key '<uuid>' --yes --export\n"
        ),
    )
    parser.add_argument("--topic", required=True, help="主题词，同时用作背景大字，如「结婚」「孤独」")
    parser.add_argument("--workdir", help="工作目录，默认 ./jinriyulu_output/<主题词>")
    parser.add_argument("--api-key", help="简创 AIGC apiKey；也可用 JCAIGC_API_KEY")
    parser.add_argument("--content-file", help="自定义文案文件；不调用文案模型")
    parser.add_argument(
        "--max-chars",
        type=int,
        default=300,
        help="最多保留多少字（默认 300，与原提示词一致；0 表示不限制）",
    )
    parser.add_argument("--tts-model", default=common.DEFAULT_TTS_MODEL, help="语音合成模型")
    parser.add_argument(
        "--voice",
        default=common.DEFAULT_VOICE,
        help="音色 ID，默认深夜播客 zh_male_shenyeboke_uranus_bigtts",
    )
    parser.add_argument("--speed", type=float, default=common.DEFAULT_SPEED, help="语速 0.5-2.0")
    parser.add_argument("--bgm-url", default=common.DEFAULT_BGM_URL, help="背景音乐 URL")
    parser.add_argument("--no-bgm", action="store_true", help="不加背景音乐")
    parser.add_argument(
        "--bgm-volume", type=float, default=common.DEFAULT_BGM_VOLUME, help="背景音乐音量 0-2（默认 0.3）"
    )
    parser.add_argument(
        "--voice-volume", type=float, default=common.DEFAULT_VOICE_VOLUME, help="口播音量 0-2（默认 1.0）"
    )
    parser.add_argument("--bg-video-url", default=common.DEFAULT_BG_VIDEO_URL, help="背景视频 URL")
    parser.add_argument("--no-bg-video", action="store_true", help="不加背景视频")
    parser.add_argument(
        "--bg-video-alpha",
        type=float,
        default=common.DEFAULT_BG_VIDEO_ALPHA,
        help="背景视频透明度 0-1（默认 0.5）",
    )
    parser.add_argument("--effect", default=common.DEFAULT_EFFECT, help="画面特效名，默认「大雪纷飞」")
    parser.add_argument("--no-effect", action="store_true", help="不加画面特效")
    parser.add_argument("--bg-text-image-url", help="自定义背景大字透明 PNG 的 URL")
    parser.add_argument("--bg-text-image-file", help="自定义背景大字透明 PNG 的本地路径（会先上传）")
    parser.add_argument("--no-bg-text", action="store_true", help="不加背景大字")
    parser.add_argument("--bg-text-font", default=common.FONT_BG_TEXT, help="背景大字字体（字幕方案）")
    parser.add_argument(
        "--bg-text-font-size", type=int, default=0, help="背景大字字号；0 表示自动"
    )
    parser.add_argument("--bg-text-color", default=common.BG_TEXT_COLOR, help="背景大字颜色")
    parser.add_argument(
        "--bg-text-alpha", type=float, default=common.BG_TEXT_ALPHA, help="背景大字透明度 0-1"
    )
    parser.add_argument(
        "--bg-text-animation",
        default=common.BG_TEXT_LOOP_ANIMATION,
        help="背景大字循环动画；none 表示不加",
    )
    parser.add_argument("--seed", type=int, help="随机动画种子；不传则每次随机")
    parser.add_argument("--export", action="store_true", help="组装后导出成片（0.3 元/分钟）")
    parser.add_argument("--poll-timeout", type=float, default=900.0, help="导出轮询超时秒数")
    parser.add_argument("--dry-run", action="store_true", help="只打印费用预估，不调用任何生成接口")
    parser.add_argument("--yes", action="store_true", help="确认计费并执行")
    parser.add_argument("--force", action="store_true", help="全部重新生成（会重新计费）")
    return parser


def run_stage(script: str, args: List[str], env: Dict[str, str]) -> int:
    command = [sys.executable, os.path.join(SCRIPT_DIR, script)] + args
    common.eprint("")
    common.eprint(f"$ {' '.join(command)}")
    completed = subprocess.run(command, env=env)
    return completed.returncode


def estimated_chars(args: argparse.Namespace) -> int:
    if args.content_file:
        try:
            text = common.read_text(args.content_file)
            return len([char for char in text if not char.isspace()])
        except OSError:
            pass
    return 300


def print_estimate(args: argparse.Namespace) -> None:
    chars = min(estimated_chars(args), args.max_chars) if args.max_chars else estimated_chars(args)
    segments = max(3, chars // 6)
    tts_unit = common.TTS_PRICES.get(args.tts_model)
    tts_total = common.tts_cost(args.tts_model, chars) if tts_unit else None
    upload_total = 0.002 * segments
    bg_text_upload = 0.002 if args.bg_text_image_file else 0.0
    estimated_duration = chars / 4.0 if chars else 60.0
    export_total = estimated_duration / 60.0 * 0.3 if args.export else 0.0

    common.eprint("")
    common.eprint(f"== 费用预估（按约 {chars} 字 / {segments} 段配音估算） ==")
    common.eprint(
        "文案：使用 --content-file，不调用模型（0 元）"
        if args.content_file
        else f"文案：{common.DEFAULT_LLM_MODEL}，约 1k 输入 / 0.4k 输出 token，通常 < 0.02 元"
    )
    common.eprint(
        f"配音：约 {chars} 字 × {tts_unit or '?'} 元/万字符 ≈ "
        f"{common.format_money(tts_total or 0)}（{args.tts_model} / {args.voice}）"
    )
    common.eprint(
        f"音频上传：约 {segments} 个文件，最低 {common.format_money(upload_total)}"
    )
    common.eprint(
        f"背景大字上传：{common.format_money(bg_text_upload)}"
        + ("（使用自定义图片文件）" if args.bg_text_image_file else "（默认字幕方案，免费）")
    )
    common.eprint(
        f"导出成片：{'约 ' + common.format_money(export_total) + '（按时长结算）' if args.export else '不导出'}"
    )
    llm_estimate = 0.0 if args.content_file else 0.01
    low = llm_estimate + (tts_total or 0) + upload_total + bg_text_upload + export_total
    high = low + (0.0 if args.content_file else 0.05) + 0.02 * segments
    common.eprint(f"合计预估：约 {common.format_money(low)} ～ {common.format_money(high)}")
    common.eprint("实际费用以接口返回的 usage / cost 为准，会在 summary.json 里汇总。")


def main() -> int:
    args = build_parser().parse_args()
    args.topic = args.topic.strip().strip("《》 ")
    if not args.topic:
        raise SystemExit("--topic 不能为空")
    if args.max_chars < 0:
        raise SystemExit("--max-chars 不能为负")
    if args.bg_text_image_url and args.bg_text_image_file:
        raise SystemExit("--bg-text-image-url 与 --bg-text-image-file 不能同时使用。")
    if args.content_file and not os.path.isfile(args.content_file):
        raise SystemExit(f"找不到文案文件：{args.content_file}")

    workdir = common.workdir_arg(args.workdir, args.topic)

    common.eprint("=" * 60)
    common.eprint("今日语录")
    common.eprint(f"主题词：{args.topic}")
    common.eprint(f"工作目录：{workdir}")
    common.eprint(
        f"画布：1920×1080；语音：{args.tts_model} / {args.voice}；"
        f"特效：{'大雪纷飞' if not args.no_effect else '无'}"
    )
    common.eprint("=" * 60)

    if args.dry_run:
        print_estimate(args)
        common.eprint("")
        common.eprint("已按 --dry-run 停止，未调用任何生成接口。")
        return 0

    if not args.yes:
        print_estimate(args)
        common.eprint("")
        raise SystemExit(
            "这是计费流程，确认上面的预估后追加 --yes 再运行；只想看预估请用 --dry-run。"
        )

    api_key = common.get_api_key(args.api_key, required=True)
    assert api_key is not None
    common.ensure_dir(workdir)
    child_env = os.environ.copy()
    # 通过环境变量传给子进程，避免 apiKey 出现在进程参数里
    child_env["JCAIGC_API_KEY"] = api_key

    copy_args = [
        "--topic", args.topic,
        "--workdir", workdir,
        "--max-chars", str(args.max_chars),
        "--yes",
    ]
    if args.content_file:
        copy_args += ["--content-file", os.path.abspath(args.content_file)]
    if args.force:
        copy_args.append("--force")
    code = run_stage("generate_copy.py", copy_args, child_env)
    if code != 0:
        return code

    voice_args = [
        "--workdir", workdir,
        "--tts-model", args.tts_model,
        "--voice", args.voice,
        "--speed", str(args.speed),
        "--yes",
    ]
    if args.force:
        voice_args.append("--force")
    code = run_stage("generate_voice.py", voice_args, child_env)
    if code != 0:
        common.eprint("配音阶段未全部完成；已成功的音频会复用，修复后可重跑。")
        return code

    assemble_args = ["--workdir", workdir]
    if args.no_bgm:
        assemble_args.append("--no-bgm")
    else:
        assemble_args += ["--bgm-url", args.bgm_url, "--bgm-volume", str(args.bgm_volume)]
    assemble_args += ["--voice-volume", str(args.voice_volume)]
    if args.no_bg_video:
        assemble_args.append("--no-bg-video")
    else:
        assemble_args += [
            "--bg-video-url", args.bg_video_url,
            "--bg-video-alpha", str(args.bg_video_alpha),
        ]
    if args.no_effect:
        assemble_args.append("--no-effect")
    else:
        assemble_args += ["--effect", args.effect]
    if args.no_bg_text:
        assemble_args.append("--no-bg-text")
    else:
        assemble_args += [
            "--bg-text-font", args.bg_text_font,
            "--bg-text-font-size", str(args.bg_text_font_size),
            "--bg-text-color", args.bg_text_color,
            "--bg-text-alpha", str(args.bg_text_alpha),
            "--bg-text-animation", args.bg_text_animation,
        ]
        if args.bg_text_image_url:
            assemble_args += ["--bg-text-image-url", args.bg_text_image_url]
        if args.bg_text_image_file:
            assemble_args += ["--bg-text-image-file", os.path.abspath(args.bg_text_image_file)]
    if args.seed is not None:
        assemble_args += ["--seed", str(args.seed)]
    if args.export:
        assemble_args += ["--export", "--yes", "--poll-timeout", str(args.poll_timeout)]
    code = run_stage("assemble_draft.py", assemble_args, child_env)
    if code != 0:
        return code

    summary = common.read_json(os.path.join(workdir, "summary.json")) or {}
    common.eprint("")
    common.eprint("=" * 60)
    common.eprint("完成")
    if summary.get("draft_url"):
        common.eprint(f"草稿地址：{summary['draft_url']}")
        if summary.get("video_url"):
            common.eprint(f"成片地址：{summary['video_url']}")
        common.eprint(f"时长：{common.format_duration(int(summary.get('duration_us') or 0))}")
        cost = summary.get("cost") or {}
        common.eprint(f"费用合计约：{common.format_money(float(cost.get('total') or 0))}")
        common.eprint(f"汇总文件：{os.path.join(workdir, 'summary.json')}")
        common.eprint("下一步：用剪映小助手把草稿下载到本机剪映草稿箱后再打开。")
    else:
        common.eprint("没有读到 summary.json，请检查 assemble_draft.py 的输出。")
    common.eprint("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
