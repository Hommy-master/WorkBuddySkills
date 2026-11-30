# 常见问题排查

## 环境问题

### 找不到 ffmpeg

现象：`--check` 显示 `ffmpeg ❌ 未找到`，或运行时报
`code=9998，未找到 ffmpeg`。

安装系统 FFmpeg：

| 系统 | 命令 |
|---|---|
| macOS | `brew install ffmpeg` |
| Windows | `winget install Gyan.FFmpeg`（或 `choco install ffmpeg`） |
| Debian / Ubuntu | `sudo apt-get install ffmpeg` |
| Fedora | `sudo dnf install ffmpeg` |
| Arch | `sudo pacman -S ffmpeg` |

如果 ffmpeg 不在 PATH，可显式指定：

```bash
export FFMPEG_BIN=/path/to/ffmpeg
export FFPROBE_BIN=/path/to/ffprobe   # 可选
```

PySceneDetect 内部固定调用命令名 `ffmpeg`，所以 `FFMPEG_BIN` 指向的文件
应命名为 `ffmpeg`（脚本会把它的所在目录临时加入子进程 PATH）；
如果文件名不同，请自行创建同名软链，或把其目录加入 PATH。

### 找不到 scenedetect

```bash
python3 scripts/setup_env.py --install
```

它会创建技能目录下的 `.venv` 并安装 `scenedetect[opencv]`。
如果已有其他位置的 scenedetect，也可以：

```bash
export SCENEDETECT_BIN=/path/to/scenedetect
```

### `scenedetect version` 能运行但检测时报 OpenCV 错误

Linux 服务器常见于缺少图形库：

```bash
sudo apt-get install libgl1 libglib2.0-0 libsm6 libxext6 libxrender1
```

或者改用无头版 OpenCV：

```bash
.venv/bin/python -m pip uninstall -y opencv-python
.venv/bin/python -m pip install opencv-python-headless
```

### Python 版本过低

要求 Python 3.9+。系统 Python 太旧时：

```bash
python3 scripts/setup_env.py --install --python /path/to/python3.11
```

## 检测结果问题

### 只检测到 1 个镜头

先确认视频里确实有明显的镜头切换。若有，降低阈值：

```bash
python3 scripts/detect_scenes.py video.mp4 --threshold 18
python3 scripts/detect_scenes.py video.mp4 --threshold 12
```

注意 `detect-content` 对**淡入淡出、叠化**不敏感；这类渐变转场可能不会切。
参考服务同样使用 `detect-content`，本技能不擅自换成其他检测器。

### 镜头切得太碎 / 误切太多

提高阈值：

```bash
python3 scripts/detect_scenes.py video.mp4 --threshold 40
python3 scripts/detect_scenes.py video.mp4 --threshold 50
```

闪光灯、快速摇镜、字幕/贴纸大面积变化都可能被判定为切点。

### 很短的闪帧也变成了镜头

参考命令是 `--min-scene-len 2`，即**至少 2 帧**（不是 2 秒），
所以极短闪帧也可能单独成段。这是与参考实现一致的行为；若要合并短镜头，
需要修改源码里的 `MIN_SCENE_LEN` 并改用 `2.0s` 这类秒数写法，但这会偏离参考实现。

## 切分问题

### 超时 `code=1002`

默认超时 180 秒（与参考服务一致）。长视频或慢机器上：

```bash
python3 scripts/detect_scenes.py video.mp4 --timeout 600
python3 scripts/detect_scenes.py video.mp4 --timeout 0   # 不限制
```

### `code=2001`，stderr 里 FFmpeg 报错

常见原因：

- 输入视频损坏或编码不受支持；
- 磁盘空间不足；
- 视频带特殊字幕流，PySceneDetect 默认参数
  `-map 0:s?` 但没有指定字幕编码器，FFmpeg 可能失败。

可以先用 ffmpeg 去掉字幕/重新封装，再分镜：

```bash
ffmpeg -i input.mp4 -map 0:v:0 -map 0:a? -c copy cleaned.mp4
python3 scripts/detect_scenes.py cleaned.mp4
```

也可以先只做检测、不做切分，确认视频能否解码：

```bash
scenedetect -i input.mp4 detect-content --threshold 27
```

### 视频无法解码 / OpenCV 后端报错

PySceneDetect 默认用 OpenCV 解码。遇到 OpenCV 不支持的编码时，先用 ffmpeg
转成 H.264 MP4 再分镜：

```bash
ffmpeg -i input.mkv -c:v libx264 -pix_fmt yuv420p -c:a aac normalized.mp4
python3 scripts/detect_scenes.py normalized.mp4
```

### 输出片段不是无损的

参考实现的 `split-video` 默认重新编码：

```text
-c:v libx264 -preset veryfast -crf 22 -c:a aac
```

因此会有轻微画质损失、文件大小变化。这是与参考实现一致的行为。

### 输出目录里混入旧片段

本技能每次运行前会清理输出目录中：

- `<视频名>-Scene-NNN.mp4`
- `scenes.csv`
- `scenes.json`
- `summary.json`

不会删除其他文件。如果两个同名视频（不同目录）使用同一个默认输出目录，
后一次会覆盖前一次；请用 `--output` 分开。

## 输出与路径

- 视频名可以是中文、空格、多个点号，脚本用参数列表调用外部命令，不经过 shell；
- 输出路径统一为绝对路径，写入 `scenes.json` / `summary.json`；
- 默认输出在**当前工作目录**的 `video_scene_split_output/<视频名>/`；
  不是视频所在目录。需要放在视频旁边时：

```bash
python3 scripts/detect_scenes.py "/path/video.mp4" \
  --output "/path/video_scenes"
```

## 完全卸载

```bash
rm -rf .venv video_scene_split_output
```

系统 FFmpeg 与 Python 不会被本技能修改。
