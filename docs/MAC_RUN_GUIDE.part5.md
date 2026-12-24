### 9.1 图号或图片与 PDF 对不上时（只读排查，不上传、不花钱）

例：笔记把“第 21 页、无图注”的 3 张小图放进了某张图，但 PDF 那页没有这些图。

0. 先按第 2 节“更新到新版本”解压新的 `litreader.zip`（`--page` 是新功能，旧版本会报 `unrecognized arguments: --page`）。
1. 打开“终端”，进入程序目录：
   ```bash
   cd ~/litreader
   ```
2. 列出这几页的全部块（把 `GBLV2NPH` 换成该论文的 Zotero 条目 Key，页码换成你要查的页，前后各多看一页）：
   ```bash
   ./.venv/bin/litreader inspect-parse GBLV2NPH --page 20-22
   ```
   每页会显示：MinerU 的块类型（image/chart/table/equation…）、位置 bbox（0–1000）、占页面百分比、裁剪图片文件的完整路径和像素大小、被归入笔记里的哪张图、像图注的段落（如“图 7. …”，含类型和位置），以及这一页的“页码/页眉/页脚文字”（能看出印刷页码和物理页差几页）。
3. 想亲眼看某个裁剪图，复制上一步输出里“图片：”后面的路径：
   ```bash
   open "/把/路径/粘贴在这里.jpg"
   ```
4. 如果还需要看这几页正文的开头（判断图注是否被识别成正文），加 `--text`（这一步的输出含论文内容，只在你愿意时发给我）：
   ```bash
   ./.venv/bin/litreader inspect-parse GBLV2NPH --page 21 --text
   ```
5. 把第 2 步的终端输出（截图或复制）发给我，并告诉我：在 Zotero 里点笔记中的 `p21` 链接，打开的那一页上有没有这 3 张图；如果没有，它们实际在第几页、是什么（公式、表格、标志、某张图的一部分）。

这个命令只读本机缓存：不上传、不调用模型、不写任何文件。

**笔记里出现“图注请在 Zotero 原页阅读”**：说明 MinerU 的解析结果里根本没有这段图注（例：DeepGaitLab 第 21 页图 7，`--text` 和 discarded 列表里都找不到）。这是解析器遗漏，程序不会转录或猜测图注和图号；请点提示里的页码链接，在 Zotero 中直接读图注。图注藏在分图标签后面（如 “(C) 图4. …”）的情况程序已能自动识别。

## 10. 常见问题

| 现象 | 原因 / 解决 |
|---|---|
| `command not found: brew` | 第 1.2 步没完成，或没执行“加入路径”那两行；关掉终端重开再试 `brew --version` |
| `❌ 没找到 Python 3.11+` | 执行 `brew install python@3.12`，再重跑 `zsh scripts/mac_install.sh` |
| `Python 3.9.6` / 语法错误 | 用了系统自带 Python。始终用 `./.venv/bin/litreader`，不要用 `python3 …` |
| Zotero 本地接口 ❌ / `Forbidden` | Zotero 没开，或第 3 步没勾选 |
| 浏览器打开 `localhost:23119/api/…` 显示 Forbidden | 正常：Zotero 拒绝浏览器访问，只用终端 `curl` 测试 |
| Zotero 附件目录 ❌ | 你的 Zotero 数据不在 `~/Zotero`。Zotero → 设置 → 高级 → 文件和文件夹 → “数据存储位置”，把路径填到 `config.local.toml` 的 `[zotero] data_dir` |
| 指令里的题名带英文双引号 | 整句外面用英文双引号，句子里面改用中文引号“ ”或《》 |
| `⛔ 已停止：抽取完整度 E0/E1` | E0 = 扫描件/加密，没有可用文字。E1 = 有页面解析器什么都没读到（只有页眉页脚或空白），而且这些页在“方法/结果”部分、或超过全文 20%；提示会逐页写明。整页图、表格、公式、图注、参考文献、附录页**不算**缺页。请运行 `./.venv/bin/litreader inspect-parse` 把输出发给我（只有每页的块数统计，不含论文内容）。MinerU 结果已缓存，修好后重跑**不会重新上传** |
| 钥匙串弹窗 | 点“始终允许” |
| 不想读图 / 没有 MiniMax Key | `./.venv/bin/litreader models remove 看图 1`（图的“主要发现”会标“未经视觉模型看图”） |
| `models test` 提示“可能不支持 JSON 模式” | 在 `models.toml` 该模型下面加一行 `json_mode = false` |
| 提示“模型设置仍在旧格式” | `./.venv/bin/litreader models migrate` |
| 模板显示“待审” | 模板里有可疑内容或缺 front matter：`templates show <ID>` 看原因，确认没问题再 `templates approve <ID>@<版本>` |
| “模板登记正被另一个 litreader 使用” | 另一个终端还在运行；等它结束。精读本身会继续用上一次完整的模板登记 |
| 候选列表显示“题名机翻失败，只显示英文” | 没网、Key 未设置或模型暂时不可用；不影响精读。关掉：`[candidates] translate_titles = false` |
| 你的旧 `config.local.toml` 里没有 `[candidates]` | 不用改：默认提供手动翻译选项；需要关闭时自己加上 `[candidates]` 和 `translate_titles = false` 两行 |
| 课题题目里不想被识别为文件路径 | 文件路径要以 `/`、`~` 或 `./` 开头；题目直接输入即可 |
| “课题登记上次中断” / “校验失败” | `./.venv/bin/litreader project recover`（同模板登记，残留移到 `quarantine/`，不删除） |
| “模板登记上次中断” / “校验失败” | 运行 `./.venv/bin/litreader templates recover`：先列出要做的事，确认后把残留移到 `quarantine/`（不删除任何文件） |

**编辑 `config.local.toml`：**

```zsh
open -e ~/litreader/config.local.toml
```

在“文本编辑”里，先点菜单 **编辑 → 替换 → 取消勾选“智能引号”**，否则英文引号 `"` 会变成弯引号导致出错。改完 `⌘ + S` 保存。

---

## 11. 撤销 / 清理

- **删除精读结果**：在访达或 Obsidian 里删除库中的 `litreader` 文件夹即可，库里其他文件从未被改动。
- **删除解析缓存与回执**：

  ```zsh
  open ~/Library/Application\ Support/litreader
  ```
  在打开的窗口里删除 `jobs` 文件夹（模板登记在 `templates` 文件夹，删除后下次会重新登记，固定/首选设置会丢失）。
- **删除题名机翻缓存**：删除上面窗口里的 `title_translations.json`（下次手动请求时会重新翻译）。
- **删除课题档案**：删除 `litreader/科研项目库/` 和上面窗口里的 `projects` 文件夹（两者一起删；只删其一时运行 `litreader project recover --from-vault` 可从库里的历史版本重建登记）。
- **删除钥匙串里的 Key**（每个 Key 一条）：

  ```zsh
  security delete-generic-password -s litreader -a DEEPSEEK_API_KEY
  ```
- **卸载程序**：删除 `~/litreader` 文件夹。Homebrew 和 Python 3.12 可以保留。

---

## 12. 跑完后发给我

1. 第 7 步终端里的全部输出（截图或复制文字；里面没有 Key）。
2. 第 9 节核对表的结果；以及 `models test` 的输出。
3. 回执文件（第 7 步显示的 `receipt-….json`，里面有 PDF 前后指纹与 token 用量，不含 Key）。

> 目前这些真实环境检查（Zotero 跳页、Obsidian 显示、Mac 钥匙串）在开发环境里都**没有运行过**（NOT_RUN），要以你这次的结果为准。


---
原版文档分册 5/5  |  [1](MAC_RUN_GUIDE.md) · [2](MAC_RUN_GUIDE.part2.md) · [3](MAC_RUN_GUIDE.part3.md) · [4](MAC_RUN_GUIDE.part4.md) · [5](MAC_RUN_GUIDE.part5.md)
