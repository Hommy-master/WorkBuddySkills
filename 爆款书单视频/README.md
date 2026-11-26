# 爆款书单视频（铅笔画风格）

扣子工作流 **JCAIGC_ShuDanAnHei_493（书单视频-铅笔画风格）** 的 Python 技能实现。

输入书名和作者，自动生成：

- 名著金句 / 1000～1200 字口播稿；
- 按标点分句，每句一张纯白背景的铅笔简笔画配图；
- 逐句配音与字幕，时间轴严格对齐；
- 顶部四个板块标签、金粉闪闪特效；
- 可直接在剪映里继续编辑的 1440×1080 草稿。

```bash
# 先看预估
python3 scripts/run_workflow.py --book '人性的弱点' --author '卡耐基' \
  --api-key '<uuid>' --dry-run

# 确认费用后生成
python3 scripts/run_workflow.py --book '人性的弱点' --author '卡耐基' \
  --api-key '<uuid>' --yes
```

## 目录

```text
爆款书单视频/
├── SKILL.md                         # 技能说明（给 AI 助手读的主文档）
├── README.md
├── scripts/
│   ├── run_workflow.py              # 一键编排
│   ├── generate_copy.py             # 文案 / 分句 / 板块标签
│   ├── generate_scenes.py           # 描述词 / 配图
│   ├── generate_voice.py            # 配音 / 上传 / 时长
│   ├── assemble_draft.py            # 组装剪映草稿
│   ├── call_api.py                  # 通用接口调试器
│   ├── _common.py                   # 公共库
│   └── prompts.py                   # 提示词
├── references/
│   ├── workflow-mapping.md          # 与原工作流逐节点对照
│   ├── api.md                       # 接口说明
│   ├── billing.md                   # 计费
│   ├── voice-options.md             # 音色
│   └── troubleshooting.md           # 排错
├── tests/
│   └── test_common.py               # 不联网的单元测试
└── Workflow-JCAIGC_ShuDanAnHei_493-draft-5931/
    ├── MANIFEST.yml
    └── workflow/JCAIGC_ShuDanAnHei_493-draft.yaml
```

## 环境

- Python 3.9 或更高版本，**只用标准库**，不需要 pip 安装任何东西；
- 需要能访问 `https://capcut-mate.jcaigc.cn` 与 `https://api.jcaigc.cn`；
- 配图与配音需要 [jcaigc.cn](https://jcaigc.cn) 的 apiKey。

单元测试：

```bash
python3 -m unittest discover -s tests -v
```

## 计费

| 步骤 | 单价（默认） |
|---|---|
| 文案 / 描述词 LLM | 输入 2.25、输出 18.75 元/百万 token |
| 配图 `doubao-seedream-5-0-flash` | 0.12 元/张 |
| 配音 `seed-tts-2.0` | 2.8 元/万字符 |
| 音频上传 | 0.005 元/MB，单次最低 0.002 元 |

详见 [references/billing.md](references/billing.md)。生成前先用 `--dry-run` 向用户报费用。

## 安装

把本目录放到 WorkBuddy / Claude Code 的技能目录即可。`SKILL.md` 的 `name` 是
`viral-booklist-video`；如果平台要求目录名与技能名一致，把目录重命名为该名称，
仓库内保留中文目录名便于识别。

下载草稿到本机剪映草稿箱需要本机执行脚本，请配合「开源剪映小助手」
（<https://github.com/Hommy-master/capcut-mate-skill>）使用。

## 许可

MIT。剪映草稿后端 [CapCut Mate](https://github.com/Hommy-master/capcut-mate) 为 Apache-2.0。
原始工作流文件仅作对照保留。
