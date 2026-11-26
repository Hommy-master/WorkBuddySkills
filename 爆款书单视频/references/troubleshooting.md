# 排错与常见问题

## 1. 先看状态文件

每个阶段都把结果写在 `--workdir` 下：

| 文件 | 关键字段 |
|---|---|
| `copy.json` | `source`、`content`、`segments`、`sections`、`warnings` |
| `scenes.json` | `items[].description`、`image_url`、`width/height`、`image_error` |
| `voice.json` | `items[].audio_url`、`duration_us`、`duration_source`、`warnings` |
| `draft.json` | `draft_url`、各阶段 `segment_ids`、`warnings` |
| `summary.json` | 时长、模型、费用拆分、最终 `draft_url` |

重跑任何阶段都会复用已经成功的条目；失败条目会保留空字段，重跑时只补缺失部分。

## 2. 剪映小助手错误码

| code | 含义 | 处理 |
|---|---|---|
| 1001 | 参数校验失败 | 检查必填字段、JSON 字符串是否写成了对象数组 |
| 2034 | 获取音频时长失败 | 音频 URL 是否公网可访问、格式是否支持 |
| 2035 | 账户余额不足 | 到 jcaigc.cn 充值；`upload_file` 要求余额覆盖本次费用 |
| 2036 | 无效的 apiKey | 检查 UUID；不要在没 key 时反复重试 |
| 2049 | 无效的文件名 | 上传文件名清洗后为空，换一个英文文件名 |
| 2050 | 不支持的文件类型 | 用 mp3/wav/mp4/jpg/png 等白名单格式 |
| 2004 | 文件超出大小限制 | 单文件 ≤500MB |
| 2005 | 下载文件失败 | 素材 URL 过期或服务端访问不到 |
| 9998 | 系统内部错误 | 稍后重试；检查服务状态 |

## 3. 生成网关错误

| 现象 | 原因 | 处理 |
|---|---|---|
| HTTP 503 `model_not_priced` | 价目表没有该模型 | 换回默认模型，或查 `/v1/models` 当前可用清单 |
| `音色不存在或与模型不匹配` | 模型/音色跨家混用 | 按 [voice-options.md](voice-options.md) 配套 |
| HTTP 200 但空音频 | `seed-tts-2.0` 配了千问音色 | 换豆包 `*_uranus_bigtts` 音色 |
| 图像生成成功但 URL 打不开 | 临时 URL 过期/被清理 | 尽快下载；重新生成或重新上传 |
| LLM 返回空正文 | 触发了内容过滤或超时 | 重试；或改用 `--content-file` |
| 429 / 5xx | 限流或服务波动 | 脚本会自动退避重试 3 次；仍失败就稍后再跑 |

## 4. 成片相关问题

### 4.1 配图没有铺满画面

`assemble_draft.py` 会读取 `scenes.json` 里每张图的 `width/height` 计算 cover 缩放。若图片尺寸未知
（下载失败），会按画布尺寸登记并可能留黑边。

重新运行 `generate_scenes.py` 会**免费**补下载已有 `image_url` 但尺寸/本地文件缺失的图片
（`download_existing_images`），不会重新生成、不会产生图像费用。图片 URL 本身过期时只能重新生成
（会重新计费），可只清空对应条目的 `image_url` 再跑，避免整批重做。

### 4.2 顶部标签位置/大小不合适

顶部标签是字幕，参数在 `scripts/assemble_draft.py::add_header_stage()`：

- 中心 x：`centers = [156.3, 522.7, 906.7, 1264.3]`（1440 画布）；
- 中心 y：`HEADER_TRANSFORM_Y = 988`（对应距顶部约 46px）；
- 字号：`HEADER_FONT_SIZE = 7`；
- 背景：`background_height/width/round_radius`。

注意 `transform` 传值 = 目标像素位移 × 2（单位是半个画布）。

### 4.3 字幕位置不合适

`BODY_TRANSFORM_Y = -780` 对应画布底部附近（y≈930 / 1080）。想更靠下/上调整这个值即可。
字幕字号在 `BODY_FONT_SIZE = 8`。

### 4.4 特效没有加上

先运行：

```bash
python3 scripts/call_api.py --endpoint get_effects --data '{"mode":0}' | grep 金粉
```

如果清单里没有「金粉闪闪」，换一个特效名或加 `--no-effect`。脚本本身会先查清单，找不到就跳过并写警告。

### 4.5 字体回退

顶部标签优先用「抖音美好体」。如果接口拒绝该字体，`assemble_draft.py` 会自动去掉字体重试并写警告。
成片仍可正常打开，只是字体变成默认字体。

### 4.6 配音和字幕对不齐

- `voice.json` 的 `duration_us` 来自 `get_audio_duration`，是最准的；
- 如果某些条目 `duration_source=estimated`，说明时长接口失败，按字数估算，可能有几百毫秒误差；
- 重新运行 `generate_voice.py` 会**免费**对 `duration_source != "api"` 的条目再调用一次
  `get_audio_duration` 校正（`refresh_durations`），不需要重新合成，也不产生 TTS/上传费用；
- 音频 URL 失效（超过约 7 天）或音色/语速变了，才需要重新合成（会重新计费）。URL 失效时把对应条目的
  `audio_url` 清空再跑，脚本只会补这几条，不会整批重做。

### 4.7 草稿打不开或素材丢失

- 图像生成/上传返回的都是临时 URL（约 7 天）。超过有效期后，草稿里的素材会 404；
- 尽快用剪映小助手下载草稿到本机（下载器会把远程素材本地化）；
- 已经下载过但素材丢失时，重新生成素材、重新组装即可，不要手改草稿 JSON。

## 5. 运行环境

- 需要 Python 3.9+；只用标准库，不需要 pip；
- 网络必须能访问 `capcut-mate.jcaigc.cn` 与 `api.jcaigc.cn`；
- `apiKey` 可放 `--api-key` 或环境变量 `JCAIGC_API_KEY`；
- 不要用 `sudo` 运行；工作目录需要可写。

## 6. 单元测试

```bash
python3 -m unittest discover -s tests -v
```

不联网、不花钱，覆盖分句、板块解析、成本计算、图片尺寸探测等。

## 7. 继续/重来

```bash
# 继续：只补缺失的图片/配音
python3 scripts/run_workflow.py --book ... --author ... --api-key ... --yes

# 全部重来（会重新计费）
python3 scripts/generate_scenes.py --workdir <dir> --api-key ... --yes --force
python3 scripts/generate_voice.py --workdir <dir> --api-key ... --yes --force

# 只重新组装（免费）
python3 scripts/assemble_draft.py --workdir <dir>
```

## 8. 调试技巧

- 加 `--print-payload` 查看 `assemble_draft.py` 即将提交的时间轴预览；
- 用 `call_api.py --endpoint get_draft` 拿到 `draft_content.json`，检查 `tracks[].segments[].clip.transform`
  与 `target_timerange`；
- 用 `call_api.py --endpoint get_effects` 校验特效名；
- 用 `call_api.py --endpoint get_audio_duration` 校验音频 URL 是否可访问。
