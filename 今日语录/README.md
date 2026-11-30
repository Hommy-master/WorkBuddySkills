# 今日语录

把扣子工作流 **JCAIGC_JinRiYuLu_98（今日语录）** 实现成可复用的 Python 技能：

- 输入一个主题词（如「结婚」「孤独」）；
- 大模型生成 300 字内情感文案，固定以「今日主题，XXX」开头；
- 按标点拆成短句，逐句配音；
- 红色 30% 透明度的主题大字漂浮在背景；
- 全片大雪纷飞；
- 每句字幕随机入场，最后两个字红色高亮；
- 组装成 1920×1080 剪映草稿。

工作流里的剪映 / 数据生成 / 语音接口节点都换成了
[capcut-mate-skill](https://github.com/Hommy-master/capcut-mate) 提供的同名接口；
原「画板 + 抠图」的背景大字默认用红色半透明大字字幕近似，也可传入透明 PNG 还原。
逐节点对照见 [references/workflow-mapping.md](references/workflow-mapping.md)。

## 快速开始

```bash
# 1）看费用预估（不调用生成接口）
python3 scripts/run_workflow.py --topic '结婚' --dry-run

# 2）确认后正式生成
python3 scripts/run_workflow.py --topic '结婚' --api-key '<uuid>' --yes
```

产物在 `./jinriyulu_output/<主题词>/`，最后一行是 `draft_url`。

## 文档

- [SKILL.md](SKILL.md)：完整使用说明、参数、硬规则
- [references/workflow-mapping.md](references/workflow-mapping.md)：26 个节点逐项对照
- [references/api.md](references/api.md)：接口与字段
- [references/billing.md](references/billing.md)：价目与费用预估
- [references/troubleshooting.md](references/troubleshooting.md)：错误码与续跑

## 测试

```bash
python3 -m unittest discover -s tests
```

## 许可

MIT；后端 CapCut Mate 为 Apache-2.0。
