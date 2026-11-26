#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第一步：生成文案、分句与四个板块标签。

对应扣子工作流：
  开始 → 大模型_风格3（提取金句）→ 代码_3（自定义文案）→ 选择器
  → 内容生成（1000～1200 字口播稿，兜底）→ 变量聚合
  → 分割内容 → 标题时间轴

输出：<workdir>/copy.json
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common
import prompts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="生成书单视频文案：金句/口播稿 → 分句 → 四个板块标签。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/generate_copy.py --book '人性的弱点' --author '卡耐基' "
            "--api-key <uuid> --workdir ./booklist_output/renxing\n"
            "  python3 scripts/generate_copy.py --book '小王子' --author '圣埃克苏佩里' "
            "--auto-text ./copy.txt --workdir ./booklist_output/xiaowangzi\n"
        ),
    )
    parser.add_argument("--book", required=True, help="书名，例如 人性的弱点")
    parser.add_argument("--author", required=True, help="作者，例如 卡耐基")
    parser.add_argument(
        "--auto-text",
        help="自定义文案（优先于自动生成；传入字符串“无”视为未提供，与原始工作流一致）",
    )
    parser.add_argument("--content-file", help="从本地文本文件读取文案，优先于 LLM 生成")
    parser.add_argument("--workdir", help="工作目录（默认 ./booklist_output/<书名>）")
    parser.add_argument(
        "--api-key",
        help="jcaigc 网关 apiKey；也可用环境变量 JCAIGC_API_KEY。使用 --auto-text/--content-file 时可选",
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "quote", "long"],
        default="auto",
        help="文案模式：quote=金句提取，long=1000～1200 字口播稿，auto=先金句、失败再长稿（默认）",
    )
    parser.add_argument("--max-len", type=int, default=25, help="每句最多字数（默认 25）")
    parser.add_argument("--min-len", type=int, default=6, help="短句合并阈值（默认 6）")
    parser.add_argument(
        "--max-segments",
        type=int,
        default=100,
        help="最多分句数（默认 100，与原工作流批处理上限一致；超出会报错，避免悄悄丢内容）",
    )
    parser.add_argument("--force", action="store_true", help="忽略已有 copy.json，重新生成")
    return parser


def call_quote(
    api_key: str,
    book: str,
    author: str,
    usage: Dict[str, int],
) -> str:
    content, tokens = common.retry_call(
        lambda: common.chat(
            api_key,
            [
                {"role": "system", "content": prompts.quote_system(book, author)},
                {"role": "user", "content": prompts.quote_user(book, author)},
            ],
            temperature=0.8,
            max_tokens=1600,
        ),
        attempts=3,
        label="金句提取",
    )
    common.merge_usage(usage, tokens)
    return content


def call_long_script(
    api_key: str,
    book: str,
    author: str,
    usage: Dict[str, int],
) -> str:
    content, tokens = common.retry_call(
        lambda: common.chat(
            api_key,
            [
                {"role": "system", "content": prompts.long_script_system(book)},
                {"role": "user", "content": prompts.long_script_user(book, author)},
            ],
            temperature=0.9,
            max_tokens=3000,
        ),
        attempts=3,
        label="口播稿生成",
    )
    common.merge_usage(usage, tokens)
    return content


def call_sections(
    api_key: str,
    content: str,
    usage: Dict[str, int],
) -> List[str]:
    raw, tokens = common.retry_call(
        lambda: common.chat(
            api_key,
            [
                {"role": "system", "content": prompts.SECTIONS_SYSTEM},
                {"role": "user", "content": prompts.sections_user(content)},
            ],
            temperature=0.5,
            max_tokens=200,
        ),
        attempts=3,
        label="板块标签生成",
    )
    common.merge_usage(usage, tokens)
    return common.parse_section_labels(raw)


def main() -> int:
    args = build_parser().parse_args()
    if args.max_len < 4:
        raise SystemExit("--max-len 至少为 4")
    if args.min_len < 1:
        raise SystemExit("--min-len 至少为 1")
    if args.max_segments < 1:
        raise SystemExit("--max-segments 至少为 1")

    workdir = common.workdir_arg(args.workdir, args.book)
    common.ensure_dir(workdir)
    copy_path = os.path.join(workdir, "copy.json")

    auto_text = (args.auto_text or "").strip()
    if auto_text == "无":
        auto_text = ""

    file_text = ""
    if args.content_file:
        if not os.path.isfile(args.content_file):
            raise SystemExit(f"找不到文案文件：{args.content_file}")
        file_text = common.read_text(args.content_file).strip()
        if not file_text:
            raise SystemExit(f"文案文件为空：{args.content_file}")

    fingerprint = common.stage_fingerprint(
        {
            "kind": "copy-v1",
            "prompt_version": prompts.PROMPT_VERSION,
            "book": args.book,
            "author": args.author,
            "auto_text": auto_text,
            "file_text": common.sha256_text(file_text) if file_text else "",
            "mode": args.mode,
            "max_len": args.max_len,
            "min_len": args.min_len,
        }
    )

    existing = common.read_json(copy_path)
    if existing and existing.get("fingerprint") == fingerprint and not args.force:
        segments = existing.get("segments") or []
        common.eprint(f"复用已有文案：{copy_path}")
        common.eprint(
            f"来源：{existing.get('source')}，正文 {len(existing.get('content') or '')} 字，"
            f"分句 {len(segments)} 段，板块：{' / '.join(existing.get('sections') or [])}"
        )
        return 0

    api_key = common.get_api_key(args.api_key, required=False)
    usage: Dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    warnings: List[str] = []
    content = ""
    source = ""
    description = ""

    if auto_text:
        content = auto_text
        source = "auto"
        description = "自定义文案 --auto-text"
    elif file_text:
        content = file_text
        source = "file"
        description = f"本地文案文件 {args.content_file}"
    else:
        if not api_key:
            raise SystemExit(
                "自动生成文案需要 --api-key 或环境变量 JCAIGC_API_KEY；\n"
                "也可以先用 --auto-text 或 --content-file 提供现成文案。"
            )
        if args.mode in ("auto", "quote"):
            common.eprint("正在提取名著金句……")
            try:
                content = call_quote(api_key, args.book, args.author, usage)
            except Exception as exc:  # noqa: BLE001 - 需要兜底到长稿
                if args.mode == "quote":
                    raise
                warnings.append(f"金句提取失败，改用长口播稿：{exc}")
                common.eprint(warnings[-1])
                content = ""
            if content.strip():
                source = "quote"
                description = "名著金句提取"
        if (not content.strip() or len(content.strip()) < 20) and args.mode in ("auto", "long"):
            common.eprint("正在生成 1000～1200 字口播稿……")
            content = call_long_script(api_key, args.book, args.author, usage)
            source = "long"
            description = "1000～1200 字口播稿"
        if not content.strip():
            raise SystemExit("文案生成失败：模型没有返回内容")

    content = common.normalize_generated_text(content)
    if source == "quote":
        content = common.ensure_quote_intro(content, args.book)
    if len(content) < 20:
        raise SystemExit(f"文案太短（{len(content)} 字），请检查输入或自定义文案。")

    segments = common.split_script(content, max_len=args.max_len, min_len=args.min_len)
    if not segments:
        raise SystemExit("分句结果为空，请检查文案内容。")
    if len(segments) > args.max_segments:
        raise SystemExit(
            f"分句数 {len(segments)} 超过 --max-segments {args.max_segments}。\n"
            "请缩短文案，或明确提高 --max-segments（图片和配音会按段计费）。"
        )

    sections: List[str] = []
    if api_key:
        common.eprint("正在划分四个板块……")
        try:
            sections = call_sections(api_key, content, usage)
        except Exception as exc:  # noqa: BLE001 - 板块标签可降级
            warnings.append(f"板块标签生成失败，使用默认标签：{exc}")
            common.eprint(warnings[-1])
    else:
        warnings.append("未提供 apiKey，板块标签使用默认值。")
    sections = common.finalize_sections(sections)

    cost = common.llm_cost(usage["prompt_tokens"], usage["completion_tokens"])
    payload: Dict[str, Any] = {
        "schema": 1,
        "kind": "booklist-copy",
        "book": args.book,
        "author": args.author,
        "source": source,
        "source_description": description,
        "content": content,
        "segments": segments,
        "sections": sections,
        "settings": {
            "mode": args.mode,
            "max_len": args.max_len,
            "min_len": args.min_len,
            "max_segments": args.max_segments,
        },
        "llm_model": common.DEFAULT_LLM_MODEL,
        "llm_usage": usage,
        "llm_cost": round(cost, 6),
        "warnings": warnings,
        "fingerprint": fingerprint,
        "created_at": common.now_iso(),
    }
    common.write_json(copy_path, payload)

    common.eprint("")
    common.eprint(f"文案来源：{description or source}")
    common.eprint(f"正文：{len(content)} 字，分句 {len(segments)} 段")
    common.eprint(f"板块：{' / '.join(sections)}")
    if usage.get("total_tokens"):
        common.eprint(
            f"LLM 用量：输入 {usage['prompt_tokens']} token，输出 {usage['completion_tokens']} token，"
            f"费用约 {common.format_money(cost)}"
        )
    for warning in warnings:
        common.eprint(f"警告：{warning}")
    common.eprint(f"已保存：{copy_path}")
    print(copy_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
