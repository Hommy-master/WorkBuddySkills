# 接口说明

本技能只使用两类固定服务，脚本已封装好；手工调试可用 `scripts/call_api.py`。

| 服务 | 基地址 | 鉴权 |
|---|---|---|
| 剪映小助手（CapCut Mate） | `https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1` | 草稿接口免费；`upload_file` / `gen_video` 需 apiKey |
| 简创 AIGC 生成网关 | `https://api.jcaigc.cn/v1` | `Authorization: Bearer <apiKey>` |

> 时间单位：剪映小助手全部是**微秒**（1 秒 = 1 000 000）。ASR 的毫秒口径与本技能无关。
> 列表字段（`image_infos`、`captions`、`audio_infos`、`effect_infos`、`keyframes`）都是
> **JSON 字符串**，不是 JSON 数组本身。

## 剪映小助手

### create_draft

```json
POST /create_draft
{"width": 1440, "height": 1080}
```

返回：

```json
{"code":0,"message":"成功","draft_url":"https://.../get_draft?draft_id=..."}
```

后续所有写接口都原样传这个 `draft_url`。

### add_images

```json
POST /add_images
{
  "draft_url": "<draft_url>",
  "image_infos": "[{\"image_url\":\"https://...\",\"width\":1440,\"height\":1080,\"start\":0,\"end\":3239184,\"in_animation\":\"放大\",\"in_animation_duration\":300000}]",
  "scale_x": 1.0,
  "scale_y": 1.0,
  "transform_x": 0,
  "transform_y": 0
}
```

- `start/end`：微秒；`end - start` 即该片段时长。
- `in_animation` 必须是剪映的入场动画展示名；本技能用「放大」，时长 0.3 秒。
- `scale_x/scale_y` 是**整批图片**共用的缩放；本技能按实际图片尺寸计算 cover 缩放，保证铺满画布。
- 图片按添加顺序叠放；音频始终在最底层。

### add_captions

```json
POST /add_captions
{
  "draft_url": "<draft_url>",
  "captions": "[{\"start\":0,\"end\":3239184,\"text\":\"今天要分享的是：《小王子》\"}]",
  "font_size": 8,
  "text_color": "#000000",
  "alignment": 1,
  "transform_x": 0,
  "transform_y": -780
}
```

- 字幕位置：`transform_y = -780`（1440×1080 画布）落到底部；顶部标签用 `transform_y = 988`。
- 顶部四个标签需要不同 x 位置，而 `transform_x` 是调用级参数，所以 `assemble_draft.py` 对每个标签
  单独调用一次 `add_captions`。
- `has_background: true` + `background_info` 可给标签加灰色底板：
  `background_color="#CCCCCC"`、`background_round_radius=0.25`、`background_height=0.55`、
  `background_width=0.35`。
- 字体可选「抖音美好体」（顶部标签）；字体不被接受时脚本会自动回退到默认字体。

### add_audios

```json
POST /add_audios
{
  "draft_url": "<draft_url>",
  "audio_infos": "[{\"audio_url\":\"https://...\",\"duration\":3239184,\"volume\":1.0,\"start\":0,\"end\":3239184}]"
}
```

- `volume` 取值范围 0～2；原始工作流写 10，本技能按接口范围用 1.0。
- 背景音乐用另一次 `add_audios` 调用，音量建议 0.2。

### add_effects

```json
POST /add_effects
{
  "draft_url": "<draft_url>",
  "effect_infos": "[{\"effect_title\":\"金粉闪闪\",\"start\":0,\"end\":38870208}]"
}
```

`effect_title` 必须是剪映特效展示名。可先用 `get_effects` 查询：

```json
POST /get_effects
{"mode": 0}
```

返回 `effects[].name`。本技能会先查；找不到「金粉闪闪」时跳过并警告。

### save_draft

```json
POST /save_draft
{"draft_url": "<draft_url>"}
```

### get_draft（GET）

```text
GET /get_draft?draft_id=<draft_id>
```

返回 `files` 数组，可下载 `draft_content.json` 检查轨道与参数。

### get_audio_duration

```json
POST /get_audio_duration
{"mp3_url": "https://..."}
```

返回 `{"code":0,"duration":3239184}`，单位微秒。音频需要服务端可公开访问。

### upload_file（收费）

```bash
curl -X POST "https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1/upload_file" \
  -F "file=@audio.mp3" \
  -F "apiKey=<uuid>"
```

返回：

```json
{"code":0,"url":"https://...","size":123456,"size_mb":0.118,"cost":0.002,"url_expire_days":7}
```

- **0.005 元/MB，单次最低 0.002 元**；
- 返回的是带签名的临时 URL，默认 7 天；
- 单文件最大 500MB；`mp4/mov/mp3/wav/jpg/png/...` 等白名单格式。

## 简创 AIGC 生成网关

鉴权：

```text
Authorization: Bearer <apiKey>
Content-Type: application/json
```

### 文案 / 描述词：POST /chat/completions

```json
{
  "model": "gemini-3.5-flash-lite",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "stream": false,
  "temperature": 0.8,
  "max_tokens": 1600
}
```

返回 OpenAI 风格：

```json
{
  "choices": [{"message": {"content": "..."}}],
  "usage": {"prompt_tokens": 123, "completion_tokens": 456, "total_tokens": 579}
}
```

本技能只接入 `gemini-3.5-flash-lite`；计费按 `usage` 计算（输入 2.25、输出 18.75 元/百万 token）。

### 图像：POST /images/generations

```json
{
  "model": "doubao-seedream-5-0-flash",
  "prompt": "现代写实与简笔画融合风格……，纯白色背景，干净的背景。",
  "size": "1440x1080",
  "n": 1
}
```

返回：

```json
{"created": 1699999999, "data": [{"url": "https://..."}]}
```

- 同步返回，不需要轮询；`n=1`。
- 默认模型 `doubao-seedream-5-0-flash` 0.12 元/张；其它模型见 `billing.md`。
- Gemini 两条支持 `aspect_ratio`，脚本会按 4:3 自动传；其它模型只传 `size`。
- 结果 URL 可能是临时地址，尽快使用或下载。

### 语音合成：POST /audio/speech

```json
{
  "model": "seed-tts-2.0",
  "input": "今天要分享的是：《小王子》",
  "voice": "zh_female_vv_uranus_bigtts",
  "response_format": "mp3",
  "speed": 1.2
}
```

成功时响应体是**音频二进制**；失败时是 JSON 错误体。本技能保存为本地 `audio/NNN.mp3`，
再用 `upload_file` 换成公网 URL，最后用 `get_audio_duration` 取精确时长。

音色必须与模型配套，见 [voice-options.md](voice-options.md)。

## 错误处理

- 剪映小助手返回的 `code` 不是 `0/200` 即失败，即使 HTTP 是 200。
- 生成网关失败时返回 `error.message` / `error.type`。
- 脚本对网络错误、429、5xx 做 3 次指数退避；鉴权/参数错误不重试。
- 常见错误码见 [troubleshooting.md](troubleshooting.md)。
