## 7. 精读一篇论文（一句话指令）

**一次精读一篇。** 在终端里直接用中文说要读哪篇（题名或关键词都行，**整句放在英文双引号里**）：

```zsh
cd ~/litreader
./.venv/bin/litreader "精读zotero中的步态运动学，并将精读笔记存入obsidian中"
```

或者先进入**交互模式**，再一句一句输入（输入 `q` 退出）：

```zsh
./.venv/bin/litreader
```

接下来程序会一步步问你，下面是一次完整对话的样子（你输入的只有 `1`、`y` 和选模板时的一次回车）：

```
理解为：精读 Zotero 中的「步态运动学」（规则解析）
找到 2 篇候选，请选择：
  1. 轻度认知障碍与主观认知下降老年人的步态运动学及动力学特征：一项横断面研究
      2021 · 加入 Zotero：2026-09-30 · 条目 AAAA1111
  2. Gait kinematics during dual-task walking in older adults
      中文：老年人双任务行走的步态运动学
      2024 · 加入 Zotero：2026-08-02 · 条目 BBBB2222
请输入序号（q 取消）：1
—— 运行前估算（ESTIMATE，按 Zhong 2021 与 DeepGaitLab 实测比例推算，实际可能 ±40% 或更多）——
  PDF：11 页；正文约 32187 字；图约 2 个
  MinerU：将上传 PDF 副本（云端），约 11 页计入 MinerU 额度
  主笔（DeepSeek deepseek-flash）：输入 约 14,612（8,767–20,456），输出 约 8,767（5,260–12,273） tokens；费用：未填单价
  交叉核对（DeepSeek deepseek-flash）：输入 约 23,118（…），输出 约 2,090（…） tokens；费用：未填单价
  看图（MiniMax（中国站） MiniMax-M3）：输入 约 2,900（…），输出 约 500（…） tokens；费用：未填单价
  写入位置：<你的库路径>/litreader/论文库/<主题文件夹>/
是否继续？(y/n)：y
… 正在上传 PDF 副本到 MinerU 解析（可能需要几分钟）
✔ 解析完成，抽取完整度 E3
… 判定论文类型并选择模板
论文类型：横断面研究（模型判定；依据：「……一项横断面研究」p1；置信度 0.95；关键词交叉验证一致）
本次使用：单篇科研精读笔记V2.0（内置 v1） ＋ 无专业模块
  理由：通用主模板（没有适用于横断面研究的专用主模板）
  未用模块：诊断准确性与预测模型评价模块（适用于次要类型，可按 m 手动添加）
可选主模板：
  1. 单篇科研精读笔记V2.0（内置 v1） —— 通用主模板 ← 本次
  2. 单篇科研精读笔记（规范附录A九章）（内置 v1） —— 通用主模板
回车确认 / 输入序号改选主模板 / m 调整专业模块 / q 取消：
… 看图
… 主笔精读
… 交叉核对与措辞审查
主题文件夹：复用已有「认知与步态」（同为认知衰退老年人步态研究）
—— 实际用量 ——
  主笔（DeepSeek deepseek-flash）：输入 14,626，输出 8,842 tokens（估算 14,612/8,767）；费用：未填单价
  …
✅ 精读完成
   笔记：<你的库路径>/litreader/论文库/认知与步态/<中文题名>.md
```

要点：

- **候选题名按需翻译**。先查看 Zotero 译名和本地缓存。点翻译或按 t 才会将缺译名的题名发送给模型，可能产生费用，直接选论文会跳过翻译。翻译结果保存在 `~/Library/Application Support/litreader/title_translations.json`，同一篇论文（题名不变）以后不再翻译；**从不写回 Zotero**。数字和缩写（如 12、MCI、IMU、COVID-19）必须原样保留，否则该条只显示英文；没网或调用失败时整张列表只显示英文，精读照常继续。不想要：`config.local.toml` 里 `[candidates] translate_titles = false`；想改用主笔模型：`translate_with = "主笔"`。
  ```
    （3 个英文题名已机翻：DeepSeek deepseek-flash，输入 261/输出 91 tokens，1.7 秒）
    2. Wearable IMU-Based Gait Analysis for Fall Risk Prediction in Community-Dwelling Elderly
        中文：基于可穿戴IMU的步态分析用于社区居住老年人跌倒风险预测（机翻）
  ```
- **找不到** → 直接停止，什么都不做。**有多篇** → 列出编号（题名、中文译名〔如果你在 Zotero“其他”(Extra) 里写了 `titleTranslation: …`〕、年份、加入 Zotero 的日期），你输入序号；输入 `q` 取消。一个条目有多个 PDF 时也会让你选。
- **运行前估算**：在上传和调用任何模型**之前**显示。这是按实测比例（2026-10-17 用 DeepGaitLab 的真实用量重新校准）推算的**估算**；只有在 5.5 里填了单价才显示费用。输入 `n` → 不上传、不调用模型、不写任何文件。
- 输入 `y` 就表示**同意把 PDF 副本上传到 MinerU**。同一篇论文第二次运行会显示“已有解析缓存，不上传”。
- **主题文件夹**：程序会看你 `论文库/` 下已有的主题文件夹（不含 `_阅读版本`、`_证据档案`、`_图表` 等系统文件夹），有相近的就直接复用；如果建议**新建**，会先问你：

  ```
  建议新建主题文件夹「老年步态力学」（无相近的已有文件夹）
  也可以改用已有文件夹：
    1. 认知与步态
    2. 跌倒风险
  回车 = 新建「老年步态力学」 / 序号改用已有 / 直接输入其他新名称 / q 取消：
  ```
  直接**回车**（或 `y`）= 按建议新建。
- **选模板**（解析之后、主笔之前）：程序先判断论文类型（随机对照试验、横断面、诊断准确性、系统综述、方法学/AI……）。判断依据必须是原文里逐字找得到的一句话，否则置信度记 0；你在 Zotero 里给条目加了类型标签（如 `随机对照试验`、`横断面研究`、`type:cohort`）时直接用标签，不调用模型。然后选一份主模板＋若干专业模块：
  - 直接**回车** = 用推荐的；输入标着“← 本次”的那个**序号**也等于确认；输入**其他序号** = 改用别的主模板；输入 **`m`** = 增减专业模块（RCT/干预、诊断准确性与预测模型、系统综述/Meta、方法学/技术/AI）；`q` = 取消（不调用主笔模型、不写笔记）。
  - 类型不确定或两个模板一样合适时，程序**不会替你随便选**，会要求你输入序号。
  - 也可以在一句话里直接指定：`litreader "用规范附录A模板精读zotero中的步态运动学，并将精读笔记存入obsidian中"`。
  - 内置两份主模板：**单篇科研精读笔记V2.0**（默认，十章，就是你确认过的样稿版式）和**规范附录A九章**（章节标题逐字照规范附录 A）。想以后默认用九章版：`./.venv/bin/litreader templates prefer main.spec_appendix_a`。
  - 无论用哪份模板，PAPER/INFERENCE/UNKNOWN 标注、逐字核对、页码链接、真实原图、你的批注保护区都由程序强制保留，模板删不掉。
- 如果你说的话程序没看懂，它会问你“要让模型帮忙理解这句话吗？”，输入 `y` 才会调用模型（一次很小的调用）。
- 一句话里说“批量/全部/这几篇”会被拒绝：目前只支持一次一篇。
- **抽取完整度**：解析后显示 E0–E3。没有正文的页面会逐页说明类型（如“第 8 页 整页图（无正文）”）；整页图、表格、公式、图注、参考文献、附录/补充材料页都算已读到。真正什么都没读到的页（空白或只有页眉页脚）：如果不在方法/结果部分、且不超过全文 20%，照常精读，这些页记为 **UNKNOWN 页面**列在证据档案里；否则停止并写明是哪几页。排查用：`./.venv/bin/litreader inspect-parse`（最近一次）或 `inspect-parse <Zotero条目Key>`，只读本机缓存，打印每页各类块的数量，不上传、不含论文内容。
- 只想在 Zotero 里查一下有没有某篇（不精读）：`./.venv/bin/litreader find "关键词"`。

### 7.1 模板库（可选）

想用自己的版式时，在 Obsidian 库根目录建一个 `模板库/` 文件夹，放入模板 `.md` 文件。**程序只读这个文件夹，从不修改里面的文件**；登记信息保存在 `~/Library/Application Support/litreader/templates/`。

```zsh
./.venv/bin/litreader templates export main.general     # 把内置模板导出到 litreader/模板导出/ 作参考
./.venv/bin/litreader templates lint ~/某个模板.md       # 只检查，不登记
./.venv/bin/litreader "刷新模板库"                        # 或 templates refresh：登记新放入/改过的模板（不会跑论文）
./.venv/bin/litreader templates list                     # 看有哪些模板、哪些“待审”
./.venv/bin/litreader templates show <模板ID>            # 详情：章节、会送给模型的（已清洗）提示、版本历史
```

- 复制内置模板修改时，请把 front matter 里的 `id` 改成 `user.` 开头的新名字（如 `user.my_rct`）、改 `title`。
- 模板里出现“忽略规则”、命令、网址、“没有就编”等内容，或缺少 front matter（角色/适用类型），会被标为**待审**，不会被自动选用；你看过后：`templates approve <ID>@<版本>`（缺角色时加 `--role main --types any`），或 `templates reject <ID>@<版本>`。
- AI 帮你起草：`templates draft 示例笔记.md --id user.my_style --title 我的版式`（调用一次交叉核对模型，结果为待审）。
- 改了模板文件 = 新版本，旧版本保留；用旧版：`templates rollback <ID>`（或 `templates pin <ID>@1`，取消用 `unpin`）。已生成的笔记永远不变。
- 设首选：`templates prefer <ID>`（默认主模板）、`templates prefer <ID> --for rct`（某论文类型的首选）；清除加 `--clear`。停用 / 启用：`templates disable|enable <ID>`。
- 想每次都自己选模板：在 `config.local.toml` 的 `[templates]` 里写 `selection = "ask"`。



---
原版文档分册 3/5  |  [1](MAC_RUN_GUIDE.md) · [2](MAC_RUN_GUIDE.part2.md) · [3](MAC_RUN_GUIDE.part3.md) · [4](MAC_RUN_GUIDE.part4.md) · [5](MAC_RUN_GUIDE.part5.md)
