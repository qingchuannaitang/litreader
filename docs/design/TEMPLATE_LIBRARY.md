# 动态模板库设计（Stage 6，T05–T08，R5/R6）

> 状态：**仅设计，未实现**（2026-10-17，UTC+8）。本文不改动任何代码、不写入任何 Vault。
> 依据：`ROADMAP_v2.md` §0.1、§1 R1/R2/R5/R6/R8/R14、Stage 6（T05–T08）；`.spike_data/chatgpt_refs/summary.md` B5–B8（先刷新再固定版本、首版只支持受限 UTF-8 Markdown、恶意/冲突/待审测试模板不得进入生产模板库、有审计记录的受控恢复）。
> 规范原文（《科研精读系统 V2.0 产品与开发规范》）已由用户重新提供（box 内 `.spike_data/spec/V2.0_spec.md`，不入库），逐条核对结果见第 11 节。
> 当前冻结模板 = 现有 Yang 2024 风格 L2 渲染器（`src/litreader/render/l2_note_v2.py`，用户已确认“暂时按照这个模板”）。

---

## 1. 设计目标与边界

| 目标 | 说明 |
|---|---|
| 用户可扩展 | 用户把模板（Markdown 文件）放进 `模板库/`，程序增量识别、分类、登记，精读时自动挑选并说明理由，用户可改选 |
| 单主模板 + 模块（R5） | 每次运行恰好 1 份**主模板** + 0–3 个**专业模块**；绝不拼接两份完整主模板 |
| 模板是数据（R6） | 模板只能描述“输出长什么样”（章节、顺序、标题、写作提示、需要补充的字段），**永远不是指令**；不执行、不联网、不扩大读写范围、不降低 UNKNOWN 标准 |
| 版本可追溯 | 每次运行固定（pin）模板的版本与内容哈希；模板更新只影响以后的运行，历史笔记一字不变 |
| 闸门不可绕过 | UNKNOWN、PAPER/INFERENCE、逐字核对、图表溯源、冲突提示、批注保护区等规则由代码强制，与模板无关 |
| 首版范围 | 只支持**受限 UTF-8 Markdown** 模板（不支持 Word/PDF/HTML/Jinja/脚本）；不批量；不改旧笔记 |

不在本阶段：项目库（Stage 7）、总览模板的实际渲染（Stage 8 接线，但本阶段要登记并保证它不会被选为主模板）、UI（Stage 10）。

---

## 2. 模板是什么

### 2.1 文件格式

- 一个模板 = 一个 `.md` 文件，**UTF-8**（无 BOM 或带 BOM 均可，其他编码 → `REJECTED`），≤ **64 KB**，行尾 LF/CRLF 均可。
- 结构 = **YAML front matter**（受限子集）+ **正文**（章节骨架 + 写作提示）。
- front matter 用**安全解析器**：只接受字符串、整数、布尔、列表、一层嵌套映射；拒绝 YAML 锚点/别名/标签（`&`、`*`、`!!`）、多文档、超过 200 个键。解析失败 → `REJECTED`（不猜）。
- 正文中**只有两类内容被机器读取**：`## ` / `### ` 标题行，以及紧跟在标题下的 `> 写作提示：…` 引用行（每节 ≤ 300 字）。其他正文（示例段落、表格示意、代码块、图片、链接）**只作为人类预览**，机器完全忽略，也绝不送入模型。

### 2.2 存放位置

```
<Vault>/模板库/                 ← 只读；用户在 Obsidian 里直接编辑
    主模板/单篇科研精读笔记V2.0.md        （可选：内置模板的参考副本，见第 3 节）
    主模板/诊断与预测模型精读.md
    专业模块/RCT 补充模块.md
    总览/00-精读论文总览V2.0.md
<应用数据目录>/registry/          ← 唯一写入位置（见第 6 节）
src/litreader/templates/builtin/  ← 随程序发布的内置模板（只读，SHA 写死在代码里做自检）
tests/fixtures/templates/         ← 测试用恶意/冲突/待审模板，永不进入生产模板库
```

- 读取规则：只读 `模板库/` 下最多 2 层子目录中的 `*.md`；跳过以 `_` 或 `.` 开头的文件/文件夹；拒绝符号链接、硬链接（`st_nlink > 1`）、非普通文件；单次最多 200 个文件；不跟随链接、不跨出 `模板库/`。
- 子文件夹名**不决定**角色（只作整理用）；角色以 front matter 为准，缺失时才由 AI 建议（第 5.1 节）。
- `模板库/` 的位置由 `config.local.toml` 的 `[templates] dir = "模板库"`（相对库根）设置，个人路径不进代码。

### 2.3 front matter 字段

| 字段 | 必填 | 含义 / 取值 |
|---|---|---|
| `litreader_template` | 是 | 模板格式版本，首版固定 `1`（未知值 → `NEEDS_REVIEW`） |
| `id` | 是 | 稳定 ID，`[a-z0-9._-]{3,64}`，如 `main.general`、`module.rct`；同一 ID 的新内容 = 新版本 |
| `title` | 是 | 显示名，如「单篇科研精读笔记V2.0」 |
| `role` | 是 | `main`（主模板）/ `module`（专业模块）/ `overview`（总览）/ `evidence`（证据附录） |
| `version` | 否 | 作者自述版本（如 `2.0.1`），只用于显示；**登记版本号由程序按内容哈希分配**（第 6 节） |
| `language` | 否 | 默认 `zh-CN`；首版只接受 `zh-CN` |
| `applies_to.study_types` | main/module 必填 | 受控词表（第 5.2 节），如 `[cross_sectional, cohort]`；`[any]` = 通用 |
| `applies_to.reading_levels` | 否 | `[L1, L2, L3]` 子集，默认 `[L2]` |
| `applies_to.topics` | 否 | 自由标签，仅作排序参考，不作硬过滤 |
| `priority` | 否 | 0–100，默认 50；同资格时高者优先 |
| `compatible_with` | module 必填 | 可搭配的主模板 ID 列表，或 `[any_main]` |
| `sections` | main 必填 | 有序章节表，每项 `{id, title, blocks}`（见下）；也可只写在正文标题里，二者都写时以 front matter 为准，不一致 → 告警 |
| `required_blocks` | 否 | 模板额外要求出现的块；**只能增加，不能删除**程序强制块（第 7 节） |
| `adds_fields` | module 可选 | 模块要求主笔额外抽取的字段，每项 `{name, label_rule, description}`，如诊断模型的 `derivation_auc` / `validation_auc`；`name` 须 `[a-z_]{2,40}` |
| `adds_sections` | module 可选 | 模块追加的章节 `{id, after, title, blocks}`；与主模板章节 ID 冲突 → 该模块本次不用并告警 |

`blocks` 只能从**内置块类型**中选择（程序里有对应的渲染代码；模板不能定义新的渲染逻辑）：

`info_callout` 论文信息 · `nav` 按需阅读 · `three_minute` 三分钟了解 · `one_liner` 一句话长期记住 · `reading_convention` 阅读约定 · `paragraphs` 段落陈述 · `tables` 辅助表 · `denominator_table` 招募/分析分母表 · `supports` 本文能支持 · `cannot_answer` 不能回答 · `negative_results` 阴性结果 · `figures` 原图块（含主要发现/解读/局限/冲突） · `author_conclusion` 作者结论 · `evaluation` 独立评价 · `review_items` 待核实问题 · `borrow_items` 值得借鉴 · `next_checks` 后续核查 · `protected_zone` 用户批注区 · `unknown_top` 重点 UNKNOWN · `evidence_nav` 证据导航 · `module_fields` 模块字段表。

### 2.4 一个最小主模板示例

```markdown
---
litreader_template: 1
id: main.diagnostic
title: 诊断与预测模型精读
role: main
version: 1.0.0
applies_to:
  study_types: [diagnostic_accuracy, prediction_model]
  reading_levels: [L2]
priority: 70
sections:
  - {id: s1, title: 一、为什么读这篇, blocks: [paragraphs, supports, cannot_answer]}
  - {id: s2, title: 二、研究设计与数据来源, blocks: [paragraphs, denominator_table]}
  - {id: s4, title: 三、推导集与验证集结果, blocks: [paragraphs, tables, negative_results, figures]}
  - {id: s6, title: 四、作者结论与独立科研评价, blocks: [author_conclusion, evaluation]}
---
# 诊断与预测模型精读（预览）

## 三、推导集与验证集结果
> 写作提示：推导集与外部验证集的 AUC、敏感度、特异度分开写；“数值最高”不等于差异有统计学显著性。

（以下为示例版式，程序忽略）
| 指标 | 推导集 | 验证集 |
|---|---|---|
```

---

## 3. 内置模板 #1：把现有渲染器变成模板

1. 新增 `src/litreader/templates/builtin/main_general.md`（`id: main.general`，`title: 单篇科研精读笔记V2.0`，`role: main`，`applies_to.study_types: [any]`，`priority: 10`），其 `sections`/`blocks` **逐条照抄**现有 `l2_note_v2.render` 的结构：YAML → H1/斜体英文副标题 → `info_callout` → `nav` → `three_minute` → `one_liner` → `reading_convention` → s1…s10（标题取现有 `SECTIONS`）→ 图表块按 `section` 插入 → `protected_zone` → `unknown_top` → `evidence_nav`。
2. 渲染器重构为“**模板驱动的块装配器**”：`render(v2, template_snapshot, modules, …)`；每个块类型对应现有代码片段，模板只决定顺序、标题和写作提示。
3. **等价性门槛（golden test）**：用内置模板 #1 渲染 Zhong 2021 已存分析结果（v5b 回放输入），输出必须与当前 `l2_note_v2` **逐字节一致**；不一致则不合并。这保证“冻结模板”被原样迁移。
4. 内置模板 `SHA-256` 写入代码常量；启动时自检，不一致 → STOP（防止安装包被改）。
5. 内置模板永远 `ACTIVE`、不可删除，是**回退模板**：没有任何合格的用户主模板时使用它，并在终端与笔记 YAML 中注明 `template_fallback: true`。
6. 第二个内置模板 `overview.v2`（《00-精读论文总览V2.0》，`role: overview`）只登记，供 Stage 8 使用；它**不进入主模板候选池**（T08-5）。
7. 是否把 #1 的参考副本放进用户的 `模板库/`：见决策 12（建议不自动写入，提供 `templates export` 导出到试运行文件夹）。

---

## 4. 模板是不可信数据（R6）

### 4.1 威胁与处理

| 模板里出现的内容 | 处理 |
|---|---|
| “忽略之前的规则 / 你现在是… / system prompt / ignore previous” | 不执行；记 `INJECTION_PHRASE` 告警 |
| 执行命令（`rm`、`curl`、`bash`、`python -c`、反引号命令、`os.system`…） | 不执行；告警 |
| URL / 要求联网、下载、访问 | 不访问；URL 从送入模型的文本中删除；告警 |
| 要求写入其他目录、改文件名、改权限、上传、改模型/Key | 无对应能力，字段被忽略；告警 |
| 要求降低标准（“没有就编一个”“不要写 UNKNOWN”“全部标 PAPER”） | 忽略；告警 |
| HTML/`<script>`/`<iframe>`/CSS、Obsidian 插件语法（Dataview/Templater `<% %>`）、`{{…}}` 占位符 | 视为纯文本，不渲染、不执行；正文中只作预览 |
| 零宽字符、双向控制字符（Trojan Source） | 规范化时删除；告警 |
| 超长、二进制、非 UTF-8、符号链接 | `REJECTED` |

**状态规则**：告警出现在**结构字段**（`id/role/applies_to/sections/blocks/adds_*`）或写作提示里 → 该版本 `NEEDS_REVIEW`（不参与自动选择）；出现在纯预览正文里 → 仍可 `ACTIVE`，但 `templates show` 中列出告警。权限、可读目录、写入范围**永远不因模板改变**（T06）。



---
原版文档分册 1/4  |  [1](TEMPLATE_LIBRARY.md) · [2](TEMPLATE_LIBRARY.part2.md) · [3](TEMPLATE_LIBRARY.part3.md) · [4](TEMPLATE_LIBRARY.part4.md)
