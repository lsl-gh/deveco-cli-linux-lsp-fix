# 验证记录（端到端）

环境：Linux、`DEVECO_CLI_CLT_PATH=/home/lsl/dev/command-line-tools`、`DEVECO_SDK_HOME=/opt/huawei/command-line-tools/sdk`。

## 基线（排除法，证明环境本身健康）

| 检查 | 结果 |
|---|---|
| `ohpm install --all` | ✅ 成功 |
| `hvigorw --sync` | ✅ EXIT=0 |
| 完整构建 `assembleHap/assembleApp` | ✅ BUILD SUCCESSFUL，产出 signed hap/app |
| `devecocli check arkts <file>`（CLI，非 LSP 路径） | ✅ 返回诊断 |
| `deveco_check`（MCP，LSP 路径） | ❌ Project initialization failed 3/3 |

## 修复前：MCP `check`（独立进程，旧 common）

```
CHECK#1: ERR Project initialization failed, auto-retrying ...
CHECK#3: ERR Project initialization failed repeatedly (auto-retry exhausted: 3/3) ...
>>> EXHAUSTED
```

## 修复后：MCP `check`（独立进程，加载补丁后的 common）

用与真实运行完全相同的启动器与环境变量起一个独立 MCP 进程，走真实 MCP 协议调用 `check`：

```
INIT: ok
CHECK#1: ERR ArkTS init [4/4] LSP init: indexing 4/6 modules (videoplayer) (67%) [3s]
         Pipeline: ohpm install ✓ → hvigor sync ✓ → dependency parse ✓ → LSP init(…)
CHECK#2: OK  .../Index.ets => no diagnostics
CHECK#3: OK  .../Index.ets => no diagnostics
...
>>> SUCCESS
```

说明：LSP 已成功启动并完成索引，`check` 工具正常返回结果（`no diagnostics` = 该文件无 LSP 诊断）。
复现脚本见仓库 issue/说明（探针脚本为临时验证用，未随仓库分发）。

## 生效条件

补丁改的是磁盘上的 `cli.js`。**运行中的 MCP node 进程持有旧代码，必须重启 DevEco Code / 新开会话才能加载补丁**；
`deveco_restart` 仅重置 check 工具状态，不会重新加载 JS 模块。
