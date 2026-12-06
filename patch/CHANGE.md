# 变更片段（before / after）

文件：`node_modules/@deveco/deveco-cli/node_modules/@deveco/deveco-cli-common/dist/cli.js`
方法：`buildCltToolPaths(e)`

## before

```js
buildCltToolPaths(e){
  ...
  return {
    nodePath: ..., ohpmJsPath: ..., hvigorJsPath: ..., javaPath:"",
    sdkPath:i, hdcPath: ..., emulatorPath: ...,
    appanalyzerPath: ...,
    clangdPath:n.clangdPathFor(i),
    arktsLangServerCandidates:[{root:U.join(e,"arkts-lsp","lib"),marker:U.join(e,"arkts-lsp","lib","out","index.js")}],
    codelinterCandidates:n.codelinterCandidatesFor(e,"clt")
  }
}
```

## after

```js
buildCltToolPaths(e){
  ...
  return {
    ...,
    arktsLangServerCandidates:[
      {root:U.join(e,"arkts-lsp","lib"),marker:U.join(e,"arkts-lsp","lib","out","index.js")},
      // 环境变量精确指定
      (process.env.DEVECO_CLI_LSP_SERVER_PATH ? {
        root:U.dirname(U.dirname(process.env.DEVECO_CLI_LSP_SERVER_PATH)),
        marker:process.env.DEVECO_CLI_LSP_SERVER_PATH } : null),
      // 从 DEVECO_SDK_HOME 推导（<CLT>/sdk -> <CLT>/arkts-lsp/lib）
      (process.env.DEVECO_SDK_HOME ? {
        root:U.join(U.dirname(U.dirname(process.env.DEVECO_SDK_HOME)),"arkts-lsp","lib"),
        marker:U.join(U.dirname(U.dirname(process.env.DEVECO_SDK_HOME)),"arkts-lsp","lib","out","index.js") } : null),
      // 常见绝对布局
      {root:"/opt/huawei/command-line-tools/arkts-lsp/lib",marker:"/opt/huawei/command-line-tools/arkts-lsp/lib/out/index.js"},
      {root:"/opt/devecostudio/plugins/openharmony",marker:"/opt/devecostudio/plugins/openharmony/ace-server/out/index.js"}
    ].filter(Boolean),
    codelinterCandidates:n.codelinterCandidatesFor(e,"clt")
  }
}
```

> 仅此一处替换即可。`get arktsLangServerPath()` / `sa()` / `np()` 现有逻辑会自动选择第一个存在的候选，
> 并自动区分 `<root>/out/index.js` 与 `<root>/ace-server/out/index.js` 两种布局。
