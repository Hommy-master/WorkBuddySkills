#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段一：生成今日语录文案，并按标点拆成逐句配音用的短句。

对应扣子工作流：

- 122598 大模型（豆包·1.5·Pro·32k → 本技能用 gemini-3.5-flash-lite）
- 1844526 代码_字幕切割_1（按中英文标点拆句）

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
        description="生成今日语录文案并拆句（今日语录技能）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/generate_copy.py --topic '结婚' --dry-run\n"
            "  python3 scripts/generate_copy.py --topic '结婚' --api-key '<uuid>' --yes\n"
            "  python3 scripts/generate_copy.py --topic '结婚' --content-file ./copy.txt --yes\n"
        ),
    )
    parser.add_argument("--topic", required=True, help="主题词，同时用作背景大字，如「结婚」「孤独」")
    parser.add_argument("--workdir", help="工作目录，默认 ./jinriyulu_output/<主题词>")
    parser.add_argument("--api-key", help="简创 AIGC apiKey（也可用 JCAIGC_API_KEY）")
    parser.add_argument("--content-file", help="自定义文案文件；传了就不再调用大模型")
    parser.add_argument(
        "--max-chars",
        type=int,
        default=300,
        help="最多保留多少字（默认 300，与原提示词一致；0 表示不限制）",
    )
    parser.add_argument("--dry-run", action="store_true", help="只打印计划与费用")
    parser.add_argument("--yes", action="store_true", help="确认计费并执行")
    parser.add_argument("--force", action="store_true", help="忽略已有 copy.json 重新生成")
    return parser


def load_custom_text(path: str) -> str:
    if not os.path.isfile(path):
        raise SystemExit(f"找不到文案文件：{path}")
    return common.read_text(path)


def main() -> int:
    args = build_parser().parse_args()
    topic = args.topic.strip().strip("《》 ")
    if not topic:
        raise SystemExit("--topic 不能为空")
    if args.max_chars < 0:
        raise SystemExit("--max-chars 不能为负")
    if args.content_file and not os.path.isfile(args.content_file):
        raise SystemExit(f"找不到文案文件：{args.content_file}")

    workdir = common.workdir_arg(args.workdir, topic)
    copy_path = os.path.join(workdir, "copy.json")
    content_text = load_custom_text(args.content_file) if args.content_file else ""

    fingerprint = common.stage_fingerprint(
        {
            "stage": "copy",
            "topic": topic,
            "content": content_text,
            "max_chars": args.max_chars,
            "llm": common.DEFAULT_LLM_MODEL,
        }
    )
    existing = common.read_json(copy_path)
    if existing and existing.get("fingerprint") == fingerprint and not args.force:
        common.eprint(f"已有同一输入的结果，直接复用：{copy_path}")
        print(copy_path)
        return 0

    estimate_lines = [
        f"主题词：{topic}",
        (
            f"自定义文案：{args.content_file}（不调用大模型）"
            if args.content_file
            else f"文案模型：{common.DEFAULT_LLM_MODEL}（约 1k 输入 token / 0.4k 输出 token）"
        ),
        f"字数上限：{args.max_chars if args.max_chars else '不限制'} 字",
        (
            "预估费用：0 元（使用自定义文案）"
            if args.content_file
            else "预估费用：约 0.01 元以内（按实际 usage 结算）"
        ),
    ]
    if not common.stage_gate(
        args.dry_run,
        args.yes or bool(args.content_file),
        "阶段一：生成文案并拆句",
        estimate_lines,
    ):
        return 0

    usage_total: Dict[str, int] = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }
    warnings: List[str] = []

    if args.content_file:
        raw_text = content_text
        prepared = common.clean_script_text(raw_text, topic, prepend_intro=False)
    else:
        api_key = common.get_api_key(args.api_key, required=True)
        assert api_key is not None
        common.eprint("正在生成今日语录……")
        try:
            raw_text, usage = common.retry_call(
                lambda: common.chat(
                    api_key,
                    prompts.script_messages(topic),
                    temperature=0.8,
                    max_tokens=1200,
                ),
                attempts=3,
                label="生成文案",
            )
        except common.ApiError as exc:
            raise SystemExit(f"文案生成失败：{exc}")
        common.merge_usage(usage_total, usage)
        if not common.starts_with_intro(raw_text):
            warnings.append("模型输出没有以「今日主题」开头，已自动补全开场。")
        prepared = common.clean_script_text(raw_text, topic, prepend_intro=True)

    lines, total_chars, truncated = common.split_script(
        prepared, max_chars=args.max_chars
    )
    if truncated:
        warnings.append(
            f"文案超过 {args.max_chars} 字，已在句边界截断；可用 --max-chars 调整。"
        )
    if not lines:
        raise SystemExit("没有得到任何文案；请检查模型返回或 --content-file 内容。")
    if len(lines) < 3:
        warnings.append("文案少于 3 句，成片会很短；建议重跑或换一个主题词。")
    if topic not in prepared:
        warnings.append("文案正文没有出现主题词，请检查模型是否跑题。")
    if not prepared.startswith("今日主题"):
        warnings.append("文案没有以「今日主题」开头，成片会缺少固定开场。")

    cost = common.llm_cost(
        usage_total.get("prompt_tokens", 0),
        usage_total.get("completion_tokens", 0),
    )
    payload = {
        "topic": topic,
        "raw": raw_text,
        "text": prepared,
        "lines": lines,
        "total_chars": total_chars,
        "truncated": truncated,
        "fingerprint": fingerprint,
        "models": {"llm": common.DEFAULT_LLM_MODEL},
        "usage": usage_total,
        "cost": {"llm": round(cost, 6), "total": round(cost, 6)},
        "warnings": warnings,
        "created_at": common.now_iso(),
    }
    common.write_json(copy_path, payload)
    common.eprint(
        f"完成：{copy_path}（{len(lines)} 句，{total_chars} 字，"
        f"LLM {common.format_money(cost)}）"
    )
    print(copy_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
