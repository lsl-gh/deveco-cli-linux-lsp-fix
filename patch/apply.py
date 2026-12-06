#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
deveco-cli Linux fix: make the MCP `check` tool (deveco_check) able to find an
ArkTS language server on Linux + CLT.

Root cause: @deveco/deveco-cli-common ToolProvider.buildCltToolPaths() exposes a
single arkts LSP candidate (<clt>/arkts-lsp/lib/out/index.js) which does not
exist on a plain Linux CLT -> arktsLangServerPath is null ->
"arkts-lang-server path not found" -> deveco_check init fails (3/3 retries).

This patcher expands `arktsLangServerCandidates` with ordered fallbacks
(env override + DEVECO_SDK_HOME-derived + common CLT/Studio layouts).

Robustness for "re-apply quickly after an upgrade":
  * auto-detects every deveco-cli-*/dist/cli.js that contains the anchor;
  * tolerant anchor matching (works even if the internal path-module alias is
    renamed, e.g. U <-> S);
  * idempotent (skips already-patched files);
  * auto-backup, and auto-revert the file if `node --check` fails;
  * supports env override and explicit --file.

Usage:
  ./apply.sh                      # one-liner wrapper -> python3 patch/apply.py
  python3 patch/apply.py          # apply
  python3 patch/apply.py --dry-run
  python3 patch/apply.py --revert
  DEVECO_CLI_LSP_SERVER_PATH=/path/out/index.js python3 patch/apply.py
  DEVECO_CLI_COMMON_CLI=/abs/cli.js python3 patch/apply.py --file /abs/cli.js
"""
import os, sys, re, glob, time, shutil, subprocess

MARKER = "DEVECO_CLI_LSP_SERVER_PATH"
# exact (current) anchor
OLD = ('arktsLangServerCandidates:[{root:U.join(e,"arkts-lsp","lib"),'
       'marker:U.join(e,"arkts-lsp","lib","out","index.js")}]')
# tolerant anchor: capture the path-module alias (U / S / ...)
ANCHOR_RE = re.compile(
    r'arktsLangServerCandidates:\[\{root:(\w+)\.join\(e,"arkts-lsp","lib"\),'
    r'marker:\1\.join\(e,"arkts-lsp","lib","out","index\.js"\)\}\]')


def build_new(alias):
    A = alias
    return ('arktsLangServerCandidates:['
            f'{{root:{A}.join(e,"arkts-lsp","lib"),marker:{A}.join(e,"arkts-lsp","lib","out","index.js")}},'
            f'(process.env.DEVECO_CLI_LSP_SERVER_PATH?{{root:{A}.dirname({A}.dirname(process.env.DEVECO_CLI_LSP_SERVER_PATH)),marker:process.env.DEVECO_CLI_LSP_SERVER_PATH}}:null),'
            f'(process.env.DEVECO_SDK_HOME?{{root:{A}.join({A}.dirname({A}.dirname(process.env.DEVECO_SDK_HOME)),"arkts-lsp","lib"),marker:{A}.join({A}.dirname({A}.dirname(process.env.DEVECO_SDK_HOME)),"arkts-lsp","lib","out","index.js")}}:null),'
            '{root:"/opt/huawei/command-line-tools/arkts-lsp/lib",marker:"/opt/huawei/command-line-tools/arkts-lsp/lib/out/index.js"},'
            '{root:"/opt/devecostudio/plugins/openharmony",marker:"/opt/devecostudio/plugins/openharmony/ace-server/out/index.js"}'
            '].filter(Boolean)')


def candidate_files():
    home = os.path.expanduser("~")
    if os.environ.get("DEVECO_CLI_COMMON_CLI"):
        return [os.environ["DEVECO_CLI_COMMON_CLI"]]
    roots = [
        f"{home}/.local/lib/node_modules/@deveco/deveco-cli/node_modules/@deveco",
        f"{home}/.local/share/deveco/node_modules/@deveco/deveco-cli/node_modules/@deveco",
        "/usr/local/lib/node_modules/@deveco/deveco-cli/node_modules/@deveco",
        "/usr/lib/node_modules/@deveco/deveco-cli/node_modules/@deveco",
    ]
    out, seen = [], set()
    for r in roots:
        for f in glob.glob(os.path.join(r, "deveco-cli-*", "dist", "cli.js")):
            rp = os.path.realpath(f)
            if rp not in seen:
                seen.add(rp)
                out.append(rp)
    return out


def node_check(path):
    node = os.environ.get("NODE") or shutil.which("node")
    if not node:
        print("  [warn] 未找到 node，跳过语法校验")
        return True
    r = subprocess.run([node, "--check", path], capture_output=True, text=True)
    if r.returncode != 0:
        print("  [ERROR] node --check 失败:\n" + (r.stderr or r.stdout)[:800])
        return False
    return True


def lsp_candidates_check():
    cands = []
    if os.environ.get("DEVECO_CLI_LSP_SERVER_PATH"):
        cands.append(os.environ["DEVECO_CLI_LSP_SERVER_PATH"])
    sdk = os.environ.get("DEVECO_SDK_HOME", "")
    if sdk:
        cands.append(os.path.join(os.path.dirname(os.path.dirname(sdk)), "arkts-lsp", "lib", "out", "index.js"))
    cands += [
        "/opt/huawei/command-line-tools/arkts-lsp/lib/out/index.js",
        "/opt/devecostudio/plugins/openharmony/ace-server/out/index.js",
    ]
    for c in cands:
        if c and os.path.isfile(c):
            print(f"  [LSP OK] {c}")
            return c
    print("  [WARN] 未发现可用 arkts LSP 入口；可用 DEVECO_CLI_LSP_SERVER_PATH 指定。")
    return None


def patch_one(f, dry):
    s = open(f, encoding="utf-8").read()
    if MARKER in s:
        print(f"SKIP (already patched): {f}")
        return 0
    if OLD in s and s.count(OLD) == 1:
        new, old = build_new("U"), OLD
    else:
        m = ANCHOR_RE.search(s)
        if not m or len(ANCHOR_RE.findall(s)) != 1:
            print(f"SKIP (anchor not found / not unique): {f}")
            return 0
        old, new = m.group(0), build_new(m.group(1))
    if dry:
        print(f"[dry-run] would patch: {f}")
        return 0
    bak = f + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(f, bak)
    open(f, "w", encoding="utf-8").write(s.replace(old, new, 1))
    if not node_check(f):
        shutil.copy2(bak, f)
        print(f"  [REVERTED] 语法校验失败，已回滚: {f}")
        return 3
    print(f"PATCHED: {f}\n  backup: {bak}")
    return 0


def do_apply():
    if "--file" in sys.argv:
        files = [sys.argv[sys.argv.index("--file") + 1]]
    else:
        files = candidate_files()
    if not files:
        print("ERROR: 未找到 deveco-cli-*/dist/cli.js。可用 --file 或 DEVECO_CLI_COMMON_CLI 指定。")
        return 2
    rc = 0
    for f in files:
        if os.path.isfile(f):
            rc = max(rc, patch_one(f, "--dry-run" in sys.argv))
    print("\n将使用的 ArkTS LSP:")
    lsp_candidates_check()
    print("\n完成。请重启 DevEco Code / 新开会话以加载补丁（运行中的 MCP 进程不会热更新代码）。")
    print("验证：重启后调用 deveco_check，应返回诊断而非 'Project initialization failed'。")
    return rc


def do_revert():
    files = candidate_files()
    if "--file" in sys.argv:
        files = [sys.argv[sys.argv.index("--file") + 1]]
    done = False
    for f in files:
        baks = sorted(glob.glob(f + ".bak-*"))
        if baks:
            shutil.copy2(baks[-1], f)
            print(f"REVERTED: {f}  <- {baks[-1]}")
            done = True
    if not done:
        print("没有找到备份（*.bak-*）。")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(do_revert() if "--revert" in sys.argv else do_apply())
