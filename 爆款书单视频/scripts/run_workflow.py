#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键跑完爆款书单视频：文案 → 描述/配图 → 配音 → 草稿。

这是四个阶段脚本的编排器：
  generate_copy.py → generate_scenes.py → generate_voice.py → assemble_draft.py

建议流程：
  1. 先加 --dry-run 看文案和费用预估；
  2. 向用户确认费用后，加 --yes 正式生成；
  3. 拿到 draft_url 后，用剪映小助手下载到本机草稿箱。

费用：文案/描述 LLM、图像生成、语音合成、音频上传都会产生费用，
详见 references/billing.md。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from typing import Dict, List, Optional

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import _common as common


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="一键生成爆款书单视频剪映草稿（铅笔画风格）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  # 只生成文案并看费用预估\n"
            "  python3 scripts/run_workflow.py --book '人性的弱点' --author '卡耐基' "
            "--api-key <uuid> --dry-run\n\n"
            "  # 确认费用后正式生成\n"
            "  python3 scripts/run_workflow.py --book '人性的弱点' --author '卡耐基' "
            "--api-key <uuid> --yes\n\n"
            "  # 用自己的文案，不调用文案 LLM\n"
            "  python3 scripts/run_workflow.py --book '小王子' --author '圣埃克苏佩里' "
            "--content-file ./copy.txt --api-key <uuid> --yes\n"
        ),
    )
    parser.add_argument("--book", required=True, help="书名")
    parser.add_argument("--author", required=True, help="作者")
    parser.add_argument("--auto-text", help="自定义文案（字符串“无”视为未提供）")
    parser.add_argument("--content-file", help="从本地文本文件读取文案")
    parser.add_argument("--workdir", help="工作目录（默认 ./booklist_output/<书名>）")
    parser.add_argument("--api-key", help="jcaigc 网关 apiKey；也可用 JCAIGC_API_KEY")
    parser.add_argument("--mode", choices=["auto", "quote", "long"], default="auto", help="文案模式（默认 auto）")
    parser.add_argument("--max-len", type=int, default=25, help="每句最多字数（默认 25）")
    parser.add_argument("--min-len", type=int, default=6, help="短句合并阈值（默认 6）")
    parser.add_argument("--max-segments", type=int, default=100, help="最多分句/配图数（默认 100）")

    parser.add_argument("--image-model", default=common.DEFAULT_IMAGE_MODEL, help="图像生成模型")
    parser.add_argument("--image-size", default="1440x1080", help="图片尺寸（默认 1440x1080）")
    parser.add_argument("--concurrency", type=int, default=3, help="图片/配音并发数（默认 3）")

    parser.add_argument("--tts-model", default=common.DEFAULT_TTS_MODEL, help="语音合成模型")
    parser.add_argument("--voice", help=f"音色 ID（默认 {common.DEFAULT_VOICE}）")
    parser.add_argument("--speed", type=float, default=common.DEFAULT_SPEED, help="语速 0.5～2.0（默认 1.2）")

    parser.add_argument("--width", type=int, default=common.DEFAULT_CANVAS_WIDTH, help="画布宽（默认 1440）")
    parser.add_argument("--height", type=int, default=common.DEFAULT_CANVAS_HEIGHT, help="画布高（默认 1080）")
    parser.add_argument("--effect", default=common.DEFAULT_EFFECT, help="画面特效名（默认 金粉闪闪）")
    parser.add_argument("--no-effect", action="store_true", help="不添加画面特效")
    parser.add_argument("--no-header", action="store_true", help="不添加顶部板块标签")
    parser.add_argument("--ip-name", default="", help="可选：右下角 IP 水印")
    parser.add_argument("--bgm-url", default="", help="可选：背景音乐 URL")
    parser.add_argument("--bgm-volume", type=float, default=0.2, help="背景音乐音量（默认 0.2）")

    parser.add_argument("--dry-run", action="store_true", help="生成文案并打印费用预估，不生成图片/配音")
    parser.add_argument("--yes", action="store_true", help="确认计费，正式生成图片和配音")
    parser.add_argument("--force", action="store_true", help="全部重新生成（会重新计费）")
    return parser


def run_stage(script: str, args: List[str], env: Optional[Dict[str, str]] = None) -> int:
    command = [sys.executable, os.path.join(SCRIPT_DIR, script)] + args
    common.eprint("")
    common.eprint(f"$ {' '.join(redact(command))}")
    completed = subprocess.run(command, env=env)
    return completed.returncode


def redact(command: List[str]) -> List[str]:
    result: List[str] = []
    skip_next = False
    for index, token in enumerate(command):
        if skip_next:
            result.append("***")
            skip_next = False
            continue
        result.append(token)
        if token == "--api-key":
            skip_next = True
    return result


def main() -> int:
    args = build_parser().parse_args()
    workdir = common.workdir_arg(args.workdir, args.book)
    common.ensure_dir(workdir)
    copy_path = os.path.join(workdir, "copy.json")
    display_voice = (
        args.voice
        or common.default_voice_for_model(args.tts_model)
        or common.DEFAULT_VOICE
    )
    child_env = os.environ.copy()
    if args.api_key:
        # 通过环境变量传给子进程，避免 apiKey 出现在进程参数里
        child_env["JCAIGC_API_KEY"] = args.api_key

    common.eprint("=" * 56)
    common.eprint("爆款书单视频（铅笔画风格）")
    common.eprint(f"书名：《{args.book}》  作者：{args.author}")
    common.eprint(f"工作目录：{workdir}")
    common.eprint(
        f"画布：{args.width}×{args.height}；图像模型：{args.image_model}；语音：{display_voice}"
    )
    common.eprint("=" * 56)

    copy_args = [
        "--book", args.book,
        "--author", args.author,
        "--workdir", workdir,
        "--mode", args.mode,
        "--max-len", str(args.max_len),
        "--min-len", str(args.min_len),
        "--max-segments", str(args.max_segments),
    ]
    if args.auto_text:
        copy_args += ["--auto-text", args.auto_text]
    if args.content_file:
        copy_args += ["--content-file", os.path.abspath(args.content_file)]
    if args.force:
        copy_args.append("--force")

    code = run_stage("generate_copy.py", copy_args, env=child_env)
    if code != 0:
        return code

    copy_data = common.read_json(copy_path)
    if not copy_data:
        common.eprint("文案阶段完成，但没有读到 copy.json。")
        return 1
    segments = copy_data.get("segments") or []
    sections = copy_data.get("sections") or []
    total_chars = sum(len(segment) for segment in segments)
    unit = common.image_unit_price(args.image_model, args.image_size)
    image_total = common.image_cost(args.image_model, len(segments), args.image_size)
    tts_total = common.tts_cost(args.tts_model, total_chars)

    common.eprint("")
    common.eprint("== 本次成片规划 ==")
    common.eprint(f"分句：{len(segments)} 段；正文约 {len(copy_data.get('content') or '')} 字")
    common.eprint(f"板块：{' / '.join(sections)}")
    if unit is None:
        common.eprint(f"配图：未知图像模型 {args.image_model}；支持的模型见 references/billing.md")
    else:
        common.eprint(f"配图：{len(segments)} 张 × {unit} 元/张 = {common.format_money(image_total or 0)}")
    tts_unit = common.TTS_PRICES.get(args.tts_model)
    if tts_unit is None:
        common.eprint(f"配音：未知语音模型 {args.tts_model}；支持的模型见 references/voice-options.md")
    else:
        common.eprint(f"配音：约 {total_chars} 字符 × {tts_unit} 元/万字符 ≈ {common.format_money(tts_total or 0)}")
    common.eprint(f"音频上传：{len(segments)} 次，单次最低 0.002 元，预计 ≥ {common.format_money(0.002 * len(segments))}")
    common.eprint("文案/描述 LLM：按 token 计费，通常几角钱以内。")
    common.eprint("")

    if args.dry_run:
        scenes_args = ["--workdir", workdir, "--image-model", args.image_model, "--image-size", args.image_size, "--dry-run"]
        voice_args = [
            "--workdir", workdir,
            "--tts-model", args.tts_model,
            "--speed", str(args.speed),
            "--dry-run",
        ]
        if args.voice:
            voice_args += ["--voice", args.voice]
        code = run_stage("generate_scenes.py", scenes_args, env=child_env)
        if code != 0:
            return code
        code = run_stage("generate_voice.py", voice_args, env=child_env)
        if code != 0:
            return code
        common.eprint("")
        common.eprint("已按 --dry-run 停止。确认费用后，去掉 --dry-run 并加 --yes 正式生成。")
        return 0

    if not args.yes:
        common.eprint("已生成文案。这是计费流程，确认费用后请加 --yes 再运行。")
        common.eprint("如果只想看分阶段预估，保持 --dry-run。")
        return 0

    api_key = common.get_api_key(args.api_key, required=True)
    assert api_key is not None
    child_env["JCAIGC_API_KEY"] = api_key

    scenes_args = [
        "--workdir", workdir,
        "--image-model", args.image_model,
        "--image-size", args.image_size,
        "--concurrency", str(args.concurrency),
        "--max-images", str(args.max_segments),
        "--yes",
    ]
    if args.force:
        scenes_args.append("--force")
    code = run_stage("generate_scenes.py", scenes_args, env=child_env)
    if code != 0:
        common.eprint("配图阶段未全部完成，请修复后重新运行（已成功的图片会复用）。")
        return code

    voice_args = [
        "--workdir", workdir,
        "--tts-model", args.tts_model,
        "--speed", str(args.speed),
        "--concurrency", str(args.concurrency),
        "--yes",
    ]
    if args.voice:
        voice_args += ["--voice", args.voice]
    if args.force:
        voice_args.append("--force")
    code = run_stage("generate_voice.py", voice_args, env=child_env)
    if code != 0:
        common.eprint("配音阶段未全部完成，请修复后重新运行（已成功的配音会复用）。")
        return code

    assemble_args = [
        "--workdir", workdir,
        "--width", str(args.width),
        "--height", str(args.height),
    ]
    if args.no_effect:
        assemble_args.append("--no-effect")
    else:
        assemble_args += ["--effect", args.effect]
    if args.no_header:
        assemble_args.append("--no-header")
    if args.ip_name:
        assemble_args += ["--ip-name", args.ip_name]
    if args.bgm_url:
        assemble_args += ["--bgm-url", args.bgm_url, "--bgm-volume", str(args.bgm_volume)]

    code = run_stage("assemble_draft.py", assemble_args, env=child_env)
    if code != 0:
        return code

    summary = common.read_json(os.path.join(workdir, "summary.json")) or {}
    common.eprint("")
    common.eprint("=" * 56)
    common.eprint("完成")
    if summary.get("draft_url"):
        common.eprint(f"草稿地址：{summary['draft_url']}")
        common.eprint(f"时长：{summary.get('duration_s')} 秒；画面 {summary.get('segments')} 段")
        cost = summary.get("cost") or {}
        common.eprint(f"合计费用约：{common.format_money(float(cost.get('total') or 0))}")
        common.eprint(f"汇总文件：{os.path.join(workdir, 'summary.json')}")
        common.eprint("下一步：用剪映小助手把草稿下载到本机剪映草稿箱，或在支持的环境里导出成片。")
    else:
        common.eprint("没有读到 summary.json，请检查 assemble_draft.py 的输出。")
    common.eprint("=" * 56)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
