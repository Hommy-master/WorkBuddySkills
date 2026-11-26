#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不依赖网络和 apiKey 的单元测试。

运行：
  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import re
import struct
import sys
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.join(os.path.dirname(TESTS_DIR), "scripts")
sys.path.insert(0, SCRIPTS_DIR)

import _common as common  # noqa: E402


def alnum(text: str) -> str:
    return re.sub(r"[^\w一-鿿]", "", text or "", flags=re.UNICODE)


class SplitScriptTests(unittest.TestCase):
    def test_preserves_all_content(self) -> None:
        text = (
            "今天要分享的是：《人性的弱点》。人性有一个弱点，就是习惯责怪别人；"
            "但真正成熟的人，会先反省自己！你以为这是在讲道理，其实这是在讲人性。"
        )
        segments = common.split_script(text)
        self.assertGreater(len(segments), 3)
        self.assertEqual(alnum("".join(segments)), alnum(text))
        for segment in segments:
            self.assertTrue(segment.strip())
            self.assertLessEqual(len(segment), 26, segment)

    def test_short_pieces_are_merged_not_dropped(self) -> None:
        text = "他说，好。然后转身离开，再也没有回头。"
        segments = common.split_script(text, min_len=6)
        self.assertEqual(alnum("".join(segments)), alnum(text))
        self.assertTrue(all(len(segment) >= 1 for segment in segments))

    def test_long_piece_without_punctuation_is_wrapped(self) -> None:
        text = "这是一段完全没有标点符号的很长很长的文字用来测试自动切分是否能够正常工作并且不会丢字"
        segments = common.split_script(text, max_len=25, min_len=6)
        self.assertEqual(alnum("".join(segments)), alnum(text))
        self.assertTrue(all(len(segment) <= 25 for segment in segments))

    def test_newlines_are_split(self) -> None:
        text = "第一句话\n第二句话\n第三句话"
        segments = common.split_script(text)
        self.assertEqual(segments, ["第一句话", "第二句话", "第三句话"])

    def test_empty_input(self) -> None:
        self.assertEqual(common.split_script(""), [])
        self.assertEqual(common.split_script("   \n  "), [])

    def test_first_intro_keeps_colon(self) -> None:
        segments = common.split_script("今天要分享的是：《人性的弱点》")
        self.assertEqual(segments, ["今天要分享的是：《人性的弱点》"])


class SectionTests(unittest.TestCase):
    def test_parse_json_array(self) -> None:
        raw = '```json\n["开篇","人物","冲突","升华"]\n```'
        labels = common.parse_section_labels(raw)
        self.assertEqual(labels, ["开篇", "人物", "冲突", "升华"])

    def test_parse_numbered_lines(self) -> None:
        raw = "1. 开篇\n2. 故事\n3. 观点\n4. 升华"
        labels = common.parse_section_labels(raw)
        self.assertEqual(labels, ["开篇", "故事", "观点", "升华"])

    def test_labels_are_capped_to_six_chars(self) -> None:
        labels = common.parse_section_labels('["这是一个很长的标签","第二段","第三段","第四段"]')
        self.assertEqual(labels[0], "这是一个很长")

    def test_finalize_pads_to_four(self) -> None:
        self.assertEqual(common.finalize_sections(["开场"]), ["开场", "故事", "观点", "升华"])
        self.assertEqual(common.finalize_sections(["a", "b", "c", "d", "e"]), ["a", "b", "c", "d"])


class TextHelperTests(unittest.TestCase):
    def test_ensure_quote_intro_prepends(self) -> None:
        result = common.ensure_quote_intro("人性最大的弱点\n是不愿意承认错误", "人性的弱点")
        self.assertTrue(result.startswith("今天要分享的是：《人性的弱点》"))

    def test_ensure_quote_intro_keeps_existing(self) -> None:
        original = "今天要分享的是：《小王子》\n真正重要的东西用眼睛是看不见的"
        self.assertEqual(common.ensure_quote_intro(original, "小王子"), original)

    def test_normalize_removes_markdown_fences(self) -> None:
        self.assertEqual(common.normalize_generated_text("```\n你好\n```"), "你好")


class CostTests(unittest.TestCase):
    def test_image_cost_default(self) -> None:
        self.assertAlmostEqual(common.image_cost("doubao-seedream-5-0-flash", 10) or 0, 1.2)

    def test_image_cost_gemini_tier(self) -> None:
        self.assertAlmostEqual(
            common.image_unit_price("gemini-3.1-flash-lite-image", "1440x1080") or 0,
            0.252,
        )
        self.assertAlmostEqual(
            common.image_unit_price("gemini-3.1-flash-image", "4096x4096") or 0,
            1.12,
        )

    def test_tts_cost(self) -> None:
        self.assertAlmostEqual(common.tts_cost("seed-tts-2.0", 1000) or 0, 0.28)
        self.assertAlmostEqual(common.tts_cost("qwen3-tts-flash", 1000) or 0, 0.08)

    def test_llm_cost(self) -> None:
        self.assertAlmostEqual(common.llm_cost(1_000_000, 1_000_000), 21.0)

    def test_voice_pairing(self) -> None:
        self.assertIsNone(common.validate_tts_voice("seed-tts-2.0", common.DEFAULT_VOICE))
        self.assertIsNotNone(common.validate_tts_voice("seed-tts-2.0", "Cherry"))
        self.assertIsNone(common.validate_tts_voice("qwen3-tts-flash", "Cherry"))
        self.assertIsNotNone(common.validate_tts_voice("qwen3-tts-flash", common.DEFAULT_VOICE))

    def test_estimate_audio_duration(self) -> None:
        duration = common.estimate_audio_duration_us("一二三四五六七八九十", 1.2)
        self.assertGreater(duration, 1_000_000)


class ImageProbeTests(unittest.TestCase):
    def test_png(self) -> None:
        data = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 1440, 1080)
        self.assertEqual(common.probe_image_size_bytes(data), (1440, 1080))

    def test_gif(self) -> None:
        data = b"GIF89a" + struct.pack("<HH", 320, 240)
        self.assertEqual(common.probe_image_size_bytes(data), (320, 240))

    def test_unknown(self) -> None:
        self.assertIsNone(common.probe_image_size_bytes(b"not an image"))


class MiscTests(unittest.TestCase):
    def test_book_slug(self) -> None:
        self.assertEqual(common.book_slug("人性的弱点 / 卡耐基"), "人性的弱点_卡耐基")
        self.assertTrue(common.book_slug("《小王子》").startswith("小王子"))

    def test_parse_size(self) -> None:
        self.assertEqual(common.parse_size("1440x1080"), (1440, 1080))
        self.assertEqual(common.parse_size("1440×1080"), (1440, 1080))
        with self.assertRaises(ValueError):
            common.parse_size("bad")

    def test_fingerprint_stable(self) -> None:
        a = common.stage_fingerprint({"b": 2, "a": 1})
        b = common.stage_fingerprint({"a": 1, "b": 2})
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
