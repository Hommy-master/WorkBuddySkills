#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段二：生成金句文案与中英双语字幕。

对应扣子工作流：

- 134353 书本金句生成（DeepSeek-V3.2 → 本技能用 gemini-3.5-flash-lite）
- 117954 中英互译大模型

工作流里中英互译的第一项固定为空，字幕接口按索引配对，
所以第一句（开场白）不出字幕，从第二句开始显示「中文 + 英文」。

输出：<workdir>/copy.json
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common
import prompts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="生成书单视频的金句文案与中英双语字幕（爆款书单视频·高级版）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/generate_copy.py --workdir ./shudan_advanced_output/huozhe "
            "--api-key '<uuid>' --dry-run\n"
            "  python3 scripts/generate_copy.py --workdir ./shudan_advanced_output/huozhe "
            "--api-key '<uuid>' --yes\n"
            "  python3 scripts/generate_copy.py --workdir ./shudan_advanced_output/huozhe "
            "--content-file ./copy.txt --no-translate\n"
        ),
    )
    parser.add_argument("--workdir", required=True, help="阶段一生成的工作目录")
    parser.add_argument("--api-key", help="简创 AIGC apiKey（也可用 JCAIGC_API_KEY）")
    parser.add_argument("--content-file", help="自定义文案文件，一句一行；传了就不再调用金句模型")
    parser.add_argument("--no-translate", action="store_true", help="不做中英互译，字幕只用中文")
    parser.add_argument("--max-lines", type=int, default=40, help="最多保留多少句（默认 40）")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划与费用")
    parser.add_argument("--yes", action="store_true", help="确认计费并执行")
    parser.add_argument("--force", action="store_true", help="忽略已有 copy.json 重新生成")
    return parser


def load_custom_lines(path: str, book: str) -> List[str]:
    if not os.path.isfile(path):
        raise SystemExit(f"找不到文案文件：{path}")
    raw = common.read_text(path)
    return common.normalize_quote_lines(raw, book)


def main() -> int:
    args = build_parser().parse_args()
    if args.max_lines < 1:
        raise SystemExit("--max-lines 必须大于 0")
    if args.content_file and not os.path.isfile(args.content_file):
        raise SystemExit(f"找不到文案文件：{args.content_file}")
    workdir = os.path.abspath(args.workdir)
    books_path = os.path.join(workdir, "books.json")
    copy_path = os.path.join(workdir, "copy.json")
    books = common.load_required_json(
        books_path, "请先运行 scripts/generate_books.py 生成 books.json。"
    )
    book = str(books.get("book") or "").strip()
    author = str(books.get("author") or "").strip()
    if not book:
        raise SystemExit(f"{books_path} 缺少 book 字段。")

    content_text = ""
    if args.content_file:
        content_text = common.read_text(args.content_file)
    fingerprint = common.stage_fingerprint(
        {
            "stage": "copy",
            "book": book,
            "author": author,
            "content": content_text,
            "no_translate": args.no_translate,
            "max_lines": args.max_lines,
        }
    )
    existing = common.read_json(copy_path)
    if existing and existing.get("fingerprint") == fingerprint and not args.force:
        common.eprint(f"已有同一输入的结果，直接复用：{copy_path}")
        print(copy_path)
        return 0

    estimate_lines = [
        f"书名：{book}" + (f"　作者：{author}" if author else ""),
        "金句模型：gemini-3.5-flash-lite（约 1k 输入 token / 0.5k 输出 token）",
        "翻译模型：gemini-3.5-flash-lite（约 0.8k 输入 token / 0.8k 输出 token）"
        if not args.no_translate
        else "中英互译：已关闭",
        "预估 LLM 费用：约 0.03 元以内（按实际 usage 结算）",
    ]
    if args.content_file:
        estimate_lines.insert(1, f"自定义文案：{args.content_file}（不调用金句模型）")
    if not common.stage_gate(args.dry_run, args.yes, "阶段二：金句与字幕", estimate_lines):
        return 0

    need_llm = (not args.content_file) or (not args.no_translate)
    api_key = common.get_api_key(args.api_key, required=need_llm)
    warnings: List[str] = []
    usage_total: Dict[str, int] = {}

    if args.content_file:
        lines = load_custom_lines(args.content_file, book)
        quotes_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    else:
        assert api_key is not None
        common.eprint("正在生成金句文案……")
        try:
            raw, quotes_usage = common.retry_call(
                lambda: common.chat(
                    api_key,
                    prompts.quotes_messages(book, author),
                    temperature=0.8,
                    max_tokens=2200,
                ),
                attempts=3,
                label="生成金句",
            )
        except common.ApiError as exc:
            raise SystemExit(f"金句生成失败：{exc}")
        lines = common.normalize_quote_lines(raw, book, max_lines=args.max_lines)

    if not lines:
        raise SystemExit("没有得到任何文案；请检查模型返回或 --content-file 内容。")
    if len(lines) < 3:
        warnings.append("文案少于 3 句，后续封面/边框/特效动画会缺少足够的时长。")
    common.merge_usage(usage_total, quotes_usage)

    translations: List[str] = [""] * len(lines)
    translate_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    if not args.no_translate:
        assert api_key is not None
        common.eprint("正在生成中英双语字幕……")
        try:
            raw_translation, translate_usage = common.retry_call(
                lambda: common.chat(
                    api_key,
                    prompts.translate_messages(lines),
                    temperature=0.3,
                    max_tokens=4096,
                ),
                attempts=2,
                label="中英互译",
            )
            translations = common.parse_translations(raw_translation, len(lines))
        except common.ApiError as exc:
            warnings.append(f"中英互译失败，字幕只用中文：{exc}")
            translations = [""] * len(lines)
        common.merge_usage(usage_total, translate_usage)

    caption_texts: List[str] = []
    for index, line in enumerate(lines):
        if index == 0:
            caption_texts.append("")  # 开场白不出字幕，与原工作流一致
            continue
        translated = translations[index].strip() if index < len(translations) else ""
        caption_texts.append(translated or line)

    cost = common.llm_cost(
        usage_total.get("prompt_tokens", 0), usage_total.get("completion_tokens", 0)
    )
    payload = {
        "book": book,
        "author": author,
        "lines": lines,
        "translations": translations,
        "caption_texts": caption_texts,
        "fingerprint": fingerprint,
        "models": {"llm": common.DEFAULT_LLM_MODEL},
        "usage": usage_total,
        "cost": {"llm": round(cost, 6), "total": round(cost, 6)},
        "warnings": warnings,
        "created_at": common.now_iso(),
    }
    common.write_json(copy_path, payload)
    common.eprint(
        f"完成：{copy_path}（{len(lines)} 句，LLM {common.format_money(cost)}）"
    )
    print(copy_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
