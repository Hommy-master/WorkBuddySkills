# 接口参考

本技能只使用两个固定域名，脚本里不接受任意 API 主机：

| 服务 | 基地址 | 鉴权 | 计费 |
|---|---|---|---|
| 剪映小助手（CapCut Mate） | `https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1` | 草稿接口免费、无需 Key；`upload_file` / `gen_video` 需要 `apiKey` | 见 [billing.md](billing.md) |
| 简创 AIGC 生成网关 | `https://api.jcaigc.cn/v1` | `Authorization: Bearer <apiKey>` | 文案按 token、图像按张、TTS 按字符 |

时间单位统一为**微秒**：1 秒 = `1000000`。
所有列表型字段（`image_infos` / `audio_infos` / `video_infos` / `captions` /
`effect_infos` / `keyframes`）都要传**JSON 字符串**，不是对象数组。

## 剪映小助手

### 草稿生命周期

| 接口 | 方法 | 本技能用途 |
|---|---|---|
| `create_draft` | POST | 创建 1920×1080 草稿 |
| `save_draft` | POST | 全部素材添加完后保存 |
| `get_draft` | GET（`draft_id` 走 query） | 调试时查看草稿文件列表 |
| `gen_video` | POST | 可选导出，需 `apiKey` |
| `gen_video_status` | POST | 轮询导出状态 |

```json
POST /create_draft
{"width": 1920, "height": 1080}
→ {"code": 0, "draft_url": "https://.../get_draft?draft_id=...", "tip_url": "https://docs.jcaigc.cn"}
```

`draft_url` 必须原样透传给后续所有写接口，不要自行拼接 `draft_id`。

### 素材编排

| 接口 | 本技能用途 | 关键参数 |
|---|---|---|
| `add_videos` | 背景视频（最先添加） | `video_infos` JSON 字符串 |
| `add_images` | 8 张封面、主封面、边框、放大封面 | `image_infos`、`scale_x/y`、`transform_x/y` |
| `add_audios` | 配音、BGM、4 个音效 | `audio_infos` JSON 字符串 |
| `add_captions` | 中英字幕、书名作者 | `captions` JSON 字符串、字体/字号/颜色/位置 |
| `add_effects` | 水波纹、金粉闪闪 | `effect_infos` JSON 字符串 |
| `add_keyframes` | 位移/缩放/透明度/旋转动画 | `keyframes` JSON 字符串 |

`add_images` 示例：

```json
{
  "draft_url": "https://.../get_draft?draft_id=...",
  "image_infos": "[{\"image_url\":\"https://.../a.jpg\",\"start\":0,\"end\":3000000,\"width\":1400,\"height\":2160}]",
  "scale_x": 0.4,
  "scale_y": 0.4,
  "transform_x": -1400,
  "transform_y": 600
}
```

坐标说明：`transform_x/y` 以画布中心为原点，单位为像素；服务端按
`值 / 画布宽或高` 存进草稿。原工作流用的是同一套语义，所以本技能把
-2800…2100、±1400、±600、350/-750、450/300 等坐标**原值透传**。

`add_audios` 的 `audio_infos`：

```json
[{"audio_url":"https://.../a.mp3","start":0,"end":3000000,"duration":3000000,"volume":0.3}]
```

`add_keyframes` 的 `keyframes`：

```json
[{"segment_id":"...","property":"KFTypePositionX","offset":1080000,"value":-1.4583}]
```

`offset` 是**片段内**的微秒偏移；`KFTypePositionX/Y` 的值是归一化坐标，
`UNIFORM_SCALE` / `KFTypeRotation` / `KFTypeAlpha` 直接给数值。

### 数据生成器

这些接口对应工作流里的「剪映小助手数据生成器」插件。脚本逐节点调用，
不要手工拼这些 JSON。

| 接口 | 请求（示例） | 响应字段 | 本技能用途 |
|---|---|---|---|
| `audio_timelines` | `{"links":["https://.../1.mp3", ...]}` | `timelines`、`all_timelines` | 逐句配音、开场白时长 |
| `imgs_infos` | `{"imgs":["..."],"timelines":[{"start":0,"end":3000000}],"height":2160,"width":1400}` | `infos`（JSON 字符串） | 封面/边框/放大图 |
| `audio_infos` | `{"mp3_urls":["..."],"timelines":[...],"volume":0.3}` | `infos` | 配音/BGM/音效 |
| `caption_infos` | `{"texts":["..."],"timelines":[...]}` | `infos` | 中英字幕/书名 |
| `video_infos` | `{"video_urls":["..."],"timelines":[...],"width":1920,"height":1080,"volume":0}` | `infos` | 背景视频 |
| `effect_infos` | `{"effects":["金粉闪闪"],"timelines":[...]}` | `infos` | 两个特效 |
| `keyframes_infos` | `{"ctype":"UNIFORM_SCALE","offsets":"0\|100","values":"0.5\|0.8","segment_infos":[{"id":"...","start":0,"end":3000000}]}` | `keyframes_infos` | 所有关键帧 |
| `str_to_list` | `{"obj":"金粉闪闪"}` | `infos` | 工作流里的列表化节点 |
| `get_url` | `{"output":"https://...png"}` | `output` | 封面链接整理（当前原样返回） |

`keyframes_infos` 的 `ctype` 可用值：

| ctype | 含义 | 值范围 | 需要 width/height |
|---|---|---|---|
| `KFTypePositionX` | X 轴位移 | -1.0～1.0（归一化） | 需要 `width` |
| `KFTypePositionY` | Y 轴位移 | -1.0～1.0 | 需要 `height` |
| `KFTypeRotation` | 旋转 | -360～360 | 否 |
| `UNIFORM_SCALE` | 等比缩放 | 0.01～5 | 否 |
| `KFTypeAlpha` | 透明度 | 0～1 | 否 |

`offsets` 与 `values` 用 `|` 分隔，元素个数必须一致；`offsets` 是片段内百分比（0～100）。

### 上传与导出

```json
POST /upload_file   (multipart/form-data)
file=@voice.mp3, apiKey=<uuid>
→ {"url":"https://...","size":12345,"cost":0.002,"url_expire_days":7}
```

```json
POST /gen_video      {"draft_url":"...","apiKey":"<uuid>"}
POST /gen_video_status {"draft_url":"..."}
→ {"status":"processing","progress":65}
→ {"status":"completed","video_url":"https://..."}
```

`gen_video` 只表示任务已提交，必须继续轮询，直到 `completed` 或 `failed`。

## 生成网关

### 文案

```json
POST https://api.jcaigc.cn/v1/chat/completions
{
  "model": "gemini-3.5-flash-lite",
  "messages": [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}],
  "stream": false,
  "temperature": 0.8,
  "max_tokens": 2200
}
```

正文在 `choices[0].message.content`；用量在 `usage.prompt_tokens` /
`usage.completion_tokens`。本技能只接入 `gemini-3.5-flash-lite`。

### 图像

```json
POST https://api.jcaigc.cn/v1/images/generations
{
  "model": "doubao-seedream-5-0-flash",
  "prompt": "为文学名著《活着》设计一张竖版书籍封面插画……不要出现任何文字",
  "size": "1080x1620",
  "n": 1
}
→ {"data": [{"url": "https://..."}]}
```

同步返回；Gemini 两条支持 `aspect_ratio`，结果 URL 默认 7 天有效。

### 语音合成

```json
POST https://api.jcaigc.cn/v1/audio/speech
{
  "model": "seed-tts-2.0",
  "voice": "zh_female_vv_uranus_bigtts",
  "input": "今天要分享的是：《活着》",
  "response_format": "mp3",
  "speed": 1.0
}
```

成功时响应体是**音频二进制**，直接写 `.mp3`；失败时是 JSON 错误体。
音色必须与模型配套：`seed-tts-2.0` 只能配 `*_uranus_bigtts`。

## 错误处理约定

- 不要只看 HTTP 200：业务失败通常返回 `{"code": <非 0>, "message": "..."}`。
- 剪映小助手常见错误码：`2001` 草稿无效、`2018` 字幕无效、`2035` 余额不足、
  `2036` apiKey 无效、`2042` 草稿锁超时。
- 生成网关常见错误：`error.type = model_not_priced`（模型未定价）、
  `image_timeout`（生图超时）、`invalid_request`（音色与模型不配套）。
- 脚本对网络错误、5xx、429 自动重试 3 次；4xx 和业务校验错误直接报出。
