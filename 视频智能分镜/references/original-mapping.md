# 与参考仓库 SceneDetect 的对照

参考仓库：<https://github.com/Hommy-master/SceneDetect>

原项目是一个 FastAPI 在线服务：用户提交 `apiKey + video_url + threshold`，
服务下载视频、按积分计费、调用 PySceneDetect 切分、上传结果到对象存储或
生成本地下载 URL。本技能只保留“检测 + 切分”的核心，改成本机 CLI。

## 保留的核心

原仓库 `service.py` 中真正执行分镜的函数：

```python
def _execute_scene_detection(video_file, base_name, threshold, timeout):
    command = [
        'scenedetect',
        '-i', video_file,
        'detect-content',
        '--threshold', str(threshold),
        '--min-scene-len', '2',
        'split-video',
        '-o', config.VIDEO_OUTPUT_DIR,
        '-q'
    ]
    subprocess.run(command, capture_output=True, text=True,
                   timeout=timeout, check=True)
```

本技能 `scripts/scene_split.py` 的 `build_scenedetect_command()` 生成：

```bash
scenedetect -i <video> \
  detect-content --threshold <threshold> --min-scene-len 2 \
  list-scenes -o <output> -f scenes.csv -q \
  split-video -o <output> -q
```

- `detect-content`、`--threshold`、`--min-scene-len 2`、`split-video`、`-q`
  与原命令完全一致；
- `list-scenes` 是本技能新增的**只读元数据**步骤，用来保存精确的场景边界，
  不改变检测结果或切分结果；
- 输出文件名沿用 PySceneDetect 默认的
  `$VIDEO_NAME-Scene-$SCENE_NUMBER.mp4`，与原仓库的
  `${原文件名}-Scene-${场景编号}.mp4` 一致。

> 单位提醒：PySceneDetect 里纯整数 `2` 表示 **2 帧**，不是 2 秒。
> 原仓库写的就是 `--min-scene-len 2`，本技能原样保留。

## 文件级对照

| 原仓库文件 | 本技能 | 说明 |
|---|---|---|
| `service.py` `video_scene_split()` | `scripts/detect_scenes.py` `run()` | 主流程：校验 → 检测 → 切分 → 输出结果 |
| `service.py` `_execute_scene_detection()` | `scripts/scene_split.py` `split_scenes()` / `build_scenedetect_command()` | 核心命令，参数一致 |
| `service.py` `_calculate_video_cost()` / 积分 | 无 | 免费，不计算费用 |
| `service.py` `_deduct_user_points_if_possible()` | 无 | 不扣积分 |
| `helper.py` `download()`（断点续传/重试） | 无 | 只接受本地文件，不下载 |
| `helper.py` `get_user_points()` / `deduct_user_points()` | 无 | 无账号体系 |
| `helper.py` `gen_download_url()` / `cos_upload_file()` | 无 | 直接返回本地绝对路径 |
| `helper.py` `get_video_duration()`（ffprobe） | `scripts/scene_split.py` `probe_video()` | 改为可选：ffprobe 缺失时跳过规格展示 |
| `schemas.py` `VideoSceneSplitRequest` | `scripts/detect_scenes.py` argparse | `threshold` 默认 27、范围 1～254 保持一致 |
| `schemas.py` `VideoSceneSplitResponse.scene_list` | `--json` 的 `data.scene_list` | 由 URL 改为本地绝对路径 |
| `router.py` / `main.py` / `middlewares.py` | 无 | 不提供 HTTP 服务，改为本地 CLI |
| `exceptions.py` 错误码 | `scene_split.py` 常量 + `SceneSplitError` | 保留 1001/1002/2001/9998/9999 |
| `logger.py` | 标准错误输出 | 进度写 stderr，结果写 stdout |
| `config.py` | `DEFAULT_OUTPUT_ROOT` 等常量 | 不再依赖 `/app/` 路径与 DOWNLOAD_URL |
| `tools/ffmpeg/*` | 系统 ffmpeg | 原仓库内置的是 x86-64 Linux 二进制，不适合跨平台技能 |
| `Dockerfile` / `docker-compose*` | 无 | 本技能直接在本机运行 |

## 错误码对照

| 错误码 | 原仓库文案 | 本技能使用场景 |
|---|---|---|
| `1001` | 参数校验失败 | 视频不存在/是目录/空文件、threshold 越界、传 URL、timeout 为负 |
| `1002` | 视频场景分割超时 | 子进程超时 |
| `2001` | 视频场景分割失败 | scenedetect 返回非 0，或没有产出片段 |
| `2002` | 文件大小超出限制 | 未使用（无下载） |
| `2003` | 下载文件失败 | 未使用（无下载） |
| `2004` | 帐户余额不足 | 未使用（免费） |
| `2005` | 无效的 apiKey | 未使用（无 API Key） |
| `2006` | 下载文件超时 | 未使用（无下载） |
| `9998` | 系统内部错误 | 找不到 scenedetect / ffmpeg，或外部命令无法执行 |
| `9999` | 未知异常 | 未预期的 Python 异常 |

## 有意为之的差异

| 项目 | 原仓库 | 本技能 | 原因 |
|---|---|---|---|
| 输入 | `video_url` | 本地文件路径 | 完全本地运行，不上传/下载 |
| 认证 | `apiKey` | 无 | 免费开源 |
| 计费 | 0.01 积分/秒 | 无 | 免费 |
| 结果 | 下载 URL | 本地绝对路径 | 文件直接落在本机 |
| 输出目录 | 固定 `output/video` | 默认 `./video_scene_split_output/<视频名>/` | 避免同名视频互相覆盖 |
| 旧文件 | glob 可能混入旧结果 | 运行前清理同目录下本技能生成的片段与清单 | 结果更可预测 |
| 场景排序 | 字符串排序 | 按场景编号数值排序 | 超过 999 个场景时顺序仍正确 |
| 元数据 | 无 | 额外输出 `scenes.csv` / `scenes.json` / `summary.json`，并给出 `sensitivity` 灵敏度回执与调整建议 | 方便后续剪辑/自动化与参数调优 |
| 超时 | `EXEC_TIMEOUT = 180` | `--timeout` 默认 180，`0` 可关闭 | 长视频可手动放宽 |
| 视频大小 | 下载上限 200MB | 不限制 | 本地文件无需下载上限 |
| 进度输出 | 日志 | stderr | 保证 `--json` 的 stdout 干净 |

## 一致性验证

`tests/test_detect_scenes.py` 里有一个测试会：

1. 用 ffmpeg 生成一个 9 秒、3 个纯色镜头的测试视频；
2. 直接执行参考仓库的命令
   `scenedetect -i video detect-content --threshold 27 --min-scene-len 2 split-video -o ref -q`；
3. 再执行本技能；
4. 逐字节比较两边的 `*-Scene-NNN.mp4`（SHA-256）。

在当前环境（PySceneDetect 0.6.7.1、FFmpeg 9.0.2、macOS arm64）上，
3 个片段在两边的哈希全部一致。额外加入的 `list-scenes` 只写 CSV，不改变产物。
不同 FFmpeg/PySceneDetect 版本之间，编码器输出可能有差异，但检测参数与
切分逻辑保持一致。

## 为什么不做成 HTTP 服务

需求是“完全本地运行、不需要联网、不需要 API Key”。把 FastAPI、鉴权、
积分、对象存储全部去掉后，剩下的就是一条 `scenedetect` 命令和一个本地
CLI 入口；这样技能可以直接被 WorkBuddy/Claude 调用，也不会暴露端口。
