# 常见问题与排查

## 先检查这几件事

1. `python3 --version` 是否为 3.9+；本技能只依赖标准库，不需要额外安装包。
2. 是否使用了固定域名：`capcut-mate.jcaigc.cn` 与 `api.jcaigc.cn`；不接受其它主机。
3. 是否把 `--api-key` 或 `JCAIGC_API_KEY` 配好；文案、图像、TTS、上传都需要它。
4. 是否先跑了前一个阶段：`books.json → copy.json → voice.json → draft.json`。

## 阶段一：书名与封面

### 大模型返回的书名解析不出来

`parse_books` 支持以下格式：

- JSON 字符串数组：`["《活着》|余华", ...]`
- 每行一本：`《百年孤独》 加西亚·马尔克斯`
- 带编号/项目符号：`1. 《围城》|钱钟书`

如果模型答非所问，脚本会用内置的 10 本名著兜底，并在 `books.json.warnings` 里提示。
想固定书名与作者，直接传 `--author`，或者用 `--cover-urls` 自备封面。

### 封面生成失败

单个封面失败会自动重试 3 次；仍失败时用上一张成功的封面兜底，并写入警告。
如果全部失败，草稿会跳过 8 张封面与主封面，其余流程仍可完成。

常见原因：

- `model_not_priced`：模型不在价目表里 → 换回默认 `doubao-seedream-5-0-flash`。
- `image_timeout`：生图超时，任务可能仍在后台跑，不要盲目重复提交。
- 余额不足（`2035`）：到 <https://jcaigc.cn> 充值。
- 尺寸被拒：默认 `1080x1620`（2:3）；可换 `1024x1536` 或 `1080x1920`，
  草稿里仍按 1400×2160 的封面元数据展示，不影响排版。

### 想用真实封面

```bash
python3 scripts/generate_books.py --book '活着' --author '余华' \
  --cover-urls 'https://a.jpg,https://b.jpg,https://c.jpg,...' \
  --api-key '<uuid>' --yes
```

URL 少于 8 个会循环补齐；建议直接给 8 个，且第 3 个是用户书的封面。
封面 URL 必须是公网可访问的 http(s) 地址。

## 阶段二：文案与字幕

### 金句太长 / 句数太少

`normalize_quote_lines` 会：

- 去掉句末标点；
- 保证第一句是 `今天要分享的是：《书名》`；
- 超过 24 字的长句按标点拆开；
- 最多保留 `--max-lines`（默认 40）句。

如果文案少于 3 句，`copy.json.warnings` 会提示，后续翻书/放大动画可能没有足够时长。
可以重跑（`--force`）或用自己的 `--content-file`。

### 字幕第一句不见了

这是**原工作流的设计**：中英互译结果第一项固定为空，字幕接口按索引配对，
所以开场白只朗读、不出字幕；从第二句开始显示「中文 + 英文」。
需要第一句也出字幕时，改 `copy.json` 的 `caption_texts[0]` 后再跑 `assemble_draft.py`。

### `add_captions` 报 2018（invalid text）

字幕文本不能为空。本技能在调用前已经过滤空文本；如果是手工调用接口，
请检查 `captions` 里是否有 `"text": ""`。

## 阶段三：配音

### 音色与模型不配套

- `seed-tts-2.0` 只能配 `*_uranus_bigtts`；配千问音色会得到 **HTTP 200 + 空音频**。
- `qwen3-tts-flash` 只能配千问内置音色（Cherry / Serena / Ethan / Chelsie）。
- `cosyvoice-v3.5-*` 没有系统音色，必须先用声音复刻创建音色。

脚本在开始前会用 `validate_tts_voice` 检查，不配套直接退出。

### 上传失败

- `2036`：apiKey 缺失或非法。
- `2035`：余额不足，或不足以覆盖本次上传费用。
- `2050`：扩展名不在白名单；只支持 mp4/mov/mp3/wav/png/jpg 等常见格式。
- 文件为空会被拒绝。

上传成功后返回的 URL 默认 **7 天有效**。草稿下载或导出要在这之前完成。

### `audio_timelines` 返回数量不对

接口会真的下载每个音频并测量时长。常见原因：

- 某个 URL 不可公网访问 → 返回 `2005`；
- 音频不是合法 MP3/WAV → 返回 `2034`；
- 链接数量与配音段数不一致。

修复后重跑 `generate_voice.py`，已上传的音频会按文本 hash 复用，不会重复计费。

## 阶段四：组装

### `add_keyframes` 报 2013

- `keyframes` 必须是 JSON **字符串**；
- `segment_id` 必须来自同一次 `add_images` 返回的 `segment_infos`；
- `property` 必须是 `KFTypePositionX/Y`、`KFTypeRotation`、`UNIFORM_SCALE`、
  `KFTypeAlpha` 等支持的类型；
- `offset` 必须是非负整数（微秒）。

本技能的 `keyframes_infos` 已经按接口要求生成，不要手工改写返回值。

### 边框上传需要 apiKey

默认边框是本地生成的 `assets/frame.png`，通过 `upload_file` 上传（最低 0.002 元）。
没有 apiKey 时可以：

```bash
# 用公网图片代替
python3 scripts/assemble_draft.py --workdir ... --border-image-url 'https://.../frame.png'

# 或者直接不加边框
python3 scripts/assemble_draft.py --workdir ... --no-border
```

### 报 2042（草稿锁超时）

同一草稿同时只允许一个写操作。脚本是顺序调用的，一般不会触发；
如果你在别处同时操作同一 `draft_url`，等 30 秒后重跑组装即可（草稿免费重建）。

### 画面层级不对

capcut-mate 的图层规则：**先添加的在底层，后添加的在上层**。
本技能已把背景视频放在最前面；如果你手工调整调用顺序，注意别让背景视频盖住封面。

### 字幕/标题位置偏了

`transform_x/y` 以画布中心为原点，单位为像素，服务端按 `值 / 画布宽高` 存储。
本技能沿用原工作流的坐标（字幕 450/300、标题 350/-750、主封面 -1400/600），
在 1920×1080 下与原工作流一致。换画布尺寸时要按比例调整这些值。

## 导出

### `gen_video` 报 2035 / 2036

- `2035`：余额不足；导出会按草稿时长预估费用并提前校验。
- `2036`：apiKey 缺失或非法。
- 导出只提交任务，必须继续轮询 `gen_video_status`。

### 导出一直 pending / 超时

脚本默认轮询 900 秒。超时后可以用同一个 `draft_url` 再查一次；
不要重复提交任务。失败时读取 `error_message`，不要死循环。

### 不想导出

默认就只出草稿。拿到 `draft_url` 后，用剪映小助手把草稿下载到本机草稿箱再打开即可。

## 续跑与缓存

| 文件 | 缓存行为 |
|---|---|
| `books.json` | 同一输入（书名/作者/封面/模型）直接复用；`--force` 重新生成 |
| `copy.json` | 同一文案输入直接复用；`--force` 重新生成 |
| `voice.json` | 按「文本 + 模型 + 音色 + 语速」hash 复用已上传音频 |
| `assets/frame.json` | 同一 PNG hash 且 6 天内复用上传 URL |
| `draft.json` | 每次组装都会**新建草稿**（免费），不复用旧草稿 |

`run_workflow.py --force` 会把 `--force` 传给前三个阶段。
只想重做某一个阶段，直接运行对应脚本加 `--force`。

## 素材 URL 过期

- 图像生成（Gemini）与 `upload_file` 返回的签名 URL 默认 **7 天**有效。
- 草稿里的素材只是登记 URL，真正下载发生在「下载草稿」或「导出」时。
- 过期后需要重新生成/上传，草稿里的旧 URL 就失效了。

## 安全提醒

- 不要把账号密码、证件、客户名单、Cookie、Token 发给生成网关。
- 不要把 apiKey 写进脚本、截图或提交到仓库；用 `--api-key` 或环境变量。
- 不要去执行来源不明的「草稿安装包」或修改本机剪映草稿文件。
