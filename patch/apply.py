#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fix: deveco_check / MCP `check` tool fails to initialize on Linux + CLT because
the ArkTS language-server path (arktsLangServerPath) resolves to null.

Root: @deveco/deveco-cli-common/dist/cli.js -> ToolProvider.buildCltToolPaths()
provides only ONE arkts LSP candidate (<clt>/arkts-lsp/lib/out/index.js), which
does not exist in a plain Linux CLT layout -> arkts-lang-server path not found.

This script expands `arktsLangServerCandidates` with additional, ordered
candidates (env override + CLT/Studio common layouts). Idempotent. Auto-backups.

Usage:
  python3 apply.py                 # apply
  python3 apply.py --revert        # restore newest backup
  python3 apply.py --dry-run       # show what would be changed
  DEVECO_CLI_COMMON_CLI=/abs/path python3 apply.py   # target explicit file
"""
import os, sys, glob, time, shutil

OLD = ('arktsLangServerCandidates:[{root:U.join(e,"arkts-lsp","lib"),'
       'marker:U.join(e,"arkts-lsp","lib","out","index.js")}]')

NEW = ('arktsLangServerCandidates:['
       '{root:U.join(e,"arkts-lsp","lib"),marker:U.join(e,"arkts-lsp","lib","out","index.js")},'
       '(process.env.DEVECO_CLI_LSP_SERVER_PATH?{root:U.dirname(U.dirname(process.env.DEVECO_CLI_LSP_SERVER_PATH)),marker:process.env.DEVECO_CLI_LSP_SERVER_PATH}:null),'
       '(process.env.DEVECO_SDK_HOME?{root:U.join(U.dirname(U.dirname(process.env.DEVECO_SDK_HOME)),"arkts-lsp","lib"),marker:U.join(U.dirname(U.dirname(process.env.DEVECO_SDK_HOME)),"arkts-lsp","lib","out","index.js")}:null),'
       '{root:"/opt/huawei/command-line-tools/arkts-lsp/lib",marker:"/opt/huawei/command-line-tools/arkts-lsp/lib/out/index.js"},'
       '{root:"/opt/devecostudio/plugins/openharmony",marker:"/opt/devecostudio/plugins/openharmony/ace-server/out/index.js"}'
       '].filter(Boolean)')

MARKER = "DEVECO_CLI_LSP_SERVER_PATH"  # idempotency marker


def candidate_files():
    home = os.path.expanduser("~")
    paths = []
    if os.environ.get("DEVECO_CLI_COMMON_CLI"):
        paths.append(os.environ["DEVECO_CLI_COMMON_CLI"])
    patterns = [
        f"{home}/.local/lib/node_modules/@deveco/deveco-cli/node_modules/@deveco/deveco-cli-common/dist/cli.js",
        f"{home}/.local/share/deveco/node_modules/@deveco/deveco-cli/node_modules/@deveco/deveco-cli-common/dist/cli.js",
        "/usr/local/lib/node_modules/@deveco/deveco-cli/node_modules/@deveco/deveco-cli-common/dist/cli.js",
        "/usr/lib/node_modules/@deveco/deveco-cli/node_modules/@deveco/deveco-cli-common/dist/cli.js",
    ]
    paths.extend(patterns)
    # also glob any npx/npm global copies
    paths.extend(glob.glob(f"{home}/.npm-global/lib/node_modules/@deveco/deveco-cli/node_modules/@deveco/deveco-cli-common/dist/cli.js"))
    out, seen = [], set()
    for p in paths:
        rp = os.path.realpath(p)
        if rp in seen:
            continue
        seen.add(rp)
        if os.path.isfile(rp):
            out.append(rp)
    return out


def find_target():
    files = candidate_files()
    match = []
    for f in files:
        try:
            s = open(f, encoding="utf-8").read()
        except Exception:
            continue
        if OLD in s:
            match.append((f, False))   # not yet patched
        elif MARKER in s:
            match.append((f, True))    # already patched
    return match


def lsp_candidates_check():
    """Print which LSP entry the patched resolver will likely pick (best-effort)."""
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
            print(f"  [LSP candidate OK] {c}")
            return c
    print("  [WARN] 未找到任何可用的 arkts LSP 入口；可用 DEVECO_CLI_LSP_SERVER_PATH 指定。")
    return None


def do_apply():
    matches = find_target()
    if not matches:
        print("ERROR: 未找到 deveco-cli-common/dist/cli.js，或版本不含预期锚点。")
        print("      可用 DEVECO_CLI_COMMON_CLI=/abs/path 手动指定。")
        return 2
    rc = 0
    for f, patched in matches:
        if patched:
            print(f"SKIP (already patched): {f}")
            continue
        s = open(f, encoding="utf-8").read()
        if s.count(OLD) != 1:
            print(f"ERROR: 锚点出现 {s.count(OLD)} 次（期望 1）: {f}")
            rc = 3
            continue
        if "--dry-run" in sys.argv:
            print(f"[dry-run] would patch: {f}")
            continue
        bak = f + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
        shutil.copy2(f, bak)
        open(f, "w", encoding="utf-8").write(s.replace(OLD, NEW, 1))
        print(f"PATCHED: {f}")
        print(f"  backup: {bak}")
    print("\n将使用的 ArkTS LSP:")
    lsp_candidates_check()
    print("\n完成。请重启 DevEco Code / 新开会话以加载补丁（运行中的 MCP 进程不会热更新）。")
    return rc


def do_revert():
    files = [f for f, _ in find_target()]
    if not files:
        files = candidate_files()
    done = False
    for f in files:
        baks = sorted(glob.glob(f + ".bak-*"))
        if not baks:
            continue
        shutil.copy2(baks[-1], f)
        print(f"REVERTED: {f}  <- {baks[-1]}")
        done = True
    if not done:
        print("没有找到备份（*.bak-*）。")
        return 2
    return 0


if __name__ == "__main__":
    if "--revert" in sys.argv:
        sys.exit(do_revert())
    sys.exit(do_apply())
