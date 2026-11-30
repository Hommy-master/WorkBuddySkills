---
name: video-shot-splitter
description: >-
  输入一个本地短视频，自动按镜头切换点切分成多个视频片段，并输出每个镜头的
  起止时间、帧号、时长与文件大小。完全本地、免费、开源，不需要 API Key，
  运行时不联网；检测与切分参数与开源项目 Hommy-master/SceneDetect 完全一致
  （PySceneDetect detect-content、threshold 默认 27、min-scene-len 2 帧）。
  灵敏度可通过 --threshold 调整，值越小越灵敏。触发词：视频智能分镜、视频分镜、
  智能分镜、镜头分割、场景检测、按镜头切割、视频切分、短视频分镜、镜头切点、
  scene detection、shot detection、scene split、video scene split。
description_zh: >-
  输入一个本地短视频，自动按镜头切换点切分成多个视频片段，并输出每个镜头的
  起止时间、帧号、时长与文件大小。完全本地、免费、开源，不需要 API Key，
  运行时不联网；检测与切分参数与开源项目 Hommy-master/SceneDetect 完全一致
  （PySceneDetect detect-content、threshold 默认 27、min-scene-len 2 帧）。
  灵敏度可通过 --threshold 调整，值越小越灵敏。触发词：视频智能分镜、视频分镜、
  智能分镜、镜头分割、场景检测、按镜头切割、视频切分、短视频分镜、镜头切点、
  scene detection、shot detection、scene split、video scene split。
description_en: >-
  Split a local short video into one clip per shot with PySceneDetect + FFmpeg,
  and report each scene's start/end time, frame numbers, duration and file size.
  Fully local, free and open source: no API key, no upload, no network at
  runtime. Detection/splitting parameters match the open-source SceneDetect
  service (detect-content, threshold default 27, min-scene-len 2 frames).
  Sensitivity is tunable via --threshold (lower = more sensitive). Triggers:
  video shot splitter, video scene split, shot detection, scene detection,
  split video by scene, short-video storyboard, shot boundary detection.
slug: video-shot-splitter
version: 1.2.0
displayName: 视频智能分镜
display_name: 视频智能分镜
display_name_en: Video Shot Splitter
summary: 输入一个本地短视频，用 PySceneDetect + FFmpeg 按镜头切分，输出每个镜头的片段与时间轴；完全本地、免费、无 API Key、运行时不联网，参数与开源 SceneDetect 一致。
tags:
  - 视频分镜
  - 智能分镜
  - 镜头分割
  - 场景检测
  - 视频切分
  - 短视频分镜
  - PySceneDetect
  - FFmpeg
  - 本地运行
  - 免费开源
  - 无APIKey
  - scene detection
  - shot detection
license: MIT
homepage: https://github.com/Hommy-master/SceneDetect
disable: false
---

# 视频智能分镜

输入**一个本地短视频**，自动按镜头切换点把它切成多个视频片段：

- 每个镜头输出一个 `<视频名>-Scene-NNN.mp4`；
- 同时输出每个镜头的**起始时间、结束时间、起始帧、结束帧、时长、文件大小**；
- 灵敏度可调：`--threshold` 默认 `27`，**值越小越灵敏**，范围 `1～254`；
- **完全本地、免费、开源**：不需要 API Key、不需要账号、不扣积分、不上传视频；
  安装好依赖后运行时不联网；
- 检测与切分参数**完全复制**开源项目
  [Hommy-master/SceneDetect](https://github.com/Hommy-master/SceneDetect)：
  PySceneDetect `detect-content` + `--threshold` + `--min-scene-len 2` +
  `split-video`。

> 本技能做的是“按镜头切换点切割视频”（shot / scene detection），
> 不是生成文字版分镜脚本或画面描述。

---

## 硬规则（必须遵守）

1. **只接受一个本地视频路径**。不要接受 URL、网盘链接、在线视频地址；
   “完全本地运行”意味着不替用户下载视频。用户给链接时，先请对方把视频保存到本地。
2. **永远不要索要 API Key、账号、密码或积分**。本技能没有任何计费接口；
   参考仓库里的 `apiKey`、积分校验、对象存储上传都已被移除。
3. **运行时不联网、不上传视频**。只调用本机的 PySceneDetect 与 FFmpeg。
   只有首次安装依赖（PySceneDetect / OpenCV）时需要联网下载一次。
4. **不修改用户的原始视频**。只写入输出目录；重跑时只清理本技能生成的
   `<视频名>-Scene-NNN.mp4`、`scenes.csv`、`scenes.json`、`summary.json`。
5. **保持参考实现的参数**：`detect-content`、默认 `threshold=27`、
   `--min-scene-len 2`、`split-video`。只有用户明确要求调整灵敏度时才改
   `--threshold`。
6. **注意 `min-scene-len 2` 的单位**：PySceneDetect 中纯整数表示**帧**，
   所以参考命令是“至少 2 帧”，不是 2 秒。不要在说明里写成 2 秒。
7. **如实报告**：以脚本退出码和 `summary.json` 为准；不要声称生成了不存在的片段，
   也不要把“分镜完成”说成“已导出成片”。
8. **保护隐私**：视频内容只在本地处理，不要上传到任何第三方服务；
   报告结果时给出本地路径即可。
9. **脚本只用 Python 标准库**：`scripts/*.py` 不依赖 pip 包；
   真正的检测/切分由技能 `.venv` 里的 PySceneDetect CLI 完成。
   Python 需要 3.9 或更高版本。
10. **交付时必须报告本次灵敏度**：明确写出 `threshold=X`（默认值还是自定义，
    值越小越灵敏），并告诉用户：切点太少就调小 threshold，切点太碎就调大
    threshold；修改后重新运行同一命令即可。

---

## 快速开始

在技能目录下执行：

```bash
# 1）检查环境：ffmpeg / ffprobe / PySceneDetect 是否就绪
python3 scripts/setup_env.py --check

# 2）首次使用：创建 .venv 并安装 PySceneDetect + OpenCV（需要联网一次）
python3 scripts/setup_env.py --install

# 3）给一个本地短视频分镜（最常用）
python3 scripts/detect_scenes.py "/path/to/video.mp4"

# 4）灵敏度：切点太少就调小，切点太碎就调大
python3 scripts/detect_scenes.py "/path/to/video.mp4" --threshold 18

# 5）给程序或自动化使用：输出 JSON（code/message/data，与参考服务格式一致）
python3 scripts/detect_scenes.py "/path/to/video.mp4" --json

# 6）指定输出目录
python3 scripts/detect_scenes.py "/path/to/video.mp4" --output ./my_scenes
```

如果 `--check` 提示缺少 **ffmpeg**，先安装系统 FFmpeg：

| 系统 | 命令 |
|---|---|
| macOS | `brew install ffmpeg` |
| Windows | `winget install Gyan.FFmpeg`（或 `choco install ffmpeg`） |
| Debian / Ubuntu | `sudo apt-get install ffmpeg` |
| Fedora | `sudo dnf install ffmpeg` |
| Arch | `sudo pacman -S ffmpeg` |

安装好 ffmpeg 后重新运行 `python3 scripts/setup_env.py --install`。

---

## 输入参数

| 参数 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `video` | ✅ | — | 本地视频文件路径；支持 mp4 / mov / mkv / avi / webm 等 FFmpeg 可解码格式 |
| `-t, --threshold` | ❌ | `27` | 检测灵敏度阈值，范围 `1～254`；**值越小越灵敏**（切点更多） |
| `-o, --output` | ❌ | `./video_scene_split_output/<视频名>/` | 输出目录 |
| `--timeout` | ❌ | `180` | 处理超时秒数（与参考服务一致）；`0` 表示不限制 |
| `--json` | ❌ | 关闭 | 以 JSON 输出 `code` / `message` / `data`，便于程序读取 |

`--sensitivity` 是 `--threshold` 的别名，含义完全相同。

> 技能只需要一个参数：`video`。灵敏度是可选参数，只在用户想调整切点数量时提供。

---

## 输出

默认输出目录 `./video_scene_split_output/<视频名>/`：

```text
video_scene_split_output/我的视频/
├── 我的视频-Scene-001.mp4   # 第 1 个镜头
├── 我的视频-Scene-002.mp4   # 第 2 个镜头
├── ...
├── scenes.csv               # PySceneDetect 原始场景表
├── scenes.json              # 结构化镜头清单（推荐读取）
└── summary.json             # 运行汇总、命令、参数、警告
```

### `scenes.json`

```json
{
  "input": "/abs/path/我的视频.mp4",
  "detector": "detect-content",
  "threshold": 27,
  "min_scene_len_frames": 2,
  "sensitivity": {
    "threshold": 27,
    "default": 27,
    "is_default": true,
    "range": [1, 254],
    "lower_is_more_sensitive": true,
    "more_sensitive_threshold": 18,
    "less_sensitive_threshold": 35,
    "summary": "当前灵敏度：threshold=27（默认值；值越小越灵敏）",
    "hint": "切点太少（镜头被合并）时调小 threshold；切点太碎（误切太多）时调大 threshold。"
  },
  "scene_count": 3,
  "video": {
    "duration": 9.0,
    "width": 640,
    "height": 360,
    "fps": 30.0,
    "size_bytes": 123456
  },
  "scenes": [
    {
      "scene_number": 1,
      "start_frame": 1,
      "start_time": 0.0,
      "end_frame": 90,
      "end_time": 3.0,
      "duration": 3.0,
      "length_frames": 90,
      "file": "/abs/path/我的视频-Scene-001.mp4",
      "file_name": "我的视频-Scene-001.mp4",
      "file_size_bytes": 4480
    }
  ]
}
```

### `summary.json`

包含 `code`、`message`、`input`、`output_dir`、`threshold`、
`min_scene_len_frames`、`sensitivity`、`scene_list`、`command`、
`elapsed_seconds`、`scenedetect_version`、`ffmpeg`、`video`、`warnings`
等字段。`sensitivity` 与 `scenes.json` 中的结构相同。

### `--json` 输出

成功时与参考服务的响应结构一致，`data.scene_list` 从原服务的下载 URL
换成本地绝对路径（下面 `scenes` 只截取一个镜头示意，完整字段见 `scenes.json`）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "scene_list": [
      "/abs/path/我的视频-Scene-001.mp4",
      "/abs/path/我的视频-Scene-002.mp4"
    ],
    "scene_count": 2,
    "output_dir": "/abs/path/我的视频",
    "threshold": 27,
    "min_scene_len_frames": 2,
    "sensitivity": {
      "threshold": 27,
      "default": 27,
      "is_default": true,
      "range": [1, 254],
      "lower_is_more_sensitive": true,
      "more_sensitive_threshold": 18,
      "less_sensitive_threshold": 35,
      "summary": "当前灵敏度：threshold=27（默认值；值越小越灵敏）",
      "hint": "切点太少（镜头被合并）时调小 threshold；切点太碎（误切太多）时调大 threshold。"
    },
    "scenes": [
      {
        "scene_number": 1,
        "start_time": 0.0,
        "end_time": 3.0,
        "duration": 3.0,
        "file": "/abs/path/我的视频-Scene-001.mp4",
        "file_size_bytes": 4480
      }
    ],
    "scenes_csv": "/abs/path/我的视频/scenes.csv",
    "scenes_json": "/abs/path/我的视频/scenes.json",
    "summary_json": "/abs/path/我的视频/summary.json",
    "warnings": []
  }
}
```

失败时输出 `{"code": <错误码>, "message": "<中文原因>"}`，退出码为 `1`。

---

## 灵敏度怎么调

`threshold` 是 PySceneDetect `ContentDetector` 的帧间差异阈值
（内容分值范围 0～255，超过阈值就判定为切点）。

| 目标 | 建议 `--threshold` |
|---|---|
| 参考实现默认值 | `27` |
| 切点太少，想更灵敏 | `20` → `15` → `12` |
| 切点太碎 / 误切太多 | `32` → `40` → `50` |
| 只保留明显的大段落切换 | `60` 以上 |
| 几乎不切（只保留极强变化） | `254` |

`min-scene-len` 固定为 `2`（帧），与参考命令一致；它**不是** 2 秒，
所以不会因为“镜头太短”而主动合并镜头。30fps 下 2 帧约 0.067 秒。

每次执行完成后，脚本都会打印：

```text
当前灵敏度：threshold=27（默认值；值越小越灵敏）
...
💡 切分不准确时，可调整灵敏度后重新运行：
   切点太少（镜头被合并）→ 调小 threshold，例如 --threshold 18
   切点太碎（误切太多）→ 调大 threshold，例如 --threshold 35
   修改 --threshold 后重新运行同一命令即可。
```

`--json` 的 `data.sensitivity`、`scenes.json` 与 `summary.json` 也包含
`threshold`、`is_default` 和建议的调整值，便于自动化读取。

---

## 工作原理

核心命令与参考仓库 `service._execute_scene_detection()` 一致：

```bash
scenedetect -i "<video>" \
  detect-content --threshold 27 --min-scene-len 2 \
  list-scenes -o "<output>" -f scenes.csv -q \
  split-video -o "<output>" -q
```

- `detect-content --threshold 27 --min-scene-len 2`：检测镜头切点；
- `list-scenes`：额外把精确的场景边界写成 `scenes.csv`（仅增加元数据，
  不改变检测与切分结果）；
- `split-video`：按场景切分，默认输出
  `$VIDEO_NAME-Scene-$SCENE_NUMBER.mp4`，默认用 FFmpeg 重新编码
  （libx264、`-preset veryfast`、`-crf 22`、AAC 音频）。

---

## 与参考服务的对应关系

参考仓库是一个 FastAPI 在线服务；本技能保留它的检测/切分核心，
去掉所有联网与计费部分：

| 参考仓库 | 本技能 |
|---|---|
| `POST /openapi/v1/video/scene-split` | `python3 scripts/detect_scenes.py <视频>` |
| `apiKey` 校验 + 积分计费 | 无（免费、无须账号） |
| `video_url` 下载视频 | 只接受本地文件 |
| `threshold` 默认 27、范围 1～254 | 完全一致（`--threshold`） |
| `--min-scene-len 2`、`split-video`、`-q` | 完全一致 |
| `scene_list` 是下载 URL | `scene_list` 是本地绝对路径 |
| 腾讯云 COS 上传 | 无，直接写本地输出目录 |
| 错误码 1001/1002/2001/9998/9999 | 保留同样的错误码与中文文案 |
| 200MB 下载上限、90 秒下载超时 | 不适用（无下载）；改为 180 秒处理超时 |

逐项对照见 [references/original-mapping.md](references/original-mapping.md)。

---

## 错误码

| code | message | 常见原因 |
|---|---|---|
| `0` | success | 成功 |
| `1001` | 参数校验失败 | 视频不存在、路径是目录、空文件、threshold 不在 1～254、传了 URL |
| `1002` | 视频场景分割超时 | 视频较长或机器较慢；加大 `--timeout` 或设为 `0` |
| `2001` | 视频场景分割失败 | 视频无法解码、FFmpeg 切分失败、没有生成片段 |
| `9998` | 系统内部错误 | 找不到 scenedetect / ffmpeg，或无法执行外部命令 |
| `9999` | 未知异常 | 其他未预期错误 |

更多排查见 [references/troubleshooting.md](references/troubleshooting.md)。

---

## 结果交付（给用户看什么）

完成后向用户报告：

1. **镜头数量**与**切点时间**（例如 `00:00:03.000、00:00:06.000`）；
2. **本次灵敏度**：`threshold=X`（默认值还是自定义；值越小越灵敏）；
   如果切分不准确，明确提示：
   - 切点太少（镜头被合并）→ 调小 `--threshold`（例如 18）；
   - 切点太碎（误切太多）→ 调大 `--threshold`（例如 35）；
   - 修改后重新运行同一命令即可；
3. **输出目录**与每个片段文件名；必要时列出每个镜头的起止时间与时长；
4. 其他参数：`min-scene-len=2 帧`；
5. **警告**：例如只检测到 1 个镜头、平均镜头过短、超时风险；
6. 明确说明：**所有处理都在本机完成，视频没有上传**。

如果用户想要的是“按镜头文本描述/分镜脚本”，本技能不生成文字描述，
应在交付时说明它只做镜头切割。

---

## 限制

- `detect-content` 擅长**硬切**；淡入淡出、叠化等渐变转场可能不会切分。
- 强烈闪光、快速摇镜、大面积字幕/贴纸变化可能造成误切。
- 最小镜头长度是 **2 帧**（参考实现），极短的闪帧也可能单独成段。
- 输出片段是重新编码的 MP4（libx264 CRF 22 + AAC），不是无损切割。
- 主要面向短视频；长视频可能触发 180 秒默认超时，可加 `--timeout 0`。
- 只检测画面变化，不做人脸、物体或语义理解。

---

## 打包分发

在技能目录执行：

```bash
bash zipit.sh
```

生成 `VideoShotSplitter.zip`（解压后顶层目录为 `VideoShotSplitter/`）。
压缩包自动排除 `.venv/`、`video_scene_split_output/`、`__pycache__/`、
`*.pyc`、`.DS_Store`、`.gitignore`、`zipit.sh` 本身以及生成的 zip，
可直接分发或上传。

---

## 参考文件

| 文件 | 内容 |
|---|---|
| [references/original-mapping.md](references/original-mapping.md) | 与开源 SceneDetect 仓库的逐项对照、去掉的模块 |
| [references/scenedetect.md](references/scenedetect.md) | PySceneDetect 检测参数、CLI 行为、FFmpeg 默认参数 |
| [references/troubleshooting.md](references/troubleshooting.md) | 常见环境问题、切点过多/过少、超时、Linux OpenCV 依赖 |

## 许可

本技能以 MIT 发布。核心依赖：

- [PySceneDetect](https://github.com/Breakthrough/PySceneDetect)：BSD-3-Clause；
- [FFmpeg](https://ffmpeg.org/)：LGPL/GPL（取决于具体构建）；
- 参考项目 [Hommy-master/SceneDetect](https://github.com/Hommy-master/SceneDetect)：
  仅作行为对照，本技能重新实现了本地 CLI 版本。
