---
name: daily-quote-video
description: >-
  输入一个主题词，一键生成「今日语录」剪映草稿：大模型写 300 字内情感文案，
  按标点拆成短句逐句配音，红色半透明主题大字漂浮在背景，全片大雪纷飞，
  字幕随机入场、关键词红色高亮，成片 1920×1080。工作流里的接口节点改用开源
  剪映小助手（CapCut Mate），脚本全部为 Python 标准库。触发词：今日语录、
  每日语录、情感语录、深夜语录、今日文案、主题语录、红色大字、大雪纷飞、
  剪映语录草稿、随手拍语录、daily quote video。
description_zh: >-
  输入一个主题词，一键生成「今日语录」剪映草稿：大模型写 300 字内情感文案，
  按标点拆成短句逐句配音，红色半透明主题大字漂浮在背景，全片大雪纷飞，
  字幕随机入场、关键词红色高亮，成片 1920×1080。工作流里的接口节点改用开源
  剪映小助手（CapCut Mate），脚本全部为 Python 标准库。触发词：今日语录、
  每日语录、情感语录、深夜语录、今日文案、主题语录、红色大字、大雪纷飞、
  剪映语录草稿、随手拍语录、daily quote video。
description_en: >-
  One-click "daily quote" Jianying/CapCut draft from a single topic word:
  an LLM writes a ≤300-character emotional monologue, punctuation splits it
  into short lines, each line gets its own TTS voiceover, a translucent red
  topic caption floats behind the subtitles, snow falls across the whole
  video, subtitles enter with random animation and highlight the last two
  characters in red, on a 1920×1080 canvas. Every workflow API node maps to
  the open-source CapCut Mate API; all scripts use Python's standard library.
  Triggers: daily quote video, emotional quote, late-night monologue,
  snow effect, red topic text, Jianying quote draft.
slug: daily-quote-video
version: 1.0.0
displayName: 今日语录
display_name: 今日语录
display_name_en: Daily Quote Video
summary: 输入主题词，生成 300 字内情感文案、逐句配音、红色半透明主题大字、大雪纷飞与关键词高亮字幕，组装 1920×1080 剪映草稿。基于开源 CapCut Mate，Python 实现。
tags:
  - 今日语录
  - 情感语录
  - 深夜文案
  - 剪映草稿
  - CapCut Mate
  - 大雪纷飞
  - 红色大字
  - 关键词高亮
  - 逐句配音
  - 语音合成
  - 情感文案
license: MIT
homepage: https://github.com/Hommy-master/capcut-mate
disable: false
---

# 今日语录

输入一个**主题词**（如「结婚」「孤独」「成长」），自动产出一条可以直接在剪映里继续编辑的语录视频草稿：

- **1920×1080 横屏**，星空飘雪背景视频铺满全片；
- 大模型生成 **2～3 段、总计不超过 300 字**的情感文案，固定以「今日主题，XXX」开头；
- 按中英文标点拆成短句，**逐句配音**，按配音时长顺序排布；
- 主题词以**红色 30% 透明度**的大字漂浮在画面中央，作为背景；
- 全片叠加 **大雪纷飞** 特效；
- 每句字幕从 **12 种入场动画**里随机挑一个；超过 8 字的句子从中间拆成两段，分别放在左下与右上；
- 每句最后两个字用 **红色 + 更大字号**高亮；
- 输出 `draft_url`，可在剪映中打开、继续修改或导出。

本技能是扣子工作流 **JCAIGC_JinRiYuLu_98（今日语录）** 的 Python 复刻版。
工作流里的剪映接口节点都换成了 capcut-mate-skill 的对应接口；
背景大字、音色、背景素材等无法直接复用的部分见
[references/workflow-mapping.md](references/workflow-mapping.md)。

---

## 硬规则（必须遵守）

1. **固定域名**：草稿、数据生成与素材上传只用
   `https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1`；
   文案与语音走 `https://api.jcaigc.cn/v1`。不要换域名，也不要把两类接口混用。
2. **时间单位是微秒**：1 秒 = `1000000`。脚本内部已经处理，手工调接口时务必注意。
3. **先确认费用，再执行计费步骤**：
   - 文案：`gemini-3.5-flash-lite`，输入 2.25、输出 18.75 元/百万 token，通常 < 0.02 元；
   - 语音合成：默认 `seed-tts-2.0` **2.8 元/万字符**，300 字约 **0.08 元**；
   - 音频上传：**0.005 元/MB，单次最低 0.002 元**，约 50 段 ≈ **0.10 元**；
   - 自定义背景大字图片上传：**0.002 元起**；
   - 导出 `gen_video`：**0.3 元/分钟**（VIP 0.24、SVIP 0.18）。
   先跑 `--dry-run` 把句数、字符数和预估费用报给用户，得到确认后再加 `--yes`。
4. **apiKey 只在用户主动提供时使用**，不要猜测、不要写进日志或提交到仓库。
   用户没有 key 时引导到 <https://jcaigc.cn> 获取。
   原工作流里内置的 token **不可复用**，本技能只用用户自己的 key。
5. **只交付草稿，不要谎称已生成 MP4**。默认输出的是剪映草稿 `draft_url`；
   需要 MP4 时显式加 `--export`（收费），或之后用剪映小助手导出。
6. **素材 URL 是临时的**：图像/音频上传后的签名 URL 通常约 7 天有效。
   成片做完后尽快下载草稿或导出，不要长期只留 URL。
7. **事实性内容要提醒用户核实**：文案由模型生成，可能跑题或与事实不符；
   涉及医疗、法律、金融、婚姻建议等内容时不要当作专业意见交付。
8. **不要修改剪映草稿文件**：需要调整时重跑组装生成新草稿（免费），
   或复用素材 URL 重新组装。
9. **只处理用户确认的内容与素材**：不要把账号密码、证件、客户名单等敏感信息发给生成网关。
10. **脚本全部是 Python 3.9+**，只依赖标准库；不要引入 Node.js 或额外的 pip 包。

---

## 快速开始

在技能目录下执行（`python3` 需 3.9 或更高）：

```bash
# 1）先看完整费用预估（不调用任何生成接口）
python3 scripts/run_workflow.py --topic '结婚' --dry-run

# 2）确认费用后正式生成；草稿地址会打印在最后
python3 scripts/run_workflow.py --topic '结婚' \
  --api-key '<uuid>' --yes

# 3）用自己的文案，不调用文案模型
python3 scripts/run_workflow.py --topic '孤独' \
  --content-file ./copy.txt --api-key '<uuid>' --yes

# 4）只换音色 / 语速（音色必须与模型配套）
python3 scripts/run_workflow.py --topic '成长' \
  --voice zh_female_vv_uranus_bigtts --speed 0.9 \
  --api-key '<uuid>' --yes

# 5）还原原工作流的「透明 PNG 背景大字」（图片需公网可访问）
python3 scripts/run_workflow.py --topic '结婚' \
  --bg-text-image-url 'https://.../topic.png' \
  --api-key '<uuid>' --yes

# 6）组装完再导出成片（0.3 元/分钟）
python3 scripts/run_workflow.py --topic '结婚' \
  --api-key '<uuid>' --yes --export
```

产物默认在工作目录 `./jinriyulu_output/<主题词>/`：

```text
jinriyulu_output/结婚/
├── copy.json       # 主题词、完整文案、按标点拆好的 lines、LLM 用量
├── voice.json      # 逐句配音 URL、时间线、总时长
├── audio/          # 合成到本地的逐句配音
├── assets/         # 可选：上传后的背景大字图片缓存
├── draft.json      # 草稿地址、可选成片地址、步骤与警告
└── summary.json    # 时长、模型、费用、警告汇总
```

中间状态会自动复用：重跑不会重复合成已成功的音频；
要全部重来，加 `--force`（会重新计费）。

---

## 成片规格（默认值）

| 项目 | 默认值 | 说明 |
|---|---|---|
| 画布 | 1920×1080（16:9） | 与原工作流一致 |
| 文案 | 2～3 段，≤300 字 | 提示词要求每段 80～100 字；超出按句截断 |
| 拆句 | 按 `。！？；，、.!?;` 拆 | 原工作流 1844526 节点的标点集合；丢弃标点 |
| 配音 | `seed-tts-2.0` + 深夜播客，语速 1.0 | 原工作流音色不能跨平台使用 |
| 字幕字体 | 挥墨体 | 与原工作流一致 |
| 字幕字号 | 16 | 白字、黑边、居中 |
| 关键词 | 每句最后 2 字 | `#ff0303`，字号 18 |
| 长句拆分 | >8 字从中间拆两段 | 左下 `(-573,523)`、右上 `(573,-523)`，同一时长 |
| 字幕动画 | 12 种随机入场动画 | 渐显 / 羽化向右擦开 / 放大 / 向上露出 / 向下滑动 / 向下飞入 / 站起 / 逐字旋转 / 甩出 / 右上弹入 / 滑动上升 / 旋入 |
| 背景大字 | 主题词，红色 `#ff0000`，alpha 0.3 | 默认用字幕实现，循环动画「漂浮」；字号按长度自动 56/44/34/26 |
| 背景大字（图片） | 可选 `--bg-text-image-url/file` | 图片方案用 `scale=0.66`、alpha 0.3、入场 `Kira游动` |
| 画面特效 | 大雪纷飞 | 全片；可 `--no-effect` |
| 背景视频 | 星空飘雪 MP4，alpha 0.5，音量 0 | 原工作流链接已失效，换成可访问素材 |
| 背景音乐 | `shudanbg.MP3`，音量 0.3 | 原工作流 BGM 已失效，换成可访问素材 |
| 口播音量 | 1.0 | 原工作流为 2.0；可用 `--voice-volume 2` 还原 |
| 导出 | 不导出 | `--export` 才走 `gen_video` |

> 星空背景视频只有约 12 秒；配音更长时画面会在最后一帧停住，
> 但「大雪纷飞」特效会继续。想要全程动态背景时，用 `--bg-video-url` 传更长的视频。

---

## 输入

| 参数 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `--topic` | ✅ | — | 主题词，同时用作背景大字，如「结婚」「孤独」 |
| `--content-file` | ❌ | — | 自定义文案文件（UTF-8 纯文本）；传了就不调用文案模型，仍按标点拆句 |
| `--api-key` | 计费步骤必填 | 环境变量 `JCAIGC_API_KEY` | 简创 AIGC 的 apiKey（UUID） |
| `--workdir` | ❌ | `./jinriyulu_output/<主题词>` | 工作目录与续跑依据 |
| `--max-chars` | ❌ | 300 | 文案字数上限；0 表示不限制 |
| `--tts-model` | ❌ | `seed-tts-2.0` | 见 [references/billing.md](references/billing.md) |
| `--voice` | ❌ | `zh_male_shenyeboke_uranus_bigtts` | 音色 ID，必须与模型配套 |
| `--speed` | ❌ | 1.0 | 语速 0.5～2.0 |
| `--bgm-url` | ❌ | `shudanbg.MP3` | 背景音乐 |
| `--no-bgm` | ❌ | 关闭 | 不加背景音乐 |
| `--bgm-volume` | ❌ | 0.3 | 背景音乐音量 0～2 |
| `--voice-volume` | ❌ | 1.0 | 口播音量 0～2 |
| `--bg-video-url` | ❌ | 星空飘雪 MP4 | 背景视频 |
| `--no-bg-video` | ❌ | 关闭 | 不加背景视频（纯黑背景） |
| `--bg-video-alpha` | ❌ | 0.5 | 背景视频透明度 0～1 |
| `--effect` | ❌ | 大雪纷飞 | 画面特效名；需在剪映特效清单内 |
| `--no-effect` | ❌ | 关闭 | 不加画面特效 |
| `--bg-text-image-url` | ❌ | — | 背景大字透明 PNG 的 URL（还原原工作流） |
| `--bg-text-image-file` | ❌ | — | 背景大字 PNG 本地路径；会先上传（0.002 元起） |
| `--no-bg-text` | ❌ | 关闭 | 不加背景大字 |
| `--bg-text-font` | ❌ | 挥墨体 | 背景大字字体（字幕方案） |
| `--bg-text-font-size` | ❌ | 0（自动） | 背景大字号；短主题自动更大 |
| `--bg-text-color` | ❌ | `#ff0000` | 背景大字颜色 |
| `--bg-text-alpha` | ❌ | 0.3 | 背景大字透明度 0～1 |
| `--bg-text-animation` | ❌ | 漂浮 | 背景大字循环动画；`none` 表示不加 |
| `--seed` | ❌ | — | 固定随机入场动画，便于复现；不传则每次随机 |
| `--export` | ❌ | 关闭 | 组装后导出成片（收费） |
| `--poll-timeout` | ❌ | 900 | 导出轮询超时秒数 |
| `--dry-run` / `--yes` | — | — | 预估 / 确认计费 |
| `--force` | ❌ | 关闭 | 忽略已有状态，全部重做 |

完整参数见 `python3 scripts/run_workflow.py --help`；分阶段脚本的参数见各自 `--help`。

---

## 脚本

| 脚本 | 作用 | 计费 |
|---|---|---|
| `scripts/run_workflow.py` | 一键编排三个阶段；`--dry-run` 看完整预估 | 取决于阶段 |
| `scripts/generate_copy.py` | 生成文案 + 按标点拆句 | LLM（有 `--content-file` 时免费） |
| `scripts/generate_voice.py` | 逐句 TTS + 上传 + `audio_timelines` | TTS + 上传 |
| `scripts/assemble_draft.py` | 创建草稿、加背景视频/BGM/口播/特效/大字/字幕、保存、可选导出 | 免费（大字图片上传/导出除外） |
| `scripts/call_api.py` | 剪映小助手 / 生成网关通用调用器（调试用） | 视接口 |
| `scripts/_common.py` | HTTP、数据生成器、成本、拆句、字幕分段、时间线 | — |
| `scripts/prompts.py` | 原工作流的情感文案系统提示词 | — |

分阶段运行示例：

```bash
# 文案（计费；有 content-file 时免费）
python3 scripts/generate_copy.py --topic '结婚' --dry-run
python3 scripts/generate_copy.py --topic '结婚' --api-key '<uuid>' --yes

# 配音（计费；先 --dry-run）
python3 scripts/generate_voice.py --workdir ./jinriyulu_output/结婚 --dry-run
python3 scripts/generate_voice.py --workdir ./jinriyulu_output/结婚 \
  --api-key '<uuid>' --yes

# 组装（免费）
python3 scripts/assemble_draft.py --workdir ./jinriyulu_output/结婚
```

通用接口调试：

```bash
python3 scripts/call_api.py --endpoint create_draft --data '{"width":1920,"height":1080}'
python3 scripts/call_api.py --endpoint get_effects --data '{"mode":0}'
python3 scripts/call_api.py --endpoint audio_timelines \
  --data '{"links":["https://.../a.mp3"]}'
python3 scripts/call_api.py --path /chat/completions --api-key '<uuid>' \
  --data '{"model":"gemini-3.5-flash-lite","messages":[{"role":"user","content":"你好"}],"stream":false}'
```

---

## 与原始扣子工作流的对应

| 原工作流节点 | 原接口 | 本技能 |
|---|---|---|
| 122598 大模型 | 豆包·1.5·Pro·32k | `/v1/chat/completions`（`generate_copy.py`） |
| 1844526 代码_字幕切割_1 | code | `common.split_script` |
| 118941 画板_背景大字 | 画板 | 默认红色半透明大字字幕；可 `--bg-text-image-*` |
| 161447 cutout（背景大字抠图） | 抠图 | 默认不需要；图片方案由用户提供透明 PNG |
| 1256633 speech_synthesis_1 | speech_synthesis | `/v1/audio/speech` + `upload_file` |
| 1906869 get_audio_duration_1 | get_audio_duration | `audio_timelines`（一次测完） |
| 134481 代码 | code | `common.build_caption_segments` + `audio_infos`/`timelines` |
| 191539 / 137494 | create_draft / save_draft | 同名接口 |
| 162860 / 116495 / 1611172 | add_videos / add_audios ×2 | 同名接口 |
| 136720 / 146360 / 113974 | str_to_list / effect_infos / add_effects | 同名接口，`大雪纷飞` |
| 167516 / 176256 / 163142 | str_to_list / imgs_infos / add_images | 仅图片方案使用 |
| 200446 / 1219276 | keyframes_infos / add_keyframes | 图片方案改用 `add_images.alpha`，不再加透明度关键帧 |
| 130518 循环（195958 / 163288 / 105844） | caption_infos / add_captions / code | 按位置分组后批量 `add_captions`，保留逐条动画 |
| 100001 / 900001 | start / end | `run_workflow.py` 参数 + `summary.json` |

逐节点（26 个节点 ID）见 [references/workflow-mapping.md](references/workflow-mapping.md)。

### 有意为之的差异

| 原工作流 | 本技能 | 原因 |
|---|---|---|
| 豆包·1.5·Pro·32k | `gemini-3.5-flash-lite` | capcut-mate-skill 只接入这一个文案模型 |
| Coze 音色 `7468512265151725595` | `seed-tts-2.0` + 深夜播客 | Coze 音色 ID 不能跨平台使用；提示词要求「深夜促膝长谈」 |
| 画板 + 抠图 + 图片 + 透明度关键帧 | 默认红色半透明大字字幕（循环「漂浮」） | 没有可用的文字排版/抠图接口；字幕方案零上传、零图片费用 |
| 原背景视频 / BGM（扣子临时链接） | 星空飘雪 MP4 + `shudanbg.MP3` | 原链接 2026-11 实测 404 |
| 口播与 BGM 音量 2.0 | 口播 1.0、BGM 0.3（可改回 2.0） | 替换后的 BGM 较响，避免盖住口播 |
| 每个字幕片段一次 `add_captions` | 按字幕位置分组（3 类位置） | 减少接口调用；逐条入场动画通过 captions 项保留 |
| `get_audio_duration` 批量逐条测时长 | `audio_timelines` 一次测完并生成连续时间线 | 更少的请求，结果等价 |
| 字幕拆分代码里 `/g` 正则 `test` 的状态问题 | 按标点一次性拆分的健壮实现 | 正常文案结果一致，连续标点不会漏拆 |
| 批处理并发 10 | 顺序执行 + 失败重试 | 降低限流与草稿锁冲突的概率 |

---

## 计费（重要）

| 步骤 | 服务 | 单价 | 典型费用 |
|---|---|---|---|
| 文案 | LLM `gemini-3.5-flash-lite` | 输入 2.25、输出 18.75 元/百万 token | 约 0.005～0.02 元 |
| 配音 | `seed-tts-2.0` | 2.8 元/万字符 | 300 字 ≈ 0.08 元 |
| 上传 | `upload_file` | 0.005 元/MB，最低 0.002 | 50 段 ≈ 0.10 元 |
| 背景大字图片 | `upload_file` | 0.005 元/MB，最低 0.002 | 0 或 0.002 元 |
| 导出 | `gen_video` | 0.3 元/分钟 | 75 秒 ≈ 0.38 元 |

完整价目、典型组合与省钱建议见 [references/billing.md](references/billing.md)。
**任何计费步骤前都要先把数量和费用告诉用户，得到确认后再加 `--yes`。**

---

## 结果交付

完成后向用户交付：

1. **`draft_url`**：打印在 `assemble_draft.py` 最后一行，也在 `summary.json` 的 `draft_url`；
2. 主题词、句数、字幕条数、画布尺寸、总时长；
3. 使用的模型（LLM / TTS / 音色 / 语速）与背景大字方案（字幕 / 图片）；
4. 费用拆分：文案、配音、上传、大字图片、导出，以及合计；
5. 警告（哪些地方降级了，例如文案过短、背景视频冻结、导出失败）；
6. 下一步：用「开源剪映小助手」把草稿下载到本机剪映草稿箱后再打开；
   需要 MP4 时另行走导出（收费）。

如果用户只要文案，不想出草稿，可以只跑 `generate_copy.py`，
不加 `--yes` 就不会产生任何生成费用（有 `--content-file` 时连模型都不调用）。

---

## 安全边界

- 只把用户明确提供的主题词、文案、素材发给接口；不要发送账号密码、验证码、Cookie、Token、
  证件、客户名单等敏感信息。
- `apiKey` 只在用户主动提供时使用；不要打印完整 key，不要写入仓库。
- 只使用固定 API 域名：`capcut-mate.jcaigc.cn` 与 `api.jcaigc.cn`。不接受任意 API 主机。
- 背景音乐/视频/大字图片等素材 URL 由用户决定；不要从不信任的来源安装草稿文件。
- 模型生成的文案可能不适合直接发布，交付时提醒用户按平台规范自查。

---

## 参考文件

| 文件 | 内容 |
|---|---|
| [references/workflow-mapping.md](references/workflow-mapping.md) | 26 个节点的逐项对照、参数来源与差异 |
| [references/api.md](references/api.md) | 剪映小助手与生成网关接口、字段与示例 |
| [references/billing.md](references/billing.md) | 价目表、典型组合、确认规则 |
| [references/troubleshooting.md](references/troubleshooting.md) | 常见错误码、续跑、URL 过期处理 |

## 许可

本技能以 MIT 发布；后端 [CapCut Mate](https://github.com/Hommy-master/capcut-mate) 为 Apache-2.0。
原始工作流由「JCAIGC_JinRiYuLu_98」提供，仅作对照。
