---
name: viral-booklist-video-advanced
description: 用书名一键生成「爆款书单视频（高级版）」剪映草稿：大模型生成 8 本名著、8 张封面扇形滑入、约 200 字金句、逐句中英双语字幕与配音、翻书入场、反向旋转金色边框、水波纹与金粉闪闪特效，成片 1920×1080。工作流里能对应的节点全部改用开源剪映小助手（CapCut Mate）接口，豆瓣搜书改用 AI 生成封面，脚本全部为 Python。触发词：爆款书单视频高级版、书单高级版、书单号、8本书、扇形封面、翻书入场、金色边框、金粉闪闪、水波纹、中英字幕、书单配音、剪映书单草稿、booklist video advanced。
description_zh: 用书名一键生成「爆款书单视频（高级版）」剪映草稿：大模型生成 8 本名著、8 张封面扇形滑入、约 200 字金句、逐句中英双语字幕与配音、翻书入场、反向旋转金色边框、水波纹与金粉闪闪特效，成片 1920×1080。工作流里能对应的节点全部改用开源剪映小助手（CapCut Mate）接口，豆瓣搜书改用 AI 生成封面，脚本全部为 Python。触发词：爆款书单视频高级版、书单高级版、书单号、8本书、扇形封面、翻书入场、金色边框、金粉闪闪、水波纹、中英字幕、书单配音、剪映书单草稿、booklist video advanced。
description_en: "One-click viral booklist video (advanced) draft for CapCut/Jianying: generate eight classic titles, fan eight covers into frame, write a ~200-character quote montage, synthesize per-line Chinese voiceover with bilingual subtitles, flip-in main cover, counter-rotating gold frame, water-ripple and gold-sparkle effects on a 1920×1080 canvas. Every editable workflow node maps to the open-source CapCut Mate API (the Douban cover lookup is replaced by AI-generated covers); all scripts are Python. Triggers: booklist video advanced, eight-book fan, flip-book cover, gold frame, gold sparkle, water ripple, bilingual subtitles, Jianying booklist draft."
slug: viral-booklist-video-advanced
version: 1.0.0
displayName: 爆款书单视频（高级版）
display_name: 爆款书单视频（高级版）
display_name_en: Viral Booklist Video (Advanced)
summary: 输入书名，自动生成 8 本名著与封面、约 200 字金句、逐句配音与中英字幕，组装 1920×1080 剪映草稿：封面扇形滑入、翻书入场、双圈反向旋转金色边框、水波纹与金粉闪闪。基于开源 CapCut Mate，Python 实现。
tags:
  - 书单视频
  - 爆款书单
  - 高级版
  - 剪映草稿
  - CapCut Mate
  - 翻书
  - 金色边框
  - 金粉闪闪
  - 水波纹
  - 中英字幕
  - 语音合成
  - 图像生成
license: MIT
homepage: https://github.com/Hommy-master/capcut-mate
disable: false
---

# 爆款书单视频（高级版）

输入一个**书名**（可选作者），自动产出一条可以直接在剪映里继续编辑的书单视频草稿：

- **1920×1080 横屏**，深色背景视频铺满全片；
- 开场 **8 本书封面扇形滑入**，用户的书固定在第 3 本；
- 约 **200 字金句**，一句一行，逐句配音；
- 开场白结束时主封面**放大并旋转**、叠加**水波纹**；
- 第二句起显示 **中英双语字幕**，同时翻开主封面、书名作者出现在右上；
- 主封面外有两圈**金色边框反向旋转**；
- 全片叠加**金粉闪闪**；
- 输出 `draft_url`，可在剪映中打开、继续修改或导出。

本技能是扣子工作流 **SUTUI_ShuDan_video_566（一键生成书单类视频【高级版】）**
的 Python 复刻版。除豆瓣搜书外，工作流里的接口节点都换成了 capcut-mate-skill
的对应接口；豆瓣搜书改用同网关的大语言模型 + 图像生成（也可传真实封面）。
逐节点见 [references/workflow-mapping.md](references/workflow-mapping.md)。

---

## 硬规则（必须遵守）

1. **固定域名**：草稿、数据生成与素材上传只用
   `https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1`；
   文案、图像、语音走 `https://api.jcaigc.cn/v1`。不要换域名，也不要把两类接口混用。
2. **时间单位是微秒**：1 秒 = `1000000`。脚本内部已经处理，手工调接口时务必注意。
3. **先确认费用，再执行计费步骤**：
   - 图像：默认 `doubao-seedream-5-0-flash` **0.12 元/张**，8 张 ≈ **0.96 元**；
   - 语音合成：默认 `seed-tts-2.0` **2.8 元/万字符**；
   - 音频/边框上传：**0.005 元/MB，单次最低 0.002 元**；
   - 文案/翻译 LLM：`gemini-3.5-flash-lite`，输入 2.25、输出 18.75 元/百万 token；
   - 导出 `gen_video`：**0.3 元/分钟**（VIP 0.24、SVIP 0.18）。
   先跑 `--dry-run` 把张数、字符数和预估费用报给用户，得到确认后再加 `--yes`。
4. **apiKey 只在用户主动提供时使用**，不要猜测、不要写进日志或提交到仓库。
   用户没有 key 时引导到 <https://jcaigc.cn> 获取。
   原工作流里内置的 `gen_video` token **不可复用**，本技能只用用户自己的 key。
5. **只交付草稿，不要谎称已生成 MP4**。默认输出的是剪映草稿 `draft_url`；
   需要 MP4 时显式加 `--export`（收费），或之后用剪映小助手导出。
6. **素材 URL 是临时的**：图像生成结果与上传后的签名 URL 通常约 7 天有效。
   成片做完后尽快下载草稿或导出，不要长期只留 URL。
7. **事实性内容要提醒用户核实**：书名、作者、金句由模型生成，可能有误；
   涉及历史、医疗、法律、金融等内容时不要当作事实交付。
8. **不要修改剪映草稿文件**：需要调整时重跑组装生成新草稿（免费），
   或复用素材 URL 重新组装。
9. **只处理用户确认的内容与素材**：不要把账号密码、证件、客户名单等敏感信息发给生成网关。
10. **脚本全部是 Python 3.9+**，只依赖标准库；不要引入 Node.js 或额外的 pip 包。

---

## 快速开始

在技能目录下执行（`python3` 需 3.9 或更高）：

```bash
# 1）先看完整费用预估（不调用任何生成接口）
python3 scripts/run_workflow.py \
  --book '活着' --author '余华' \
  --api-key '<uuid>' --dry-run

# 2）确认费用后正式生成；草稿地址会打印在最后
python3 scripts/run_workflow.py \
  --book '活着' --author '余华' \
  --api-key '<uuid>' --yes

# 3）自备真实封面（建议 8 个 URL，第 3 个是用户书），省掉 0.96 元封面费
python3 scripts/run_workflow.py \
  --book '小王子' --author '圣埃克苏佩里' \
  --cover-urls 'https://a.jpg,https://b.jpg,https://c.jpg,https://d.jpg,https://e.jpg,https://f.jpg,https://g.jpg,https://h.jpg' \
  --api-key '<uuid>' --yes

# 4）用自己的文案，不调用金句模型
python3 scripts/run_workflow.py \
  --book '围城' --author '钱钟书' \
  --content-file ./copy.txt --api-key '<uuid>' --yes

# 5）组装完再导出成片（0.3 元/分钟）
python3 scripts/run_workflow.py \
  --book '活着' --author '余华' \
  --api-key '<uuid>' --yes --export
```

产物默认在工作目录 `./shudan_advanced_output/<书名>/`：

```text
shudan_advanced_output/活着/
├── books.json      # 8 本书名/作者/封面 URL
├── copy.json       # 金句、中英翻译、字幕文本
├── voice.json      # 逐句配音 URL、时间线、timeline1~4
├── audio/          # 合成到本地的配音
├── assets/         # 本地生成的金色圆环边框 + 上传缓存
├── draft.json      # 草稿地址、可选成片地址、步骤与警告
└── summary.json    # 时长、模型、费用、警告汇总
```

中间状态会自动复用：重跑不会重复生成已成功的图片/配音；
要全部重来，加 `--force`（会重新计费）。

---

## 成片规格（默认值）

| 项目 | 默认值 | 说明 |
|---|---|---|
| 画布 | 1920×1080（16:9） | 与原工作流一致 |
| 书籍 | 8 本，用户书固定第 3 本 | 可用 `--count` 调整（布局仍按 8 张位置） |
| 金句 | 约 200 字，提示词要求每句 ≤15 字 | 第一句固定「今天要分享的是：《书名》」；超长句按标点拆分（硬上限 24 字） |
| 字幕 | 第二句起，中文 + 英文 | 第一句按原工作流不出字幕 |
| 封面 | 8 张 AI 装饰封面（2:3） | 可 `--cover-urls` 换真实封面 |
| 开场 | 8 张封面扇形滑入 | 位移关键帧，X 从 -2800 到 2100 |
| 主封面 | 翻书入场 1.3 秒 | 左下角，缩放 0.33 |
| 边框 | 本地金色圆环 PNG | 双圈虚线 + 刻度 + 菱形；可 `--border-image-url` |
| 旋转 | 两圈反向旋转（0/180/360） | 跟随主封面出现 |
| 特效 | 水波纹 + 金粉闪闪 | 可 `--no-effects` |
| 配音 | `seed-tts-2.0` + Vivi，语速 1.0 | 可换模型/音色，但必须配套 |
| 背景音乐 | 默认工作流 MP3，音量 0.3 | 可 `--bgm-url` / `--no-bgm` |
| 背景视频 | 默认工作流 MP4，音量 0 | 可 `--bg-video-url` / `--no-bg-video` |
| 导出 | 不导出 | `--export` 才走 `gen_video` |

---

## 输入

| 参数 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `--book` | ✅ | — | 书名 |
| `--author` | ❌ | 模型给出 | 作者；不填时用大模型返回的作者，仍为空则写「佚名」 |
| `--api-key` | 计费步骤必填 | 环境变量 `JCAIGC_API_KEY` | 简创 AIGC 的 apiKey（UUID） |
| `--workdir` | ❌ | `./shudan_advanced_output/<书名>` | 工作目录与续跑依据 |
| `--count` | ❌ | 8 | 书籍/封面数量（至少 3，用户书固定第 3 本） |
| `--cover-urls` | ❌ | — | 自备封面 URL，逗号分隔或重复传入 |
| `--cover-file` | ❌ | — | 从文本文件读取封面 URL |
| `--no-covers` | ❌ | 关闭 | 不生成封面（草稿跳过封面相关画面） |
| `--image-model` | ❌ | `doubao-seedream-5-0-flash` | 见 [references/billing.md](references/billing.md) |
| `--image-size` | ❌ | `1080x1620` | 封面生成尺寸（2:3） |
| `--content-file` | ❌ | — | 自定义文案，一句一行 |
| `--no-translate` | ❌ | 关闭 | 不做中英互译，字幕只用中文 |
| `--max-lines` | ❌ | 40 | 最多保留多少句 |
| `--tts-model` | ❌ | `seed-tts-2.0` | 见 [references/billing.md](references/billing.md) |
| `--voice` | ❌ | `zh_female_vv_uranus_bigtts` | 音色 ID，必须与模型配套 |
| `--speed` | ❌ | 1.0 | 语速 0.5～2.0 |
| `--bgm-url` | ❌ | 工作流默认 MP3 | 背景音乐 |
| `--no-bgm` | ❌ | 关闭 | 不加背景音乐 |
| `--bg-video-url` | ❌ | 工作流默认 MP4 | 背景视频 |
| `--no-bg-video` | ❌ | 关闭 | 不加背景视频 |
| `--border-image-url` | ❌ | 本地生成 | 自定义边框图片 |
| `--no-border` | ❌ | 关闭 | 不加边框及其关键帧 |
| `--no-effects` | ❌ | 关闭 | 不加金粉闪闪/水波纹 |
| `--export` | ❌ | 关闭 | 组装后导出成片（收费） |
| `--poll-timeout` | ❌ | 900 | 导出轮询超时秒数 |
| `--dry-run` / `--yes` | — | — | 预估 / 确认计费 |
| `--force` | ❌ | 关闭 | 忽略已有状态，全部重做 |

完整参数见 `python3 scripts/run_workflow.py --help`；分阶段脚本的参数见各自 `--help`。

---

## 脚本

| 脚本 | 作用 | 计费 |
|---|---|---|
| `scripts/run_workflow.py` | 一键编排四个阶段；`--dry-run` 看完整预估 | 取决于阶段 |
| `scripts/generate_books.py` | 8 本书名/作者 + 封面生成 + 封面整理 | LLM + 图像 |
| `scripts/generate_copy.py` | 金句 + 中英互译 | LLM |
| `scripts/generate_voice.py` | 逐句 TTS + 上传 + `audio_timelines` + 时间线切割 | TTS + 上传 |
| `scripts/make_frame.py` | 本地生成金色圆环边框 PNG | 免费 |
| `scripts/assemble_draft.py` | 创建草稿、加图片/关键帧/音频/字幕/特效、保存、可选导出 | 免费（边框上传/导出除外） |
| `scripts/call_api.py` | 剪映小助手 / 生成网关通用调用器（调试用） | 视接口 |
| `scripts/_common.py` | HTTP、数据生成器封装、成本、文本解析、时间线 | — |
| `scripts/prompts.py` | 三段提示词与封面提示词，可直接微调 | — |

分阶段运行示例：

```bash
# 书名与封面（计费；先 --dry-run）
python3 scripts/generate_books.py --book '活着' --author '余华' \
  --api-key '<uuid>' --dry-run
python3 scripts/generate_books.py --book '活着' --author '余华' \
  --api-key '<uuid>' --yes

# 金句与字幕（计费；先 --dry-run）
python3 scripts/generate_copy.py --workdir ./shudan_advanced_output/活着 --dry-run
python3 scripts/generate_copy.py --workdir ./shudan_advanced_output/活着 \
  --api-key '<uuid>' --yes

# 配音（计费；先 --dry-run）
python3 scripts/generate_voice.py --workdir ./shudan_advanced_output/活着 --dry-run
python3 scripts/generate_voice.py --workdir ./shudan_advanced_output/活着 \
  --api-key '<uuid>' --yes

# 组装（免费）
python3 scripts/assemble_draft.py --workdir ./shudan_advanced_output/活着

# 只生成边框 PNG
python3 scripts/make_frame.py --output ./frame.png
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
| 随机生成 8 本书的书名 | 豆包·1.5·Pro | `/v1/chat/completions`（`generate_books.py`） |
| 搜索每一本书的封面 | 豆瓣搜书 | 无对应接口 → LLM + `/v1/images/generations`；可 `--cover-urls` |
| 书本金句生成 | DeepSeek-V3.2 | `/v1/chat/completions`（`generate_copy.py`） |
| 中英互译 | 豆包·1.5·Pro | `/v1/chat/completions`（`generate_copy.py`） |
| 批处理语音合成 | `speech_synthesis` | `/v1/audio/speech` + `upload_file` |
| 获取音频时间线 | `audio_timelines` | `audio_timelines` |
| 字幕格式整理 | `caption_infos` | `caption_infos` |
| 创建/保存草稿 | `create_draft` / `save_draft` | 同名接口 |
| 添加图片/视频/音频/字幕/特效 | `add_images` / `add_videos` / `add_audios` / `add_captions` / `add_effects` | 同名接口 |
| 图片/音频/视频/特效/关键帧数据 | `imgs_infos` / `audio_infos` / `video_infos` / `effect_infos` / `keyframes_infos` | 同名接口 |
| 字符串转列表 / 提取链接 | `str_to_list` / `get_url` | 同名接口 |
| 时间线切割 / 8 张图片 offsets | code 节点 | `make_timelines` / `cover_offsets` |
| 批量添加图片/关键帧 | batch + `add_*` | 逐张循环调用 |
| 导出 | `gen_video` | `gen_video` + `gen_video_status`（可选） |

逐节点（含 94 个节点 ID）见 [references/workflow-mapping.md](references/workflow-mapping.md)。

### 有意为之的差异

| 原工作流 | 本技能 | 原因 |
|---|---|---|
| 豆包 / DeepSeek-V3.2 | `gemini-3.5-flash-lite` | capcut-mate-skill 只接入这一个文案模型 |
| 豆瓣真实封面 | AI 装饰封面 / 用户自备 | 没有图书搜索接口；AI 封面不写文字，避免乱码 |
| Coze 音色 ID | `seed-tts-2.0` + Vivi | Coze 音色不能跨平台使用 |
| 过期边框图片链接 | 本地生成金色圆环 PNG | 原链接 2026-11 返回 403 |
| 背景视频最后添加 | 背景视频最先添加 | 后添加的轨道在上层，最后加会盖住图片 |
| 中英互译第一项为空直接进字幕 | 过滤空文本后再进字幕 | 实测空文本会让 `add_captions` 报 2018 |
| 固定 api_token | 用户自己的 apiKey | 不复制他人密钥 |
| 批处理并发 10 | 顺序执行 + 重试 | 降低限流与草稿锁冲突 |

---

## 计费（重要）

| 步骤 | 服务 | 单价 | 典型费用 |
|---|---|---|---|
| 书名/金句/翻译 | LLM `gemini-3.5-flash-lite` | 输入 2.25、输出 18.75 元/百万 token | 合计约 0.03～0.06 元 |
| 封面 | `doubao-seedream-5-0-flash` | 0.12 元/张 | 8 张 ≈ 0.96 元 |
| 配音 | `seed-tts-2.0` | 2.8 元/万字符 | 240 字 ≈ 0.07 元 |
| 上传 | `upload_file` | 0.005 元/MB，最低 0.002 | 18 次 ≈ 0.04 元 |
| 导出 | `gen_video` | 0.3 元/分钟 | 60 秒 ≈ 0.30 元 |

完整价目、三种典型组合与省钱建议见 [references/billing.md](references/billing.md)。
**任何计费步骤前都要先把数量和费用告诉用户，得到确认后再加 `--yes`。**

---

## 结果交付

完成后向用户交付：

1. **`draft_url`**：打印在 `assemble_draft.py` 最后一行，也在 `summary.json` 的 `draft_url`；
2. 书名、作者、8 本书名、画布尺寸、总时长、句数/封面数/字幕数；
3. 使用的模型（LLM / 图像 / TTS / 音色 / 语速）；
4. 费用拆分：书名封面、文案、配音、边框上传、导出，以及合计；
5. 警告（哪些地方降级了，例如封面生成失败、没有翻译、只有一段配音）；
6. 下一步：用「开源剪映小助手」把草稿下载到本机剪映草稿箱后再打开；
   需要 MP4 时另行走导出（收费）。

如果用户只要书名/文案，不想出草稿，可以只跑 `generate_books.py` +
`generate_copy.py`，不加 `--yes` 就不会进入配音和组装。

---

## 安全边界

- 只把用户明确提供的书名、作者、文案、素材发给接口；不要发送账号密码、验证码、Cookie、Token、
  证件、客户名单等敏感信息。
- `apiKey` 只在用户主动提供时使用；不要打印完整 key，不要写入仓库。
- 只使用固定域名：`capcut-mate.jcaigc.cn` 与 `api.jcaigc.cn`。不接受任意 API 主机。
- 图像提示词、配音文本、书名等都会发送到生成网关；不符合用户预期时先停下列给用户确认。
- 模型生成的书籍内容与金句可能不准确，交付时提醒用户核实。
- 下载/安装草稿请使用受信任的剪映小助手下载器；不要把来源不明的草稿文件安装到本机。

---

## 参考文件

| 文件 | 内容 |
|---|---|
| [references/workflow-mapping.md](references/workflow-mapping.md) | 94 个节点的逐项对照、参数来源与差异 |
| [references/api.md](references/api.md) | 剪映小助手与生成网关接口、字段与示例 |
| [references/billing.md](references/billing.md) | 价目表、典型组合、确认规则 |
| [references/troubleshooting.md](references/troubleshooting.md) | 常见错误码、续跑、URL 过期处理 |

## 许可

本技能以 MIT 发布；后端 [CapCut Mate](https://github.com/Hommy-master/capcut-mate) 为 Apache-2.0。
原始工作流由「SUTUI_ShuDan_video_566」提供，仅作对照。
