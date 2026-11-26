#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段一：生成 8 本书 + 8 张封面图。

对应扣子工作流：

- 171205 随机生成 8 本书的书名（大语言模型）
- 190371 搜索每一本书的封面出来（豆瓣搜书插件）
- 117420 作者名提取 / 887116 本次分享的封面链接 / 196393 get_url /
  131421 str_to_list（封面链接整理）

由于 capcut-mate-skill 没有豆瓣搜书接口，本技能改用同一网关的
`/v1/chat/completions` 一次性生成「书名 + 作者」，再用
`/v1/images/generations` 生成 8 张装饰性封面插画；也可以用
`--cover-urls` 直接传入用户自己的封面图，完全不产生图像费用。

输出：<workdir>/books.json
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common
import prompts

FALLBACK_BOOKS = [
    ("百年孤独", "加西亚·马尔克斯"),
    ("活着", "余华"),
    ("小王子", "圣埃克苏佩里"),
    ("老人与海", "欧内斯特·海明威"),
    ("围城", "钱钟书"),
    ("月亮与六便士", "威廉·萨默塞特·毛姆"),
    ("人类简史", "尤瓦尔·赫拉利"),
    ("追风筝的人", "卡勒德·胡赛尼"),
    ("杀死一只知更鸟", "哈珀·李"),
    ("平凡的世界", "路遥"),
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="生成 8 本书的书名、作者与封面图（爆款书单视频·高级版）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/generate_books.py --book '活着' --author '余华' "
            "--api-key '<uuid>' --dry-run\n"
            "  python3 scripts/generate_books.py --book '活着' --author '余华' "
            "--api-key '<uuid>' --yes\n"
            "  python3 scripts/generate_books.py --book '活着' --author '余华' "
            "--cover-urls 'https://a.jpg,https://b.jpg' --api-key '<uuid>' --yes\n"
        ),
    )
    parser.add_argument("--book", required=True, help="书名（会固定放在第 3 本）")
    parser.add_argument("--author", help="作者；不填则由大模型/用户封面推断")
    parser.add_argument("--api-key", help="简创 AIGC apiKey（也可用 JCAIGC_API_KEY）")
    parser.add_argument("--workdir", help="工作目录，默认 ./shudan_advanced_output/<书名>")
    parser.add_argument(
        "--count", type=int, default=8, help="书籍数量（默认 8，至少 3）"
    )
    parser.add_argument(
        "--cover-urls",
        action="append",
        default=[],
        help="用户自备封面 URL，逗号分隔或重复传入；传了就不再生成图片",
    )
    parser.add_argument("--cover-file", help="从文本文件读取封面 URL")
    parser.add_argument(
        "--no-covers",
        action="store_true",
        help="不生成封面图（草稿里会跳过 8 张封面与主封面）",
    )
    parser.add_argument(
        "--image-model",
        default=common.DEFAULT_IMAGE_MODEL,
        help=f"图像模型，默认 {common.DEFAULT_IMAGE_MODEL}",
    )
    parser.add_argument(
        "--image-size", default="1080x1620", help="封面尺寸，默认 1080x1620（2:3 竖版）"
    )
    parser.add_argument("--dry-run", action="store_true", help="只打印计划与费用")
    parser.add_argument("--yes", action="store_true", help="确认计费并执行")
    parser.add_argument("--force", action="store_true", help="忽略已有 books.json 重新生成")
    return parser


def collect_cover_urls(args: argparse.Namespace, normalize: bool = True) -> List[str]:
    raw_parts: List[str] = []
    for item in args.cover_urls or []:
        raw_parts.extend(item.split(","))
    if args.cover_file:
        if not os.path.isfile(args.cover_file):
            raise SystemExit(f"找不到封面文件：{args.cover_file}")
        raw_parts.append(common.read_text(args.cover_file))
    text = "\n".join(part.strip() for part in raw_parts if part.strip())
    if not text:
        return []
    # 复刻工作流 196393 get_url + 131421 str_to_list 的整理步骤
    normalized = text
    if normalize:
        try:
            normalized = common.get_url(text)
            normalized = "\n".join(
                str(item) for item in common.str_to_list(normalized)
            )
        except common.ApiError as exc:
            common.eprint(f"警告：get_url / str_to_list 调用失败，改用本地解析：{exc}")
    return common.parse_cover_urls(normalized, count=args.count)


def generate_cover_urls(
    books: List[Dict[str, str]],
    api_key: str,
    model: str,
    size: str,
    warnings: List[str],
) -> List[str]:
    covers: List[str] = []
    last_success: Optional[str] = None
    for index, item in enumerate(books):
        prompt = prompts.cover_prompt(item["title"], item.get("author", ""), index)
        try:
            url = common.retry_call(
                lambda prompt=prompt: common.generate_image(
                    api_key, prompt, model=model, size=size
                ),
                attempts=3,
                label=f"生成《{item['title']}》封面",
            )
            covers.append(url)
            last_success = url
            common.eprint(f"封面 {index + 1}/{len(books)}：《{item['title']}》完成")
        except common.ApiError as exc:
            warnings.append(f"《{item['title']}》封面生成失败：{exc}")
            covers.append(last_success or "")
            common.eprint(f"警告：{warnings[-1]}")
    # 如果第一张就失败，后面用第一张成功图兜底；仍然没有就留空
    first_success = next((url for url in covers if url), "")
    return [url or first_success for url in covers]


def main() -> int:
    args = build_parser().parse_args()
    if args.count < 3:
        raise SystemExit("--count 至少为 3（用户书固定在第 3 本）")
    args.book = args.book.strip().strip("《》 ")
    if not args.book:
        raise SystemExit("--book 不能为空")
    args.author = (args.author or "").strip() or None
    workdir = common.workdir_arg(args.workdir, args.book)
    books_path = os.path.join(workdir, "books.json")

    supplied_covers = collect_cover_urls(args, normalize=not args.dry_run)
    will_generate_covers = not supplied_covers and not args.no_covers

    fingerprint = common.stage_fingerprint(
        {
            "stage": "books",
            "book": args.book,
            "author": args.author or "",
            "count": args.count,
            "covers": supplied_covers,
            "no_covers": args.no_covers,
            "image_model": args.image_model,
            "image_size": args.image_size,
        }
    )
    existing = common.read_json(books_path)
    if existing and existing.get("fingerprint") == fingerprint and not args.force:
        common.eprint(f"已有同一输入的结果，直接复用：{books_path}")
        print(books_path)
        return 0

    image_unit = common.image_unit_price(args.image_model, args.image_size)
    estimate_lines = [
        f"书名：{args.book}" + (f"（作者：{args.author}）" if args.author else ""),
        f"书籍数量：{args.count}",
        "文案模型：gemini-3.5-flash-lite（输入 2.25、输出 18.75 元/百万 token）",
    ]
    if supplied_covers:
        unique_covers = len(set(supplied_covers))
        estimate_lines.append(
            f"封面：使用用户提供的封面 URL（去重 {unique_covers} 个，"
            f"循环补齐到 {args.count} 个；不生成图片）"
        )
    elif args.no_covers:
        estimate_lines.append("封面：不生成，草稿会跳过封面相关画面")
    elif image_unit is None:
        estimate_lines.append(
            f"封面：{args.image_model} 不在价目表里，无法预估；请先确认模型可用性"
        )
    else:
        estimate_lines.append(
            f"封面：{args.image_model} × {args.count} 张 = "
            f"{common.format_money(image_unit * args.count)}（{image_unit} 元/张，{args.image_size}）"
        )
    if not common.stage_gate(
        args.dry_run, args.yes, "阶段一：书名与封面", estimate_lines
    ):
        return 0

    api_key = common.get_api_key(args.api_key, required=True)
    assert api_key is not None

    common.eprint(f"正在生成 {args.count} 本书的书名与作者……")
    try:
        raw, usage = common.retry_call(
            lambda: common.chat(
                api_key, prompts.books_messages(args.book, count=args.count)
            ),
            attempts=3,
            label="生成书名",
        )
    except common.ApiError as exc:
        raise SystemExit(f"书名生成失败：{exc}")

    parsed = common.parse_books(raw, count=args.count)
    books = common.ensure_selected_book(
        parsed,
        title=args.book,
        author=args.author or "",
        count=args.count,
        selected_index=2,
        fallback=FALLBACK_BOOKS,
    )
    selected = books[2] if len(books) > 2 else books[0]
    author = (args.author or selected.get("author") or "").strip()
    selected["author"] = author
    if not author:
        author = "佚名"
        selected["author"] = author

    warnings: List[str] = []
    if len(parsed) < args.count:
        warnings.append(
            f"大模型只返回了 {len(parsed)} 本书，已用内置名著补齐到 {len(books)} 本。"
        )

    covers: List[str] = []
    if supplied_covers:
        covers = supplied_covers[: args.count]
        while len(covers) < args.count:
            covers.append(covers[-1] if covers else "")
        cover_source = "user"
    elif will_generate_covers:
        covers = generate_cover_urls(books, api_key, args.image_model, args.image_size, warnings)
        cover_source = "ai"
    else:
        cover_source = "none"

    if cover_source != "none" and not all(covers):
        warnings.append("部分封面 URL 缺失，草稿里会跳过对应封面。")

    llm_cost = common.llm_cost(
        usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    )
    image_total = 0.0
    if cover_source == "ai" and image_unit is not None:
        image_total = image_unit * len([url for url in covers if url])

    payload = {
        "book": args.book,
        "author": author,
        "count": args.count,
        "selected_index": 2,
        "books": books,
        "covers": covers,
        "cover_source": cover_source,
        "fingerprint": fingerprint,
        "models": {"llm": common.DEFAULT_LLM_MODEL, "image": args.image_model},
        "usage": usage,
        "cost": {
            "llm": round(llm_cost, 6),
            "image": round(image_total, 6),
            "total": round(llm_cost + image_total, 6),
        },
        "warnings": warnings,
        "created_at": common.now_iso(),
    }
    common.write_json(books_path, payload)
    common.eprint(
        f"完成：{books_path}（LLM {common.format_money(llm_cost)}，"
        f"图像 {common.format_money(image_total)}）"
    )
    print(books_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
