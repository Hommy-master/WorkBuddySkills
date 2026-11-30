# 接口参考

本技能只使用两个固定 API 域名，脚本里不接受任意 API 主机：

| 服务 | 基地址 | 鉴权 | 计费 |
|---|---|---|---|
| 剪映小助手（CapCut Mate） | `https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1` | 草稿接口免费、无需 Key；`upload_file` / `gen_video` 需要 `apiKey` | 见 [billing.md](billing.md) |
| 简创 AIGC 生成网关 | `https://api.jcaigc.cn/v1` | `Authorization: Bearer <apiKey>` | 文案按 token、TTS 按字符 |

时间单位统一为**微秒**：1 秒 = `1000000`。
所有列表型字段（`image_infos` / `audio_infos` / `video_infos` / `captions` /
`effect_infos` / `keyframes`）都要传 **JSON 字符串**，不是对象数组。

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
| `add_videos` | 背景视频（最先添加） | `video_infos` JSON 字符串、`alpha` 0～1 |
| `add_audios` | 背景音乐、逐句口播 | `audio_infos` JSON 字符串 |
| `add_effects` | 大雪纷飞 | `effect_infos` JSON 字符串 |
| `add_images` | 可选：背景大字透明 PNG | `image_infos`、`scale_x/y`、`alpha`、`transform_x/y` |
| `add_captions` | 背景大字（字幕方案）、口播字幕 | `captions` JSON 字符串、字体/字号/颜色/透明度/位置 |

`add_videos` 示例（原工作流 `alpha=0.5`）：

```json
{
  "draft_url": "https://.../get_draft?draft_id=...",
  "video_infos": "[{\"video_url\":\"https://.../bg.mp4\",\"width\":1920,\"height\":1080,\"start\":0,\"end\":60000000,\"volume\":0}]",
  "alpha": 0.5
}
```

`add_audios` 的 `audio_infos`：

```json
[{"audio_url":"https://.../a.mp3","start":0,"end":3000000,"volume":1.0}]
```

`volume` 范围 **0.0～2.0**：1.0 原始音量，0.5 一半，0 静音。
本技能默认口播 1.0、BGM 0.3；原工作流两者都是 2.0。

`add_images` 示例（背景大字图片方案）：

```json
{
  "draft_url": "https://.../get_draft?draft_id=...",
  "image_infos": "[{\"image_url\":\"https://.../topic.png\",\"start\":0,\"end\":60000000,\"in_animation\":\"Kira游动\"}]",
  "scale_x": 0.66,
  "scale_y": 0.66,
  "alpha": 0.3,
  "transform_x": 0,
  "transform_y": 0
}
```

`imgs_infos` 的 `in_animation` 可用值见 `references/add-images.md`，
`Kira游动` 在清单内。

### 字幕（重点）

`add_captions` 的 `captions` 每一项支持：

| 字段 | 说明 |
|---|---|
| `start` / `end` | 起止时间（微秒），必须 `end > start` |
| `text` | 字幕文本，不能为空 |
| `keyword` | 关键词，多个用 `\|` 分隔 |
| `keyword_color` | 关键词颜色，如 `#ff0303` |
| `keyword_font_size` | 关键词字号 |
| `font_size` | 本条字幕字号 |
| `in_animation` | 入场动画，如 `渐显` / `羽化向右擦开` / `旋入` |
| `out_animation` / `loop_animation` | 出场 / 循环动画 |
| `in_animation_duration` | 入场动画时长（微秒） |

接口级参数还支持 `font`、`font_size`、`text_color`、`border_color`、
`alignment`、`alpha`、`transform_x/y`、`scale_x/y`、`line_spacing` 等。
`alpha` 作用于这一批全部字幕，**不是逐条**。

本技能的两类字幕：

**背景大字（字幕方案）**

```json
{
  "draft_url": "https://.../get_draft?draft_id=...",
  "captions": "[{\"start\":0,\"end\":60000000,\"text\":\"结婚\",\"font_size\":56,\"loop_animation\":\"漂浮\"}]",
  "font": "挥墨体",
  "font_size": 56,
  "text_color": "#ff0000",
  "alignment": 1,
  "alpha": 0.3,
  "transform_x": 0,
  "transform_y": 0
}
```

- 不加 `border_color`，所以没有描边；
- `alpha=0.3` 还原原工作流的 30% 透明度；
- `loop_animation=漂浮` 近似原 `Kira游动` 的轻微游动；
- 字号由 `common.bg_text_font_size` 按主题词长度选择：≤4 字 56、≤8 字 44、
  ≤12 字 34、更长 26。

**口播字幕**

```json
{
  "draft_url": "https://.../get_draft?draft_id=...",
  "captions": "[{\"start\":0,\"end\":1200000,\"text\":\"今日主题\",\"keyword\":\"主题\",\"keyword_color\":\"#ff0303\",\"keyword_font_size\":18,\"font_size\":16,\"in_animation\":\"滑动上升\"}]",
  "font": "挥墨体",
  "font_size": 16,
  "text_color": "#ffffff",
  "border_color": "#000000",
  "alignment": 1,
  "transform_x": 0,
  "transform_y": 0
}
```

- 长句拆两段时，两段分别用 `transform=(-573,523)` 与 `(573,-523)`；
- 原工作流逐条调用 `add_captions`；本技能按位置分 3 组批量调用，
  每条字幕的 `in_animation` 仍独立；
- `font` 必须是剪映字体展示名。本技能用 `挥墨体`（字体清单内）。

### 数据生成器

这些接口对应工作流里的「剪映小助手数据生成器」插件。脚本逐节点调用，
不要手工拼这些 JSON。

| 接口 | 请求（示例） | 响应字段 | 本技能用途 |
|---|---|---|---|
| `audio_timelines` | `{"links":["https://.../1.mp3", ...]}` | `timelines`、`all_timelines` | 逐句配音时长与连续时间线 |
| `get_audio_duration` | `{"mp3_url":"https://.../1.mp3"}` | `duration`（微秒） | 单条时长（调试/兜底） |
| `audio_infos` | `{"mp3_urls":["..."],"timelines":[...],"volume":0.3}` | `infos` | BGM / 口播 |
| `video_infos` | `{"video_urls":["..."],"timelines":[...],"width":1920,"height":1080,"volume":0}` | `infos` | 背景视频 |
| `effect_infos` | `{"effects":["大雪纷飞"],"timelines":[...]}` | `infos` | 画面特效 |
| `imgs_infos` | `{"imgs":["..."],"timelines":[...],"in_animation":"Kira游动"}` | `infos` | 背景大字图片 |
| `caption_infos` | `{"texts":["..."],"timelines":[...],"keywords":["..."],"in_animation":"渐显"}` | `infos` | 字幕（调试用，主流程手工构造 captions） |
| `keyframes_infos` | `{"ctype":"KFTypeAlpha","offsets":"0\|100","values":"0.3\|0.3","segment_infos":[...]}` | `keyframes_infos` | 原工作流的透明度关键帧（本技能改用 alpha） |
| `str_to_list` | `{"obj":"大雪纷飞"}` | `infos` | 工作流里的列表化节点 |

`caption_infos` 的 `in_animation` 是一个字符串，会应用到这一批全部文本；
原工作流的循环里 `in_animation_str` 可能是 `动画|动画`，而 capcut-mate 的
`caption_infos` 不按 `|` 拆分。本技能因此不把 `in_animation_str` 直接传给
`caption_infos`，而是逐条构造 captions 项。

### 特效

`add_effects` 的 `effect_title` 必须在剪映特效清单内；本技能默认
`大雪纷飞`（清单内）。需要换特效时先用 `get_effects` 查询当前线上清单：

```json
POST /get_effects   {"mode": 0}
→ {"effects": [{"title": "大雪纷飞", ...}, ...]}
```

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
  "messages": [{"role": "system", "content": "..."}, {"role": "user", "content": "结婚"}],
  "stream": false,
  "temperature": 0.8,
  "max_tokens": 1200
}
```

正文在 `choices[0].message.content`；用量在 `usage.prompt_tokens` /
`usage.completion_tokens`。本技能只接入 `gemini-3.5-flash-lite`。

原工作流用豆包·1.5·Pro·32k、`maxTokens=4096`、`responseFormat=2`。
本技能把 `max_tokens` 降到 1200，避免模型跑长；正文长度仍由提示词的
「总字数不超过 300 字」约束，并在 `--max-chars` 处按句截断。

### 语音合成

```json
POST https://api.jcaigc.cn/v1/audio/speech
{
  "model": "seed-tts-2.0",
  "voice": "zh_male_shenyeboke_uranus_bigtts",
  "input": "今日主题",
  "response_format": "mp3",
  "speed": 1.0
}
```

成功时响应体是**音频二进制**，直接写 `.mp3`；失败时是 JSON 错误体。
音色必须与模型配套：`seed-tts-2.0` 只能配 `*_uranus_bigtts`。
本技能默认「深夜播客」，可选 Vivi、云舟、磁性解说男声等，完整清单见
capcut-mate-skill 的 `references/voice-voices.md`。

## 错误处理约定

- 不要只看 HTTP 200：业务失败通常返回 `{"code": <非 0>, "message": "..."}`。
- 剪映小助手常见错误码：`2001` 草稿无效、`2018` 字幕无效、`2035` 余额不足、
  `2036` apiKey 无效、`2042` 草稿锁超时、`2050` 上传扩展名不支持。
- 生成网关常见错误：`model_not_priced`（模型未定价）、
  `invalid_request`（音色与模型不配套）。
- 脚本对网络错误、5xx、429 自动重试 3 次；4xx 和业务校验错误直接报出。
