#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二步：为每个分句生成简笔画描述词和配图。

对应扣子工作流：
  分割内容 → 描述动作（批处理 LLM）→ 画面内容（图像生成 / 抠图 / 语音合成 / 获取时长）

本技能用“纯白背景全屏简笔画”替代原工作流的“背景画板 + 抠图小人”：
提示词同样要求纯白背景，图片铺满 1440×1080 画布，顶部进度标签由字幕叠加，
少一次抠图和上传，成片观感基本一致。

输出：
  <workdir>/scenes.json
  <workdir>/images/001.png ...
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _common as common
import prompts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="生成书单视频的简笔画描述词与配图（图像生成按张计费）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/generate_scenes.py --workdir ./booklist_output/renxing --dry-run\n"
            "  python3 scripts/generate_scenes.py --workdir ./booklist_output/renxing "
            "--api-key <uuid> --yes\n"
        ),
    )
    parser.add_argument("--workdir", required=True, help="工作目录（generate_copy.py 的输出目录）")
    parser.add_argument("--api-key", help="jcaigc 网关 apiKey；也可用 JCAIGC_API_KEY")
    parser.add_argument(
        "--image-model",
        default=common.DEFAULT_IMAGE_MODEL,
        help=f"图像生成模型（默认 {common.DEFAULT_IMAGE_MODEL}，0.12 元/张）",
    )
    parser.add_argument("--image-size", default="1440x1080", help="图片尺寸（默认 1440x1080）")
    parser.add_argument("--concurrency", type=int, default=3, help="图像并发生成数（默认 3）")
    parser.add_argument("--desc-concurrency", type=int, default=5, help="描述词并发生成数（默认 5）")
    parser.add_argument("--max-images", type=int, default=100, help="最多生成张数（默认 100）")
    parser.add_argument("--force", action="store_true", help="重新生成描述词和图片")
    parser.add_argument("--refresh-descriptions", action="store_true", help="只重新生成描述词（会连带重生成图片）")
    parser.add_argument("--refresh-images", action="store_true", help="保留描述词，只重新生成图片")
    parser.add_argument("--dry-run", action="store_true", help="只打印张数和费用预估")
    parser.add_argument("--yes", action="store_true", help="确认计费并执行")
    return parser


def clean_description(raw: str) -> str:
    text = common.normalize_generated_text(raw)
    text = text.strip().strip("`'\"“”‘’ ")
    text = re.sub(r"^(描述词|画面描述|提示词)[:：]\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 600:
        cut = text[:600]
        for punct in ("。", "！", "？", ".", "!", "?"):
            pos = cut.rfind(punct)
            if pos >= 300:
                cut = cut[: pos + 1]
                break
        text = cut.strip()
    return text


def describe_segment(
    api_key: str,
    segment: str,
) -> Tuple[str, str, Dict[str, int]]:
    """返回 (描述词, 来源, usage)。失败时由调用方兜底。"""
    raw, usage = common.retry_call(
        lambda: common.chat(
            api_key,
            [
                {"role": "system", "content": prompts.DESCRIPTION_SYSTEM},
                {"role": "user", "content": prompts.description_user(segment)},
            ],
            temperature=0.8,
            max_tokens=600,
        ),
        attempts=3,
        label="描述词生成",
    )
    text = clean_description(raw)
    if len(text) < 10:
        raise common.ApiError("描述词过短")
    return text, "llm", usage


def fallback_description(segment: str) -> str:
    return prompts.DESCRIPTION_FALLBACK.format(segment=segment)


def build_image_prompt(description: str) -> str:
    description = description.strip().rstrip("。")
    if "纯白色背景" in description or "纯白背景" in description:
        return description + "。"
    return f"{description}，纯白色背景，干净的背景。"


def save_image_bytes(workdir: str, index: int, data: bytes, content_type: str) -> str:
    extension = common.detect_image_extension(data, content_type)
    directory = os.path.join(workdir, "images")
    common.ensure_dir(directory)
    path = os.path.join(directory, f"{index + 1:03d}{extension}")
    tmp_path = path + ".tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)
    return path


def run_descriptions(
    api_key: str,
    items: List[Dict[str, Any]],
    pending: List[int],
    state: Dict[str, Any],
    state_path: str,
    lock: threading.Lock,
    concurrency: int,
) -> int:
    failures = 0

    def work(index: int) -> Tuple[int, str, str, Dict[str, int]]:
        segment = items[index]["segment"]
        try:
            text, source, usage = describe_segment(api_key, segment)
            return index, text, source, usage
        except Exception as exc:  # noqa: BLE001 - 单条失败不拖垮整批
            common.eprint(f"[{index + 1}/{len(items)}] 描述词失败，使用兜底模板：{exc}")
            return index, fallback_description(segment), "fallback", {}

    done = 0
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {pool.submit(work, index): index for index in pending}
        for future in as_completed(futures):
            index = futures[future]
            try:
                index, text, source, usage = future.result()
            except Exception as exc:  # noqa: BLE001
                failures += 1
                common.eprint(f"描述词任务异常：{exc}")
                continue
            with lock:
                items[index]["description"] = text
                items[index]["description_source"] = source
                if usage:
                    common.merge_usage(state["llm_usage"], usage)
                if source == "fallback":
                    warning = f"第 {index + 1} 段描述词使用兜底模板"
                    if warning not in state["warnings"]:
                        state["warnings"].append(warning)
                else:
                    common.drop_warnings(state, [f"第 {index + 1} 段描述词"])
                common.write_json(state_path, state)
            done += 1
            common.eprint(f"[{done}/{len(pending)}] 描述词完成：{text[:32]}……")
    return failures


def download_existing_images(
    workdir: str,
    items: List[Dict[str, Any]],
    pending: List[int],
    state: Dict[str, Any],
    state_path: str,
    lock: threading.Lock,
    concurrency: int,
) -> int:
    """重新下载已有 image_url 的图片并补上尺寸，不重新生成、不产生图像费用。"""
    failures = 0

    def work(index: int) -> Dict[str, Any]:
        url = items[index]["image_url"]
        data, content_type = common.download_bytes(url)
        dims = common.probe_image_size_bytes(data)
        if not dims:
            raise common.ApiError("下载内容不是有效图片（可能是拦截页或错误页）")
        width, height = dims
        image_file = save_image_bytes(workdir, index, data, content_type)
        return {
            "image_file": image_file,
            "width": width,
            "height": height,
        }

    done = 0
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {pool.submit(work, index): index for index in pending}
        for future in as_completed(futures):
            index = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # noqa: BLE001 - 只能降级
                failures += 1
                with lock:
                    warning = f"第 {index + 1} 张图片重新下载失败：{exc}"
                    if warning not in state["warnings"]:
                        state["warnings"].append(warning)
                    common.write_json(state_path, state)
                common.eprint(f"[{index + 1}/{len(items)}] 重新下载失败：{exc}")
                continue
            with lock:
                items[index].update(result)
                common.drop_warnings(state, [f"第 {index + 1} 张图片"])
                common.write_json(state_path, state)
            done += 1
            common.eprint(f"[{done}/{len(pending)}] 重新下载完成：第 {index + 1} 张")
    return failures


def run_images(
    api_key: str,
    workdir: str,
    items: List[Dict[str, Any]],
    pending: List[int],
    model: str,
    size: str,
    state: Dict[str, Any],
    state_path: str,
    lock: threading.Lock,
    concurrency: int,
) -> int:
    failures = 0
    unit_price = common.image_unit_price(model, size) or 0.0

    def work(index: int) -> Dict[str, Any]:
        item = items[index]
        prompt = build_image_prompt(item["description"])
        url = common.retry_call(
            lambda: common.generate_image(api_key, prompt, model=model, size=size),
            attempts=3,
            base_delay=3.0,
            label=f"第 {index + 1} 张图像生成",
        )
        image_file = ""
        width = height = 0
        try:
            data, content_type = common.download_bytes(url)
            dims = common.probe_image_size_bytes(data)
            if not dims:
                raise common.ApiError("下载内容不是有效图片（可能是拦截页或错误页）")
            width, height = dims
            image_file = save_image_bytes(workdir, index, data, content_type)
        except Exception as exc:  # noqa: BLE001 - 图片 URL 仍可用
            common.eprint(f"[{index + 1}/{len(items)}] 图片下载失败（URL 仍会写入草稿）：{exc}")
        return {
            "index": index,
            "image_url": url,
            "image_file": image_file,
            "width": width,
            "height": height,
        }

    done = 0
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {pool.submit(work, index): index for index in pending}
        for future in as_completed(futures):
            index = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # noqa: BLE001 - 记录失败，允许续跑
                failures += 1
                with lock:
                    items[index]["image_error"] = str(exc)
                    warning = f"第 {index + 1} 张图片生成失败：{exc}"
                    if warning not in state["warnings"]:
                        state["warnings"].append(warning)
                    common.write_json(state_path, state)
                common.eprint(f"[{index + 1}/{len(items)}] 图片失败：{exc}")
                continue
            with lock:
                items[index].update(result)
                items[index].pop("image_error", None)
                items[index]["cost"] = round(unit_price, 6)
                common.drop_warnings(state, [f"第 {index + 1} 张图片"])
                common.write_json(state_path, state)
            done += 1
            common.eprint(f"[{done}/{len(pending)}] 图片完成：{result['image_url'][:80]}")
    return failures


def main() -> int:
    args = build_parser().parse_args()
    workdir = os.path.abspath(args.workdir)
    copy_path = os.path.join(workdir, "copy.json")
    scenes_path = os.path.join(workdir, "scenes.json")

    copy_data = common.load_required_json(
        copy_path,
        "请先运行 generate_copy.py 生成文案，或检查 --workdir 是否正确。",
    )
    segments = copy_data.get("segments") or []
    if not segments:
        raise SystemExit("copy.json 中没有 segments，请重新运行 generate_copy.py。")
    if not isinstance(segments, list) or not all(isinstance(seg, str) and seg.strip() for seg in segments):
        raise SystemExit("copy.json 的 segments 格式不正确。")
    if len(segments) > args.max_images:
        raise SystemExit(
            f"分句 {len(segments)} 段超过 --max-images {args.max_images}；"
            "请缩短文案或明确提高上限（每张图片都会计费）。"
        )

    unit_price = common.image_unit_price(args.image_model, args.image_size)
    if unit_price is None:
        raise SystemExit(
            f"不认识的图像模型：{args.image_model}；可选：{' / '.join(common.IMAGE_PRICES)}"
        )

    copy_fingerprint = copy_data.get("fingerprint") or common.stage_fingerprint(
        {"book": copy_data.get("book"), "segments": segments}
    )
    scenes_fingerprint = common.stage_fingerprint(
        {
            "kind": "scenes-v1",
            "copy_fingerprint": copy_fingerprint,
            "prompt_version": prompts.PROMPT_VERSION,
        }
    )

    # 载入已有状态
    existing = common.read_json(scenes_path) or {}
    reuse = (
        existing.get("copy_fingerprint") == copy_fingerprint
        and existing.get("prompt_version") == prompts.PROMPT_VERSION
        and isinstance(existing.get("items"), list)
        and len(existing.get("items") or []) == len(segments)
        and not args.force
        and not args.refresh_descriptions
    )
    if reuse:
        items = existing["items"]
        # 补齐可能缺失的字段
        for index, segment in enumerate(segments):
            item = items[index]
            item["index"] = index
            item["segment"] = segment
            item.setdefault("description", "")
            item.setdefault("description_source", "")
            item.setdefault("image_url", "")
            item.setdefault("image_file", "")
            item.setdefault("width", 0)
            item.setdefault("height", 0)
            item.setdefault("cost", 0)
        llm_usage = existing.get("llm_usage") or {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
        warnings = list(existing.get("warnings") or [])
    else:
        items = []
        for index, segment in enumerate(segments):
            items.append(
                {
                    "index": index,
                    "segment": segment,
                    "description": "",
                    "description_source": "",
                    "image_url": "",
                    "image_file": "",
                    "width": 0,
                    "height": 0,
                    "cost": 0,
                }
            )
        llm_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        warnings = []

    if args.refresh_descriptions or args.force:
        for item in items:
            item.update(
                {
                    "description": "",
                    "description_source": "",
                    "image_url": "",
                    "image_file": "",
                    "width": 0,
                    "height": 0,
                    "cost": 0,
                }
            )
    elif args.refresh_images:
        for item in items:
            item.update(
                {
                    "image_url": "",
                    "image_file": "",
                    "width": 0,
                    "height": 0,
                    "cost": 0,
                }
            )

    # 图像模型或尺寸变了：图片需要重做，描述词可保留
    if reuse and (
        existing.get("image_model") != args.image_model
        or existing.get("image_size") != args.image_size
    ):
        for item in items:
            item.update(
                {
                    "image_url": "",
                    "image_file": "",
                    "width": 0,
                    "height": 0,
                    "cost": 0,
                }
            )

    state: Dict[str, Any] = {
        "schema": 1,
        "kind": "booklist-scenes",
        "copy_fingerprint": copy_fingerprint,
        "scenes_fingerprint": scenes_fingerprint,
        "prompt_version": prompts.PROMPT_VERSION,
        "book": copy_data.get("book"),
        "author": copy_data.get("author"),
        "image_model": args.image_model,
        "image_size": args.image_size,
        "items": items,
        "llm_usage": llm_usage,
        "warnings": warnings,
        "created_at": existing.get("created_at") or common.now_iso(),
        "updated_at": common.now_iso(),
    }

    pending_desc = [item["index"] for item in items if not item.get("description")]
    pending_img = [item["index"] for item in items if not item.get("image_url")]
    pending_download = [
        item["index"]
        for item in items
        if item.get("image_url")
        and (
            int(item.get("width") or 0) <= 0
            or int(item.get("height") or 0) <= 0
            or not item.get("image_file")
        )
    ]
    image_total_cost = unit_price * len(pending_img)
    estimated_desc_input_tokens = len(pending_desc) * 900
    estimated_desc_output_tokens = len(pending_desc) * 240
    estimated_desc_cost = common.llm_cost(
        estimated_desc_input_tokens, estimated_desc_output_tokens
    )

    plan_lines = [
        f"待生成描述词：{len(pending_desc)} 条（LLM {common.DEFAULT_LLM_MODEL}，按 token 计费，约 {common.format_money(estimated_desc_cost)}）",
        f"待生成图片：{len(pending_img)} 张 × {unit_price} 元/张 = {common.format_money(image_total_cost)}",
        f"待补下载/探测尺寸：{len(pending_download)} 张（免费，不重新生成）",
        f"图片模型：{args.image_model}；尺寸：{args.image_size}",
        f"完成后预计新增费用约 {common.format_money(estimated_desc_cost + image_total_cost)}",
    ]

    if args.dry_run:
        common.stage_gate(True, args.yes, "简笔画描述与配图（计费）", plan_lines)
        return 0

    lock = threading.Lock()

    if pending_desc or pending_img:
        if not common.stage_gate(False, args.yes, "简笔画描述与配图（计费）", plan_lines):
            return 0
        api_key = common.get_api_key(args.api_key, required=True)
        assert api_key is not None

        if pending_desc:
            common.eprint("")
            common.eprint(f"开始生成 {len(pending_desc)} 条描述词……")
            run_descriptions(
                api_key,
                items,
                pending_desc,
                state,
                scenes_path,
                lock,
                args.desc_concurrency,
            )

        pending_img = [item["index"] for item in items if not item.get("image_url")]
        if pending_img:
            common.eprint("")
            common.eprint(f"开始生成 {len(pending_img)} 张图片……")
            run_images(
                api_key,
                workdir,
                items,
                pending_img,
                args.image_model,
                args.image_size,
                state,
                scenes_path,
                lock,
                args.concurrency,
            )
    else:
        common.eprint("没有新的描述词或图片需要生成；只补下载/探测尺寸。")

    pending_download = [
        item["index"]
        for item in items
        if item.get("image_url")
        and (
            int(item.get("width") or 0) <= 0
            or int(item.get("height") or 0) <= 0
            or not item.get("image_file")
        )
    ]
    if pending_download:
        common.eprint("")
        common.eprint(f"开始补下载 {len(pending_download)} 张已有配图（免费）……")
        download_existing_images(
            workdir,
            items,
            pending_download,
            state,
            scenes_path,
            lock,
            args.concurrency,
        )

    missing = [item["index"] for item in items if not item.get("image_url")]
    dims_missing = [
        item["index"]
        for item in items
        if int(item.get("width") or 0) <= 0 or int(item.get("height") or 0) <= 0
    ]
    # 已经恢复健康的条目，清掉历史失败警告
    for item in items:
        if (
            item.get("image_url")
            and int(item.get("width") or 0) > 0
            and int(item.get("height") or 0) > 0
        ):
            common.drop_warnings(state, [f"第 {item['index'] + 1} 张图片"])
    state["image_cost"] = round(unit_price * sum(1 for item in items if item.get("image_url")), 6)
    state["updated_at"] = common.now_iso()
    common.write_json(scenes_path, state)

    desc_done = sum(1 for item in items if item.get("description"))
    image_done = len(items) - len(missing)
    common.eprint("")
    common.eprint(f"描述词：{desc_done}/{len(items)} 条")
    common.eprint(f"图片：{image_done}/{len(items)} 张")
    if state.get("llm_usage", {}).get("total_tokens"):
        usage = state["llm_usage"]
        cost = common.llm_cost(usage["prompt_tokens"], usage["completion_tokens"])
        common.eprint(
            f"描述词 LLM 用量：输入 {usage['prompt_tokens']}，输出 {usage['completion_tokens']}，"
            f"费用约 {common.format_money(cost)}"
        )
    common.eprint(f"图片费用：{common.format_money(state.get('image_cost', 0.0))}（按成功张数计）")
    common.eprint(f"已保存：{scenes_path}")

    if missing:
        preview = "、".join(str(index + 1) for index in missing[:10])
        common.eprint(
            f"警告：还有 {len(missing)} 张图片未生成（第 {preview} 段……）。"
            "状态已保存，重新运行本脚本会从失败处继续。"
        )
        return 1
    if dims_missing:
        preview = "、".join(str(index + 1) for index in dims_missing[:10])
        common.eprint(
            f"警告：还有 {len(dims_missing)} 张图片的尺寸未知（第 {preview} 段……），"
            "组装时会按画布尺寸登记，可能留黑边；重新运行本脚本会再尝试免费下载探测。"
        )
    print(scenes_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
