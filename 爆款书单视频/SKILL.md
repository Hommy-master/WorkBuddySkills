---
name: viral-booklist-video
description: 用书名和作者一键生成「爆款书单视频（铅笔画风格）」剪映草稿。自动提取名著金句或写 1000～1200 字口播稿，按标点分句，为每句生成铅笔简笔画配图与逐句配音，拼成 1440×1080 草稿：顶部四段进度标签、逐句字幕、金粉闪闪特效、配音时间轴。基于开源 CapCut Mate 草稿接口与简创 AIGC 生成网关，脚本全部为 Python。触发词：爆款书单视频、书单号、书单视频、铅笔画风格、简笔画书单、三分钟读书、名著金句、书单文案、书单配音、剪映书单草稿、booklist video。
description_zh: 用书名和作者一键生成「爆款书单视频（铅笔画风格）」剪映草稿。自动提取名著金句或写 1000～1200 字口播稿，按标点分句，为每句生成铅笔简笔画配图与逐句配音，拼成 1440×1080 草稿：顶部四段进度标签、逐句字幕、金粉闪闪特效、配音时间轴。基于开源 CapCut Mate 草稿接口与简创 AIGC 生成网关，脚本全部为 Python。触发词：爆款书单视频、书单号、书单视频、铅笔画风格、简笔画书单、三分钟读书、名著金句、书单文案、书单配音、剪映书单草稿、booklist video。
description_en: "One-click viral booklist video (pencil-sketch style) drafts for CapCut/Jianying: extract book quotes or write a 1000–1200 character voiceover script, split it into short lines, generate a pencil sketch per line plus per-line TTS, and assemble a 1440×1080 draft with a four-section progress header, subtitles, gold-sparkle effect and a voiceover timeline. Python-only, built on the open-source CapCut Mate draft API and JCAIGC generation gateway. Triggers: booklist video, pencil sketch book video, book quotes, three-minute book summary, Jianying booklist draft."
slug: viral-booklist-video
version: 1.0.0
displayName: 爆款书单视频（铅笔画风格）
display_name: 爆款书单视频（铅笔画风格）
display_name_en: Viral Booklist Video (Pencil Sketch)
summary: 输入书名 + 作者，自动生成金句/口播稿、简笔画配图、逐句配音，并组装成剪映草稿；顶部有四个板块进度标签，画面带金粉特效。基于开源 CapCut Mate 与简创 AIGC 网关，Python 实现。
tags:
  - 书单视频
  - 爆款书单
  - 铅笔画
  - 简笔画
  - 剪映草稿
  - CapCut Mate
  - 三分钟读书
  - 名著金句
  - 语音合成
  - 图像生成
license: MIT
homepage: https://github.com/Hommy-master/capcut-mate
disable: false
---

# 爆款书单视频（铅笔画风格）

输入**书名**和**作者**，自动产出一条可以直接在剪映里继续编辑的书单视频草稿：

- 1440×1080 横屏，白色画布；
- 开头先分享一句书名，随后是金句感悟或 1000～1200 字口播稿；
- 每句话配一张“现代写实 + 简笔画”风格的纯白背景配图，逐句切换并轻微放大；
- 每句话有独立字幕和配音，时间轴严格对齐；
- 顶部四个板块标签（≤6 字）作为进度导航；
- 全片叠加「金粉闪闪」特效；
- 输出 `draft_url`，可在剪映中打开、继续修改或导出。

本技能是扣子工作流 **JCAIGC_ShuDanAnHei_493（书单视频-铅笔画风格）** 的 Python 复刻版。原始工作流文件保留在
[Workflow-JCAIGC_ShuDanAnHei_493-draft-5931/](Workflow-JCAIGC_ShuDanAnHei_493-draft-5931/)，
逐节点对照见 [references/workflow-mapping.md](references/workflow-mapping.md)。

---

## 硬规则（必须遵守）

1. **固定域名**：草稿与素材接口只用 `https://capcut-mate.jcaigc.cn/openapi/capcut-mate/v1`；
   文案、图像、语音、上传走 `https://api.jcaigc.cn/v1`。不要换域名，也不要把两类接口混用。
2. **时间单位是微秒**：1 秒 = `1000000`。脚本内部已经处理，手工调接口时务必注意。
3. **先确认费用，再执行计费步骤**：
   - 图像生成：默认 `doubao-seedream-5-0-flash` **0.12 元/张**；
   - 语音合成：默认 `seed-tts-2.0` **2.8 元/万字符**；
   - 音频上传 `upload_file`：**0.005 元/MB，单次最低 0.002 元**；
   - 文案/描述词 LLM：`gemini-3.5-flash-lite`，输入 2.25、输出 18.75 元/百万 token。
   先跑 `--dry-run` 把张数、字符数和预估费用报给用户，得到确认后再加 `--yes`。
4. **apiKey 只在用户主动提供时使用**，不要猜测、不要写进日志或提交到仓库。
   用户没有 key 时引导到 <https://jcaigc.cn> 获取。文案可以用 `--auto-text` / `--content-file` 绕过，
   但配图和配音仍然需要 apiKey。
5. **只交付草稿，不要谎称已生成 MP4**。本技能输出的是剪映草稿 `draft_url`；
   下载到本机草稿箱请用「开源剪映小助手」技能（CapCut Mate 的下载器），导出成片需要另外走 `gen_video`（收费）。
6. **素材 URL 是临时的**：图像生成结果与上传后返回的签名 URL 通常约 7 天有效。
   成片做完后尽快下载草稿或导出，不要长期只留 URL。
7. **事实性内容要提醒用户核实**：书名、作者、书中情节由模型生成，可能有误；涉及历史、医疗、法律、
   金融等内容时不要当作事实交付。
8. **不要修改剪映草稿文件**：需要调整时重跑脚本生成新草稿，或复用素材 URL 重新组装。
9. **只处理用户确认的内容与素材**：不要把账号密码、证件、客户名单等敏感信息发给生成网关。
10. **脚本全部是 Python 3.9+**，只依赖标准库；不要引入 Node.js 或额外的 pip 包。

---

## 快速开始

在技能目录下执行（`python3` 需 3.9 或更高）：

```bash
# 1）先看文案和费用预估（文案生成会产生少量 LLM 费用；不想花这笔钱可用 --content-file）
python3 scripts/run_workflow.py \
  --book '人性的弱点' --author '卡耐基' \
  --api-key '<uuid>' --dry-run

# 2）向用户确认费用后正式生成；草稿地址会打印在最后
python3 scripts/run_workflow.py \
  --book '人性的弱点' --author '卡耐基' \
  --api-key '<uuid>' --yes

# 3）使用现成文案（不调用文案 LLM，但配图/配音仍需 apiKey）
python3 scripts/run_workflow.py \
  --book '小王子' --author '圣埃克苏佩里' \
  --content-file ./copy.txt --api-key '<uuid>' --yes

# 4）自定义文案、指定音色、显示 IP 水印
python3 scripts/run_workflow.py \
  --book '活着' --author '余华' \
  --auto-text '今天要分享的是：《活着》……' \
  --voice zh_male_shenyeboke_uranus_bigtts \
  --ip-name '姬先森' --api-key '<uuid>' --yes
```

产物默认在工作目录 `./booklist_output/<书名>/`：

```text
booklist_output/人性的弱点/
├── copy.json        # 文案、分句、四个板块标签
├── scenes.json      # 每句描述词 + 配图 URL / 本地文件 / 尺寸
├── voice.json       # 每句配音 URL + 精确时长
├── images/          # 下载到本地的配图（用于探测尺寸）
├── audio/           # 合成到本地的配音
├── draft.json       # 草稿地址与各阶段返回的 segment_ids
└── summary.json     # 时长、模型、费用、警告汇总
```

中间状态会自动复用：重跑 `run_workflow.py --yes` 不会重复生成已成功的图片和配音。
要全部重来，加 `--force`（会重新计费）。

---

## 成片规格（默认值）

| 项目 | 默认值 | 说明 |
|---|---|---|
| 画布 | 1440×1080（4:3） | 与原工作流一致，可用 `--width/--height` 调整 |
| 文案 | 金句提取约 200 字；兜底 1000～1200 字口播稿 | `--mode auto/quote/long` |
| 分句 | 每句 ≤25 字，短句同句合并 | 与原工作流 25 字上限一致，且不丢字 |
| 配图 | 每句 1 张，纯白背景简笔画，铺满画布 | 默认 `doubao-seedream-5-0-flash` |
| 图片动画 | 入场“放大” 0.3 秒 | `add_images` |
| 字幕 | 8 号字、黑色、居中、底部 | 位置 `transform_y = -780`（1080 画布） |
| 顶部标签 | 4 个板块、每个 ≤6 字，灰色圆角底 | 用字幕实现，替代原画板的背景图 |
| 特效 | 金粉闪闪，覆盖全片 | 可 `--no-effect` 关闭 |
| 配音 | `seed-tts-2.0` + Vivi，语速 1.2 | 可换模型/音色，但必须配套 |
| 背景音乐 | 不加 | 可选 `--bgm-url` |
| IP 水印 | 不加 | 可选 `--ip-name` |

---

## 输入

| 参数 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `--book` | ✅ | — | 书名 |
| `--author` | ✅ | — | 作者 |
| `--auto-text` | ❌ | — | 自定义文案；传“无”等同未提供（与原工作流一致） |
| `--content-file` | ❌ | — | 从文本文件读文案 |
| `--api-key` | 计费步骤必填 | 环境变量 `JCAIGC_API_KEY` | 简创 AIGC 的 apiKey（UUID） |
| `--workdir` | ❌ | `./booklist_output/<书名>` | 工作目录与续跑依据 |
| `--mode` | ❌ | `auto` | `quote` 金句 / `long` 长口播稿 / `auto` 先金句再兜底 |
| `--max-segments` | ❌ | 100 | 最多分句/配图数，超出会报错 |
| `--image-model` | ❌ | `doubao-seedream-5-0-flash` | 见 [references/billing.md](references/billing.md) |
| `--image-size` | ❌ | `1440x1080` | 输出尺寸 |
| `--voice` | ❌ | `zh_female_vv_uranus_bigtts` | 音色 ID，见 [references/voice-options.md](references/voice-options.md) |
| `--speed` | ❌ | 1.2 | 语速 0.5～2.0 |
| `--effect` / `--no-effect` | ❌ | 金粉闪闪 | 画面特效 |
| `--no-header` | ❌ | 关闭 | 不显示顶部四个标签 |
| `--ip-name` | ❌ | 空 | 右下角 IP 水印（原工作流声明该字段但未实际使用） |
| `--bgm-url` | ❌ | 空 | 背景音乐公网 URL |
| `--dry-run` / `--yes` | — | — | 预估 / 确认计费 |
| `--force` | ❌ | 关闭 | 忽略已有状态，全部重做 |

完整参数见 `python3 scripts/run_workflow.py --help`；分阶段脚本的参数见各自 `--help`。

---

## 脚本

| 脚本 | 作用 | 计费 |
|---|---|---|
| `scripts/run_workflow.py` | 一键编排四个阶段；`--dry-run` 看预估 | 取决于阶段 |
| `scripts/generate_copy.py` | 金句/口播稿 → 分句 → 四板块标签 | LLM token |
| `scripts/generate_scenes.py` | 每句描述词 + 图像生成 + 下载探测尺寸 | LLM + 图像 |
| `scripts/generate_voice.py` | 逐句 TTS + 上传 + 获取精确时长 | TTS + 上传 |
| `scripts/assemble_draft.py` | 创建草稿、加图片/标签/字幕/特效/配音/保存 | 免费 |
| `scripts/call_api.py` | 通用剪映小助手调用器（调试用） | 视接口 |
| `scripts/_common.py` | HTTP、成本、分句、图片探测等公共库 | — |
| `scripts/prompts.py` | 全部提示词，可直接微调 | — |

分阶段运行示例：

```bash
# 文案（本地文案可免 apiKey）
python3 scripts/generate_copy.py --book '人性的弱点' --author '卡耐基' \
  --api-key '<uuid>' --workdir ./booklist_output/renxing

# 描述 + 配图（计费；先 --dry-run）
python3 scripts/generate_scenes.py --workdir ./booklist_output/renxing --dry-run
python3 scripts/generate_scenes.py --workdir ./booklist_output/renxing \
  --api-key '<uuid>' --yes

# 配音（计费；先 --dry-run）
python3 scripts/generate_voice.py --workdir ./booklist_output/renxing --dry-run
python3 scripts/generate_voice.py --workdir ./booklist_output/renxing \
  --api-key '<uuid>' --yes

# 组装（免费）
python3 scripts/assemble_draft.py --workdir ./booklist_output/renxing
```

通用接口调试：

```bash
python3 scripts/call_api.py --endpoint create_draft --data '{"width":1440,"height":1080}'
python3 scripts/call_api.py --endpoint get_effects --data '{"mode":0}'
python3 scripts/call_api.py --endpoint get_draft --data '{"draft_id":"..."}'
python3 scripts/call_api.py --endpoint upload_file --file ./audio.mp3 \
  --data '{"apiKey":"<uuid>"}'
```

---

## 计费（重要）

| 步骤 | 服务 | 单价 | 典型费用 |
|---|---|---|---|
| 文案 / 描述词 | LLM `gemini-3.5-flash-lite` | 输入 2.25、输出 18.75 元/百万 token | 几角钱以内 |
| 配图 | `doubao-seedream-5-0-flash` | 0.12 元/张 | 20 张 ≈ 2.4 元；40 张 ≈ 4.8 元 |
| 配音 | `seed-tts-2.0` | 2.8 元/万字符 | 1000 字 ≈ 0.28 元 |
| 上传音频 | `upload_file` | 0.005 元/MB，单次最低 0.002 | 20 段 ≈ 0.04～0.1 元 |

完整价目、其它图像/语音模型与预估方法见 [references/billing.md](references/billing.md)。
**任何计费步骤前都要先把数量和费用告诉用户，得到确认后再加 `--yes`。**

---

## 结果交付

完成后向用户交付：

1. **`draft_url`**：直接打印在 `assemble_draft.py` 最后一行，也在 `summary.json` 的 `draft_url`；
2. 书名、作者、画布尺寸、总时长、分句/配图/配音数量；
3. 板块标签（4 个）；
4. 使用的模型（LLM / 图像 / 语音 / 音色 / 语速）；
5. 费用拆分：文案 LLM、描述 LLM、图像、TTS、上传，以及合计；
6. 警告（哪些地方降级了，例如顶部字体回退、特效不存在、时长是估算值）；
7. 下一步：用「开源剪映小助手」把草稿下载到本机剪映草稿箱后再打开；需要 MP4 时另行走导出（收费）。

如果用户只要文案/分镜，不想出草稿，可以只跑 `generate_copy.py`，或者加 `--dry-run` 停在前两步。

---

## 与原始扣子工作流的差异

| 原工作流 | 本技能 | 原因 |
|---|---|---|
| DeepSeek-R1 / 豆包 / DeepSeek-V3.2 | `gemini-3.5-flash-lite` | jcaigc 文案网关目前只接入这一个模型 |
| 图像生成（1024×1024）+ 抠图 + 画板背景 | 生成 1440×1080 纯白背景简笔画，铺满画布；顶部标签用字幕叠加 | 不依赖第三方抠图插件，减少上传与失败点，观感基本一致 |
| 画板生成 1440×1080 顶部灰条背景 | 4 条带灰底的字幕标签 | 同上，且位置按原画板坐标还原 |
| 时间轴指针图 + 关键帧移动 | 省略 | 原图是已过期的扣子临时链接 |
| 工作流内置 BGM（实际未接入） | 默认不加，可用 `--bgm-url` 指定 | 原 BGM 链接已失效 |
| `ip_name` 输入（实际未使用） | 可选 `--ip-name` 右下角水印 | 按输入说明实现，默认不显示 |
| 分割代码会丢弃 <6 字的片段 | 合并到相邻片段，不丢字 | 修复原实现的内容缺失问题 |

逐节点说明与参数对照见 [references/workflow-mapping.md](references/workflow-mapping.md)。

---

## 安全边界

- 只把用户明确提供的书名、作者、文案、素材发给接口；不要发送账号密码、验证码、Cookie、Token、
  证件、客户名单等敏感信息。
- `apiKey` 只在用户主动提供时使用；不要打印完整 key，不要写入仓库。
- 只使用固定域名：`capcut-mate.jcaigc.cn` 与 `api.jcaigc.cn`。不接受任意 API 主机。
- 图像提示词、配音文本、书名等都会发送到生成网关；不符合用户预期时先停下列给用户确认。
- 模型生成的书籍内容可能不准确，交付时提醒用户核实。
- 下载/安装草稿请使用受信任的剪映小助手下载器；不要把来源不明的草稿文件安装到本机。

---

## 参考文件

| 文件 | 内容 |
|---|---|
| [references/workflow-mapping.md](references/workflow-mapping.md) | 扣子工作流逐节点对照、参数来源 |
| [references/api.md](references/api.md) | 用到的剪映小助手与生成网关接口、字段与示例 |
| [references/billing.md](references/billing.md) | 价目表、费用预估、确认规则 |
| [references/voice-options.md](references/voice-options.md) | TTS 模型/音色配套规则与常用音色 |
| [references/troubleshooting.md](references/troubleshooting.md) | 常见错误码、续跑、URL 过期处理 |

## 许可

本技能以 MIT 发布；后端 [CapCut Mate](https://github.com/Hommy-master/capcut-mate) 为 Apache-2.0。
原始工作流由「JCAIGC_ShuDanAnHei_493」提供，仅作对照。
