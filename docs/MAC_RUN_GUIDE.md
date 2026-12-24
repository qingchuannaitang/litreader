# 在你的 Mac 上运行 litreader（新手版）

> 这份说明只做一件事：**在你自己的 Mac 上，用一篇论文跑一次精读**。
> 精读只会在你的 Obsidian 库里新建（或使用）一个文件夹 `litreader/`（可在「基础设置」里改），**不碰库里任何已有文件**，也**不修改 Zotero**。
> 不满意的话，把这个文件夹整个删掉就恢复原样。

每一步都写成可以**整段复制**的命令。打开“终端”的方法：按 `⌘ + 空格`，输入 `终端`（或 `Terminal`），回车。
复制一个灰色代码框 → 在终端窗口里按 `⌘ + V` 粘贴 → 按回车。看到 `✅` 就是成功，看到 `❌` 就停下来，把整屏文字截图发给我。

---

## 0. 你需要准备的东西

| 项目 | 说明 |
|---|---|
| Zotero 7（已打开） | 里面已有要读的论文和 PDF 附件 |
| Obsidian 库 | 你的库文件夹（只需在第 4 步把它拖进终端一次） |
| DeepSeek API Key | 正文分析、交叉核对 |
| MinerU API Token | PDF 解析（云端服务，会上传 PDF **副本**，见第 8 节） |
| MiniMax API Key（可选） | 看图；没有也能跑，图的“主要发现”会标“未经视觉模型看图” |
| 代码压缩包 `litreader.zip` | 我会单独发给你，下载到“下载”文件夹即可 |

---

## 1. 安装 Homebrew 和 Python 3.12（只需做一次）

你的 Mac 自带 Python 是 3.9.6，太旧（本工具需要 3.11 或更高），所以要装一个新的，**不会影响系统自带的那个**。

**1.1 先检查是否已经装过 Homebrew：**

```zsh
brew --version
```

- 如果显示 `Homebrew 4.x.x` 之类 → 已安装，跳到 1.3。
- 如果显示 `command not found: brew` → 做 1.2。

**1.2 安装 Homebrew**（会要求输入你的开机密码，输入时屏幕上不显示，正常现象；过程可能 5–15 分钟）：

```zsh
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

装完后，**把 Homebrew 加入路径**（Apple 芯片 M1/M2/M3/M4 的 Mac 需要；Intel 芯片的 Mac 执行了也无害）：

```zsh
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
eval "$(/opt/homebrew/bin/brew shellenv)"
brew --version
```

**1.3 安装 Python 3.12 和 PDF 页数工具 poppler：**

```zsh
brew install python@3.12 poppler
python3.12 --version
```

看到 `Python 3.12.x` 即成功。（poppler 用来核对 PDF 总页数；它是抽取完整度 E 级判断的一部分。）

---

## 2. 放好代码

把 `litreader.zip` 下载到“下载”文件夹，然后：

```zsh
cd ~
unzip -q ~/Downloads/litreader.zip
cd ~/litreader
ls
```

能看到 `README.md  config.example.toml  docs  scripts  src ...` 即可。

> 以后每次使用前，都先执行一次 `cd ~/litreader`。

**更新到新版本**（以后收到新的 `litreader.zip` 时）：

```zsh
cd ~
unzip -o -q ~/Downloads/litreader.zip     # -o = 用新文件覆盖旧文件
cd ~/litreader
```

你的 `config.local.toml`、`models.toml`、`.venv`、钥匙串里的 Key 都不在压缩包里，不会被覆盖；程序是“可编辑安装”，一般不用重新运行安装脚本（只有说明里特别提到时才需要）。

---

## 3. 打开 Zotero 的本地接口（只需做一次）

1. 打开 Zotero → 菜单 **Zotero → 设置…**（Settings）→ **高级**（Advanced）。
2. 勾选 **“允许此计算机上的其他应用程序与 Zotero 通讯”**（Allow other applications on this computer to communicate with Zotero）。
3. 保持 Zotero 开着，在终端测试：

```zsh
curl -s "http://localhost:23119/api/users/0/items/top?limit=1" | head -c 200; echo
```

- 显示一段以 `[{"key":` 开头的文字 → 成功。
- 显示 `Forbidden` 或空白 → 回到第 1、2 步检查勾选，并确认 Zotero 正在运行。

本工具**只向这个本地地址发送“读取”（GET）请求**，不会修改、删除 Zotero 里的任何条目或文件。

---

## 4. 安装 litreader

```zsh
cd ~/litreader
zsh scripts/mac_install.sh
```

脚本会：找到 Python 3.12 → 在 `~/litreader/.venv` 建一个独立环境 → 安装 litreader 和钥匙串组件（keyring）。

中途会提示：**“请把你的 Obsidian 库文件夹从访达拖进这个窗口”**。
这时打开访达，找到你的 Obsidian 库文件夹（就是 Obsidian 里“管理仓库”显示的那个文件夹），**用鼠标把这个文件夹拖进终端窗口**，路径会自动出现，然后按回车。

看到 `✅ 已生成 config.local.toml` 和 `root = "<你的库路径>"`（与你拖进去的文件夹一致），以及 `✅ 已生成 models.toml（主笔/交叉核对：DeepSeek，看图：MiniMax 中国站）` 就对了。

> 你的库路径**只写在** `~/litreader/config.local.toml` 这一个本地文件里，不在代码里。
> 脚本可以重复运行；已有的 `config.local.toml`、`models.toml` 不会被覆盖。

---

## 5. 模型和 Key（只需做一次）

程序有三个“岗位”，每个岗位 1 个**主用**模型 + 最多 **3 个备用**（主用失败时按顺序自动换下一个）：

| 岗位 | 做什么 | 安装后默认 |
|---|---|---|
| 主笔 | 读全文、写精读笔记 | DeepSeek |
| 看图 | 看论文里的图 | MiniMax（中国站） |
| 交叉核对 | 核对看图结论、审查比较措辞、选主题文件夹 | DeepSeek |

每个模型有 4 项：**厂商名称**（随便写，只用于显示）、**模型名**、**URL**、**API Key**。
Key 存在 macOS 自带的“钥匙串”里，**不写进任何文件**。

**5.1 保存 Key**：每条命令运行后，粘贴对应的 Key 再按回车（**粘贴时屏幕不显示，正常**）：

```zsh
cd ~/litreader
./.venv/bin/litreader key set DEEPSEEK_API_KEY
```

```zsh
./.venv/bin/litreader key set MINIMAX_API_KEY
```

```zsh
./.venv/bin/litreader key set MINERU_API_TOKEN
```

首次使用时 macOS 可能弹窗“python 想要访问钥匙串…”，点 **“始终允许”**。

**5.2 钥匙串自检**（存入一个测试项 → 读回 → 删除）：

```zsh
./.venv/bin/litreader key test
```

看到 `✅ 钥匙串自检：Keyring` 即成功。

**5.3 看看现在的模型设置：**

```zsh
./.venv/bin/litreader models list
```

**5.4 实际测试每个模型能不能用**（每个模型发一次极小的请求，和正式精读用**完全相同**的请求设置；看图的发一张白底红色圆形的小图；会产生极少量费用）：

```zsh
./.venv/bin/litreader models test
```

示例：

```
✅ 主笔·主用（DeepSeek deepseek-flash）：OK，JSON 正常，1.2s
✅ 看图·主用（MiniMax（中国站） MiniMax-M3）：OK，识别正确（红），2.0s
✅ 交叉核对·主用（DeepSeek deepseek-flash）：OK，JSON 正常，0.9s
```

`❌ … AUTH` = Key 不对；`❌ … MODEL_OR_URL_NOT_FOUND` = 模型名或 URL 不对；`❌ … KEY_MISSING` = 没存 Key；`❌ … NOT_JSON` = 模型回复了但不是合法 JSON。

想看细节（发给我排查时用）：`./.venv/bin/litreader models test --verbose`，会多显示每个模型的请求设置（JSON 模式、max_tokens、关闭思考等，不含 Key）和原始回复片段（Key 自动隐去）。

**5.5 添加备用模型 / 换模型（可选）**

例如给“主笔”加一个备用（会依次询问 4 项；方括号里是可直接回车保留的值）：

```zsh
./.venv/bin/litreader models set 主笔
```

```
设置 主笔·备用1（直接回车保留方括号里的值）
厂商名称（随便写，例如 DeepSeek / Gemini / 通义）：Gemini
   这个厂商没有预设 URL：请从厂商文档找到 “OpenAI 兼容” 的 Base URL（通常以 /v1 结尾）
URL（OpenAI 兼容 Base URL）：<从厂商文档复制>
模型名（从厂商文档/控制台复制模型 ID）：<从厂商控制台复制>
（可选）单价：输入“输入价 输出价”（元/百万 tokens），例如 2 8；直接回车跳过：
API Key（存入钥匙串，名称 GEMINI_API_KEY；屏幕不显示）：
✅ 已保存 主笔·备用1：…
   下一步：litreader models test 主笔 2
```

- 只有 DeepSeek、MiniMax（中国站/国际站）会自动填好 URL（已核实）；其他厂商请自己从官方文档复制，程序**不会猜**。
- 改某一个：`models set 主笔 1`（1=主用，2–4=备用）；删除：`models remove 主笔 2`。
- **单价**是可选的：填了，运行前后会显示费用估算；不填只显示 token 数。程序里没有任何内置价格，请照厂商价目表自己填。

---

## 6. 环境体检

```zsh
./.venv/bin/litreader doctor
```

正常应全部是 ✅，例如：

```
✅ Python 3.12.x（需要 3.11 或更高）
✅ 配置文件：/Users/<你的用户名>/litreader/config.local.toml
✅ Obsidian 库：<你的库路径>
   笔记只会写入：<你的库路径>/litreader（首次精读时创建）
✅ Zotero 本地接口可用（最近条目：……）
✅ Zotero 附件目录：/Users/<你的用户名>/Zotero/storage
✅ 钥匙串（keyring）：Keyring
✅ MinerU Token（MINERU_API_TOKEN）：已保存
✅ 模型设置：/Users/<你的用户名>/litreader/models.toml
✅ 主笔·主用：DeepSeek / deepseek-flash  Key DEEPSEEK_API_KEY：已保存
...
➖ 模板库（只读）：<你的库路径>/模板库（不存在：只用内置模板）
✅ 模板登记：~/Library/Application Support/litreader/templates（快照 #0，可用主模板 0，待审 0，锁 free） → 首次精读或 litreader templates refresh 时登记
```

`doctor` 不写文件、不上传、不调用任何模型。
如果“Zotero 附件目录”是 ❌（你把 Zotero 数据放在别处），见第 10 节。

---



---
原版文档分册 1/5  |  [1](MAC_RUN_GUIDE.md) · [2](MAC_RUN_GUIDE.part2.md) · [3](MAC_RUN_GUIDE.part3.md) · [4](MAC_RUN_GUIDE.part4.md) · [5](MAC_RUN_GUIDE.part5.md)
