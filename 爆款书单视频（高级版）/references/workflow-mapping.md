# 扣子工作流逐节点对照

原始工作流：**SUTUI_ShuDan_video_566（一键生成书单类视频【高级版】）**
文件：`Workflow-SUTUI_ShuDan_video_566-draft-167/workflow/SUTUI_ShuDan_video_566-draft.yaml`

工作流共 90 个顶层节点，另有 4 个批处理子节点（190569、196393、131421、122738），
合计 **94 个节点 ID**；下表全部覆盖。

除豆瓣搜书外，工作流里的接口节点都换成了 capcut-mate-skill 提供的接口：

| 类别 | 原工作流插件 | 本技能实现 |
|---|---|---|
| 剪映草稿 | 视频合成_剪映小助手（create_draft / add_* / save_draft / gen_video） | 同名接口，`_common.capcut_call` + `assemble_draft.py` |
| 数据生成 | 剪映小助手数据生成器（audio_timelines / imgs_infos / audio_infos / caption_infos / video_infos / effect_infos / keyframes_infos / str_to_list / get_url） | 同名接口，`_common.py` 里一一封装 |
| 语音合成 | 语音合成 / speech_synthesis | `POST https://api.jcaigc.cn/v1/audio/speech` |
| 大语言模型 | 豆包 / DeepSeek-V3.2 节点 | `POST https://api.jcaigc.cn/v1/chat/completions`（`gemini-3.5-flash-lite`） |
| 豆瓣搜书 | 豆瓣搜书 / books_search_v1_suggest | **没有对应接口**：改用大语言模型生成书名+作者，再用 `POST /v1/images/generations` 生成装饰封面；也可用 `--cover-urls` 传真实封面 |
| 文本/代码节点 | text / code / batch | 用 Python 函数复刻，见下表 |

> 为什么豆瓣搜书要替换：capcut-mate-skill 只提供剪映草稿、数据生成、文案/图像/视频/语音/音乐生成、
> 上传、导出与 ASR，没有图书搜索接口。替换后仍有 8 张封面、同样的扇形滑入与旋转动画；
> 如果在意真实封面，用 `--cover-urls` 传入 8 个图片 URL 即可，其余流程完全不变。

## 输入与文案

| 节点 ID | 原节点 | 原接口/类型 | 本技能实现 | 说明 |
|---|---|---|---|---|
| 100001 | 开始 | start | `run_workflow.py --book/--author` | 原工作流输入书名、BGM、背景视频；本技能另加作者、封面、音色等 |
| 900001 | 结束 | end | `summary.json` / `draft.json` | 返回 `draft_url` 与可选 `video_url` |
| 171205 | 随机生成 8 本书的书名 | 豆包·1.5·Pro | `generate_books.py` + `prompts.books_messages` | 提示词保留，改成输出「《书名》\|作者」，用户书固定第 3 本 |
| 190371 | 搜索每一本书的封面出来 | 豆瓣搜书 | `generate_books.py`（LLM + 图像生成） | 见上方替换说明 |
| 117420 | 作者名提取 | text concat | `generate_books.py` 解析返回的作者 | 不再从豆瓣结果里取 |
| 134353 | 书本金句生成 | DeepSeek-V3.2 | `generate_copy.py` + `prompts.quotes_messages` | 约 200 字、每句 ≤15 字、第一句固定开场白 |
| 117954 | 中英互译大模型 | 豆包·1.5·Pro | `generate_copy.py` + `prompts.translate_messages` | 第一项固定为空，字幕从第二句开始 |
| 141751 | 批处理-音频生成 | batch | `generate_voice.py` 循环 | 逐句 TTS |
| 190569 | 金句文案转语音合成 | speech_synthesis | `common.text_to_speech` | 音色 ID 改为 capcut-mate 音色（默认 Vivi） |
| 159177 | 获取音频时间线 | audio_timelines | `common.audio_timelines` | 返回 `timelines` / `all_timelines`（微秒） |
| 132095 | 输入前的字幕格式整理 | caption_infos | `common.caption_infos` | 空字符串会被本技能提前过滤 |
| 127963 | 时间线切割代码 | code | `common.make_timelines` | timeline1~4 规则完全一致 |
| 163300 | 今天要分享的是，语音合成 | speech_synthesis | `generate_voice.py` 合成 `今天要分享的是。` | 只用于测量开场白时长 |
| 978021 | 今天要分享的是时间线 | audio_timelines | `common.audio_timelines` | 得到 `intro_end_us` |
| 115787 | str_to_list | str_to_list | `common.str_to_list` | 开场白链接列表化 |
| 111477 | 8 张图片 offsets | code | `common.cover_offsets` | `0\|60%\*x\|x`，x = 开场白时长/第一句时长 |

## 草稿与图片

| 节点 ID | 原节点 | 原接口 | 本技能实现 | 关键参数 |
|---|---|---|---|---|
| 148842 | 创建剪映草稿 | create_draft | `assemble_draft.py` | 1920×1080（原工作流同） |
| 113449 | 保存草稿 | save_draft | `assemble_draft.py` | 最后调用 |
| 132868 | gen_video | gen_video | `assemble_draft.py --export` | 只使用用户自己的 apiKey；原工作流内置的 token 不复用 |
| 129767 | 批处理-书本封面图片 | batch | `generate_books.py` | 逐本生成/整理封面 |
| 196393 | 获取所有书本封面链接 | get_url | `common.get_url` | 当前服务端原样返回，仅保留调用链路 |
| 131421 | 封面图片链接转数组 | str_to_list | `common.parse_cover_urls` + `common.str_to_list` | 支持逗号、分号、换行分隔 |
| 175235 | 批处理_2 | batch | `assemble_draft.py` | 每张封面一次 `imgs_infos` |
| 122738 | 输入前图片格式处理 | imgs_infos | `common.imgs_infos` | `height=2160,width=1400` |
| 151678 | 添加 8 张图片 | add_images | `_add_image` | `scale=0.4`，`transform_x` 取 -2800…2100 |
| 159808 | 图片位置坐标 | text split | `common.COVER_POSITIONS` | -2800/-2100/-1400/-700/0/700/1400/2100 |
| 150084 | 添加 8 张图片关键帧 | add_keyframes | `_add_keyframes` | 逐张添加 |
| 153503 | 8 张图片关键帧生成格式整理 | keyframes_infos | `common.keyframes_infos` | `KFTypePositionX`，offsets 来自 111477 |
| 110647 | 8 张图片关键帧移动参数 | text split | `common.COVER_MOVES` | 每张 `-2800\|0\|-2800` … `2100\|4900\|2100` |
| 501522 | 添加开场边框图片 | add_images | `_add_image` | `scale=0.6`，时间线为开场白 |
| 125607 | 输入前开场边框图片格式整理 | imgs_infos | `common.imgs_infos` | `imgs=[边框]`，`timelines=开场白` |
| 142783 | 边框图片 | text split | `make_frame.build_frame` | 原链接已过期，改为本地生成金色圆环 PNG，可 `--border-image-url` 覆盖 |
| 698662 | 边框图片缩放关键帧格式整理 | keyframes_infos | `common.keyframes_infos` | `UNIFORM_SCALE`，`0\|60\|100` → `1\|0.45\|0.45` |
| 731224 | 添加开场边框图片缩放关键帧 | add_keyframes | `_add_keyframes` | — |
| 823721 | 边框图片透明度关键帧格式整理 | keyframes_infos | `common.keyframes_infos` | `KFTypeAlpha`，`0\|36\|60` → `0.3\|1\|1` |
| 639486 | 添加透明度关键帧 | add_keyframes | `_add_keyframes` | — |
| 557577 | 添加本次分享封面图 | add_images | `_add_image` | `scale=0.33`，`transform=(-1400,600)` |
| 368825 | 输入前封面图格式整理 | imgs_infos | `common.imgs_infos` | `in_animation=翻书`，时长 1.3 秒，时间线 timeline2 |
| 887116 | 本次分享的封面链接 | text concat | `books["covers"][2]` | 第 3 本即用户书 |
| 737556 | 封面图格式列表化 | str_to_list | `common.str_to_list` | — |
| 555014 | 添加边框图片 1 | add_images | `_add_image` | `scale=0.38`，`(-1400,600)` |
| 692446 | 添加边框图片 2 | add_images | `_add_image` | 同上 |
| 245595 | 输入前边框图片格式整理 | imgs_infos | `common.imgs_infos` | 时间线 timeline2 |
| 879478 | 边框图片旋转关键帧格式整理 1 | keyframes_infos | `common.keyframes_infos` | `KFTypeRotation`，`0\|25\|50\|75\|100` → `0\|180\|360\|180\|0` |
| 332417 | 边框图片旋转关键帧格式整理 2 | keyframes_infos | `common.keyframes_infos` | 同上，值反向 `360\|180\|0\|180\|360` |
| 835065 / 874020 | 添加边框图片旋转关键帧 | add_keyframes | `_add_keyframes` | 两圈反向旋转 |
| 182771 | 封面链接列表化 | str_to_list | `common.str_to_list` | — |
| 145954 | 输入前封面链接格式整理 | imgs_infos | `common.imgs_infos` | `height=2160,width=1400`，时间线 timeline4 |
| 166620 | 添加第一张放大图片 | add_images | `_add_image` | `scale=0.4`，无位移 |
| 174572 | 第一张封面关键帧格式整理 | keyframes_infos | `common.keyframes_infos` | `UNIFORM_SCALE`，`0\|100` → `0.4\|0.8` |
| 100598 | 添加第一张封面放大关键帧 | add_keyframes | `_add_keyframes` | — |
| 483916 | 添加第二张放大+旋转图片 | add_images | `_add_image` | `scale=0.4` |
| 217444 | 第二张封面关键帧格式整理 | keyframes_infos | `common.keyframes_infos` | `UNIFORM_SCALE`，`0.4\|0.8` |
| 293522 | 添加第二张封面放大关键帧 | add_keyframes | `_add_keyframes` | — |
| 961933 | 第二张封面旋转关键帧格式整理 | keyframes_infos | `common.keyframes_infos` | `KFTypeRotation`，`0\|30` |
| 848424 | 添加第二张封面旋转关键帧 | add_keyframes | `_add_keyframes` | — |
| 828956 | 添加旋转放大边框图片 | add_images | `_add_image` | `scale=0.5`，`(0,0)` |
| 193758 | 输入前旋转边框图片格式整理 | imgs_infos | `common.imgs_infos` | 时间线 timeline4 |
| 364046 | 边框图片放大关键帧格式整理 | keyframes_infos | `common.keyframes_infos` | `UNIFORM_SCALE`，`0.5\|0.8` |
| 884316 | 添加放大边框图片关键帧 | add_keyframes | `_add_keyframes` | — |
| 357526 | 1 边框图片旋转关键帧格式整理 | keyframes_infos | `common.keyframes_infos` | `KFTypeRotation`，`0\|30` |
| 872905 | 添加放大边框图片关键帧_1 | add_keyframes | `_add_keyframes` | — |

## 音频

| 节点 ID | 原节点 | 原接口 | 本技能实现 | 关键参数 |
|---|---|---|---|---|
| 115694 | 输入前音频数据整理 | audio_infos | `common.audio_infos` | 配音，按 `timelines` 排 |
| 195389 | 添加音频 | add_audios | `_add_audios` | 配音轨 |
| 176505 | 输入前背景音乐格式处理 | audio_infos | `common.audio_infos` | `volume=0.3`，时间线 `all_timelines` |
| 190819 | 添加背景音乐 | add_audios | `_add_audios` | — |
| 510256 | 背景音乐列表化 | str_to_list | `common.str_to_list` | — |
| 182988 | 输入前背景视频格式整理 | video_infos | `common.video_infos` | `volume=0`，1920×1080 |
| 109304 | 添加背景视频 | add_videos | `_add_videos` | **改为最先添加**，避免盖住图片 |
| 175734 | 背景视频列表化 | str_to_list | `common.str_to_list` | — |
| 176800 | 发条音效 1 列表化 | text split | `common.str_to_list` | — |
| 560114 | 输入发条音效 1 格式处理 | audio_infos | `common.audio_infos` | `volume=1`，`timeline1` |
| 108008 | 添加发条音效 1 | add_audios | `_add_audios` | — |
| 125639 | 发条音效 2 列表化 | text split | `common.str_to_list` | — |
| 194069 | 输入发条音效 2 格式处理 | audio_infos | `common.audio_infos` | `volume=0.3`，开场白后 1.416 秒 |
| 916607 | 添加发条音效 2 | add_audios | `_add_audios` | — |
| 624220 | 水滴回音列表化 | text split | `common.str_to_list` | — |
| 461500 | 输入水滴回音格式处理 | audio_infos | `common.audio_infos` | `volume=3` |
| 698411 | 添加水滴回音 | add_audios | `_add_audios` | — |
| 113030 | 翻书音效链接列表化 | text split | `common.str_to_list` | — |
| 836647 | 输入前翻书音效格式处理 | audio_infos | `common.audio_infos` | `volume=3`，`timeline3` |
| 733411 | 添加翻书音效 | add_audios | `_add_audios` | — |

## 字幕与特效

| 节点 ID | 原节点 | 原接口 | 本技能实现 | 关键参数 |
|---|---|---|---|---|
| 175877 | 添加字幕 | add_captions | `_add_captions` | `励字志向黑简 特粗`，6 号，白字黑边，`(450,300)`，行距 5 |
| 100349 | 书名+作者名 | text concat | `f"《{book}》 {author}"` | — |
| 286625 | 书名作者名列表化 | str_to_list | `common.str_to_list` | — |
| 105139 | 输入前书名作者名格式整理 | caption_infos | `common.caption_infos` | 时间线 timeline2 |
| 273408 | 添加书名作者名 | add_captions | `_add_captions` | `青鸟华光标题黑`，8 号，黑字白边，`(350,-750)` |
| 194484 | 添加水波纹特效 | add_effects | `_add_effects` | 时间线 timeline4 |
| 197270 | 创建水波纹特效 | effect_infos | `common.effect_infos` | `水波纹` |
| 143951 | 水波纹文本处理 | text split | `common.str_to_list` | — |
| 113974 | add_effects（添加特效） | add_effects | `_add_effects` | 全片金粉闪闪 |
| 146360 | 输入前特效格式整理 | effect_infos | `common.effect_infos` | `all_timelines` |
| 136720 | 特效列表化 | str_to_list | `common.str_to_list` | `金粉闪闪` |

## 组内批处理与代码节点

| 节点 ID | 原节点 | 本技能实现 |
|---|---|---|
| 141751 | 批处理-音频生成（batch，并发 10） | `generate_voice.py` 顺序逐句合成；失败自动重试 3 次 |
| 129767 | 批处理-书本封面图片（batch） | `generate_books.py` 逐本生成封面 |
| 175235 | 批处理_2（batch） | `assemble_draft.py` 逐张 `imgs_infos` |
| 127963 | 时间线切割代码 | `_common.make_timelines` |
| 111477 | 8 张图片 offsets | `_common.cover_offsets` |

## 与原始工作流的差异

| 原工作流 | 本技能 | 原因 |
|---|---|---|
| 豆包·1.5·Pro / DeepSeek-V3.2 | `gemini-3.5-flash-lite` | capcut-mate-skill 的文案网关只接入这一个模型 |
| 豆瓣搜书返回真实封面 | LLM 生成书名/作者 + AI 生成装饰封面；可用 `--cover-urls` 传真实封面 | capcut-mate-skill 没有图书搜索接口 |
| Coze 音色 `7426720361733160969` | `seed-tts-2.0` + `zh_female_vv_uranus_bigtts`（Vivi），语速 1.0 | Coze 音色 ID 不能跨平台使用 |
| 边框图片是扣子临时签名链接 | 本地生成金色圆环 PNG，上传后使用 | 原链接 2026-11 已返回 403 |
| 背景视频最后添加 | 背景视频最先添加 | capcut-mate 后添加的轨道在上层，最后加会盖住图片 |
| 中英互译第一项为空，直接进 `caption_infos` | 过滤空文本后再进 `caption_infos` | 实测 `add_captions` 遇到空文本报 `2018` |
| `transform_x` 等坐标按 Coze 插件语义 | 原值透传 | 实测 capcut-mate 与 Coze 插件存储方式一致（值 / 画布宽高） |
| gen_video 内置固定 api_token | 只使用用户自己的 apiKey | 不复制他人密钥 |
| 批处理并发 10 | 顺序执行，失败重试 | 降低触发限流与草稿锁冲突的概率 |
