#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""今日语录技能共享工具。

只依赖 Python 标准库，封装：

- 剪映小助手（CapCut Mate）接口：https://capcut-mate.jcaigc.cn
- 简创 AIGC 生成网关：https://api.jcaigc.cn/v1
- 工作流里的「剪映小助手数据生成器」接口（audio_timelines /
  audio_infos / caption_infos / video_infos / effect_infos / imgs_infos /
  keyframes_infos / str_to_list / get_audio_duration）
- 文案清洗、标点拆句、字幕分段、成本估算与 JSON 读写

原始扣子工作流：JCAIGC_JinRiYuLu_98（今日语录）
"""

from __future__ import annotations

import json
import mimetypes
import os
import random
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
# 固定域名与默认值（安全边界：API 只允许这两个域名）
# ---------------------------------------------------------------------------

CAPCUT_BASE = "https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1"
AI_BASE = "https://api.jcaigc.cn/v1"

DEFAULT_LLM_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TTS_MODEL = "seed-tts-2.0"
# 原工作流用扣子内置音色；跨平台不可复用。
# 提示词要求「像在深夜与朋友促膝长谈」，这里默认豆包「深夜播客」。
DEFAULT_VOICE = "zh_male_shenyeboke_uranus_bigtts"
DEFAULT_SPEED = 1.0

CANVAS_WIDTH = 1920
CANVAS_HEIGHT = 1080

# 原工作流的背景音乐 / 背景视频是扣子临时链接（2026-11 实测 404）。
# 这里换成本仓库已验证可访问的素材：星空飘雪背景 + 安静背景音乐。
DEFAULT_BGM_URL = (
    "https://video-translate-web.oss-cn-beijing.aliyuncs.com/image/shudanbg.MP3"
)
DEFAULT_BG_VIDEO_URL = (
    "https://video-translate-web.oss-cn-beijing.aliyuncs.com/image/4%E6%9C%8827%E6%97%A5.mp4"
)

# 画面特效：原工作流固定「大雪纷飞」。
DEFAULT_EFFECT = "大雪纷飞"

# 字幕样式（原工作流 105844 代码节点 + 195958 caption_infos + 163288 add_captions）
FONT_CAPTION = "挥墨体"
FONT_BG_TEXT = "挥墨体"
CAPTION_FONT_SIZE = 16
KEYWORD_FONT_SIZE = 18
KEYWORD_COLOR = "#ff0303"
CAPTION_TEXT_COLOR = "#ffffff"
CAPTION_BORDER_COLOR = "#000000"
CAPTION_MAX_LEN = 8

# 原工作流 134481 代码节点里的 12 个随机入场动画。
CAPTION_IN_ANIMATIONS = [
    "渐显",
    "羽化向右擦开",
    "放大",
    "向上露出",
    "向下滑动",
    "向下飞入",
    "站起",
    "逐字旋转",
    "甩出",
    "右上弹入",
    "滑动上升",
    "旋入",
]
# 长句拆成两段时的对角坐标（原工作流原值）。
DIAGONAL_POSITIONS = [(-573, 523), (573, -523)]

# 背景大字（原工作流 118941 画板 + 161447 抠图 + 163142 add_images）
BG_TEXT_COLOR = "#ff0000"
BG_TEXT_ALPHA = 0.3
BG_TEXT_LOOP_ANIMATION = "漂浮"
BG_TEXT_IMAGE_ANIMATION = "Kira游动"
BG_TEXT_SCALE = 0.66

# 原工作流 add_videos alpha=0.5；音频 volume 原值为 2（0-2 表示 200%）。
# 原 BGM 已失效，换成的可用 BGM 比较响，默认 0.3 避免盖住口播；
# 想完全按原工作流跑时把 --bgm-volume/--voice-volume 都改成 2。
DEFAULT_BG_VIDEO_ALPHA = 0.5
DEFAULT_BG_VIDEO_VOLUME = 0.0
DEFAULT_BGM_VOLUME = 0.3
DEFAULT_VOICE_VOLUME = 1.0

# 成本表（来自 jcaigc 网关价目表，单位：元）
TTS_PRICES = {
    "seed-tts-2.0": 2.8,
    "seed-icl-2.0": 2.8,
    "qwen3-tts-flash": 0.8,
    "cosyvoice-v3.5-plus": 1.5,
    "cosyvoice-v3.5-flash": 0.8,
}

LLM_INPUT_PRICE_PER_MILLION = 2.25
LLM_OUTPUT_PRICE_PER_MILLION = 18.75
UPLOAD_PRICE_PER_MB = 0.005
UPLOAD_MIN_PRICE = 0.002
EXPORT_PRICE_PER_MINUTE = 0.3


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


def sha256_file(path: str) -> str:
    import hashlib

    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def topic_slug(topic: str) -> str:
    """把主题词变成安全的目录名，保留中文、字母、数字。"""
    cleaned = re.sub(r"[^\w一-鿿-]+", "_", (topic or "").strip(), flags=re.UNICODE)
    cleaned = cleaned.strip("_")
    return cleaned[:32] or "jinriyulu"


def default_workdir(topic: str) -> str:
    return os.path.join(os.getcwd(), "jinriyulu_output", topic_slug(topic))


def format_money(value: float) -> str:
    if value >= 0.1:
        return f"{value:.2f} 元"
    return f"{value:.4f} 元"


def format_duration(us: int) -> str:
    return f"{us / 1_000_000:.1f} 秒"


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def clamp_volume(value: float, maximum: float = 2.0) -> float:
    """audio_infos / add_audios 的音量范围是 0.0-2.0。"""
    return clamp(float(value), 0.0, maximum)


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
    "JinriyuluSkill/1.0 (CapCut Mate; +https://github.com/Hommy-master/capcut-mate)"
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

    boundary = "----jinriyulu" + uuid.uuid4().hex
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


def get_audio_duration(mp3_url: str, timeout: float = 120.0) -> int:
    result = capcut_call("get_audio_duration", {"mp3_url": mp3_url}, timeout=timeout)
    return int(result.get("duration") or 0)


def audio_infos(
    mp3_urls: Sequence[str],
    timelines: Sequence[Dict[str, int]],
    volume: Optional[float] = None,
    audio_effect: Optional[str] = None,
) -> str:
    payload: Dict[str, Any] = {"mp3_urls": list(mp3_urls), "timelines": list(timelines)}
    if volume is not None:
        payload["volume"] = clamp_volume(volume)
    if audio_effect:
        payload["audio_effect"] = audio_effect
    return capcut_call("audio_infos", payload)["infos"]


def caption_infos(
    texts: Sequence[str],
    timelines: Sequence[Dict[str, int]],
    font_size: Optional[int] = None,
    keyword_color: Optional[str] = None,
    keyword_font_size: Optional[int] = None,
    keywords: Optional[Sequence[str]] = None,
    in_animation: Optional[str] = None,
    loop_animation: Optional[str] = None,
) -> str:
    payload: Dict[str, Any] = {"texts": list(texts), "timelines": list(timelines)}
    if font_size is not None:
        payload["font_size"] = int(font_size)
    if keyword_color:
        payload["keyword_color"] = keyword_color
    if keyword_font_size is not None:
        payload["keyword_font_size"] = int(keyword_font_size)
    if keywords is not None:
        payload["keywords"] = list(keywords)
    if in_animation:
        payload["in_animation"] = in_animation
    if loop_animation:
        payload["loop_animation"] = loop_animation
    return capcut_call("caption_infos", payload)["infos"]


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


def imgs_infos(
    imgs: Sequence[str],
    timelines: Sequence[Dict[str, int]],
    height: Optional[int] = None,
    width: Optional[int] = None,
    in_animation: Optional[str] = None,
    in_animation_duration: Optional[int] = None,
    loop_animation: Optional[str] = None,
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
    if loop_animation:
        payload["loop_animation"] = loop_animation
    return capcut_call("imgs_infos", payload)["infos"]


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


# ---------------------------------------------------------------------------
# 生成网关：文案 / 语音
# ---------------------------------------------------------------------------


def chat(
    api_key: str,
    messages: Sequence[Dict[str, str]],
    temperature: float = 0.8,
    max_tokens: int = 1200,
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


def tts_cost(model: str, chars: int) -> Optional[float]:
    price = TTS_PRICES.get(model)
    if price is None:
        return None
    return chars / 10_000.0 * price


def upload_cost(size_bytes: int) -> float:
    return max(UPLOAD_MIN_PRICE, size_bytes / 1_048_576.0 * UPLOAD_PRICE_PER_MB)


def export_cost(duration_us: int) -> float:
    return duration_us / 1_000_000.0 / 60.0 * EXPORT_PRICE_PER_MINUTE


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
# 文案清洗、标点拆句与字幕分段
# ---------------------------------------------------------------------------

_SPLIT_PUNCT_RE = re.compile(r"[。！？；，、\.!?;,]+")
_WHITESPACE_RE = re.compile(r"\s+")
_MARKDOWN_FENCE_RE = re.compile(r"```[a-zA-Z0-9_-]*\n?|```")
_BULLET_RE = re.compile(r"^\s*(?:[0-9]+[.、)]|[-*•·])\s*")
_QUOTE_STRIP = "`'\"“”‘’《》【】[]()（） "
_PUNCT_ONLY_RE = re.compile(r"^[^\w一-鿿]+$")


def normalize_generated_text(text: str) -> str:
    text = (text or "").replace("﻿", "").replace("\r\n", "\n").replace("\r", "\n")
    text = _MARKDOWN_FENCE_RE.sub("", text)
    text = text.replace("**", "")
    lines = [line.rstrip() for line in text.split("\n")]
    compact: List[str] = []
    for line in lines:
        if not line.strip() and (not compact or not compact[-1].strip()):
            continue
        compact.append(line)
    return "\n".join(compact).strip()


def starts_with_intro(text: str) -> bool:
    """判断模型输出（去掉 Markdown 标题/引号后）是否以「今日主题」开头。"""
    normalized = normalize_generated_text(text).strip().strip(_QUOTE_STRIP)
    normalized = re.sub(r"^#{1,6}\s*", "", normalized)
    return bool(re.match(r"^【?今日主题】?", normalized))


def clean_script_text(raw: str, topic: str, prepend_intro: bool = True) -> str:
    """清洗模型输出，并保证以「今日主题，XXX」开头。"""
    text = normalize_generated_text(raw).strip()
    text = text.strip(_QUOTE_STRIP)
    # 模型偶尔写成 Markdown 标题或「今日主题：」「【今日主题】」
    text = re.sub(r"^#{1,6}\s*", "", text)
    text = re.sub(r"^【?今日主题】?\s*[：:，,]?\s*", "今日主题，", text)
    text = re.sub(r"^今日主题，([。！？])", r"今日主题\1", text)
    if prepend_intro and not text.startswith("今日主题"):
        text = f"今日主题，{topic}。\n{text}"
    return text.strip()


def strip_segment(segment: str) -> str:
    segment = _BULLET_RE.sub("", segment or "")
    segment = segment.strip().strip(_QUOTE_STRIP)
    segment = _WHITESPACE_RE.sub(" ", segment).strip()
    return segment


def split_script(text: str, max_chars: int = 300) -> Tuple[List[str], int, bool]:
    """复刻工作流 1844526「字幕切割」节点。

    按中英文逗号/句号/问号/叹号/分号/顿号拆句，丢弃标点与空段。
    额外支持 max_chars 上限（按非空白字符累计），超出时在句边界截断。
    返回 (lines, total_chars, truncated)。
    """
    if not text:
        return [], 0, False
    raw_parts = _SPLIT_PUNCT_RE.split(text)
    lines: List[str] = []
    for part in raw_parts:
        cleaned = strip_segment(part)
        if not cleaned or _PUNCT_ONLY_RE.match(cleaned):
            continue
        lines.append(cleaned)

    if max_chars and max_chars > 0:
        kept: List[str] = []
        total = 0
        truncated = False
        for index, line in enumerate(lines):
            length = len(_WHITESPACE_RE.sub("", line))
            # 至少保留前两句（「今日主题」+ 主题词），避免上限太小时开不了头
            if kept and total + length > max_chars and len(kept) >= 2:
                truncated = True
                break
            kept.append(line)
            total += length
        lines = kept
    else:
        truncated = False

    total_chars = sum(len(_WHITESPACE_RE.sub("", line)) for line in lines)
    return lines, total_chars, truncated


def split_halves(text: str) -> List[str]:
    """复刻 134481 代码节点：超过 8 字时从中间硬拆成两段。"""
    compact = _WHITESPACE_RE.sub("", text or "")
    if len(compact) <= CAPTION_MAX_LEN:
        return [compact]
    mid = len(compact) // 2
    return [compact[:mid], compact[mid:]]


def build_caption_segments(
    lines: Sequence[str],
    durations_us: Sequence[int],
    rng: Optional[random.Random] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """复刻工作流 134481 代码节点的字幕排布。

    每条文案：
    - ≤8 字：一条字幕，居中；
    - >8 字：从中间拆成两段，分别放在左下/右上，时间线相同；
    - 关键词取整句最后两个字，红色高亮；
    - 入场动画从 12 个预设里随机挑一个，同句两段共用一个动画。

    返回 (segments, total_end_us)。
    """
    if len(lines) != len(durations_us):
        raise ValueError(
            f"文案 {len(lines)} 句，但只拿到 {len(durations_us)} 段音频时长"
        )
    chooser = rng or random.Random()
    segments: List[Dict[str, Any]] = []
    offset = 0
    for index, (line, duration) in enumerate(zip(lines, durations_us)):
        duration = int(duration)
        if duration <= 0:
            raise ValueError(f"第 {index + 1} 句音频时长无效：{duration}")
        compact = _WHITESPACE_RE.sub("", line or "")
        if not compact:
            offset += duration
            continue
        halves = split_halves(compact)
        positions = (
            [(0, 0)] if len(halves) == 1 else list(DIAGONAL_POSITIONS)
        )
        keyword = compact[-2:] if len(compact) >= 2 else ""
        animation = chooser.choice(CAPTION_IN_ANIMATIONS)
        for half, (x, y) in zip(halves, positions):
            segments.append(
                {
                    "index": index,
                    "text": half,
                    "start": offset,
                    "end": offset + duration,
                    "x": x,
                    "y": y,
                    "keyword": keyword,
                    "in_animation": animation,
                }
            )
        offset += duration
    return segments, offset


def caption_item(segment: Dict[str, Any], font_size: int = CAPTION_FONT_SIZE) -> Dict[str, Any]:
    """把内部 segment 转成 add_captions 的 captions 项。"""
    item: Dict[str, Any] = {
        "start": int(segment["start"]),
        "end": int(segment["end"]),
        "text": str(segment["text"]),
        "in_animation": str(segment["in_animation"]),
        "font_size": int(font_size),
    }
    keyword = str(segment.get("keyword") or "")
    if keyword:
        item["keyword"] = keyword
        item["keyword_color"] = KEYWORD_COLOR
        item["keyword_font_size"] = KEYWORD_FONT_SIZE
    return item


def group_captions(
    segments: Sequence[Dict[str, Any]],
) -> Dict[Tuple[int, int], List[Dict[str, Any]]]:
    """按 (transform_x, transform_y) 分组，减少 add_captions 调用次数。"""
    groups: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
    for segment in segments:
        key = (int(segment["x"]), int(segment["y"]))
        groups.setdefault(key, []).append(segment)
    return groups


def bg_text_font_size(topic: str, override: int = 0) -> int:
    """背景大字字号：主题越短字越大。可用 --bg-text-font-size 覆盖。"""
    if override and override > 0:
        return int(override)
    length = len(_WHITESPACE_RE.sub("", topic or ""))
    if length <= 4:
        return 56
    if length <= 8:
        return 44
    if length <= 12:
        return 34
    return 26


def normalize_hex_color(value: str, default: str = "#ff0000") -> str:
    raw = (value or "").strip()
    digits = raw.lstrip("#")
    if len(digits) == 6 and all(c in "0123456789abcdefABCDEF" for c in digits):
        return f"#{digits}"
    return default


# ---------------------------------------------------------------------------
# 时间线
# ---------------------------------------------------------------------------


def sequential_timelines(durations_us: Sequence[int]) -> List[Dict[str, int]]:
    """把逐句时长拼成连续时间线（audio_timelines 的本地等价实现）。"""
    timelines: List[Dict[str, int]] = []
    offset = 0
    for duration in durations_us:
        duration = int(duration)
        if duration < 0:
            raise ValueError(f"音频时长不能为负：{duration}")
        timelines.append({"start": offset, "end": offset + duration})
        offset += duration
    return timelines


def full_timeline(total_end_us: int) -> List[Dict[str, int]]:
    return [{"start": 0, "end": int(total_end_us)}]


# ---------------------------------------------------------------------------
# CLI 公共部分
# ---------------------------------------------------------------------------


def get_api_key(argument_value: Optional[str], required: bool = True) -> Optional[str]:
    key = (argument_value or os.environ.get("JCAIGC_API_KEY") or "").strip()
    if not key:
        if required:
            raise SystemExit(
                "需要 --api-key 或环境变量 JCAIGC_API_KEY（在 https://jcaigc.cn 获取）。\n"
                "文案、语音合成与素材上传都会使用这把密钥，请先向用户确认。"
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


def workdir_arg(value: Optional[str], topic: str) -> str:
    return os.path.abspath(value) if value else default_workdir(topic)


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
