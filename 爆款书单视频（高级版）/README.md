# 爆款书单视频（高级版）

把扣子工作流 **SUTUI_ShuDan_video_566（一键生成书单类视频【高级版】）** 实现成
可复用的 Python 技能：

- 输入书名（可选作者）；
- 大模型生成 8 本名著与 8 张装饰封面；
- 约 200 字金句，逐句中英双语字幕与配音；
- 8 张封面扇形滑入、翻书入场、双圈反向旋转金色边框、水波纹、金粉闪闪；
- 组装成 1920×1080 剪映草稿。

工作流里的每一个接口节点都换成了
[capcut-mate-skill](https://github.com/Hommy-master/capcut-mate) 提供的接口，
逐节点对照见 [references/workflow-mapping.md](references/workflow-mapping.md)。

## 快速开始

```bash
# 1）看费用预估（不调用生成接口）
python3 scripts/run_workflow.py --book '活着' --author '余华' --dry-run

# 2）确认后正式生成
python3 scripts/run_workflow.py --book '活着' --author '余华' \
  --api-key '<uuid>' --yes
```

产物在 `./shudan_advanced_output/<书名>/`，最后一行是 `draft_url`。

## 文档

- [SKILL.md](SKILL.md)：完整使用说明、参数、硬规则
- [references/workflow-mapping.md](references/workflow-mapping.md)：90 个节点逐项对照
- [references/api.md](references/api.md)：接口与字段
- [references/billing.md](references/billing.md)：价目与费用预估
- [references/troubleshooting.md](references/troubleshooting.md)：错误码与续跑

## 测试

```bash
python3 -m unittest discover -s tests
```

## 许可

MIT；后端 CapCut Mate 为 Apache-2.0。
