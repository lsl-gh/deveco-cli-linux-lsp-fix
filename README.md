# deveco-cli Linux 修复：`deveco_check` 初始化失败

## 现象

在 HarmonyOS 开发环境（Linux + Command Line Tools）里，DevEco Code 的 MCP 工具
`deveco_check` 反复报错：

```
Project initialization failed repeatedly (auto-retry exhausted: 3/3).
Ask the user to investigate and confirm `ohpm install` + `hvigor` sync succeed manually.
Do NOT call the `restart` tool repeatedly ...
```

但实际 `ohpm install`、`hvigor sync`、完整构建（`assembleHap/assembleApp`）**全部成功**，
错误文案里的"请确认 ohpm/hvigor"具有误导性。

## 根因

`deveco_check`（即 MCP 的 `check` 工具）需要启动 **ArkTS 语言服务（ace-server / arkts-lsp）** 来做静态诊断。
它由 `@deveco/deveco-cli` 的 **`deveco-cli-common`**（`serve mcp` 的真正引擎）实现。

工具路径由 `ToolProvider.buildCltToolPaths()` 提供，其中 ArkTS LSP 候选只有一条：

```js
arktsLangServerCandidates:[
  { root: U.join(e,"arkts-lsp","lib"),
    marker: U.join(e,"arkts-lsp","lib","out","index.js") }
]
```

`get arktsLangServerPath()` 会取第一个 `marker` 存在的候选 `root`。
但在 Linux + CLT 场景下，`DEVECO_CLI_CLT_PATH` 指向的 CLT 目录里**不包含 `arkts-lsp`**
（LSP 在 DevEco Studio 插件 `plugins/openharmony/ace-server` 下，或独立 CLT 的 `arkts-lsp` 下），
于是 `arktsLangServerPath` 为 `null`：

```js
let t = this.arktsLangServerPath;
if (!t) throw new Error("arkts-lang-server path not found");
```

init 立即抛错 → 自动重试 3 次 → 你看到的 "3/3 exhausted"。

> 对比：命令行 `devecocli check arkts <file>` 能正常返回诊断，因为它走的是**不依赖 LSP 的轻量 linter 路径**；
> 而 MCP 的 `check` 工具走 LSP 路径，所以只在 MCP 场景失败。

### 关键点：真正被加载的文件

`@deveco/deveco-cli/cli.js serve mcp` 会 **再 spawn**
`@deveco/deveco-cli/node_modules/@deveco/deveco-cli-common/dist/cli.js serve mcp`
作为真正的服务进程。**要改的是 `deveco-cli-common/dist/cli.js`**，
而不是平台子包 `deveco-cli-openharmony-arm64/dist/cli.js`（后者不是 serve mcp 的运行时）。

## 修复内容（极小、无破坏）

把 `buildCltToolPaths` 的 `arktsLangServerCandidates` 从**单一候选**扩展为**按顺序探测的候选列表**，
在原有候选之后补充 CLT/Studio 常见布局（并支持环境变量覆盖）：

```js
arktsLangServerCandidates:[
  { root: U.join(e,"arkts-lsp","lib"), marker: U.join(e,"arkts-lsp","lib","out","index.js") },
  // 新增：
  (process.env.DEVECO_CLI_LSP_SERVER_PATH ? {root: U.dirname(U.dirname(process.env.DEVECO_CLI_LSP_SERVER_PATH)), marker: process.env.DEVECO_CLI_LSP_SERVER_PATH} : null),
  (process.env.DEVECO_SDK_HOME ? {root: U.join(U.dirname(U.dirname(process.env.DEVECO_SDK_HOME)),"arkts-lsp","lib"), marker: U.join(U.dirname(U.dirname(process.env.DEVECO_SDK_HOME)),"arkts-lsp","lib","out","index.js")} : null),
  { root: "/opt/huawei/command-line-tools/arkts-lsp/lib", marker: "/opt/huawei/command-line-tools/arkts-lsp/lib/out/index.js" },
  { root: "/opt/devecostudio/plugins/openharmony", marker: "/opt/devecostudio/plugins/openharmony/ace-server/out/index.js" }
].filter(Boolean)
```

- `get arktsLangServerPath()` 会自动选第一个 `marker` 存在的候选；
- 下游 `sa(root)` / `np(root)` 已天然同时支持 `<root>/out/index.js` 与 `<root>/ace-server/out/index.js` 两种布局，无需改动；
- 可用环境变量 `DEVECO_CLI_LSP_SERVER_PATH=/path/to/.../out/index.js` 精确指定 LSP 入口。

## 使用方法

```bash
python3 patch/apply.py            # 自动定位 deveco-cli-common/dist/cli.js 并打补丁（幂等，自动备份）
node --check <目标cli.js>          # 脚本会打印目标路径，可自行做语法校验
# 重启 DevEco Code / 新开会话，使 MCP 进程重新加载补丁（运行中的 node 进程不会热更新代码）
python3 patch/apply.py --revert   # 需要时从备份还原
```

> ⚠️ 补丁修改的是安装包内的 `cli.js`，**升级 DevEco Studio / 命令行工具后会被覆盖**，需要重新 apply。
> 本仓库只发布**补丁与说明**，不分发华为专有的整包代码。

## 验证（端到端）

见 `verify/verification.md`。核心：用补丁后的 `cli.js` 起一个**独立 MCP 进程**，走真实 MCP 协议调用 `check`：

- 修复前：`Project initialization failed ... 3/3 exhausted`
- 修复后：`ohpm install ✓ → hvigor sync ✓ → dependency parse ✓ → LSP init ...`，随后 `check` 返回 `no diagnostics`

## 适用范围

- 平台：Linux（Windows/macOS 走 `resolveLspServerPath` 的 `plugins/openharmony/ace-server/out/index.js`，本就有路径，不受影响）
- 模式：CLT（`DEVECO_CLI_CLT_PATH`）—— 本补丁仅改 CLT 分支的候选列表
- 组件：`@deveco/deveco-cli-common`（DevEco Code 内置 deveco MCP 的 `serve mcp` 引擎）
