#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成装饰用的金色圆环边框 PNG（带透明通道）。

原工作流的「边框图片」是一个扣子临时签名链接（2026-11 已过期，返回 403）。
本技能用纯标准库画一张确定性的金色圆环：双环 + 40 段虚线 + 刻度 + 8 颗菱形，
旋转关键帧时能看出转动感。生成的 PNG 会缓存在 <workdir>/assets/frame.png，
再由 assemble_draft.py 通过 upload_file 上传换取公网 URL。

用法：
  python3 scripts/make_frame.py --output ./frame.png
"""

from __future__ import annotations

import argparse
import math
import os
import struct
import zlib
from typing import Tuple

GOLD = (232, 200, 122)
GOLD_LIGHT = (248, 230, 180)
GOLD_DARK = (201, 162, 77)


def _blend(dst: bytearray, offset: int, color: Tuple[int, int, int], alpha: float) -> None:
    """把颜色按 alpha 叠加到 RGBA 缓冲区。"""
    if alpha <= 0:
        return
    alpha = min(1.0, alpha)
    da = dst[offset + 3] / 255.0
    out_a = alpha + da * (1.0 - alpha)
    if out_a <= 0:
        return
    for channel in range(3):
        src = color[channel] / 255.0
        dst_c = dst[offset + channel] / 255.0
        value = (src * alpha + dst_c * da * (1.0 - alpha)) / out_a
        dst[offset + channel] = int(round(value * 255))
    dst[offset + 3] = int(round(out_a * 255))


def _soft_band(r: float, low: float, high: float, feather: float = 1.2) -> float:
    """圆环径向软边：在 [low, high] 内为 1，边缘 feather 内渐变。"""
    if r < low - feather or r > high + feather:
        return 0.0
    if r < low:
        return (r - (low - feather)) / feather
    if r > high:
        return ((high + feather) - r) / feather
    return 1.0


def build_frame(path: str, size: int = 1200) -> str:
    if size < 400:
        raise ValueError("size 至少 400")
    center = (size - 1) / 2.0
    pixels = bytearray(size * size * 4)

    outer_low, outer_high = size * 0.455, size * 0.466
    inner_low, inner_high = size * 0.423, size * 0.429
    tick_low, tick_high = size * 0.436, size * 0.452
    dot_radius = size * 0.447
    dash_count = 40
    dash_duty = 0.58
    two_pi = math.pi * 2.0
    max_r = size * 0.49

    for y in range(size):
        dy = y - center
        for x in range(size):
            dx = x - center
            d2 = dx * dx + dy * dy
            if d2 < (size * 0.40) ** 2 or d2 > max_r * max_r:
                continue
            r = math.sqrt(d2)
            offset = (y * size + x) * 4

            # 外环：40 段虚线
            band = _soft_band(r, outer_low, outer_high, feather=1.0)
            if band > 0:
                angle = (math.atan2(dy, dx) + math.pi) / two_pi
                position = (angle * dash_count) % 1.0
                edge = min(position, 1.0 - position)
                if position <= dash_duty:
                    color = GOLD_LIGHT if int(angle * dash_count) % 2 == 0 else GOLD
                    _blend(pixels, offset, color, band * 0.95)
                elif edge < 0.06:
                    _blend(pixels, offset, GOLD_DARK, band * (0.6 - edge * 8))

            # 外的柔光
            glow = _soft_band(r, outer_high, outer_high + size * 0.008, feather=size * 0.006)
            if glow > 0:
                _blend(pixels, offset, GOLD, glow * 0.18)

            # 内环：细实线
            band = _soft_band(r, inner_low, inner_high, feather=0.8)
            if band > 0:
                _blend(pixels, offset, GOLD, band * 0.8)

            # 刻度线：每 15 度一根
            if tick_low <= r <= tick_high:
                angle = (math.atan2(dy, dx) + math.pi) / two_pi
                position = (angle * 24) % 1.0
                if position < 0.035 or position > 0.965:
                    _blend(pixels, offset, GOLD_LIGHT, 0.9)

            # 菱形装饰：每 45 度一颗
            angle = math.atan2(dy, dx)
            sector = round(angle / (math.pi / 4))
            target = sector * (math.pi / 4)
            if abs(angle - target) < 0.16:
                dot_dx = dx - dot_radius * math.cos(target)
                dot_dy = dy - dot_radius * math.sin(target)
                diamond = abs(dot_dx) + abs(dot_dy)
                half = size * 0.010
                if diamond <= half:
                    _blend(pixels, offset, GOLD_LIGHT, 0.95)
                elif diamond <= half + 1.4:
                    _blend(pixels, offset, GOLD, 0.4)

    _write_png_rgba(path, size, size, pixels)
    return path


def _write_png_rgba(path: str, width: int, height: int, pixels: bytearray) -> None:
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # filter type 0
        raw.extend(pixels[y * stride : (y + 1) * stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(png)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成金色圆环边框 PNG。")
    parser.add_argument("--output", default="./frame.png", help="输出 PNG 路径")
    parser.add_argument("--size", type=int, default=1200, help="画布边长，默认 1200")
    args = parser.parse_args()
    path = build_frame(args.output, args.size)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
