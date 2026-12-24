### 6. macOS 行为
- **⌘Q**：有精读在进行时，先弹窗确认：“已调用模型消耗的 token 不会退回；未完成的笔记不会写入 Obsidian”，解析缓存保留。没有进行中的精读就直接退出。PySide6 中在 `closeEvent` / `QApplication.aboutToQuit` 之前拦截（`QCoreApplication` 的 quit 事件）。
- **标准菜单栏**：Litreader（关于 / 设置… ⌘, / 退出 ⌘Q）、文件（新的精读 ⌘N / 打开结果文件夹）、编辑（撤销、复制、粘贴等标准项）、显示（切换深浅色）、窗口（最小化 ⌘M）、帮助（使用指南 / 获取 Token 链接 / 导出诊断包）。Qt 会自动把“关于 / 设置 / 退出”放进应用菜单（QAction.MenuRole）。
- **系统通知**：只在应用不在前台时发送。设置页有总开关（默认开）和三个事件开关：需要抉择 / 完成 / 出错。原型中勾选“模拟：应用在后台”就能看到通知横幅。
  - 方案 A：`QSystemTrayIcon.showMessage`。优点是简单、跨平台、不需要额外依赖。缺点是必须有托盘或菜单栏图标；macOS 上只能显示标题和正文，没有动作按钮；系统通知中心里显示的样式和来源名不太稳定。
  - 方案 B：通过 pyobjc 调用 `UNUserNotificationCenter`。优点是原生通知，可以带“去选择”等动作按钮，权限状态也能查询。缺点是要多装 pyobjc；必须是带 bundle ID 的 .app（最好签名）才稳定，直接 `python` 运行时会失败或没有反应。
  - 建议：先用方案 A，打包成签了名的 .app 以后再换成 B。
  - 权限：macOS 第一次发通知时会询问是否允许。之后可以在“系统设置 → 通知 → Litreader”里修改；用户拒绝后程序不再弹通知，界面内照常提示。

## GUI v1（PySide6，已实现，2026-10-18）

和原型相比有这些改动：
- **步骤顺序**：选择论文 → 费用确认 → 解析与精读 → 主题文件夹 → 完成。后端要先读完论文才能给出主题建议，所以主题文件夹放在精读之后。
- **头像**：默认改为原创的 “L” 字母图标（src/litreader/gui/avatar.py，导出在 assets/litreader_icon*.png）。柴犬图有版权风险，已停用，并在 .gitattributes 里设为 export-ignore，不进发布包。用户可以自选图片，裁剪后存一份副本，也可以恢复默认。
- **终端输出**：CLI 对 stage / progress 事件不额外打印，终端输出和以前完全一样；GUI 用这些事件驱动步骤条、流程节点和进度条。

### 厂商预设（OpenAI 兼容 Base URL；litreader 会在后面拼上 `/chat/completions`）

| 厂商 | Base URL | 核实来源（2026-10-18） |
|---|---|---|
| OpenAI（ChatGPT） | `https://api.openai.com/v1` | platform.openai.com 的 API 参考 |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | ai.google.dev/gemini-api/docs/openai |
| Anthropic Claude | `https://api.anthropic.com/v1` | docs.anthropic.com 的 OpenAI SDK compatibility |
| MiniMax 中国站 | `https://api.minimaxi.com/v1` | 此前 spike 中真实调用验证（官方中文文档链接未能核实，所以没有放文档链接） |
| MiniMax 国际站 | `https://api.minimax.io/v1` | platform.minimax.io 文档 |
| DeepSeek | `https://api.deepseek.com` | api-docs.deepseek.com |
| 自定义 / 中转站 | 用户自己填 | — |

- Claude Code 是命令行工具，不是 API。这里选择 Anthropic 官方的 OpenAI 兼容层（Anthropic 说明它主要用于测试和比较，并且会忽略 response_format），所以这个预设的 json_mode 设为 false，靠提示词和解析器约束输出格式。原生 Messages API 还没有实现。
- 新厂商（OpenAI、Gemini、Anthropic）默认不开 JSON 模式，需要实测后再决定。

## GUI v2 打磨（G3/G4，2026-10-19）
- 视觉上和原型 v0.3 对齐，做法：
  - 用 headless Chrome 把原型渲染成截图，和 offscreen 截图左右对比（compare_*.png）；
  - 设计变量和样式全部在 gui/theme.py；
  - 图标用 Lucide（ISC）。
- 和原型还有这些差别：
  - 没有 License 页（付费版已暂停）；
  - 头像改为原创 “L”；
  - 最近精读没有“状态”列（只列已完成的试运行）；
  - 主页的输入框里显示固定的提示标签（一次一篇 / 只写试运行文件夹 / Zotero 只读），没有课题和模板选择器；
  - 精读流程是 5 步，原型是 9 步；
  - 模型设置采用左侧列表 + 右侧表单，原型是把各个槽位依次往下排；
  - 没有动画（脉冲、流动），节点状态改用静态的虚线和描边表示。
- 模板库 & 项目库：只读的两个标签页（列表 + 详情），刷新模板库 = `templates refresh`。


---
原版文档分册 2/2  |  [1](UI_PROTOTYPE.md) · [2](UI_PROTOTYPE.part2.md)
