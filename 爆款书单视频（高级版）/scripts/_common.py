#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""爆款书单视频（高级版）技能共享工具。

只依赖 Python 标准库，封装：

- 剪映小助手（CapCut Mate）接口：https://capcut-mate.jcaigc.cn
- 简创 AIGC 生成网关：https://api.jcaigc.cn/v1
- 工作流里的「剪映小助手数据生成器」接口（audio_timelines / imgs_infos /
  audio_infos / caption_infos / video_infos / effect_infos / keyframes_infos /
  str_to_list / get_url）
- 文案解析、时间线切分、成本估算与 JSON 读写

原始扣子工作流：SUTUI_ShuDan_video_566（一键生成书单类视频【高级版】）
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import socket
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
DEFAULT_SPEED = 1.0

CANVAS_WIDTH = 1920
CANVAS_HEIGHT = 1080

# 工作流固定素材（2026-11 实测仍可访问）
DEFAULT_BGM_URL = "https://video-translate-web.oss-cn-beijing.aliyuncs.com/image/shudanbg.MP3"
DEFAULT_BG_VIDEO_URL = (
    "https://video-translate-web.oss-cn-beijing.aliyuncs.com/image/4%E6%9C%8827%E6%97%A5.mp4"
)
SFX_FATIAO_URL = "https://video-translate-web.oss-cn-beijing.aliyuncs.com/image/fatiao.mp3"
SFX_FANSHU_URL = "https://video-translate-web.oss-cn-beijing.aliyuncs.com/image/fanshu.mp3"
SFX_SHUIDI_URL = "https://video-translate-web.oss-cn-beijing.aliyuncs.com/image/shuidi.MP3"
INTRO_TEXT = "今天要分享的是。"

# 工作流「图片位置坐标」与「8 张图片关键帧移动参数」节点
COVER_POSITIONS = [-2800, -2100, -1400, -700, 0, 700, 1400, 2100]
COVER_MOVES = [
    "-2800|0|-2800",
    "-2100|700|-2100",
    "-1400|1400|-1400",
    "-700|2100|-700",
    "0|2800|0",
    "700|3500|700",
    "1400|4200|1400",
    "2100|4900|2100",
]

EFFECT_SPARKLE = "金粉闪闪"
EFFECT_RIPPLE = "水波纹"
FONT_BODY = "励字志向黑简 特粗"
FONT_TITLE = "青鸟华光标题黑"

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


# ---------------------------------------------------------------------------
# 基础输出与文件工具
# ---------------------------------------------------------------------------


def eprint(*args: Any) -> None:
    """把提示信息写到 stderr，避免污染 stdout 的 JSON。"""
    print(*args, file=sys.stderr)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def is_older_than(iso_text: Any, days: float = 6.0) -> bool:
    """判断 ISO 时间是否超过给定天数；无法解析时按「太旧」处理。"""
    if not isinstance(iso_text, str):
        return True
    try:
        value = datetime.fromisoformat(iso_text.replace("Z", "+00:00"))
    except ValueError:
        return True
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - value).total_seconds() > days * 86400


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
    """原子写 JSON，避免中断时写坏文件。"""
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
    return cleaned[:48] or "shudan_advanced"


def default_workdir(book: str) -> str:
    return os.path.join(os.getcwd(), "shudan_advanced_output", book_slug(book))


def format_money(value: float) -> str:
    if value >= 0.1:
        return f"{value:.2f} 元"
    return f"{value:.4f} 元"


def format_duration(us: int) -> str:
    return f"{us / 1_000_000:.1f} 秒"


def parse_size(size: str) -> Tuple[int, int]:
    match = re.search(r"(\d+)\s*[x×]\s*(\d+)", size or "", re.IGNORECASE)
    if not match:
        raise ValueError(f"尺寸格式不正确：{size}，应类似 1080x1620")
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        raise ValueError(f"尺寸必须为正数：{size}")
    return width, height


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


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


USER_AGENT = (
    "ShudanAdvancedSkill/1.0 (CapCut Mate; +https://github.com/Hommy-master/capcut-mate)"
)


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
        message = result.get("message") or result.get("msg") or json.dumps(
            result, ensure_ascii=False
        )
        raise ApiError(
            f"剪映小助手 {endpoint} 失败（code={code}）：{message}", code=int(code)
        )
    return result


def capcut_call(
    endpoint: str,
    payload: Dict[str, Any],
    timeout: float = 120.0,
) -> Dict[str, Any]:
    """调用剪映小助手 POST JSON 接口。"""
    if not endpoint or "/" in endpoint:
        raise ValueError(f"非法接口名：{endpoint}")
    url = f"{CAPCUT_BASE}/{endpoint}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    _status, _headers, response_body = _request(
        url,
        method="POST",
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        timeout=timeout,
    )
    result = _parse_json_response(response_body, f"剪映小助手 {endpoint}")
    _check_capcut_business(result, endpoint)
    return result


def capcut_get_draft(draft_id: str, timeout: float = 60.0) -> Dict[str, Any]:
    query = urllib.parse.urlencode({"draft_id": draft_id})
    url = f"{CAPCUT_BASE}/get_draft?{query}"
    _status, _headers, body = _request(url, method="GET", timeout=timeout)
    result = _parse_json_response(body, "get_draft")
    return _check_capcut_business(result, "get_draft")


def capcut_upload(file_path: str, api_key: str, timeout: float = 600.0) -> Dict[str, Any]:
    """通过 upload_file 上传本地文件，返回 url / cost 等字段。"""
    if not os.path.isfile(file_path):
        raise ApiError(f"找不到要上传的文件：{file_path}")
    size = os.path.getsize(file_path)
    if size <= 0:
        raise ApiError(f"文件为空，无法上传：{file_path}")

    boundary = "----shudanadvanced" + uuid.uuid4().hex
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

    _status, _headers, response_body = _request(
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
    _status, headers, response_body = _request(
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
            message = (
                error.get("message")
                or error.get("type")
                or json.dumps(error, ensure_ascii=False)
            )
            error_type = error.get("type")
            code = error.get("code")
            suffix = f"（{error_type}）" if error_type else ""
            raise ApiError(
                f"生成网关失败{suffix}：{message}",
                code=code if isinstance(code, int) else None,
            )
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
# 工作流「数据生成器」接口（原样映射到剪映小助手）
# ---------------------------------------------------------------------------


def audio_timelines(links: Sequence[str], timeout: float = 300.0) -> Dict[str, Any]:
    return capcut_call("audio_timelines", {"links": list(links)}, timeout=timeout)


def imgs_infos(
    imgs: Sequence[str],
    timelines: Sequence[Dict[str, int]],
    height: Optional[int] = None,
    width: Optional[int] = None,
    in_animation: Optional[str] = None,
    in_animation_duration: Optional[int] = None,
) -> str:
    payload: Dict[str, Any] = {"imgs": list(imgs), "timelines": list(timelines)}
    if height is not None:
        payload["height"] = height
    if width is not None:
        payload["width"] = width
    if in_animation:
        payload["in_animation"] = in_animation
    if in_animation_duration is not None:
        payload["in_animation_duration"] = int(in_animation_duration)
    return capcut_call("imgs_infos", payload)["infos"]


def audio_infos(
    mp3_urls: Sequence[str],
    timelines: Sequence[Dict[str, int]],
    volume: Optional[float] = None,
    audio_effect: Optional[str] = None,
) -> str:
    payload: Dict[str, Any] = {"mp3_urls": list(mp3_urls), "timelines": list(timelines)}
    if volume is not None:
        payload["volume"] = volume
    if audio_effect:
        payload["audio_effect"] = audio_effect
    return capcut_call("audio_infos", payload)["infos"]


def caption_infos(texts: Sequence[str], timelines: Sequence[Dict[str, int]]) -> str:
    return capcut_call(
        "caption_infos", {"texts": list(texts), "timelines": list(timelines)}
    )["infos"]


def video_infos(
    video_urls: Sequence[str],
    timelines: Sequence[Dict[str, int]],
    width: Optional[int] = None,
    height: Optional[int] = None,
    volume: Optional[float] = None,
) -> str:
    payload: Dict[str, Any] = {
        "video_urls": list(video_urls),
        "timelines": list(timelines),
    }
    if width is not None:
        payload["width"] = width
    if height is not None:
        payload["height"] = height
    if volume is not None:
        payload["volume"] = volume
    return capcut_call("video_infos", payload)["infos"]


def effect_infos(effects: Sequence[str], timelines: Sequence[Dict[str, int]]) -> str:
    return capcut_call(
        "effect_infos", {"effects": list(effects), "timelines": list(timelines)}
    )["infos"]


def keyframes_infos(
    ctype: str,
    offsets: str,
    values: str,
    segment_infos: Sequence[Dict[str, Any]],
    width: Optional[int] = None,
    height: Optional[int] = None,
) -> str:
    payload: Dict[str, Any] = {
        "ctype": ctype,
        "offsets": str(offsets),
        "values": str(values),
        "segment_infos": list(segment_infos),
    }
    if width is not None:
        payload["width"] = width
    if height is not None:
        payload["height"] = height
    return capcut_call("keyframes_infos", payload)["keyframes_infos"]


def str_to_list(obj: str) -> List[str]:
    try:
        return list(capcut_call("str_to_list", {"obj": obj})["infos"])
    except ApiError as exc:
        # 这个接口只是把字符串包成单元素列表；失败时本地兜底，不阻断组装。
        eprint(f"警告：str_to_list 调用失败，按单元素列表处理：{exc}")
        return [obj]


def get_url(output: str) -> str:
    """工作流 196393 节点的 get_url：当前服务端原样返回输入内容。"""
    result = capcut_call("get_url", {"output": output})
    value = result.get("output")
    return value if isinstance(value, str) else output


# ---------------------------------------------------------------------------
# 生成网关：文案 / 图像 / 语音
# ---------------------------------------------------------------------------


def chat(
    api_key: str,
    messages: Sequence[Dict[str, str]],
    temperature: float = 0.8,
    max_tokens: int = 4096,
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


def image_unit_price(model: str, size: str = "1080x1620") -> Optional[float]:
    price = IMAGE_PRICES.get(model)
    if isinstance(price, (int, float)):
        return float(price)
    if isinstance(price, dict):
        return float(price.get(image_tier(size), price.get("1K", 0.0)))
    return None


def image_cost(model: str, count: int, size: str = "1080x1620") -> Optional[float]:
    unit = image_unit_price(model, size)
    if unit is None:
        return None
    return unit * count


def tts_cost(model: str, chars: int) -> Optional[float]:
    price = TTS_PRICES.get(model)
    if price is None:
        return None
    return chars / 10_000.0 * price


def upload_cost(size_bytes: int) -> float:
    return max(0.002, size_bytes / 1_048_576.0 * 0.005)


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
    payload: Dict[str, Any] = {
        "model": model,
        "input": text,
        "voice": voice,
        "response_format": response_format,
    }
    if model != "qwen3-tts-flash" and speed:
        payload["speed"] = clamp(float(speed), 0.5, 2.0)
    data = ai_binary("/audio/speech", api_key, payload, timeout=timeout)
    if not data:
        raise ApiError("语音合成返回了空音频；请检查音色与模型是否配套")
    return data


def aspect_ratio_for_size(size: str) -> str:
    width, height = parse_size(size)
    ratio = width / height
    for name, value in (
        ("2:3", 2 / 3),
        ("3:4", 3 / 4),
        ("9:16", 9 / 16),
        ("1:1", 1.0),
        ("4:3", 4 / 3),
        ("3:2", 3 / 2),
        ("16:9", 16 / 9),
    ):
        if abs(ratio - value) < 0.02:
            return name
    return "1:1"


def generate_image(
    api_key: str,
    prompt: str,
    model: str = DEFAULT_IMAGE_MODEL,
    size: str = "1080x1620",
    timeout: float = 600.0,
) -> str:
    payload: Dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "n": 1,
    }
    if model.startswith("gemini-"):
        payload["aspect_ratio"] = aspect_ratio_for_size(size)
    result = ai_json("/images/generations", api_key, payload, timeout=timeout)
    data = result.get("data")
    if not isinstance(data, list) or not data:
        raise ApiError("图像生成接口没有返回图片数据")
    url = data[0].get("url") if isinstance(data[0], dict) else None
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        raise ApiError("图像生成接口没有返回可用的图片 URL")
    return url


# ---------------------------------------------------------------------------
# 导出
# ---------------------------------------------------------------------------


def gen_video(draft_url: str, api_key: str, timeout: float = 120.0) -> Dict[str, Any]:
    return capcut_call(
        "gen_video", {"draft_url": draft_url, "apiKey": api_key}, timeout=timeout
    )


def gen_video_status(draft_url: str, timeout: float = 60.0) -> Dict[str, Any]:
    return capcut_call("gen_video_status", {"draft_url": draft_url}, timeout=timeout)


def poll_gen_video(
    draft_url: str,
    timeout: float = 600.0,
    interval: float = 4.0,
) -> Dict[str, Any]:
    """轮询导出任务，返回 completed 的结果；失败或超时抛 ApiError。"""
    deadline = time.time() + timeout
    last_progress = -1
    while time.time() < deadline:
        result = gen_video_status(draft_url)
        status = str(result.get("status") or "").lower()
        progress = int(result.get("progress") or 0)
        if status == "completed":
            return result
        if status == "failed":
            message = result.get("error_message") or "导出失败"
            raise ApiError(f"导出失败：{message}")
        if progress != last_progress:
            eprint(f"导出中：{status or 'pending'} {progress}%")
            last_progress = progress
        time.sleep(interval)
    raise ApiError(f"导出超时（>{int(timeout)} 秒）；可稍后用同一 draft_url 继续查询。")


# ---------------------------------------------------------------------------
# 文案解析与清洗
# ---------------------------------------------------------------------------

_SPLIT_PUNCT = "。！？!?；;，,、"
_TERMINAL_PUNCT = "。！？!?；;，,、：:“”\"'‘’ "
_BULLET_RE = re.compile(r"^\s*(?:[0-9]+[.、)]|[-*•·])\s*")
_MARKDOWN_FENCE_RE = re.compile(r"```[a-zA-Z0-9_-]*\n?|```")
_BOOK_RE = re.compile(r"《([^》]+)》\s*(.*)")
_PUNCT_ONLY_RE = re.compile(r"^[^\w一-鿿]+$")


def normalize_generated_text(text: str) -> str:
    text = (text or "").replace("﻿", "").replace("\r\n", "\n").replace("\r", "\n")
    text = _MARKDOWN_FENCE_RE.sub("", text)
    lines = [line.rstrip() for line in text.split("\n")]
    compact: List[str] = []
    for line in lines:
        if not line.strip() and (not compact or not compact[-1].strip()):
            continue
        compact.append(line)
    return "\n".join(compact).strip()


def extract_json_array(text: str) -> List[Any]:
    """从模型输出里提取 JSON 数组；失败时返回空列表。"""
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end <= start:
        return []
    try:
        value = json.loads(text[start : end + 1])
    except ValueError:
        return []
    return value if isinstance(value, list) else []


def strip_line(line: str) -> str:
    line = _BULLET_RE.sub("", line.strip())
    line = line.strip().strip("`'\"“”‘’《》【】[]()（） ")
    line = re.sub(r"\s+", "", line)
    return line.strip(_TERMINAL_PUNCT)


def parse_books(raw: str, count: int = 8) -> List[Dict[str, str]]:
    """解析 LLM 返回的书名列表，支持 JSON、每行《书名》作者等格式。"""
    text = normalize_generated_text(raw)
    books: List[Dict[str, str]] = []

    json_items = extract_json_array(text)
    if json_items:
        for item in json_items:
            if isinstance(item, dict):
                title = str(item.get("title") or item.get("book_name") or "").strip()
                author = str(item.get("author") or item.get("author_name") or "").strip()
            else:
                title, author = _parse_book_line(str(item))
            if title:
                books.append({"title": title, "author": author})
            if len(books) >= count:
                return books
        # JSON 数组解析成功时不再用整行文本兜底，避免把 ["..."] 当成书名
        if books:
            return books

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        title, author = _parse_book_line(line)
        if title:
            books.append({"title": title, "author": author})
        if len(books) >= count:
            break
    return books


def _parse_book_line(line: str) -> Tuple[str, str]:
    line = _BULLET_RE.sub("", line.strip()).strip("`'\"“”‘’ ")
    match = _BOOK_RE.search(line)
    if match:
        title = match.group(1).strip()
        author = match.group(2).strip(" -—|，,、:：")
        return title, author
    if "|" in line:
        left, right = line.split("|", 1)
        return left.strip().strip("《》"), right.strip()
    return line.strip("《》 "), ""


def ensure_selected_book(
    books: List[Dict[str, str]],
    title: str,
    author: str,
    count: int,
    selected_index: int,
    fallback: Sequence[Tuple[str, str]],
) -> List[Dict[str, str]]:
    """保证用户书名固定在 selected_index，并补齐到 count 本、去重。"""

    def norm(value: str) -> str:
        return re.sub(r"[\s《》，,。.!?！？:：]", "", value or "")

    target = norm(title)
    result: List[Dict[str, str]] = []
    seen = {target}

    for item in books:
        item_title = str(item.get("title") or "").strip()
        if not item_title:
            continue
        key = norm(item_title)
        if key in seen:
            continue
        seen.add(key)
        result.append(
            {"title": item_title, "author": str(item.get("author") or "").strip()}
        )

    def fill(limit: int) -> None:
        for fallback_title, fallback_author in fallback:
            if len(result) >= limit:
                return
            key = norm(fallback_title)
            if key in seen:
                continue
            seen.add(key)
            result.append({"title": fallback_title, "author": fallback_author})

    # 先补足选中书之前的书籍，保证它真的落在 selected_index
    fill(selected_index)
    selected = {"title": title, "author": author or ""}
    result.insert(min(selected_index, len(result)), selected)

    fill(count)
    if len(result) > count:
        result = result[:count]
        if not any(norm(item["title"]) == target for item in result):
            result[selected_index] = selected
    return result


def normalize_quote_lines(raw: str, book: str, max_lines: int = 40) -> List[str]:
    """把金句模型输出整理成一句一行，并保证第一句是开场白。"""
    text = normalize_generated_text(raw)
    lines: List[str] = []

    for item in extract_json_array(text):
        if isinstance(item, (str, int, float)):
            cleaned = strip_line(str(item))
            if cleaned and not _PUNCT_ONLY_RE.match(cleaned):
                lines.append(cleaned)
    if not lines:
        for line in text.split("\n"):
            cleaned = strip_line(line)
            if cleaned and not _PUNCT_ONLY_RE.match(cleaned):
                lines.append(cleaned)

    intro = f"今天要分享的是：《{book}》"
    if not lines or "今天要分享的是" not in lines[0][:20]:
        lines.insert(0, intro)
    else:
        # 统一书名格式，避免模型写成《书名》以外的形式
        lines[0] = intro

    result: List[str] = []
    for index, line in enumerate(lines):
        if index == 0:
            result.append(line)
            continue
        result.extend(split_long_line(line, max_len=24))
    return result[:max_lines]


def split_long_line(line: str, max_len: int = 24) -> List[str]:
    """超长句子按标点断开，避免字幕一屏放不下；首句开场白不参与切分。"""
    if len(line) <= max_len:
        return [line]
    chunks: List[str] = []
    buffer = ""
    for char in line:
        buffer += char
        if char in _SPLIT_PUNCT and len(buffer) >= 4:
            chunks.append(buffer.strip(_TERMINAL_PUNCT))
            buffer = ""
    if buffer.strip(_TERMINAL_PUNCT):
        chunks.append(buffer.strip(_TERMINAL_PUNCT))

    result: List[str] = []
    for chunk in chunks:
        while len(chunk) > max_len:
            result.append(chunk[:max_len])
            chunk = chunk[max_len:]
        if chunk:
            result.append(chunk)
    return [item for item in result if item]


def parse_translations(raw: str, expected: int) -> List[str]:
    """解析中英互译结果，保持与原文等长；第一句按工作流置空。"""
    values = extract_json_array(raw)
    cleaned: List[str] = []
    for item in values:
        if isinstance(item, str):
            value = item.replace("\r\n", "\n").strip()
            cleaned.append(value)
        else:
            cleaned.append("")
    if not cleaned:
        # 没有 JSON 时按空行分隔的单元解析
        text = normalize_generated_text(raw)
        for block in re.split(r"\n\s*\n", text):
            block = block.strip()
            if block:
                cleaned.append(block)
    cleaned = cleaned[:expected]
    while len(cleaned) < expected:
        cleaned.append("")
    if expected:
        cleaned[0] = ""
    return cleaned


def parse_cover_urls(raw: str, count: int = 8) -> List[str]:
    urls = [
        url.rstrip("。.，,)）】]》")
        for url in re.findall(r"https?://[^\s,，;；\"'<>]+", raw or "")
    ]
    urls = [url for url in urls if url]
    if not urls:
        return []
    return [urls[index % len(urls)] for index in range(count)]


# ---------------------------------------------------------------------------
# 时间线与工作流参数
# ---------------------------------------------------------------------------


def make_timelines(
    timelines: Sequence[Dict[str, int]],
    intro_end_us: int,
) -> Dict[str, List[Dict[str, int]]]:
    """复刻工作流「时间线切割代码」节点。

    timeline1: 第一句音频
    timeline2: 第二句开始 → 最后一句结束（主封面、书名、边框）
    timeline3: 第二句开始 → +1.5 秒（翻书音效）
    timeline4: 开场白结束 → 第一句结束（封面放大、水波纹）
    """
    result: Dict[str, List[Dict[str, int]]] = {
        "timeline1": [],
        "timeline2": [],
        "timeline3": [],
        "timeline4": [],
    }
    if not timelines:
        return result

    first = {"start": int(timelines[0]["start"]), "end": int(timelines[0]["end"])}
    result["timeline1"] = [first]

    if len(timelines) > 1:
        second_start = int(timelines[1]["start"])
        last_end = int(timelines[-1]["end"])
        result["timeline2"] = [{"start": second_start, "end": last_end}]
        result["timeline3"] = [
            {"start": second_start, "end": second_start + 1_500_000}
        ]
        if intro_end_us < first["end"]:
            result["timeline4"] = [
                {"start": int(intro_end_us), "end": first["end"]}
            ]
    return result


def cover_offsets(timeline1_end_us: int, intro_end_us: int) -> str:
    """复刻工作流「8 张图片 offsets」代码节点。"""
    if timeline1_end_us <= 0:
        return "0|0|0"
    value1 = round(intro_end_us / timeline1_end_us * 100)
    value1 = int(clamp(value1, 1, 100))
    value2 = round(value1 * 0.6)
    return f"0|{value2}|{value1}"


def clamp_volume(value: float) -> float:
    """add_audios 文档范围为 0.0-2.0；工作流里有 3，这里保留原值但做上限保护。"""
    return clamp(float(value), 0.0, 3.0)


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


def iter_items_with_indices(
    items: Sequence[Dict[str, Any]],
) -> Iterable[Tuple[int, Dict[str, Any]]]:
    for index, item in enumerate(items):
        yield index, (item if isinstance(item, dict) else {})
