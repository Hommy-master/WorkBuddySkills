#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只依赖标准库的单元测试：python3 -m unittest discover -s tests"""

from __future__ import annotations

import json
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import _common as common  # noqa: E402


class SplitTests(unittest.TestCase):
    def test_split_script_basic(self) -> None:
        text = (
            "今日主题，结婚。婚姻或许是你这一生唯一一次亲手选择家人的机会。"
            "你想与怎样的人共度余生，就该去寻找怎样的人。"
        )
        lines, chars, truncated = common.split_script(text)
        self.assertEqual(
            lines[:4],
            ["今日主题", "结婚", "婚姻或许是你这一生唯一一次亲手选择家人的机会", "你想与怎样的人共度余生"],
        )
        self.assertIn("就该去寻找怎样的人", lines)
        self.assertFalse(truncated)
        self.assertGreater(chars, 30)

    def test_split_script_consecutive_punctuation(self) -> None:
        lines, _chars, _truncated = common.split_script("第一句！！第二句。。第三句、、第四句")
        self.assertEqual(lines, ["第一句", "第二句", "第三句", "第四句"])

    def test_split_script_drops_empty_and_punct_only(self) -> None:
        lines, _chars, _truncated = common.split_script("，，。！？ ")
        self.assertEqual(lines, [])

    def test_split_script_max_chars_keeps_intro(self) -> None:
        text = "今日主题，结婚。" + "婚姻是选择家人。" * 20
        lines, chars, truncated = common.split_script(text, max_chars=20)
        self.assertTrue(truncated)
        self.assertEqual(lines[0], "今日主题")
        self.assertEqual(lines[1], "结婚")
        self.assertLessEqual(chars, 20 + len("婚姻是选择家人"))

    def test_clean_script_prepends_intro(self) -> None:
        cleaned = common.clean_script_text("婚姻是选择家人。", "结婚")
        self.assertTrue(cleaned.startswith("今日主题，结婚。"))
        self.assertIn("婚姻是选择家人。", cleaned)

    def test_clean_script_normalizes_colon(self) -> None:
        cleaned = common.clean_script_text("今日主题：结婚。婚姻是选择家人。", "结婚")
        self.assertTrue(cleaned.startswith("今日主题，结婚。"))
        self.assertNotIn("今日主题：", cleaned)

    def test_clean_script_custom_keeps_text(self) -> None:
        cleaned = common.clean_script_text("第一句。第二句。", "结婚", prepend_intro=False)
        self.assertEqual(cleaned, "第一句。第二句。")

    def test_clean_script_markdown_and_brackets(self) -> None:
        self.assertTrue(common.starts_with_intro("# 今日主题，结婚。正文。"))
        cleaned = common.clean_script_text("# 今日主题，结婚。正文。", "结婚")
        self.assertTrue(cleaned.startswith("今日主题，结婚。"))
        bracket = common.clean_script_text("【今日主题】结婚。正文。", "结婚")
        self.assertTrue(bracket.startswith("今日主题，结婚。"))
        self.assertTrue(common.starts_with_intro("今日主题：结婚。"))

    def test_starts_with_intro_false(self) -> None:
        self.assertFalse(common.starts_with_intro("婚姻是选择家人。"))


class CaptionTests(unittest.TestCase):
    def test_split_halves_short(self) -> None:
        self.assertEqual(common.split_halves("今日主题"), ["今日主题"])
        self.assertEqual(common.split_halves("一二三四五六七八"), ["一二三四五六七八"])

    def test_split_halves_long(self) -> None:
        halves = common.split_halves("一二三四五六七八九")
        self.assertEqual(halves, ["一二三四", "五六七八九"])

    def test_build_caption_segments(self) -> None:
        rng = random.Random(7)
        lines = ["今日主题", "这是一个超过八个字的句子"]
        segments, end = common.build_caption_segments(lines, [3_000_000, 10_000_000], rng)
        self.assertEqual(end, 13_000_000)
        self.assertEqual(len(segments), 3)
        first = segments[0]
        self.assertEqual((first["x"], first["y"]), (0, 0))
        self.assertEqual(first["keyword"], "主题")
        self.assertEqual((first["start"], first["end"]), (0, 3_000_000))
        left = segments[1]
        right = segments[2]
        self.assertEqual((left["x"], left["y"]), (-573, 523))
        self.assertEqual((right["x"], right["y"]), (573, -523))
        self.assertEqual(left["start"], 3_000_000)
        self.assertEqual(left["end"], 13_000_000)
        self.assertEqual(right["start"], 3_000_000)
        self.assertEqual(right["end"], 13_000_000)
        self.assertEqual(left["in_animation"], right["in_animation"])
        self.assertEqual(left["keyword"], "句子")
        self.assertEqual(right["keyword"], "句子")

    def test_build_caption_segments_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            common.build_caption_segments(["a", "b"], [1_000_000])

    def test_build_caption_segments_zero_duration(self) -> None:
        with self.assertRaises(ValueError):
            common.build_caption_segments(["a"], [0])

    def test_group_captions(self) -> None:
        rng = random.Random(1)
        segments, _end = common.build_caption_segments(
            ["短句", "这是一个超过八个字的句子"], [1_000_000, 2_000_000], rng
        )
        groups = common.group_captions(segments)
        self.assertEqual(len(groups), 3)
        self.assertIn((0, 0), groups)
        self.assertIn((-573, 523), groups)
        self.assertIn((573, -523), groups)

    def test_caption_item_keyword(self) -> None:
        item = common.caption_item(
            {
                "start": 0,
                "end": 1_000_000,
                "text": "婚姻",
                "x": 0,
                "y": 0,
                "keyword": "婚姻",
                "in_animation": "渐显",
            }
        )
        self.assertEqual(item["keyword"], "婚姻")
        self.assertEqual(item["keyword_color"], common.KEYWORD_COLOR)
        self.assertEqual(item["keyword_font_size"], common.KEYWORD_FONT_SIZE)
        json.dumps(item, ensure_ascii=False)

    def test_caption_item_without_keyword(self) -> None:
        item = common.caption_item(
            {
                "start": 0,
                "end": 1_000_000,
                "text": "你",
                "x": 0,
                "y": 0,
                "keyword": "",
                "in_animation": "渐显",
            }
        )
        self.assertNotIn("keyword", item)


class TimelineTests(unittest.TestCase):
    def test_sequential_timelines(self) -> None:
        timelines = common.sequential_timelines([1_000_000, 2_000_000, 500_000])
        self.assertEqual(timelines[0], {"start": 0, "end": 1_000_000})
        self.assertEqual(timelines[1], {"start": 1_000_000, "end": 3_000_000})
        self.assertEqual(timelines[2], {"start": 3_000_000, "end": 3_500_000})

    def test_full_timeline(self) -> None:
        self.assertEqual(common.full_timeline(9_000_000), [{"start": 0, "end": 9_000_000}])


class CostTests(unittest.TestCase):
    def test_tts_cost(self) -> None:
        self.assertAlmostEqual(common.tts_cost("seed-tts-2.0", 10_000) or 0, 2.8)
        self.assertAlmostEqual(common.tts_cost("qwen3-tts-flash", 10_000) or 0, 0.8)
        self.assertIsNone(common.tts_cost("unknown", 10_000))

    def test_llm_cost(self) -> None:
        self.assertAlmostEqual(common.llm_cost(1_000_000, 0), 2.25)
        self.assertAlmostEqual(common.llm_cost(0, 1_000_000), 18.75)

    def test_upload_cost(self) -> None:
        self.assertAlmostEqual(common.upload_cost(1_048_576), 0.005)
        self.assertAlmostEqual(common.upload_cost(10), 0.002)

    def test_export_cost(self) -> None:
        self.assertAlmostEqual(common.export_cost(60_000_000), 0.3)


class MiscTests(unittest.TestCase):
    def test_topic_slug(self) -> None:
        self.assertEqual(common.topic_slug("结婚"), "结婚")
        self.assertEqual(common.topic_slug("2025年 11月/27日"), "2025年_11月_27日")
        self.assertEqual(common.topic_slug("  "), "jinriyulu")

    def test_bg_text_font_size(self) -> None:
        self.assertGreater(
            common.bg_text_font_size("结婚"), common.bg_text_font_size("孤独与成长的关系")
        )
        self.assertEqual(common.bg_text_font_size("结婚", 72), 72)

    def test_normalize_hex_color(self) -> None:
        self.assertEqual(common.normalize_hex_color("ff0000"), "#ff0000")
        self.assertEqual(common.normalize_hex_color("#AABBCC"), "#AABBCC")
        self.assertEqual(common.normalize_hex_color("red"), "#ff0000")

    def test_clamp_volume(self) -> None:
        self.assertEqual(common.clamp_volume(2), 2.0)
        self.assertEqual(common.clamp_volume(10), 2.0)
        self.assertEqual(common.clamp_volume(-1), 0.0)

    def test_validate_tts_voice(self) -> None:
        self.assertIsNone(
            common.validate_tts_voice(
                "seed-tts-2.0", "zh_male_shenyeboke_uranus_bigtts"
            )
        )
        self.assertIsNotNone(
            common.validate_tts_voice("seed-tts-2.0", "Cherry")
        )

    def test_stage_fingerprint(self) -> None:
        first = common.stage_fingerprint({"a": 1, "b": "中文"})
        second = common.stage_fingerprint({"b": "中文", "a": 1})
        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)


if __name__ == "__main__":
    unittest.main()
