#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只依赖标准库的单元测试：python3 -m unittest discover -s tests"""

from __future__ import annotations

import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import _common as common  # noqa: E402
import make_frame  # noqa: E402


class BooksTests(unittest.TestCase):
    def test_parse_books_from_lines(self) -> None:
        raw = "《百年孤独》|加西亚·马尔克斯\n《活着》 余华\n《小王子》"
        books = common.parse_books(raw, count=3)
        self.assertEqual([item["title"] for item in books], ["百年孤独", "活着", "小王子"])
        self.assertEqual(books[0]["author"], "加西亚·马尔克斯")
        self.assertEqual(books[2]["author"], "")

    def test_parse_books_from_json(self) -> None:
        raw = '["《活着》|余华", "《围城》|钱钟书"]'
        books = common.parse_books(raw, count=2)
        self.assertEqual(len(books), 2)
        self.assertEqual(books[1], {"title": "围城", "author": "钱钟书"})

    def test_selected_book_is_third_and_padded(self) -> None:
        parsed = [
            {"title": "围城", "author": "钱钟书"},
            {"title": "活着", "author": "余华"},
        ]
        books = common.ensure_selected_book(
            parsed,
            title="小王子",
            author="圣埃克苏佩里",
            count=8,
            selected_index=2,
            fallback=[
                ("百年孤独", "马尔克斯"),
                ("老人与海", "海明威"),
                ("围城", "钱钟书"),
                ("月亮与六便士", "毛姆"),
                ("人类简史", "赫拉利"),
                ("追风筝的人", "胡赛尼"),
                ("平凡的世界", "路遥"),
                ("杀死一只知更鸟", "哈珀·李"),
            ],
        )
        self.assertEqual(len(books), 8)
        self.assertEqual(books[2]["title"], "小王子")
        self.assertEqual(books[2]["author"], "圣埃克苏佩里")
        titles = [item["title"] for item in books]
        self.assertEqual(len(titles), len(set(titles)))

    def test_selected_book_padded_before_insert(self) -> None:
        books = common.ensure_selected_book(
            [{"title": "围城", "author": "钱钟书"}],
            title="小王子",
            author="圣埃克苏佩里",
            count=8,
            selected_index=2,
            fallback=[
                ("百年孤独", "马尔克斯"),
                ("老人与海", "海明威"),
                ("月亮与六便士", "毛姆"),
                ("人类简史", "赫拉利"),
                ("追风筝的人", "胡赛尼"),
                ("平凡的世界", "路遥"),
                ("杀死一只知更鸟", "哈珀·李"),
            ],
        )
        self.assertEqual(books[2]["title"], "小王子")

    def test_selected_book_moves_when_present(self) -> None:
        parsed = [
            {"title": "活着", "author": "余华"},
            {"title": "围城", "author": "钱钟书"},
            {"title": "小王子", "author": "圣埃克苏佩里"},
        ]
        books = common.ensure_selected_book(
            parsed,
            title="活着",
            author="",
            count=3,
            selected_index=2,
            fallback=[],
        )
        self.assertEqual([item["title"] for item in books], ["围城", "小王子", "活着"])


class CopyTests(unittest.TestCase):
    def test_quote_lines_from_json(self) -> None:
        raw = '["今天要分享的是：《活着》", "人是为了活着本身而活着的", "而不是为了活着之外的任何事物而活着。"]'
        lines = common.normalize_quote_lines(raw, "活着")
        self.assertEqual(lines[0], "今天要分享的是：《活着》")
        self.assertEqual(lines[1], "人是为了活着本身而活着的")
        self.assertFalse(lines[2].endswith("。"))

    def test_quote_lines_add_intro(self) -> None:
        lines = common.normalize_quote_lines("第一句\n第二句", "围城")
        self.assertEqual(lines[0], "今天要分享的是：《围城》")

    def test_split_long_line(self) -> None:
        parts = common.split_long_line("这是很长的一句话，包含很多内容，需要被拆开处理", max_len=8)
        self.assertTrue(all(len(item) <= 8 for item in parts))
        self.assertGreater(len(parts), 1)

    def test_parse_translations(self) -> None:
        raw = '["", "活着\\nAlive", "这就是人生\\nThis is life"]'
        values = common.parse_translations(raw, 3)
        self.assertEqual(values[0], "")
        self.assertEqual(values[1], "活着\nAlive")
        self.assertEqual(len(values), 3)

    def test_parse_translations_pads(self) -> None:
        values = common.parse_translations('["", "活着\\nAlive"]', 4)
        self.assertEqual(len(values), 4)
        self.assertEqual(values[3], "")

    def test_parse_cover_urls(self) -> None:
        raw = "封面：https://a.jpg；https://b.png"
        urls = common.parse_cover_urls(raw, count=4)
        self.assertEqual(urls, ["https://a.jpg", "https://b.png", "https://a.jpg", "https://b.png"])


class TimelineTests(unittest.TestCase):
    def test_make_timelines(self) -> None:
        timelines = [
            {"start": 0, "end": 3_000_000},
            {"start": 3_000_000, "end": 6_000_000},
            {"start": 6_000_000, "end": 10_000_000},
        ]
        result = common.make_timelines(timelines, intro_end_us=1_560_000)
        self.assertEqual(result["timeline1"], [{"start": 0, "end": 3_000_000}])
        self.assertEqual(result["timeline2"], [{"start": 3_000_000, "end": 10_000_000}])
        self.assertEqual(result["timeline3"], [{"start": 3_000_000, "end": 4_500_000}])
        self.assertEqual(result["timeline4"], [{"start": 1_560_000, "end": 3_000_000}])

    def test_make_timelines_single(self) -> None:
        result = common.make_timelines([{"start": 0, "end": 2_000_000}], 1_000_000)
        self.assertTrue(result["timeline1"])
        self.assertEqual(result["timeline2"], [])
        self.assertEqual(result["timeline3"], [])
        self.assertEqual(result["timeline4"], [])

    def test_cover_offsets(self) -> None:
        self.assertEqual(common.cover_offsets(3_000_000, 1_560_000), "0|31|52")
        self.assertEqual(common.cover_offsets(0, 1_560_000), "0|0|0")


class CostTests(unittest.TestCase):
    def test_image_cost(self) -> None:
        self.assertAlmostEqual(common.image_cost("doubao-seedream-5-0-flash", 8) or 0, 0.96)
        self.assertIsNone(common.image_cost("unknown", 1))

    def test_tts_cost(self) -> None:
        self.assertAlmostEqual(common.tts_cost("seed-tts-2.0", 10_000) or 0, 2.8)

    def test_upload_cost(self) -> None:
        self.assertAlmostEqual(common.upload_cost(1_048_576), 0.005)
        self.assertAlmostEqual(common.upload_cost(10), 0.002)

    def test_llm_cost(self) -> None:
        self.assertAlmostEqual(common.llm_cost(1_000_000, 0), 2.25)
        self.assertAlmostEqual(common.llm_cost(0, 1_000_000), 18.75)

    def test_aspect_ratio(self) -> None:
        self.assertEqual(common.aspect_ratio_for_size("1080x1620"), "2:3")
        self.assertEqual(common.aspect_ratio_for_size("1920x1080"), "16:9")


class FrameTests(unittest.TestCase):
    def test_build_frame_png(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "frame.png")
            make_frame.build_frame(path, size=400)
            with open(path, "rb") as handle:
                data = handle.read()
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
            width, height = struct.unpack(">II", data[16:24])
            self.assertEqual((width, height), (400, 400))


class MiscTests(unittest.TestCase):
    def test_book_slug(self) -> None:
        self.assertEqual(common.book_slug("杀死一只知更鸟"), "杀死一只知更鸟")
        self.assertEqual(common.book_slug("  "), "shudan_advanced")

    def test_parse_size(self) -> None:
        self.assertEqual(common.parse_size("1080x1620"), (1080, 1620))
        with self.assertRaises(ValueError):
            common.parse_size("bad")

    def test_clamp_volume(self) -> None:
        self.assertEqual(common.clamp_volume(3), 3.0)
        self.assertEqual(common.clamp_volume(10), 3.0)


if __name__ == "__main__":
    unittest.main()
