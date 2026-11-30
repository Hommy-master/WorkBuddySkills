# PySceneDetect 参数与行为

本技能用 PySceneDetect 0.6.x 的 CLI 完成检测与切分。参考仓库通过
`uv pip install scenedetect` 安装当时的最新版；本技能在
`requirements.txt` 中固定为：

```text
scenedetect[opencv]>=0.6.7,<0.7
```

理由：0.6.x 的命令与参数（`-i`、`detect-content`、`--min-scene-len`、
`split-video`）与参考仓库一致；0.7 之后 CLI 可能变化，避免自动升级破坏兼容。

## 检测器

`detect-content` 使用 **ContentDetector**：

- 对相邻帧计算 HSL 差异（色相、饱和度、亮度；边缘检测默认关闭）；
- 每帧得到一个 0～255 的内容分值；
- 分值超过 `--threshold` 就记为镜头切点；
- 默认 `threshold = 27`，越小越灵敏，越大越迟钝；
- 这是纯算法检测，**不需要下载任何模型**。

参考服务的 `threshold` 是整数、范围 1～254，默认 27；本技能保持一致。

### 阈值直觉

| 值 | 行为 |
|---|---|
| 1～10 | 极灵敏，几乎任何变化都可能切，容易产生大量碎镜头 |
| 12～22 | 较灵敏，适合快节奏、转场明显的短视频 |
| 27 | 参考实现默认值，建议先跑这个 |
| 32～50 | 较迟钝，只保留明显场景变化 |
| 60～150 | 只保留强烈变化 |
| 254 | 几乎不切（仍可能对极强变化生效） |

## 最小镜头长度

参考命令固定传 `--min-scene-len 2`。PySceneDetect 的时间参数规则：

- 纯整数（`2`）＝ **帧数**；
- 小数（`2.5`）＝ 秒数；
- `2s` / `00:00:02` ＝ 时间码/秒数。

因此参考实现是“每个镜头至少 2 帧”，30fps 下约 0.067 秒。本技能原样保留，
不把短镜头合并掉。想按秒设置时，PySceneDetect 需要写成 `2.5s` 这类形式；
但那会偏离参考实现，本技能不默认这样做。

## 切分

`split-video` 使用 FFmpeg 为每个场景生成一个 MP4：

- 默认文件名模板：`$VIDEO_NAME-Scene-$SCENE_NUMBER.mp4`；
- 默认参数：
  `-map 0:v:0 -map 0:a? -map 0:s? -c:v libx264 -preset veryfast -crf 22 -c:a aac`；
- 因此输出是**重新编码**的，不是 `-c copy` 的无损切割；
- 音频会被保留并转成 AAC；输入没有音频时不生成音频流；
- 输出扩展名固定为 `.mp4`，即使输入是 `.mov` / `.mkv`。

`-q` 会隐藏 FFmpeg 的逐段输出，避免刷屏；本技能会捕获 scenedetect 的
stdout/stderr，只在失败时把 stderr 尾部放进错误信息。

## 本技能执行的完整命令

```bash
scenedetect -i "<video>" \
  detect-content --threshold <1-254> --min-scene-len 2 \
  list-scenes -o "<output>" -f scenes.csv -q \
  split-video -o "<output>" -q
```

命令顺序不敏感，但每个命令只能出现一次。`list-scenes` 只写 CSV，
不改变场景列表；`--min-scene-len` 是全局选项，放在 `detect-content` 之后
与参考命令一致，PySceneDetect 0.6.x 可以正确解析。

## 工具解析顺序

`scripts/scene_split.py` 按以下顺序寻找 `scenedetect`：

1. 环境变量 `SCENEDETECT_BIN`（可执行文件路径）；
2. 技能目录下的 `.venv/bin/scenedetect`（Windows：`.venv/Scripts/scenedetect.exe`）；
3. `PATH` 中的 `scenedetect`；
4. 当前 Python 能导入 `scenedetect` 时，使用 `python -m scenedetect`。

FFmpeg：

1. 环境变量 `FFMPEG_BIN`；
2. `PATH` 中的 `ffmpeg`。

FFprobe（可选）：

1. 环境变量 `FFPROBE_BIN`；
2. `PATH` 中的 `ffprobe`。

## 离线与模型

- PySceneDetect 的 `detect-content` 是算法检测，**没有神经网络模型**，
  运行时不下载模型、不联网；
- FFmpeg 只处理本地文件；
- 安装 `scenedetect[opencv]` 会下载 PySceneDetect、OpenCV、NumPy 等轮子，
  这是唯一需要联网的步骤，由 `scripts/setup_env.py --install` 完成。

## 依赖与许可

| 依赖 | 版本 | 许可 |
|---|---|---|
| PySceneDetect | 0.6.7.x（固定 `<0.7`） | BSD-3-Clause |
| OpenCV | `scenedetect[opencv]` 自动安装 | Apache-2.0 |
| NumPy | 自动安装 | BSD-3-Clause |
| FFmpeg | 系统安装，6.x+ 建议 | LGPL/GPL（取决于构建） |

Linux 无桌面环境时，`opencv-python` 可能缺少 `libGL`。处理方式见
[troubleshooting.md](troubleshooting.md)。
