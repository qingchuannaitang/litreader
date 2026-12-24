## 6.5 图形界面（不想用终端时，可选）

图形界面和终端用的是**同一套程序、同一份 models.toml 和估算校准记录**：在界面里改的模型设置，终端里 `models list` 也能看到，反过来也一样。界面同样只写 `litreader/` 文件夹（或你在基础设置里选的笔记文件夹），Zotero 只读。

**第一次安装界面组件（只需做一次，大约下载 100 MB）：**

1. 打开“终端”（启动台里搜“终端”）。
2. 复制下面两行，粘贴到终端里，按回车：

```zsh
cd ~/litreader
./.venv/bin/python -m pip install -e ".[mac,gui]"
```

3. 最后一行出现 `Successfully installed ... PySide6 ...`（或 `Requirement already satisfied`）就装好了。

**打开界面（以后每次都这样）：**

```zsh
cd ~/litreader
./.venv/bin/litreader gui
```

- 会弹出 Litreader 窗口。**用界面期间不要关掉这个终端窗口**（关掉终端，界面也会跟着关）。
- 退出：按 **⌘Q**，或菜单 **Litreader → 退出**。正在精读时退出会先问你，确认后安全停止（不会写半截笔记）。
- 如果终端显示 `还没有安装图形界面组件`，回到上面第 2 步再装一次。
- 收到新版本（例如界面改版）后：按第 2 节解压覆盖，再重新打开 `./.venv/bin/litreader gui` 即可，不用重装界面组件。

**界面里怎么用：**

1. **主页**：在中间的大输入框里输入和终端一样的一句话，例如 `精读zotero中的步态运动学，并将精读笔记存入obsidian中`，按回车或右边的 ↑。
2. 自动跳到**精读流程**页，上方 5 步：选择论文 → 费用确认 → 解析与精读 → 主题文件夹 → 完成。
   - 需要你决定时，中间卡片会显示“需要你决定”和几个按钮（和终端里输入的序号 / 回车 / y、n 一一对应），点按钮即可；带“回车”的是默认选项。
   - 费用确认每篇都会出现：表格列出每个模型的预计 tokens 和费用，点 **[y] 继续精读** 才会上传 PDF、调用模型；点 **[n] 取消** 什么都不上传。
   - 主题文件夹：可以点建议（回车 / b / c）、点已有文件夹的序号，或在下面输入框里直接写新名字。
   - 下方“实时日志”和终端里显示的文字一样，排查时可以整段复制发给我。
   - 随时可以点左下角 **取消精读**。
3. 完成后点 **查看结果 →**：结果页显示笔记路径、实际用量和估算对比、简版预览；**打开笔记** 会用默认程序打开 .md，**在访达中显示** 会定位到文件。完整排版（图片、页码链接、折叠块）请在 Obsidian 里看。
4. **模型设置**：每个角色（主笔 / 看图 / 交叉核对）1 个主用 + 最多 3 个备用。
   - “厂商”下拉框可选：OpenAI（ChatGPT）、Google Gemini、Anthropic Claude、MiniMax 中国站、MiniMax 国际站、DeepSeek、自定义 / 中转站。选厂商会自动填官方 Base URL（可以改）；选“自定义 / 中转站”要自己填中转站给你的地址。
   - API Key 填进去点 **保存**，Key 只存进 Mac 的“钥匙串”，界面和 models.toml 里都不会出现明文；留空保存 = 保留原来的 Key。
   - **测试连接** 会真的发一条很短的请求（花极少的钱），确认 Key 和模型名可用。
   - 关于 Claude：Claude Code 是一个命令行工具，不是 API；这里用的是 Anthropic API（它官方提供的 OpenAI 兼容地址），Key 在 Anthropic 控制台申请。
5. **基础设置**：深浅色（默认跟随系统）、头像、系统通知开关。
   - 头像：点 **更换头像…**（或直接点左上角头像），选一张 png / jpg / webp 图片，拖动和缩放选好范围后确定。程序只在 `~/Library/Application Support/litreader/gui/` 保存一份 256×256 的副本，原图不动。**恢复默认** 回到 “L” 图标。
   - 通知：窗口不在最前面时，需要你决定 / 精读完成 / 出错时会发系统通知。第一次 macOS 可能会问是否允许，之后可在“系统设置 → 通知”里修改。
   - **Zotero 一键检测**：点 **一键检测 Zotero**。程序只读取 Zotero 的配置文件，检查数据目录（`zotero.sqlite`、`storage/`），再访问一次 `http://localhost:23119/api/`。它不会修改 Zotero 的任何设置。
     - 显示“找到数据目录”和“本地接口可用”：说明一切正常。
     - 显示“本地接口未开启”：按卡片里的步骤操作：Zotero 设置 → 高级 → 勾选「允许此计算机上的其他应用程序与 Zotero 通讯」，然后点 **重新检测**。
     - 显示“Zotero 没有运行”：先打开 Zotero，再点 **重新检测**。
     - 显示“没找到数据目录”：在 Zotero 设置 → 高级 里看“数据目录”是哪个文件夹，再点 **手动选择数据目录…** 选中它。
     - 如果检测结果和 config.local.toml 不一样，会列出要改的行。点 **保存到 config.local.toml**，确认后才会写入，原文件会先备份成 `config.local.toml.bak-时间`。新设置从下一次精读开始生效。这个功能和终端里的 `litreader setup zotero` 是同一套逻辑。
   - **解析器 Token**：MinerU 和百度飞桨（PaddleOCR）各占一行。点 **获取 Token ↗** 会打开官网的 Token 页面，复制 Token 后粘贴到输入框，点 **保存**。
     - Token 只存进钥匙串（名称是 MINERU_API_TOKEN、PADDLE_API_KEY），和终端里的 `litreader key set` 共用。
     - 界面不会显示 Token 的内容，只显示“已保存”或“未保存”。
     - 粘贴新的 Token 再点保存，就会替换旧的。
6. **模板库 & 项目库**（只读）：
   - “模板库”标签：左边列出所有模板（★ = 默认主模板），点一个，右边显示它的章节预览、适用类型和版本。放入或改了模板后点右上角 **刷新模板库**（等于终端里的 `templates refresh`，模板文件本身只读）。
   - “项目库”标签：列出你的课题档案（★ = 默认课题），右边按模块显示每一项内容和状态（已确认 / 待确认 / 未定）。
   - 这一版只能查看；新建、修改、批准模板和课题，继续用终端命令（见 7.1、7.2）。

**更新程序后**：按第 2 节解压新的 zip 覆盖即可，界面组件不用重装；只有说明里写了“需要重装界面组件”时再执行一次上面的安装命令。

> **2026-10-19 这一版需要重装一次界面组件**：新增 pyobjc-framework-Cocoa（只在 Mac 上安装），用来把程序坞里的图标换成 “L”。请执行上面那条 `pip install -e ".[mac,gui]"`。
>
> 不装也能打开界面，只是程序坞里会继续显示 Python 的火箭图标。
>
> 因为现在是从终端启动、还没有打包成 .app，所以有两点限制：
> - 程序坞里鼠标悬停时显示的名字仍然是 “Python”。
> - 退出程序后，程序坞里的图标会变回火箭。
>
> 菜单栏左上角通常会显示 “Litreader”。

**界面打不开时：**

| 现象 | 处理 |
|---|---|
| `还没有安装图形界面组件` | 执行上面的安装命令 |
| `zsh: no such file or directory: ./.venv/bin/litreader` | 先 `cd ~/litreader`；还不行就重新执行第 4 节安装脚本 |
| 主页顶部出现黄色提示“请先按《Mac 运行指南》完成安装” | 在终端运行 `./.venv/bin/litreader doctor`，把输出发给我 |
| 一直停在某一步不动 | 看“实时日志”最后几行；点“取消精读”，把日志复制发给我 |

---

## 6.6 更新到新版本（以 1.0.3 为例）

从 0.4.0 开始，安装包的名字带版本号：`litreader-0.4.0.zip`。这样「下载」文件夹里就不会再出现 `litreader (1).zip`，也不会解压到旧的那个。

在「终端」里一行一行复制运行：

```
cd ~
ls -lt ~/Downloads/ | grep -i litreader
```

第二条会列出下载文件夹里所有 litreader 文件，最新的在最上面，确认里面有 `litreader-1.0.3.zip`。然后：

```
unzip -o -q ~/Downloads/litreader-1.0.3.zip
grep '^version' ~/litreader/pyproject.toml
```

最后一条应显示 `version = "1.0.3"`，说明新版本已经覆盖进去了。接着重装一次组件，再打开界面：

```
cd ~/litreader
./.venv/bin/python -m pip install -e ".[mac,gui]"
./.venv/bin/litreader gui
```

重装那一步 1.0.0–1.0.3 **可以不做**（没有新增依赖；做一次也无妨，会刷新版本号与许可证信息）。0.5.0 及更早升级上来的必须做过一次（0.5.0 新增了 Mac 通知组件）。以后的更新如果没写「需要重装」，只做 unzip 和最后一条就行。

怎么确认装对了：侧边栏左下角显示 `Litreader v1.0.3`，旁边有 💬 按钮（关于与反馈）；「基础设置」最下面有「关于与反馈」卡片。

覆盖只会替换程序文件，`.venv`、`config.local.toml`、`models.toml` 和钥匙串里的 key 都不会动。

## 6.7 做成真正的 Mac 应用 Litreader.app（可选，0.5.0 起）

不想每次在终端里运行 `litreader gui` 的话，可以在你的 Mac 上把它打包成 `Litreader.app`（名字、程序坞图标、通知都是 Litreader 自己的）。这一步只在 Mac 上能做；开发这边是 Linux，**没有办法实际验证打包结果**，第一次请按下面步骤做，并把出错信息发给我。

```
cd ~/litreader
./scripts/build_app.sh
```

脚本会做这几件事：
1. 往 `.venv` 里装打包工具 PyInstaller（只用于打包）；
2. 用「L」图标生成 `build/Litreader.icns`；
3. 打包成 `dist/Litreader.app`，应用标识（CFBundleIdentifier）为 `io.github.litreader.app`，并打印出标识和版本号；
4. 做一个本机「临时签名」（不涉及 Apple ID，不上传任何东西）。

为什么用 PyInstaller 而不用 py2app：PyInstaller 自带 PySide6 的打包规则，Qt 的插件会被放进 `.app` 里正确的位置（方便签名）；py2app 打包 PySide6 需要手工补很多规则。

打开方式：在「访达」里找到 `~/litreader/dist/Litreader.app`，**第一次右键 → 打开**（本地构建没有经过苹果公证，直接双击会被拦）。可以把它拖进「应用程序」文件夹。

注意：
- 应用不包含你的配置和 key。它和终端里的 `litreader gui` 一样读取 `~/litreader/config.local.toml`、`models.toml` 和钥匙串（服务名 litreader）。第一次读钥匙串时 macOS 可能问「Litreader 想访问钥匙串」，选「始终允许」。
- 在 `.app` 里运行时，「精读完成 / 需要你决定 / 已停止」通知走系统「通知中心」，第一次会询问是否允许通知（在「系统设置 → 通知 → Litreader」里可随时改）。在终端里运行时仍用原来的方式。
- 更新版本后需要重新运行一次 `./scripts/build_app.sh`，`.app` 不会自动更新。



---
原版文档分册 2/5  |  [1](MAC_RUN_GUIDE.md) · [2](MAC_RUN_GUIDE.part2.md) · [3](MAC_RUN_GUIDE.part3.md) · [4](MAC_RUN_GUIDE.part4.md) · [5](MAC_RUN_GUIDE.part5.md)
