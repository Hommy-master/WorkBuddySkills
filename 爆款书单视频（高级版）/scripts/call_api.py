#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""剪映小助手 / 生成网关通用接口调用器（Python 版）。

用于调试和手工补充操作，例如：
  python3 scripts/call_api.py --endpoint create_draft --data '{"width":1920,"height":1080}'
  python3 scripts/call_api.py --endpoint get_effects --data '{"mode":0}'
  python3 scripts/call_api.py --endpoint upload_file --file ./a.mp3 --data '{"apiKey":"<uuid>"}'
  python3 scripts/call_api.py --path /chat/completions --api-key '<uuid>' \
      --data '{"model":"gemini-3.5-flash-lite","messages":[{"role":"user","content":"你好"}],"stream":false}'

注意：upload_file 与 gen_video 为收费接口；其余草稿接口免费。
剪映小助手基地址固定为 https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1
生成网关基地址固定为 https://api.jcaigc.cn/v1
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, Set

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common

ENDPOINTS: Set[str] = {
    "upload_file",
    "create_draft",
    "get_draft",
    "save_draft",
    "easy_create_material",
    "add_videos",
    "add_images",
    "add_audios",
    "add_captions",
    "add_effects",
    "add_filters",
    "add_keyframes",
    "add_masks",
    "add_mask_keyframes",
    "add_beauty",
    "add_sticker",
    "add_text_style",
    "gen_video",
    "gen_video_status",
    "timelines",
    "audio_timelines",
    "video_infos",
    "audio_infos",
    "imgs_infos",
    "caption_infos",
    "effect_infos",
    "filter_infos",
    "keyframes_infos",
    "get_audio_duration",
    "get_image_animations",
    "get_text_animations",
    "get_text_effects",
    "get_effects",
    "get_filters",
    "search_sticker",
    "get_url",
    "str_to_list",
    "str_list_to_objs",
    "objs_to_str_list",
}

PAID_ENDPOINTS = {"gen_video", "upload_file"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="简创AIGC 剪映小助手 / 生成网关通用接口调用器。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/call_api.py --endpoint create_draft --data '{\"width\":1920,\"height\":1080}'\n"
            "  python3 scripts/call_api.py --endpoint get_effects --data '{\"mode\":0}'\n"
            "  python3 scripts/call_api.py --endpoint upload_file --file ./audio.mp3 "
            "--data '{\"apiKey\":\"<uuid>\"}'\n"
            "  python3 scripts/call_api.py --path /images/generations --api-key '<uuid>' "
            "--data '{\"prompt\":\"一只猫\",\"size\":\"1080x1620\"}'\n"
        ),
    )
    parser.add_argument("--endpoint", help="剪映小助手接口名，例如 create_draft")
    parser.add_argument("--path", help="生成网关路径，例如 /chat/completions")
    parser.add_argument("--data", help="请求 JSON 字符串")
    parser.add_argument("--data-file", help="从文件读取请求 JSON")
    parser.add_argument("--file", help="仅 upload_file：要上传的本地文件")
    parser.add_argument("--api-key", help="upload_file 或生成网关的 apiKey")
    parser.add_argument("--timeout", type=float, help="超时秒数（默认 30，上传 600）")
    parser.add_argument("--list", action="store_true", help="列出全部剪映小助手接口名")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.list:
        for endpoint in sorted(ENDPOINTS):
            print(endpoint)
        return 0
    if not args.endpoint and not args.path:
        raise SystemExit("必须提供 --endpoint 或 --path；用 --list 查看剪映小助手接口。")
    if args.endpoint and args.path:
        raise SystemExit("--endpoint 和 --path 不能同时使用。")
    if args.endpoint and args.endpoint not in ENDPOINTS:
        raise SystemExit(f"不允许的接口：{args.endpoint}")
    if args.data and args.data_file:
        raise SystemExit("--data 和 --data-file 不能同时使用。")

    raw = "{}"
    if args.data_file:
        if not os.path.isfile(args.data_file):
            raise SystemExit(f"找不到数据文件：{args.data_file}")
        raw = common.read_text(args.data_file)
    elif args.data:
        raw = args.data
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise SystemExit(f"请求数据不是有效 JSON：{exc}")
    if not isinstance(payload, dict):
        raise SystemExit("请求数据必须是 JSON 对象。")

    timeout = args.timeout or 30.0

    if args.path:
        api_key = common.get_api_key(args.api_key, required=True)
        assert api_key is not None
        result: Dict[str, Any] = common.ai_json(args.path, api_key, payload, timeout=timeout)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    assert args.endpoint is not None
    if args.endpoint in PAID_ENDPOINTS:
        common.eprint("提示：该接口为收费接口，请确认 apiKey 与预算。")

    if args.endpoint == "upload_file":
        if not args.file:
            raise SystemExit("upload_file 需要 --file 指定本地文件。")
        api_key = (
            args.api_key
            or payload.get("apiKey")
            or os.environ.get("JCAIGC_API_KEY")
        )
        if not api_key:
            raise SystemExit(
                "upload_file 需要 --api-key、--data 里的 apiKey，或环境变量 JCAIGC_API_KEY。"
            )
        result = common.capcut_upload(
            args.file, str(api_key), timeout=timeout or 600.0
        )
    elif args.endpoint == "get_draft":
        draft_id = payload.get("draft_id")
        if not isinstance(draft_id, str) or not draft_id:
            raise SystemExit("get_draft 需要 draft_id。")
        result = common.capcut_get_draft(draft_id, timeout=timeout)
    else:
        result = common.capcut_call(args.endpoint, payload, timeout=timeout)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
