# litreader：Zotero 论文 → AI 精读笔记 → Obsidian

litreader 是一个 macOS / Windows 桌面工具（GUI，图形界面）。你用一句话指定 Zotero 里的一篇论文，它会：

1. 在 Zotero（文献管理软件）里找到这篇论文和它的 PDF 附件（**只读**，不修改 Zotero）；
2. 用 MinerU（云端 PDF 解析服务）把 PDF 解析成文字块和图表；
3. 调用你自己配置的大模型（LLM，大语言模型，如 DeepSeek；看图可选 MiniMax 等视觉模型）写一篇结构化精读笔记；
4. 逐条核对笔记里的数字和说法是否能在原文中找到（找不到的标为 `UNKNOWN`，被拒绝的说法单独存档）；
5. 把笔记、图表和证据档案（evidence file，所有原始值与核对记录）写进你的 Obsidian（笔记软件）库。

正文精读前会显示费用估算，确认后才上传 PDF 副本或开始正文精读。若另外同意理解指令、翻译题名或导入课题，可能在这之前产生费用。

## v1.1.0-alpha.8 证据收藏与批注

从搜索结果或证据卡片收藏原文，按课题和章节整理批注，导出双语 Markdown。[使用与备份](docs/EVIDENCE_FAVORITES.md)

## v1.1.0-alpha.7 跨论文证据搜索

在「证据搜索」中输入原文、已有译文、字段或数值。空格分隔的关键词须在同一条证据中命中。可按课题、年份和字段筛选。「每篇最近一次」先确定范围内最近完成的版本，再搜索。

仅搜索本地证据档案中可定位的事实摘录。可复制原文、查看对应版本的证据卡片或核验 PDF 后跳转原页。搜索不调用模型。档案有变动时点「刷新」。

## v1.1.0-alpha.6 批量任务中心

主页选择 2、3、5 或 10 篇，每行输入一条精读指令，确认清单后顺序精读。每篇正文费用单独确认。精读过程中点「任务中心」可选择「本篇后暂停」。取消或失败会暂停清单，重启后手动继续。

暂停后可调整待开始论文的顺序，跳过或恢复任务。「单篇重试」沿用断点核验，处理完这一篇后暂停。「继续队列」只启动尚未开始的任务。若上次写入状态不明，先到历史库和笔记目录核实。费用汇总包含重试和中断时已记录的用量，未定价和未知费用需核对服务账单。

任务中心显示最近一批。完成或跳过全部任务后可新建批次，旧笔记仍可从精读历史库查看。精读指令、任务状态和费用保存在本机数据目录的 gui/batches 下。

## v1.1.0-alpha.5 断点续读

在「精读历史库」选中本版中断的精读，点「断点续读」。也可再次精读同一篇论文，在费用页选择续读最近一次未完成的任务。意外退出没有留下回执时，可用后一种方式。选「重新精读」会重做文本分析，仍可使用匹配的解析和看图缓存。

续读会核对 PDF、附件、模型配置、模板、课题和各步输入。主笔按段保存，已保存的结果仍须通过原文校验。手动选择和笔记写入需要再次确认。解析缓存可用时不读取 MinerU Token。旧版没有文本断点，旧版看图缓存可能需要重新生成。

费用表按完整精读估算，匹配的步骤不再调用模型。未完成、未保存或不匹配的步骤仍可能计费。上次发出的请求即使没有收到结果也可能已计费。断点保存在本机数据目录 jobs 下，含模型返回的原文摘录和分析，完成后仍保留，请妥善保管。

## v1.1.0-alpha.4 精读历史库

打开左侧「精读历史库」，可浏览当前数据目录中有本地回执的全部精读记录。按中英文题名、第一作者、期刊、条目编号或主题文件夹搜索，可组合发表年份、关联课题与完成状态筛选。年份指论文发表年份。课题按编号区分，改名前的阅读记录仍可找到。

左侧按论文归组，右侧置顶当前筛选中最近完成的一次，其余按时间倒序。点「笔记预览」「证据卡片」「用量」查看对应版本。点「用此版对比」可将该版本与历史库内其他论文对比。返回历史库会保留筛选，可按「刷新」重读本机记录。

浏览和筛选不调用模型，不改写笔记。历史库依赖原有回执和文件，没有回执的独立 Markdown 不会导入。旧记录可能缺少作者、课题或年份，文件移走后相应按钮会停用。

## v1.1.0-alpha.3 多篇论文对比

结果页 → 最近精读的笔记 → 多篇论文对比。按题名、作者、年份或主题文件夹筛选，选择 2–5 篇已有证据档案的论文。候选取自最近 500 次精读，按条目保留最近一次带档案路径的成功记录，优先保留当前打开的版本。后续取消或失败的记录不会挡住已完成的版本。

对比表使用本地档案中有明确页码的原文摘录。可切换「全部字段」与「各篇都有」，点击页码查看对应证据卡片和本机已有译文，再核对 Zotero 原页。对比本身不调用模型。按明确的同义字段名归类，未识别的字段按原名列出。横线表示没有对应摘录，不能据此断定论文没有报告。不同亚组、时间点和计量单位要对照原文判断。

「导出 Markdown」会把当前显示的字段、论文信息、原文和已有参考译文保存到新文件。来源脚注含附件编号、页码和原文块号。不会覆盖同名文件。

## v1.1.0-alpha.2 证据卡片预览

在结果页选择一篇论文，点击「证据卡片」。原文摘录和待复核项均来自精读时保存的本地 Markdown 证据档案，支持搜索、翻页和复制原文，也可以切换到统计。浏览卡片不调用模型，不改动笔记。

新精读由主笔在同一次请求中提供英文引文的中文参考译文，可能增加输出用量。缺少译文的卡片可点「翻译成中文」，确认后仅将该条引文发送给提示的模型，可能单独计费。译文按原文在本机数据目录 quote_translations 中缓存。AI 参考译文未经逐字核对，引用时请以原文为准。「复制原文」只复制原文。

仅展示档案中能识别的已核对事实行和未解决项。卡片状态沿用生成时的记录，手动修改的档案内容不会自动复核。点击原页时，程序会先核对本机 Zotero 存储目录内的 PDF 和精读时的版本，无法核实时保留摘录并提示原因。旧档案缺少可用字段时，仍可查看统计和打开档案。

本分支为本地预览版，公开更新清单沿用上一版本。

## v1.0.5 使用变化

- **图表按版本保存**。同一 Zotero 条目换了 PDF 或重新裁图后，已有笔记和原图保留。已生成的旧笔记不会自动修订。
- **题名按需翻译**。候选列表先显示已有译名。点“翻译”或按 t 才会发送缺译名的候选题名，可能收费。旧设置 translate_titles = true 也遵循此规则。命令行 find 需显式加 --translate。
- **长文分段精读**。解析后如需多段调用，会在看图前再次询问。取消会保留解析缓存。各段分别提取并在本地合并，保留原文块号和物理页码。不同段同名事实值不一致时须核对原文。单个超长原文块无法安全拆分时会提示具体页码。

## 普通用户安装（Mac .app）

不想用命令行的话，直接下载打包好的 Mac 应用：

1. 打开 [Releases（发布页）](https://github.com/qingchuannaitang/litreader/releases/latest)，下载 `Litreader-<版本>-mac.zip`（如 `Litreader-1.0.5-mac.zip`），双击解压得到 `Litreader.app`。
2. 把 `Litreader.app` 拖进「应用程序」（Applications）文件夹。如果里面已有旧版，先删掉旧的再拖入，否则会变成「Litreader 2.app」。
3. 第一次双击时，macOS 会提示「无法验证开发者」或「Apple 无法检查其是否包含恶意软件」（本应用暂未做苹果签名与公证）。**点「完成」，不要点「移到废纸篓」**，然后用下面任一方法打开：
   - **方法一（系统设置）：** 打开「系统设置 → 隐私与安全性」，拉到最下面，看到「已阻止 Litreader」，点「仍要打开」，输入开机密码确认。
   - **方法二（终端，一条命令）：** 去掉下载隔离标记，之后即可直接双击打开：
     ```bash
     xattr -dr com.apple.quarantine /Applications/Litreader.app
     ```
4. **钥匙串（Keychain）提示：** 应用要读取你保存的 API Key 时，macOS 会询问是否允许 Litreader 访问钥匙串。输入开机密码后请点 **「始终允许」**（「允许」只放行这一次）。每把 Key 问一次；应用只在真正用到某把 Key 时才读取（开始精读前、或点「测试连接」时），不会在启动时逐个读取。更新到新版本后可能需要再点一次「始终允许」。

运行要求同下：Zotero 7（打开「允许其他应用程序与 Zotero 通讯」）、一个 Obsidian 库、你自己的 API Key。

### 在「App」/启动台和程序坞中找到 Litreader

- macOS 的「App」启动器（以前叫「启动台」Launchpad）会自动显示「应用程序」文件夹里的所有应用，所以把 `Litreader.app` 放进「应用程序」后，它就会出现在那里，不用另外添加。
- 如果「应用程序」里出现了「Litreader 2.app」，说明之前已有一个 Litreader：删掉多出来的那个（或旧版），只保留一个 `Litreader.app`。
- 也可以用终端放进去（假设解压在「下载」文件夹）：
  ```bash
  rm -rf "/Applications/Litreader 2.app"
  ditto ~/Downloads/Litreader.app /Applications/Litreader.app
  xattr -dr com.apple.quarantine /Applications/Litreader.app
  ```
  第一行删掉多出来的「Litreader 2」，第二行把应用复制进「应用程序」，第三行去掉下载隔离标记，免得打开时被拦。
- **固定到程序坞（Dock）：** 打开 Litreader 后，右键程序坞里的图标，选「选项 → 在程序坞中保留」。

## 普通用户安装（Windows）

1. 打开 [Releases（发布页）](https://github.com/qingchuannaitang/litreader/releases/latest)，下载 `Litreader-<版本>-win.zip`（如 `Litreader-1.0.5-win.zip`）。
2. 右键 →「全部解压缩」，把得到的 `Litreader` 文件夹放到一个**短路径、最好不含中文和空格**的位置，例如 `D:\Litreader`（路径太长时部分文件可能解压失败）。更新时先删掉旧的 `Litreader` 文件夹再放新的。
3. 双击文件夹里的 `Litreader.exe`。本应用暂未做代码签名，第一次打开时 Windows 会弹出蓝色的「Windows 已保护你的电脑」（SmartScreen，智能屏幕筛选）：点 **「更多信息」→「仍要运行」**。之后不会再问。
4. **第一次启动会自动生成配置文件** `%USERPROFILE%\litreader\config.local.toml`（如 `C:\Users\<你>\litreader\config.local.toml`），已有的文件绝不会被覆盖。接着在「基础设置」里：
   - 点「一键检测 Zotero」，确认后保存（只读，不改 Zotero）；
   - 在「Obsidian」卡片选好你的库（含 `.obsidian` 文件夹）并保存；
   - 保存后**关闭并重新打开** Litreader，再到「模型设置」添加模型。
5. **API Key 存在 Windows 凭据管理器（Credential Manager）**，不写进任何文件，界面不显示明文。可在「控制面板 → 凭据管理器 → Windows 凭据」里查看或删除（名称以 litreader 开头）。

通知可在 Windows「设置 → 系统 → 通知」里开关。运行要求同下。

## 运行要求（Requirements）

- macOS（Apple Silicon 或 Intel），Python 3.11 及以上（推荐用 Homebrew 安装 `python@3.12`）
- Zotero 7，并在设置中打开「允许其他应用程序与 Zotero 通讯」（local API，本地接口）
- 一个 Obsidian 库（vault，库文件夹）
- 你自己的 API Key（接口密钥）：大模型（如 DeepSeek）、MinerU Token；看图模型可选

### 看图模型是可选的

「模型设置 → 看图」可以留空：留空时精读流程跳过看图，图表照样裁剪、显示原图和图注，笔记只依据图注与正文（标注「依据图注与正文，未经视觉模型看图」）。这样更省钱、更快，但没有「主要发现」读图和读图核对。
如果你的主笔模型本身支持图片输入，可以在看图页打开「与主笔共用」，看图直接使用主笔的主用模型和同一把 Key。程序不内置哪些模型能看图：请先在厂商文档确认，再勾选「支持看图」。

## 命令行安装（Install from source）

```bash
cd ~ && unzip -o -q ~/Downloads/litreader-1.0.5.zip   # 或：git clone https://github.com/qingchuannaitang/litreader.git
cd ~/litreader
python3 -m venv .venv
./.venv/bin/pip install -e ".[mac,gui]"
./.venv/bin/litreader doctor      # 环境自检：不写文件、不上传、不调用收费接口
./.venv/bin/litreader gui         # 打开图形界面
```

首次打开后，在「基础设置」里选择 Zotero 数据目录和你的 Obsidian 库（路径由你自己选择，程序里没有任何写死的个人路径），并填写各个 API Key。更详细的新手分步说明见 [`docs/MAC_RUN_GUIDE.md`](docs/MAC_RUN_GUIDE.md)。

## 安全与隐私（Security & Privacy）

- **API Key 只存在 macOS 钥匙串（Keychain）或环境变量（environment variables）里**，不会写进配置文件、日志或笔记；本软件不内置任何 Key。
- **Zotero 只读**：只读取条目信息和 PDF，绝不修改 Zotero 数据库或原文件。
- **写入范围受限**：笔记、图表和证据档案只写进库中的 `litreader/` 文件夹（笔记在 `litreader/论文库/<主题>/`，可在「基础设置 → Obsidian → 笔记文件夹」改成库里的任意文件夹；旧版的 `_litreader_试运行/` 设置继续有效，已有笔记不会被移动）；同名文件不会被静默覆盖（自动加后缀）。
- 使用 MinerU 时会把 PDF 的**副本**上传到其云端解析，运行前会明确提示并征得同意；已解析过的论文使用本地缓存，不再上传。

## 反馈（Feedback）

- 问题与建议：[GitHub Issues](https://github.com/qingchuannaitang/litreader/issues)
- QQ 交流群：1126184965（软件内左下角 💬 也可一键复制）

## 开发与测试（Development）

```bash
./.venv/bin/pip install -e ".[dev,mac,gui]"
LITREADER_NO_UPDATE_CHECK=1 QT_QPA_PLATFORM=offscreen ./.venv/bin/python -m pytest -q
```

测试全部使用假数据和假模型（fakes），不会调用任何收费接口。

## 许可证（License）

Copyright (C) 2026 王鸿涛 (qingchuannaitang)。以 GNU AGPL-3.0-or-later（GNU Affero 通用公共许可证 第 3 版或更新版本）发布，见 [`LICENSE`](LICENSE)（标准 AGPL-3.0 全文，未改动）与 [`NOTICE`](NOTICE)；第三方组件见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

贡献代码前须同意 [`CONTRIBUTING.md`](CONTRIBUTING.md) 中的贡献者许可协议（CLA，Contributor License Agreement）。
