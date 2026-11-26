#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键跑完爆款书单视频（高级版）。

四个阶段：
  generate_books.py → generate_copy.py → generate_voice.py → assemble_draft.py

建议流程：
  1. 先加 --dry-run 看完整费用预估；
  2. 向用户确认费用后，加 --yes 正式生成；
  3. 拿到 draft_url 后，用剪映小助手把草稿下载到本机草稿箱。

计费：书名/金句/翻译 LLM、8 张封面图、逐句 TTS、音频上传、边框上传；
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
        description="一键生成爆款书单视频（高级版）剪映草稿。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  # 只看费用预估\n"
            "  python3 scripts/run_workflow.py --book '活着' --author '余华' "
            "--api-key <uuid> --dry-run\n\n"
            "  # 确认后正式生成\n"
            "  python3 scripts/run_workflow.py --book '活着' --author '余华' "
            "--api-key <uuid> --yes\n\n"
            "  # 用自备封面和自己写的文案\n"
            "  python3 scripts/run_workflow.py --book '小王子' --author '圣埃克苏佩里' "
            "--cover-urls 'https://a.jpg,https://b.jpg' --content-file ./copy.txt "
            "--api-key <uuid> --yes\n\n"
            "  # 组装完再导出成片（0.3 元/分钟）\n"
            "  python3 scripts/run_workflow.py --book '活着' --author '余华' "
            "--api-key <uuid> --yes --export\n"
        ),
    )
    parser.add_argument("--book", required=True, help="书名（会固定放在第 3 本）")
    parser.add_argument("--author", help="作者；不填则由大模型给出")
    parser.add_argument("--workdir", help="工作目录，默认 ./shudan_advanced_output/<书名>")
    parser.add_argument("--api-key", help="简创 AIGC apiKey；也可用 JCAIGC_API_KEY")
    parser.add_argument("--count", type=int, default=8, help="书籍/封面的数量（默认 8，至少 3）")
    parser.add_argument(
        "--cover-urls",
        action="append",
        default=[],
        help="自备封面 URL（逗号分隔或重复传入）；传了就不生成封面图",
    )
    parser.add_argument("--cover-file", help="从文本文件读取封面 URL")
    parser.add_argument("--no-covers", action="store_true", help="不生成封面图")
    parser.add_argument(
        "--image-model", default=common.DEFAULT_IMAGE_MODEL, help="封面图像模型"
    )
    parser.add_argument("--image-size", default="1080x1620", help="封面尺寸（默认 1080x1620）")
    parser.add_argument("--content-file", help="自定义文案，一句一行；不调用金句模型")
    parser.add_argument("--no-translate", action="store_true", help="不做中英互译")
    parser.add_argument("--max-lines", type=int, default=40, help="最多保留多少句（默认 40）")
    parser.add_argument("--tts-model", default=common.DEFAULT_TTS_MODEL, help="语音合成模型")
    parser.add_argument("--voice", default=common.DEFAULT_VOICE, help="音色 ID")
    parser.add_argument("--speed", type=float, default=common.DEFAULT_SPEED, help="语速 0.5-2.0")
    parser.add_argument("--bgm-url", default=common.DEFAULT_BGM_URL, help="背景音乐 URL")
    parser.add_argument("--no-bgm", action="store_true", help="不加背景音乐")
    parser.add_argument("--bg-video-url", default=common.DEFAULT_BG_VIDEO_URL, help="背景视频 URL")
    parser.add_argument("--no-bg-video", action="store_true", help="不加背景视频")
    parser.add_argument("--border-image-url", help="自定义边框图片 URL")
    parser.add_argument("--no-border", action="store_true", help="不加边框图片")
    parser.add_argument("--no-effects", action="store_true", help="不加金粉闪闪/水波纹特效")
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
    return 16 * 15 + len(common.INTRO_TEXT)


def print_estimate(args: argparse.Namespace) -> None:
    image_unit = common.image_unit_price(args.image_model, args.image_size)
    using_covers = bool(args.cover_urls or args.cover_file)
    image_total = 0.0
    if not using_covers and not args.no_covers and image_unit is not None:
        image_total = image_unit * args.count
    image_line = (
        f"封面：{args.image_model} × {args.count} 张 ≈ {common.format_money(image_total)}"
        if image_total
        else (
            "封面：使用自备 URL，不生成图片"
            if using_covers
            else "封面：不生成"
            if args.no_covers
            else "封面：模型不在价目表里，无法预估"
        )
    )

    chars = estimated_chars(args)
    tts_unit = common.TTS_PRICES.get(args.tts_model)
    tts_total = common.tts_cost(args.tts_model, chars) if tts_unit else None
    uploads = 17  # 估算 16 句 + 开场白 + 边框
    frame_cost = 0.0 if (args.no_border or args.border_image_url) else 0.002
    export_cost = 0.3 if args.export else 0.0

    common.eprint("")
    common.eprint("== 费用预估（按典型 16 句 / 约 240 字估算） ==")
    common.eprint("书名、金句、翻译：gemini-3.5-flash-lite，按 token 计费，合计通常 < 0.05 元")
    common.eprint(image_line)
    common.eprint(
        f"配音：约 {chars} 字 × {tts_unit or '?'} 元/万字符 ≈ "
        f"{common.format_money(tts_total or 0)}（{args.tts_model} / {args.voice}）"
    )
    common.eprint(
        f"音频上传：约 {uploads} 个文件，最低 {common.format_money(0.002 * uploads)}"
    )
    common.eprint(f"边框上传：{common.format_money(frame_cost)}")
    common.eprint(
        f"导出成片：{'约 0.30 元/分钟（按时长结算）' if args.export else '不导出'}"
    )
    low = image_total + (tts_total or 0) + 0.002 * uploads + frame_cost + export_cost
    high = low + 0.05 + 0.05 * args.count  # LLM 与上传体积的粗略上限
    common.eprint(f"合计预估：约 {common.format_money(low)} ～ {common.format_money(high)}")
    common.eprint("实际费用以接口返回的 usage / cost 为准，会在 summary.json 里汇总。")


def main() -> int:
    args = build_parser().parse_args()
    if args.count < 3:
        raise SystemExit("--count 至少为 3（用户书固定在第 3 本）")
    args.book = args.book.strip().strip("《》 ")
    if not args.book:
        raise SystemExit("--book 不能为空")
    args.author = (args.author or "").strip() or None
    workdir = common.workdir_arg(args.workdir, args.book)

    common.eprint("=" * 60)
    common.eprint("爆款书单视频（高级版）")
    common.eprint(f"书名：《{args.book}》" + (f"　作者：{args.author}" if args.author else ""))
    common.eprint(f"工作目录：{workdir}")
    common.eprint(
        f"画布：1920×1080；封面：{args.image_model}；语音：{args.tts_model} / {args.voice}"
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

    books_args = [
        "--book", args.book,
        "--count", str(args.count),
        "--image-model", args.image_model,
        "--image-size", args.image_size,
        "--yes",
    ]
    if args.author:
        books_args += ["--author", args.author]
    for item in args.cover_urls:
        books_args += ["--cover-urls", item]
    if args.cover_file:
        books_args += ["--cover-file", os.path.abspath(args.cover_file)]
    if args.no_covers:
        books_args.append("--no-covers")
    if args.force:
        books_args.append("--force")

    code = run_stage("generate_books.py", books_args, child_env)
    if code != 0:
        return code

    copy_args = ["--workdir", workdir, "--max-lines", str(args.max_lines), "--yes"]
    if args.content_file:
        copy_args += ["--content-file", os.path.abspath(args.content_file)]
    if args.no_translate:
        copy_args.append("--no-translate")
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
        assemble_args += ["--bgm-url", args.bgm_url]
    if args.no_bg_video:
        assemble_args.append("--no-bg-video")
    else:
        assemble_args += ["--bg-video-url", args.bg_video_url]
    if args.no_border:
        assemble_args.append("--no-border")
    if args.border_image_url:
        assemble_args += ["--border-image-url", args.border_image_url]
    if args.no_effects:
        assemble_args.append("--no-effects")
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
