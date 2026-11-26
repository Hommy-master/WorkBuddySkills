# 与原始扣子工作流的逐节点对照

原始工作流：`Workflow-JCAIGC_ShuDanAnHei_493-draft-5931/workflow/JCAIGC_ShuDanAnHei_493-draft.yaml`
（名称 `JCAIGC_ShuDanAnHei_493`，描述「书单视频-铅笔画风格」）。

本技能把它拆成四个可续跑的 Python 阶段。下表的「实现」列对应脚本里的函数或接口。

## 1. 文案与分句

| 原节点 | 原类型 | 作用 | 本技能实现 |
|---|---|---|---|
| `100001` 开始 | start | 输入 `book_name`、`author_name`、`auto_text`、`ip_name` | CLI 参数 `--book/--author/--auto-text/--ip-name` |
| `802866` 大模型_风格3 | llm | 按书名+作者提取约 200 字金句，一句一行，首句「今天要分享的是：《书名》」 | `generate_copy.py` → `prompts.quote_system()`（DeepSeek-R1 提示词适配到 gemini） |
| `412892` 代码_3 | code | `auto_text` 存在且不为「无」时覆盖文案，否则拼接 `content + end_content` | `generate_copy.py` 的 `--auto-text` / `--content-file` 优先级；`content` 直接使用 |
| `158193` 选择器 | condition | 文案非空走「真」分支，否则生成长口播稿 | `generate_copy.py`：金句非空且 ≥20 字则用金句；否则 `--mode auto` 兜底到长稿 |
| `121637` 内容生成 | llm | 生成 1000～1200 字书评口播稿（带联网搜索插件） | `prompts.long_script_system()`；网关没有搜索插件，改为要求基于可靠书籍知识、不要编造 |
| `157404` 变量聚合 | variable_merge | 金句/长稿二选一 | `generate_copy.py` 的 `source=quote/long/auto/file` |
| `179043` 分割内容 | code | 按中文标点切分，每段 ≤25 字，<6 字丢弃 | `_common.split_script()`：同样按标点切、≤25 字，但**短句合并、不丢字**；保留显式换行 |
| `115560` 标题时间轴 | llm | 把内容分成 4 个板块，每块 ≤6 字 | `generate_copy.py` → `prompts.SECTIONS_SYSTEM`，输出 JSON 数组；解析失败时用「开篇/故事/观点/升华」兜底 |

> 原始工作流的分割代码会在 `len < 6` 时直接丢弃片段，长文里会少字。本技能在同一行内把短片段并入
> 相邻片段，再按 25 字切分，保证每个汉字都进入字幕和配音。另外不把中文冒号当作断句点，
> 这样「今天要分享的是：《书名》」会完整保留在一条字幕里。

## 2. 画面、配音与时长

| 原节点 | 原类型 | 作用 | 本技能实现 |
|---|---|---|---|
| `180549` 背景图 | drawing_board | 1440×1080 白色画板，顶部 89px 灰条 + 四个板块文字 | `assemble_draft.py::add_header_stage()`：4 条带灰色圆角底的 7 号字幕，位置按原画板坐标（中心 x≈156/523/907/1264，y≈46）还原 |
| `186971` 描述动作 | llm（批处理） | 把每句转成 150～200 字“现代写实 + 简笔画”描述词 | `generate_scenes.py` → `prompts.DESCRIPTION_SYSTEM`，逐句并发调用，失败用模板兜底 |
| `194925` 画面内容 | batch | 批处理：图像生成 → 语音合成 → 抠图 → 获取音频时长 | 拆成 `generate_scenes.py`（描述+图像）与 `generate_voice.py`（TTS+上传+时长） |
| `153277` 图像生成_1 | image_generate | 1024×1024，提示词追加「纯白色背景，干净的背景」 | `_common.generate_image()`：默认 `doubao-seedream-5-0-flash`，1440×1080，提示词同样追加纯白背景 |
| `787331` speech_synthesis_1 | plugin | 逐句语音合成，语速 1.2，音色 `7426720361733177353` | `generate_voice.py`：默认 `seed-tts-2.0` + Vivi，语速 1.2；原音色 ID 属于扣子音色，无法一一映射 |
| `028490` 抠图_1 | plugin | 去背景，输出透明 PNG | **不执行**：改为整张纯白背景图铺满画布，顶部标签用字幕叠加 |
| `118048` get_audio_duration | plugin | 获取音频精确时长（微秒） | `generate_voice.py` 调用剪映小助手 `get_audio_duration`；失败时按字数估算 |
| `108744` 代码 | code | 统计有效音频条数（原工作流未使用） | 省略；分句数即条数 |

## 3. 草稿组装

| 原节点 | 原类型 | 作用 | 本技能实现 |
|---|---|---|---|
| `117044` 组合结构代码 | code | 计算 audios / images / images2 / texts / effect_infos / bg_mp3 / totalTimeline | `assemble_draft.py::build_timeline()` 计算每段 start/end（µs）与总时长 |
| `163434` 创建草稿 | plugin | 1440×1080 草稿 | `create_draft {"width":1440,"height":1080}` |
| `167928` add_images背景图 | plugin | 添加背景图（images2） | 省略；简笔画铺满画布后不需要背景图 |
| `133604` add_images火柴人 | plugin | 添加抠图后的简笔画，scale 0.5 | `add_images_stage()`：每句一张全屏简笔画，按实际尺寸计算 cover 缩放，入场「放大」0.3 秒 |
| `158006` add_images时间轴 | plugin | 添加时间轴指针图，`transform_y=1749` | 省略（原图是已过期的扣子临时链接） |
| `200446` keyframes_infos透明度 | plugin | 时间轴指针 alpha 0.5 | 省略 |
| `300216` add_keyframes_1 | plugin | 给时间轴加透明度关键帧 | 省略 |
| `110766` keyframes_infos移动 | plugin | 指针 X 轴移动 -2880 → 66 | 省略 |
| `116774` add_keyframes | plugin | 给指针加移动关键帧 | 省略 |
| `199678` add_captions字幕 | plugin | 逐句字幕：8 号字、黑色、居中、`transform_y=-780` | `add_body_captions_stage()`：完全沿用这些参数 |
| `157066` add_effects特效 | plugin | 「金粉闪闪」覆盖全片 | `add_effect_stage()`：先 `get_effects` 校验；不存在时跳过并警告 |
| `120765` add_audios配音 | plugin | 逐句配音；原代码 volume=10 | `add_audio_stage()`：逐句 audio_infos，volume=1.0（接口范围 0～2） |
| `196263` save_draft | plugin | 保存草稿 | `save_draft` |
| `900001` 结束 | end | 返回 `draft_url` | 打印 `draft_url`，写入 `summary.json` |

## 4. 坐标系与参数换算

剪映草稿里的 `transform.x/y` 单位是**半个画布**，而剪映小助手接口用「整幅画布宽/高」做归一化。
因此接口传入值 = 目标像素位移 × 2：

- 顶部标签：目标中心 y≈46 px（画布中心 540，上移 494 px）→ `transform_y = 988`；
- 逐句字幕：原工作流 `transform_y = -780` → 草稿 `-0.7222` → 实际下移 390 px，落到 y≈930；
- 顶部标签 x：目标中心 156.3 / 522.7 / 906.7 / 1264.3 → 偏出中心 -563.7 / -197.3 / 186.7 / 544.3 px
  → 接口传 -1127 / -395 / 373 / 1089；
- 所有时间参数统一微秒：`start`、`end`、`duration`、动画时长。

## 5. 有意省略/替换的部分

| 项目 | 处理 | 说明 |
|---|---|---|
| 抠图插件 | 不做抠图 | 生成提示词已要求纯白背景，全屏白底简笔画与“背景板 + 抠图小人”观感接近；少一次上传和失败点 |
| 时间轴指针图 | 省略 | 原图是 `p9-bot-workflow-sign.byteimg.com` 的临时签名链接，已不可用 |
| 画板背景图 | 用字幕标签替代 | 不依赖 Pillow / 图片上传；四个标签位置按原画板坐标还原 |
| 原始 BGM | 默认不加 | 原 `coze-tmp-file` 链接已 404；需要时用 `--bgm-url` |
| `ip_name` | 可选水印 | 原工作流声明了该输入但没有任何节点引用；本技能默认不显示，传 `--ip-name` 时加右下角水印 |
| 文案模型 | `gemini-3.5-flash-lite` | jcaigc 文案网关目前只接入这个模型 |
