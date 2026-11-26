# 语音模型与音色

## 一、配套规则（必须遵守）

| 模型 | 单价 | 可用音色 |
|---|---|---|
| `seed-tts-2.0` | 2.8 元/万字符 | 豆包 2.0 音色，ID 以 `_uranus_bigtts` 结尾 |
| `seed-icl-2.0` | 2.8 元/万字符 | 豆包复刻音色（`S_…` 或自定义代号） |
| `qwen3-tts-flash` | 0.8 元/万字符 | 千问内置音色（`Cherry` / `Serena` / `Ethan` / `Chelsie` 等） |
| `cosyvoice-v3.5-plus` | 1.5 元/万字符 | 只能配本模型复刻/设计的音色（`cosyvoice-v3.5-plus-…`） |
| `cosyvoice-v3.5-flash` | 0.8 元/万字符 | 只能配本模型复刻/设计的音色（`cosyvoice-v3.5-flash-…`） |

**不能跨家/跨代使用**：

- `seed-tts-2.0` 配千问的 `Cherry` 会得到 HTTP 200 + 空音频（看似成功但没声音）；
- `qwen3-tts-flash` 配豆包音色会被网关拒绝；
- `cosyvoice-v3.5-*` 没有系统音色，必须先复刻；
- 复刻音色与创建时的模型绑定。

`generate_voice.py` 会在调用前校验配对，避免白花钱。

## 二、常用豆包音色（`seed-tts-2.0`）

| 名称 | 音色 ID | 适合 |
|---|---|---|
| Vivi | `zh_female_vv_uranus_bigtts` | **默认**，通用女声 |
| 小何 | `zh_female_xiaohe_uranus_bigtts` | 通用女声 |
| 云舟 | `zh_male_m191_uranus_bigtts` | 通用男声 |
| 小天 | `zh_male_taocheng_uranus_bigtts` | 通用男声 |
| 刘飞 | `zh_male_liufei_uranus_bigtts` | 通用男声 |
| 爽快思思 | `zh_female_shuangkuaisisi_uranus_bigtts` | 通用女声，语速偏快 |
| 魅力苏菲 | `zh_female_sophie_uranus_bigtts` | 通用女声 |
| 磁性解说男声 | `zh_male_cixingjieshuonan_uranus_bigtts` | 书单/解说 |
| 解说小明 | `zh_male_jieshuoxiaoming_uranus_bigtts` | 书单/解说 |
| 广告解说 | `zh_male_guanggaojieshuo_uranus_bigtts` | 广告/宣传 |
| 温柔妈妈 | `zh_female_wenroumama_uranus_bigtts` | 温柔叙述 |
| 深夜播客 | `zh_male_shenyeboke_uranus_bigtts` | 深夜电台、书评 |
| 高冷御姐 | `zh_female_gaolengyujie_uranus_bigtts` | 冷感叙述 |
| 傲娇霸总 | `zh_male_aojiaobazong_uranus_bigtts` | 剧情/爽文 |
| TVB 女声 | `zh_female_tvbnv_uranus_bigtts` | 港风解说 |
| 暖阳女声 | `zh_female_kefunvsheng_uranus_bigtts` | 温暖治愈 |
| Tina 老师 | `zh_female_yingyujiaoxue_uranus_bigtts` | 教学 |
| 儿童绘本 | `zh_female_xiaoxue_uranus_bigtts` | 绘本/童话 |

完整音色库见 jcaigc 文档：<https://docs.jcaigc.cn>。

## 三、千问音色（`qwen3-tts-flash`）

| 名称 | 音色 ID | 说明 |
|---|---|---|
| Cherry | `Cherry` | 默认千问女声 |
| Serena | `Serena` | 女声 |
| Ethan | `Ethan` | 男声 |
| Chelsie | `Chelsie` | 女声 |

`qwen3-tts-flash` 不支持 `speed` 参数，脚本会提示并忽略。

## 四、原工作流的音色

原扣子工作流使用 `voice_id = 7426720361733177353`，这是扣子的音色资源 ID，无法直接映射到
jcaigc 网关。本技能默认用最通用的 Vivi（`zh_female_vv_uranus_bigtts`），语速保持原来的 1.2。
想要更接近“说书/书评”的感觉，推荐：

```bash
--voice zh_male_cixingjieshuonan_uranus_bigtts
# 或
--voice zh_male_shenyeboke_uranus_bigtts
```

## 五、换音色的费用

- 只换音色、不换模型：单价不变，按字符计费；
- 换成 `qwen3-tts-flash`：0.8 元/万字符，但必须同时换千问音色；
- 声音复刻（创建专属音色）：默认 `cosyvoice-v3.5-plus` 9.9 元/个，不在本技能脚本内。
