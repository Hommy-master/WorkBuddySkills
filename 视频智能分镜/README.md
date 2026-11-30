# 视频智能分镜

把开源项目 [Hommy-master/SceneDetect](https://github.com/Hommy-master/SceneDetect)
的镜头检测与切分能力做成一个**完全本地**的技能：

- 输入一个本地短视频，按镜头切换点切成多个 MP4；
- 输出每个镜头的起止时间、帧号、时长与文件大小；
- 灵敏度可调：`--threshold` 默认 27，值越小越灵敏（范围 1～254）；
- 执行完成后会打印**本次使用的灵敏度**和调整建议：切点太少就调小、
  切点太碎就调大，修改后重跑即可；
- 检测与切分参数与参考项目一致：
  `detect-content --threshold 27 --min-scene-len 2 split-video`；
- **免费、开源、无 API Key、不上传视频、运行时不联网**；
  只有首次安装 PySceneDetect / OpenCV 依赖时需要联网一次。

## 快速开始

```bash
# 1）检查环境
python3 scripts/setup_env.py --check

# 2）首次使用：安装 PySceneDetect + OpenCV 到技能目录 .venv（需要联网一次）
python3 scripts/setup_env.py --install

# 3）分镜
python3 scripts/detect_scenes.py "/path/to/video.mp4"

# 4）调整灵敏度（切点太少就调小，切点太碎就调大）
python3 scripts/detect_scenes.py "/path/to/video.mp4" --threshold 18

# 5）JSON 输出
python3 scripts/detect_scenes.py "/path/to/video.mp4" --json
```

如果缺少 ffmpeg，请先安装：macOS `brew install ffmpeg`，
Debian/Ubuntu `sudo apt-get install ffmpeg`，Windows `winget install Gyan.FFmpeg`。

产物默认在 `./video_scene_split_output/<视频名>/`：

```text
我的视频-Scene-001.mp4
我的视频-Scene-002.mp4
...
scenes.csv
scenes.json
summary.json
```

`scenes.json`、`summary.json` 和 `--json` 输出都会带上本次的
`sensitivity`（threshold、是否默认值、建议的调整值），方便程序读取。

## 文档

- [SKILL.md](SKILL.md)：完整使用说明、硬规则、参数、输出、错误码
- [references/original-mapping.md](references/original-mapping.md)：与原仓库的逐项对照
- [references/scenedetect.md](references/scenedetect.md)：检测参数与 CLI 行为
- [references/troubleshooting.md](references/troubleshooting.md)：常见问题排查

## 测试

```bash
python3 -m unittest discover -s tests
```

测试需要 ffmpeg + PySceneDetect；缺少依赖时集成测试会自动跳过，
单元测试仍会运行。

## 打包

```bash
bash zipit.sh
```

生成 `VideoShotSplitter.zip`（解压后顶层目录为 `VideoShotSplitter/`），
自动排除 `.venv`、输出目录、缓存与脚本自身。

## 许可

MIT。PySceneDetect 为 BSD-3-Clause，FFmpeg 遵循其自身 LGPL/GPL 许可。
