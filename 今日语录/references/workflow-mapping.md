# 扣子工作流逐节点对照

原始工作流：**JCAIGC_JinRiYuLu_98（今日语录）**
文件：`Workflow-JCAIGC_JinRiYuLu_98-draft-3592/workflow/JCAIGC_JinRiYuLu_98-draft.yaml`

工作流共 **23 个顶层节点**，循环体内另有 **3 个节点**，合计 **26 个节点 ID**；
下表全部覆盖。

| 类别 | 原工作流插件 | 本技能实现 |
|---|---|---|
| 剪映草稿 | 视频合成_剪映小助手（create_draft / add_* / save_draft / gen_video） | 同名接口，`_common.capcut_call` + `assemble_draft.py` |
| 数据生成 | 剪映小助手数据生成器（audio_timelines / audio_infos / caption_infos / video_infos / effect_infos / imgs_infos / keyframes_infos / str_to_list） | 同名接口，`_common.py` 里一一封装 |
| 语音合成 | 语音合成 / speech_synthesis | `POST https://api.jcaigc.cn/v1/audio/speech` |
| 大语言模型 | 豆包·1.5·Pro·32k | `POST https://api.jcaigc.cn/v1/chat/completions`（`gemini-3.5-flash-lite`） |
| 画板 + 抠图 | 画板 / cutout | 默认改用「红色半透明大字字幕」；也可传透明 PNG |
| 文本/代码节点 | text / code / batch | 用 Python 函数复刻，见下表 |

## 输入、文案与音频

| 节点 ID | 原节点 | 原接口/类型 | 本技能实现 | 说明 |
|---|---|---|---|---|
| 100001 | 开始 | start | `run_workflow.py --topic` | 原工作流输入主题词、BGM、背景视频；本技能另加音色、音量、大字方案等参数 |
| 900001 | 结束 | end | `summary.json` / `draft.json` | 返回 `draft_url` 与可选 `video_url` |
| 122598 | 大模型 | 豆包·1.5·Pro·32k | `generate_copy.py` + `prompts.script_messages` | 保留原系统提示词；温度 0.8；max_tokens 1200 |
| 1844526 | 代码_字幕切割_1 | code | `common.split_script` | 标点集合 `。！？；，、.!?;,`；丢弃标点；支持 300 字上限 |
| 1256633 | speech_synthesis_1 | speech_synthesis（批处理 100 / 并发 10） | `generate_voice.py` 顺序逐句合成 | 音色改为 `seed-tts-2.0` + 深夜播客；失败重试 3 次 |
| 1906869 | get_audio_duration_1 | get_audio_duration（批处理） | `common.audio_timelines` | 一次测完全部音频并生成连续时间线；`common.get_audio_duration` 也保留供调试 |
| 134481 | 代码 | code | `common.build_caption_segments` + `assemble_draft.py` | 逐句时长、两段拆分、对角坐标、关键词、随机动画；`initialAudioData`/`bg_audio_data`/`bg_video_data` 由组装脚本生成 |

### 134481 代码节点的复刻细节

原代码：

- `initialAudioData`：按句顺序拼 `{audio_url, duration, volume: 2, start, end}`；
- `bg_audio_data`：BGM 铺满 `0 → maxDuration`，`volume: 2`；
- `bg_video_data`：背景视频铺满 `0 → maxDuration`，1920×1080；
- `bg_big_text_timeline`：`[{start: 0, end: maxDuration}]`；
- `generateSubtitles`：
  - 去掉空白；
  - `length > 8` 时从 `floor(len/2)` 处拆两段；
  - 一段居中 `(0,0)`；两段分别为 `(-573,523)`、`(573,-523)`；
  - 关键词取整句最后 2 字；
  - 动画从 12 个预设随机挑；
  - 两段共用同一句的起止时间（同一时长）；
  - `globalOffset += duration`。

本技能：

- `_common.build_caption_segments` 完整复刻上述规则；
- 时长来自 `voice.json` 的 `audio_timelines`；
- `_common.caption_item` 把内部 segment 转成 `add_captions` 的 captions 项；
- `_common.group_captions` 按 `(transform_x, transform_y)` 分组，减少调用次数；
- 背景音乐/口播/背景视频的时间线由 `assemble_draft.py` 直接构造；
- 音量默认改为口播 1.0、BGM 0.3（原值 2.0，可用参数还原）。

## 草稿与素材

| 节点 ID | 原节点 | 原接口 | 本技能实现 | 关键参数 |
|---|---|---|---|---|
| 191539 | create_draft | create_draft | `assemble_draft.py` | 1920×1080（原工作流同） |
| 162860 | add_videos（背景视频） | add_videos | `_add_videos` | `alpha=0.5`；背景视频最先添加，保证在最底层 |
| 116495 | add_audios_背景音乐 | add_audios | `_add_audios` | 时间线 `0 → maxDuration`；默认音量 0.3 |
| 1611172 | add_audios_口播文案 | add_audios | `_add_audios` | 逐句时间线；默认音量 1.0 |
| 136720 | 特效列表化 | str_to_list | `common.str_to_list` | `大雪纷飞` |
| 146360 | 输入前特效格式整理 | effect_infos | `common.effect_infos` | 时间线 `bg_big_text_timeline`（全片） |
| 113974 | add_effects（添加特效） | add_effects | `_add_effects` | `大雪纷飞` |
| 118941 | 画板_背景大字 | 画板 | 默认 `add_captions` 大字；图片方案见下 | 画板 800×500，文字 220px，红色，`字语文畅体` |
| 161447 | cutout（背景大字抠图） | 抠图 | 默认不需要 | 原节点把画板白底抠掉，得到透明 PNG |
| 167516 | str_to_list | str_to_list | 图片方案：`common.str_to_list` | 把抠图 URL 包成列表 |
| 176256 | imgs_infos | imgs_infos | 图片方案：`common.imgs_infos` | `in_animation="Kira游动"` |
| 163142 | add_images_文字背景大字 | add_images | 图片方案：`_add_images` | `scale_x/y=0.66`，`transform=(0,0)` |
| 200446 | keyframes_infos透明度 | keyframes_infos | 图片方案改用 `add_images.alpha=0.3` | 原关键帧 `KFTypeAlpha`、`0|100`、`0.3|0.3`；常量 alpha 与两端同值等价 |
| 1219276 | add_keyframes_1 | add_keyframes | 图片方案不需要 | 同上 |
| 137494 | save_draft | save_draft | `assemble_draft.py` | 最后调用 |

## 循环体：字幕

| 节点 ID | 原节点 | 原接口 | 本技能实现 | 关键参数 |
|---|---|---|---|---|
| 130518 | 循环 | loop（loopType array） | `common.group_captions` 后逐组 `add_captions` | 原循环对 `result` 每一项执行一次 |
| 105844 | 代码_1 | code | `_common` 常量 | `in_animation_str = input.join('|')`；字体 `挥墨体`；字号 16 |
| 195958 | caption_infos | caption_infos | `common.caption_item` + captions JSON | `keyword_color=ff0303`，`keyword_font_size=18`，`keywords=input.keywords` |
| 163288 | add_captions | add_captions | `_add_captions` | `alignment=1`，`border_color=000000`，`text_color=ffffff`，`transform_x/y=input.text_positions` |

> 原工作流循环里每处理一个 segment 就调用一次 `add_captions`，每个 segment 有自己的
> `transform_x/y` 和动画。本技能按 `(transform_x, transform_y)` 分成最多 3 组
> （居中、左下、右上），每组一次 `add_captions`，并在 captions 项里保留
> 每条的 `in_animation`，视觉效果一致、接口调用更少。

## 有意为之的差异

| 原工作流 | 本技能 | 原因 |
|---|---|---|
| 豆包·1.5·Pro·32k | `gemini-3.5-flash-lite` | capcut-mate-skill 的文案网关只接入这一个模型 |
| Coze 音色 `7468512265151725595` | `seed-tts-2.0` + `zh_male_shenyeboke_uranus_bigtts`（深夜播客），语速 1.0 | Coze 音色 ID 不能跨平台使用；提示词要求「深夜与朋友促膝长谈」 |
| 画板 `字语文畅体` 220px + 抠图 + `Kira游动` + 透明度关键帧 | 默认红色 `#ff0000` 30% 透明大字字幕，`挥墨体`，循环「漂浮」；可 `--bg-text-image-url/file` 切回图片方案 | 没有文字排版/抠图接口；字幕方案零图片费用，且仍保留「红色 30% 背景大字」的观感 |
| 背景音乐 / 背景视频为扣子临时链接 | `shudanbg.MP3` + 星空飘雪 MP4 | 原链接 2026-11 实测返回 404 |
| 口播与 BGM 音量 2.0 | 口播 1.0、BGM 0.3（`--voice-volume` / `--bgm-volume` 可改回 2.0） | 替换后的 BGM 平均响度约 -13.6 dB，2.0 会盖住口播 |
| `get_audio_duration` 逐条测时长 | `audio_timelines` 一次测完 | 更少的请求，结果等价 |
| 字幕拆分代码的 `/g` 正则 `test` 状态问题 | 按标点一次性拆分的健壮实现 | 正常文案结果一致；连续标点不会漏拆或把标点带进句子 |
| 批处理并发 10 | 顺序执行 + 3 次指数退避重试 | 降低限流与草稿锁冲突的概率 |
| 循环里逐条 `add_captions` | 按位置分组批量添加 | 减少接口调用；每条动画、关键词、时间线保持不变 |
| `gen_video` 内置固定 token | 只使用用户自己的 apiKey | 不复制他人密钥 |
