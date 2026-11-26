#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""爆款书单视频技能共享工具。

本模块只依赖 Python 标准库，封装：

- 剪映小助手（CapCut Mate）接口：https://capcut-mate.jcaigc.cn
- 简创 AIGC 生成网关：https://api.jcaigc.cn/v1
- 文案分句、成本估算、图片尺寸探测、JSON 读写等工具函数

原始扣子工作流：Workflow-JCAIGC_ShuDanAnHei_493-draft-5931
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import socket
import struct
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# 固定域名与默认值（安全边界：只允许这两个域名）
# ---------------------------------------------------------------------------

CAPCUT_BASE = "https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1"
AI_BASE = "https://api.jcaigc.cn/v1"

DEFAULT_LLM_MODEL = "gemini-3.5-flash-lite"
DEFAULT_IMAGE_MODEL = "doubao-seedream-5-0-flash"
DEFAULT_TTS_MODEL = "seed-tts-2.0"
DEFAULT_VOICE = "zh_female_vv_uranus_bigtts"

DEFAULT_CANVAS_WIDTH = 1440
DEFAULT_CANVAS_HEIGHT = 1080
DEFAULT_EFFECT = "金粉闪闪"
DEFAULT_SPEED = 1.2

# 原始工作流参数（1440×1080 画布）
BODY_FONT_SIZE = 8
BODY_TRANSFORM_Y = -780
HEADER_FONT_SIZE = 7
HEADER_TRANSFORM_Y = 988
IMAGE_ANIMATION = "放大"
IMAGE_ANIMATION_DURATION_US = 300000
HEADER_BACKGROUND = "#CCCCCC"

# 成本表（来自 jcaigc 网关价目表，单位：元）
IMAGE_PRICES: Dict[str, Any] = {
    "doubao-seedream-5-0-flash": 0.12,
    "qwen-image-3.0": 0.2,
    "wan2.7-image-pro": 0.2,
    "doubao-seedream-5-0-pro": 0.3,
    "qwen-image-3.0-pro": 0.5,
    "wan2.7-image": 0.5,
    "gemini-3.1-flash-lite-image": {"1K": 0.252, "2K": 0.302, "4K": 0.363},
    "gemini-3.1-flash-image": {"1K": 0.5, "2K": 0.75, "4K": 1.12},
}

TTS_PRICES = {
    "seed-tts-2.0": 2.8,
    "seed-icl-2.0": 2.8,
    "qwen3-tts-flash": 0.8,
    "cosyvoice-v3.5-plus": 1.5,
    "cosyvoice-v3.5-flash": 0.8,
}

LLM_INPUT_PRICE_PER_MILLION = 2.25
LLM_OUTPUT_PRICE_PER_MILLION = 18.75

SECTION_FALLBACK = ["开篇", "故事", "观点", "升华"]


# ---------------------------------------------------------------------------
# 基础输出与文件工具
# ---------------------------------------------------------------------------


def eprint(*args: Any) -> None:
    """把提示信息写到 stderr，避免污染 stdout 的 JSON。"""
    print(*args, file=sys.stderr)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dir(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def read_json(path: str) -> Optional[Dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            value = json.load(handle)
            return value if isinstance(value, dict) else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        eprint(f"警告：读取 {path} 失败：{exc}")
        return None


def write_json(path: str, value: Dict[str, Any]) -> None:
    """原子写 JSON，避免线程并发时写坏文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    ensure_dir(directory)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def sha256_text(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def book_slug(book: str) -> str:
    """把书名变成安全的目录名，保留中文、字母、数字。"""
    cleaned = re.sub(r"[^\w一-鿿-]+", "_", (book or "").strip(), flags=re.UNICODE)
    cleaned = cleaned.strip("_")
    return cleaned[:48] or "booklist"


def default_workdir(book: str) -> str:
    return os.path.join(os.getcwd(), "booklist_output", book_slug(book))


def format_money(value: float) -> str:
    if value >= 0.1:
        return f"{value:.2f} 元"
    return f"{value:.4f} 元"


def format_duration(us: int) -> str:
    return f"{us / 1_000_000:.1f} 秒"


def parse_size(size: str) -> Tuple[int, int]:
    match = re.search(r"(\d+)\s*[x×]\s*(\d+)", size or "", re.IGNORECASE)
    if not match:
        raise ValueError(f"尺寸格式不正确：{size}，应类似 1440x1080")
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        raise ValueError(f"尺寸必须为正数：{size}")
    return width, height


# ---------------------------------------------------------------------------
# HTTP / 接口错误
# ---------------------------------------------------------------------------


class ApiError(RuntimeError):
    """接口调用失败，带 HTTP 状态码和业务错误码。"""

    def __init__(
        self,
        message: str,
        status: Optional[int] = None,
        code: Optional[int] = None,
        body: bytes = b"",
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.body = body

    def retryable(self) -> bool:
        if self.status is None:
            return True  # 网络错误
        if self.status in (408, 425, 429, 500, 502, 503, 504):
            return True
        if self.code in (9998,):
            return True
        return False


def _decode_body(body: bytes) -> str:
    for encoding in ("utf-8", "gb18030"):
        try:
            return body.decode(encoding)
        except UnicodeDecodeError:
            continue
    return repr(body[:200])


def _shorten(text: str, limit: int = 240) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "……"


def _extract_error_message(body: bytes, status: int) -> str:
    text = _decode_body(body)
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        detail = parsed.get("detail") or parsed.get("message") or parsed.get("msg")
        if isinstance(detail, dict):
            detail = detail.get("message") or json.dumps(detail, ensure_ascii=False)
        error = parsed.get("error")
        if not detail and isinstance(error, dict):
            detail = error.get("message") or error.get("type")
        if detail:
            return f"HTTP {status}：{_shorten(str(detail))}"
    return f"HTTP {status}：{_shorten(text) or '无响应内容'}"


USER_AGENT = "ViralBooklistVideoSkill/1.0 (CapCut Mate; +https://github.com/Hommy-master/capcut-mate)"


def _request(
    url: str,
    method: str = "GET",
    data: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 60.0,
) -> Tuple[int, Dict[str, str], bytes]:
    request = urllib.request.Request(url=url, data=data, method=method)
    provided_headers = headers or {}
    if not any(key.lower() == "user-agent" for key in provided_headers):
        request.add_header("User-Agent", USER_AGENT)
    for key, value in provided_headers.items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.getcode(), dict(response.headers.items()), response.read()
    except urllib.error.HTTPError as exc:
        body = exc.read()
        raise ApiError(_extract_error_message(body, exc.code), status=exc.code, body=body)
    except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
        reason = getattr(exc, "reason", exc)
        raise ApiError(f"网络请求失败：{reason}")


def _parse_json_response(body: bytes, context: str) -> Dict[str, Any]:
    try:
        result = json.loads(_decode_body(body))
    except ValueError:
        raise ApiError(f"{context}返回的不是 JSON：{_decode_body(body)[:300]}")
    if not isinstance(result, dict):
        raise ApiError(f"{context}返回格式不正确（不是 JSON 对象）")
    return result


def _check_capcut_business(result: Dict[str, Any], endpoint: str) -> Dict[str, Any]:
    code = result.get("code")
    if isinstance(code, (int, float)) and int(code) not in (0, 200):
        message = result.get("message") or result.get("msg") or json.dumps(result, ensure_ascii=False)
        raise ApiError(f"剪映小助手 {endpoint} 失败（code={code}）：{message}", code=int(code))
    return result


def capcut_call(
    endpoint: str,
    payload: Dict[str, Any],
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """调用剪映小助手 POST JSON 接口。"""
    if not endpoint or "/" in endpoint:
        raise ValueError(f"非法接口名：{endpoint}")
    url = f"{CAPCUT_BASE}/{endpoint}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    status, _headers, response_body = _request(
        url,
        method="POST",
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        timeout=timeout,
    )
    result = _parse_json_response(response_body, f"剪映小助手 {endpoint}")
    _check_capcut_business(result, endpoint)
    return result


def capcut_upload(file_path: str, api_key: str, timeout: float = 600.0) -> Dict[str, Any]:
    """通过 upload_file 上传本地文件，返回 url / cost 等字段。"""
    if not os.path.isfile(file_path):
        raise ApiError(f"找不到要上传的文件：{file_path}")
    size = os.path.getsize(file_path)
    if size <= 0:
        raise ApiError(f"文件为空，无法上传：{file_path}")

    boundary = "----booklistvideo" + uuid.uuid4().hex
    filename = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(file_path)) or "file.bin"
    mime = mimetypes.guess_type(file_path)[0] or "application/octet-stream"

    chunks: List[bytes] = []
    chunks.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="apiKey"\r\n\r\n'
            f"{api_key}\r\n"
        ).encode("utf-8")
    )
    chunks.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
    )
    with open(file_path, "rb") as handle:
        chunks.append(handle.read())
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)

    status, _headers, response_body = _request(
        f"{CAPCUT_BASE}/upload_file",
        method="POST",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
        timeout=timeout,
    )
    result = _parse_json_response(response_body, "upload_file")
    _check_capcut_business(result, "upload_file")
    url = result.get("url")
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        raise ApiError("upload_file 没有返回可用的文件 URL")
    return result


def _ai_request(
    path: str,
    api_key: str,
    payload: Dict[str, Any],
    timeout: float,
) -> Tuple[Dict[str, str], bytes]:
    url = f"{AI_BASE}{path}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    status, headers, response_body = _request(
        url,
        method="POST",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        timeout=timeout,
    )
    return headers, response_body


def _check_ai_error(result: Dict[str, Any]) -> Dict[str, Any]:
    error = result.get("error")
    if error:
        if isinstance(error, dict):
            message = error.get("message") or error.get("type") or json.dumps(error, ensure_ascii=False)
            error_type = error.get("type")
            code = error.get("code")
            suffix = f"（{error_type}）" if error_type else ""
            raise ApiError(f"生成网关失败{suffix}：{message}", code=code if isinstance(code, int) else None)
        raise ApiError(f"生成网关失败：{error}")
    return result


def ai_json(
    path: str,
    api_key: str,
    payload: Dict[str, Any],
    timeout: float = 300.0,
) -> Dict[str, Any]:
    _headers, response_body = _ai_request(path, api_key, payload, timeout)
    result = _parse_json_response(response_body, f"生成网关 {path}")
    return _check_ai_error(result)


def ai_binary(
    path: str,
    api_key: str,
    payload: Dict[str, Any],
    timeout: float = 180.0,
) -> bytes:
    _headers, response_body = _ai_request(path, api_key, payload, timeout)
    # 成功时是音频二进制；失败时会是 JSON 错误体。
    if response_body[:1] in (b"{", b"["):
        try:
            result = json.loads(_decode_body(response_body))
        except ValueError:
            result = None
        if isinstance(result, dict):
            _check_ai_error(result)
        raise ApiError(f"生成网关 {path} 返回了非音频内容")
    return response_body


def retry_call(func, attempts: int = 3, base_delay: float = 2.0, label: str = "接口调用"):
    """对可重试错误做指数退避；不可重试错误直接抛出。"""
    last_error: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except ApiError as exc:
            last_error = exc
            if not exc.retryable() or attempt >= attempts:
                raise
            delay = base_delay * (2 ** (attempt - 1))
            eprint(f"{label} 第 {attempt} 次失败：{exc}；{delay:.1f} 秒后重试……")
            time.sleep(delay)
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            last_error = exc
            if attempt >= attempts:
                raise ApiError(f"{label}失败：{exc}")
            delay = base_delay * (2 ** (attempt - 1))
            eprint(f"{label} 第 {attempt} 次网络失败：{exc}；{delay:.1f} 秒后重试……")
            time.sleep(delay)
    raise ApiError(f"{label}失败：{last_error}")


# ---------------------------------------------------------------------------
# 生成网关：文案 / 图像 / 语音
# ---------------------------------------------------------------------------


def chat(
    api_key: str,
    messages: Sequence[Dict[str, str]],
    temperature: float = 0.7,
    max_tokens: int = 2048,
    timeout: float = 300.0,
) -> Tuple[str, Dict[str, int]]:
    payload = {
        "model": DEFAULT_LLM_MODEL,
        "messages": list(messages),
        "stream": False,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    result = ai_json("/chat/completions", api_key, payload, timeout=timeout)
    choices = result.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ApiError("文案生成接口没有返回 choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise ApiError("文案生成接口没有返回正文")
    usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
    tokens = {
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "total_tokens": int(usage.get("total_tokens") or 0),
    }
    return content, tokens


def merge_usage(target: Dict[str, int], usage: Dict[str, int]) -> None:
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        target[key] = int(target.get(key, 0)) + int(usage.get(key, 0))


def llm_cost(prompt_tokens: int, completion_tokens: int) -> float:
    return (
        prompt_tokens / 1_000_000.0 * LLM_INPUT_PRICE_PER_MILLION
        + completion_tokens / 1_000_000.0 * LLM_OUTPUT_PRICE_PER_MILLION
    )


def image_tier(size: str) -> str:
    try:
        width, height = parse_size(size)
    except ValueError:
        return "1K"
    longest = max(width, height)
    if longest >= 4096:
        return "4K"
    if longest >= 2048:
        return "2K"
    return "1K"


def image_unit_price(model: str, size: str = "1440x1080") -> Optional[float]:
    price = IMAGE_PRICES.get(model)
    if isinstance(price, (int, float)):
        return float(price)
    if isinstance(price, dict):
        return float(price.get(image_tier(size), price.get("1K", 0.0)))
    return None


def image_cost(model: str, count: int, size: str = "1440x1080") -> Optional[float]:
    unit = image_unit_price(model, size)
    if unit is None:
        return None
    return unit * count


def tts_cost(model: str, chars: int) -> Optional[float]:
    price = TTS_PRICES.get(model)
    if price is None:
        return None
    return chars / 10_000.0 * price


def default_voice_for_model(model: str) -> Optional[str]:
    if model == "seed-tts-2.0":
        return DEFAULT_VOICE
    if model == "qwen3-tts-flash":
        return "Cherry"
    return None


def validate_tts_voice(model: str, voice: str) -> Optional[str]:
    """返回错误说明；没有问题时返回 None。"""
    if model not in TTS_PRICES:
        return f"不支持的合成模型：{model}；可选：{' / '.join(TTS_PRICES)}"
    if model == "seed-tts-2.0":
        if not voice.endswith("_uranus_bigtts"):
            return (
                "seed-tts-2.0 只能配豆包 2.0 音色（ID 以 _uranus_bigtts 结尾）；"
                f"收到 {voice}。可改用其它模型或换豆包音色。"
            )
    elif model == "seed-icl-2.0":
        if voice.endswith("_uranus_bigtts"):
            return (
                "seed-icl-2.0 用于豆包复刻音色（S_… 或自定义代号），不能配预置音色；"
                "预置音色请用 seed-tts-2.0。"
            )
    elif model == "qwen3-tts-flash":
        if voice.endswith("_uranus_bigtts") or voice.startswith("cosyvoice-"):
            return "qwen3-tts-flash 只能配千问内置音色（如 Cherry / Serena / Ethan / Chelsie）。"
    elif model in ("cosyvoice-v3.5-plus", "cosyvoice-v3.5-flash"):
        prefix = model + "-"
        if not voice.startswith(prefix):
            return (
                f"{model} 没有系统音色，只能配本模型复刻/设计的音色（ID 以 {prefix} 开头）；"
                f"收到 {voice}。请先用声音复刻创建音色。"
            )
    return None


def text_to_speech(
    api_key: str,
    text: str,
    model: str = DEFAULT_TTS_MODEL,
    voice: str = DEFAULT_VOICE,
    speed: float = DEFAULT_SPEED,
    response_format: str = "mp3",
    timeout: float = 180.0,
) -> bytes:
    payload = {
        "model": model,
        "input": text,
        "voice": voice,
        "response_format": response_format,
    }
    if model != "qwen3-tts-flash" and speed:
        payload["speed"] = max(0.5, min(2.0, float(speed)))
    data = ai_binary("/audio/speech", api_key, payload, timeout=timeout)
    if not data:
        raise ApiError("语音合成返回了空音频；请检查音色与模型是否配套")
    return data


def generate_image(
    api_key: str,
    prompt: str,
    model: str = DEFAULT_IMAGE_MODEL,
    size: str = "1440x1080",
    timeout: float = 600.0,
) -> str:
    payload: Dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "n": 1,
    }
    if model.startswith("gemini-"):
        width, height = parse_size(size)
        if abs(width / height - 4 / 3) < 0.01:
            payload["aspect_ratio"] = "4:3"
        elif width > height:
            payload["aspect_ratio"] = "16:9"
        elif height > width:
            payload["aspect_ratio"] = "9:16"
        else:
            payload["aspect_ratio"] = "1:1"
    result = ai_json("/images/generations", api_key, payload, timeout=timeout)
    data = result.get("data")
    if not isinstance(data, list) or not data:
        raise ApiError("图像生成接口没有返回图片数据")
    url = data[0].get("url") if isinstance(data[0], dict) else None
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        raise ApiError("图像生成接口没有返回可用的图片 URL")
    return url


# ---------------------------------------------------------------------------
# 下载与图片尺寸探测
# ---------------------------------------------------------------------------


def download_bytes(url: str, timeout: float = 120.0) -> Tuple[bytes, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ApiError(f"不允许下载的地址：{url}")
    status, headers, body = _request(url, method="GET", timeout=timeout)
    content_type = ""
    for key, value in headers.items():
        if key.lower() == "content-type":
            content_type = value
            break
    if not body:
        raise ApiError(f"下载到空文件：{url}")
    return body, content_type


def detect_image_extension(data: bytes, content_type: str = "") -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8"):
        return ".jpg"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    lowered = (content_type or "").lower()
    if "png" in lowered:
        return ".png"
    if "jpeg" in lowered or "jpg" in lowered:
        return ".jpg"
    if "webp" in lowered:
        return ".webp"
    return ".png"


def probe_image_size_bytes(data: bytes) -> Optional[Tuple[int, int]]:
    """从图片字节头解析宽高，支持 PNG / JPEG / GIF / WEBP。"""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return int(width), int(height)

    if data.startswith(b"\xff\xd8"):
        index = 2
        length = len(data)
        while index + 9 < length:
            if data[index] != 0xFF:
                index += 1
                continue
            marker = data[index + 1]
            index += 2
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                continue
            if index + 2 > length:
                break
            segment_length = struct.unpack(">H", data[index : index + 2])[0]
            if segment_length < 2:
                break
            if marker in (
                0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
            ) and index + 7 <= length:
                height, width = struct.unpack(">HH", data[index + 3 : index + 7])
                return int(width), int(height)
            index += segment_length
        return None

    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        chunk = data[12:16]
        if chunk == b"VP8X":
            width = int.from_bytes(data[24:27], "little") + 1
            height = int.from_bytes(data[27:30], "little") + 1
            return width, height
        if chunk == b"VP8 " and len(data) >= 30:
            start = 20
            if data[start : start + 3] == b"\x9d\x01\x2a":
                width = int.from_bytes(data[start + 3 : start + 5], "little") & 0x3FFF
                height = int.from_bytes(data[start + 5 : start + 7], "little") & 0x3FFF
                return width, height
        if chunk == b"VP8L" and len(data) >= 25:
            bits = int.from_bytes(data[21:25], "little")
            width = (bits & 0x3FFF) + 1
            height = ((bits >> 14) & 0x3FFF) + 1
            return width, height
        return None

    if (data.startswith(b"GIF87a") or data.startswith(b"GIF89a")) and len(data) >= 10:
        width, height = struct.unpack("<HH", data[6:10])
        return int(width), int(height)

    return None


def probe_image_size(path: str) -> Optional[Tuple[int, int]]:
    try:
        with open(path, "rb") as handle:
            return probe_image_size_bytes(handle.read())
    except OSError:
        return None


def estimate_audio_duration_us(text: str, speed: float = DEFAULT_SPEED) -> int:
    """在拿不到精确时长时的兜底估算：中文口播约 4.5 字/秒。"""
    chars = max(1, len(re.sub(r"\s+", "", text or "")))
    seconds = chars / max(1.5, 4.5 * max(0.5, min(2.0, speed)))
    return int(max(1.0, seconds) * 1_000_000)


# ---------------------------------------------------------------------------
# 文案清洗、分句与板块标签
# ---------------------------------------------------------------------------

_SPLIT_PUNCT = "。！？!?；;，,、"
_LEADING_PUNCT_RE = re.compile(r"^[，,、；;：:。.!?！？\s]+")
_MARKDOWN_FENCE_RE = re.compile(r"```[a-zA-Z0-9_-]*\n?|```")
_BULLET_RE = re.compile(r"^\s*(?:[0-9]+[.、)]|[-*•·])\s*")


def normalize_generated_text(text: str) -> str:
    text = (text or "").replace("﻿", "").replace("\r\n", "\n").replace("\r", "\n")
    text = _MARKDOWN_FENCE_RE.sub("", text)
    lines = [line.rstrip() for line in text.split("\n")]
    # 压缩连续空行
    compact: List[str] = []
    for line in lines:
        if not line.strip() and (not compact or not compact[-1].strip()):
            continue
        compact.append(line)
    return "\n".join(compact).strip()


def ensure_quote_intro(text: str, book: str) -> str:
    text = normalize_generated_text(text)
    intro = f"今天要分享的是：《{book}》"
    if not text:
        return intro
    head = text[:40].replace(" ", "")
    if "今天要分享的是" in head:
        return text
    return intro + "\n" + text


def _wrap_piece(piece: str, max_len: int) -> List[str]:
    """把一段过长文字切成不超过 max_len 的块，优先在标点后断开。"""
    remaining = piece.strip()
    chunks: List[str] = []
    while len(remaining) > max_len:
        window = remaining[: max_len + 1]
        cut = -1
        for index, char in enumerate(window):
            if char in "，,、；;":
                cut = index + 1
        if cut < max(4, max_len // 3):
            cut = max_len
        chunk = remaining[:cut].strip()
        if chunk:
            chunks.append(chunk)
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def _merge_short(items: List[str], min_len: int) -> List[str]:
    merged: List[str] = []
    for item in items:
        item = item.strip()
        if not item:
            continue
        if merged and (len(item) < min_len or len(merged[-1]) < min_len):
            merged[-1] = merged[-1] + item
        else:
            merged.append(item)
    return merged


def _split_line(line: str) -> List[str]:
    pieces: List[str] = []
    buffer: List[str] = []
    for char in line:
        buffer.append(char)
        if char in _SPLIT_PUNCT:
            piece = "".join(buffer).strip()
            buffer.clear()
            if piece:
                pieces.append(piece)
    tail = "".join(buffer).strip()
    if tail:
        pieces.append(tail)
    return pieces


def split_script(
    text: str,
    max_len: int = 25,
    min_len: int = 6,
) -> List[str]:
    """按中文标点分句，保证不丢字。

    原始工作流的分割代码会丢弃少于 6 个字的片段；这里改成与同一行内的
    相邻片段合并，超长片段再按标点/长度硬切，避免口播内容缺失。
    显式换行会被保留为独立句子（金句提示词就是一句一行）。
    """
    text = normalize_generated_text(text)
    if not text:
        return []

    result: List[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        pieces = _split_line(line)

        cleaned: List[str] = []
        for piece in pieces:
            piece = _LEADING_PUNCT_RE.sub("", piece.strip())
            if piece:
                cleaned.append(piece)

        merged = _merge_short(cleaned, min_len)

        wrapped: List[str] = []
        for piece in merged:
            wrapped.extend(_wrap_piece(piece, max_len))

        # 切分后可能再次出现短块，再合并一次（仍然只在本行内）
        wrapped = _merge_short(wrapped, min_len)
        result.extend(wrapped)

    # 去掉只剩标点的块（不会发生，但兜底）
    result = [item for item in result if re.search(r"[\w一-鿿]", item)]
    return result


def parse_section_labels(raw: str) -> List[str]:
    """从模型输出中解析 4 个板块标签，尽量容错。"""
    text = normalize_generated_text(raw)
    if not text:
        return []

    # 优先尝试 JSON 数组
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end > start:
        candidate = text[start : end + 1]
        try:
            value = json.loads(candidate)
            if isinstance(value, list):
                labels = [str(item) for item in value]
                return _clean_labels(labels)
        except ValueError:
            pass

    labels: List[str] = []
    for line in text.split("\n"):
        line = line.strip()
        line = _BULLET_RE.sub("", line)
        line = line.strip("`'\"“”‘’《》【】[]()（） ")
        if not line:
            continue
        # 去掉 “1. 开篇” 这类残留
        line = re.sub(r"^[0-9]+[.、)]\s*", "", line)
        if line:
            labels.append(line)
    return _clean_labels(labels)


def _clean_labels(labels: Iterable[str]) -> List[str]:
    cleaned: List[str] = []
    for label in labels:
        label = re.sub(r"\s+", "", str(label))
        label = re.sub(r"[，,。.!?！？；;：:、“”‘’\"'《》【】()（）\[\]]", "", label)
        label = label.strip()
        if label:
            cleaned.append(label[:6])
    return cleaned


def finalize_sections(labels: Sequence[str]) -> List[str]:
    result = list(labels[:4])
    while len(result) < 4:
        result.append(SECTION_FALLBACK[len(result)])
    return result


def extract_json_array(text: str) -> List[Any]:
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end <= start:
        raise ValueError("没有找到 JSON 数组")
    value = json.loads(text[start : end + 1])
    if not isinstance(value, list):
        raise ValueError("JSON 不是数组")
    return value


# ---------------------------------------------------------------------------
# CLI 公共部分
# ---------------------------------------------------------------------------


def get_api_key(argument_value: Optional[str], required: bool = True) -> Optional[str]:
    key = (argument_value or os.environ.get("JCAIGC_API_KEY") or "").strip()
    if not key:
        if required:
            raise SystemExit(
                "需要 --api-key 或环境变量 JCAIGC_API_KEY（在 https://jcaigc.cn 获取）。\n"
                "文案、图像、语音合成与素材上传都会使用这把密钥，请先向用户确认。"
            )
        return None
    if not re.match(r"^[0-9a-fA-F-]{32,40}$", key):
        eprint("提示：apiKey 看起来不是标准 UUID，服务端可能会拒绝。")
    return key


def stage_gate(dry_run: bool, yes: bool, title: str, lines: Sequence[str]) -> bool:
    """打印计费计划并判断是否继续。

    返回 True 表示继续执行；False 表示只做预估后退出。
    """
    eprint("")
    eprint(f"== {title} ==")
    for line in lines:
        eprint(line)
    eprint("")
    if dry_run:
        eprint("已按 --dry-run 停止，未产生生成费用。")
        return False
    if not yes:
        raise SystemExit(
            "这是计费步骤，请先向用户确认上面的预估费用，确认后追加 --yes 再运行；"
            "如果只是想看预估，请加 --dry-run。"
        )
    return True


def workdir_arg(value: Optional[str], book: str) -> str:
    return os.path.abspath(value) if value else default_workdir(book)


def load_required_json(path: str, hint: str) -> Dict[str, Any]:
    value = read_json(path)
    if not value:
        raise SystemExit(f"找不到或无法读取 {path}。\n{hint}")
    return value


def stage_fingerprint(payload: Dict[str, Any]) -> str:
    return sha256_text(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def iter_items_with_indices(items: Sequence[Dict[str, Any]]) -> Iterable[Tuple[int, Dict[str, Any]]]:
    for index, item in enumerate(items):
        if item is None:
            yield index, {}
        else:
            yield index, item


def drop_warnings(state: Dict[str, Any], prefixes: Sequence[str]) -> None:
    """某个条目重试成功后，清掉它旧的失败警告，避免汇总里一直挂着历史错误。"""
    warnings = state.get("warnings") or []
    state["warnings"] = [
        warning
        for warning in warnings
        if not any(str(warning).startswith(prefix) for prefix in prefixes)
    ]
