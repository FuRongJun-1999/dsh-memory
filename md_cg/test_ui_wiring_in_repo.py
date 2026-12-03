# -*- coding: utf-8 -*-
# 功能名：UI 接线纳入仓库的守卫（声明面随仓库 package.json，产物面由 scripts/build_ui.py 铺）
# 生效条件：python -X utf8 -m md_cg.test_ui_wiring_in_repo；被测面＝仓库 package.json 的 dsh.client / exports["./client"] / files / scripts，与 scripts/build_ui.py 的幂等与 --check 语义
# 子功能：①声明面齐全（platform=web + 三个 inject、exports 指向 lib/client.js）②分发面齐全（files 含 ui/web/CHANGELOG）③构建面接线（build 与 prepublishOnly 都含 build_ui）④build_ui 幂等⑤--check 两态⑥与最终用户安装器口径一致
# 执行：读 package.json 断言 → 临时目录跑 build() 两次断言幂等 → --check 两态 → install.ps1 源码锚点
# 验证方式：全部 PASS exit 0，否则 exit 1
# 不适用条件：不判 DSH 是否真的加载 client bundle（宿主面需重启目视）；不判 payload 与产物字节一致（由 build_ui --check 承接）
"""UI 接线纳入仓库的守卫（2026-10-27 使用者裁定）。"""
import json
import os
import re
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

_PASS, _FAIL = [], []


def ok(cond, msg, detail=""):
    (_PASS if cond else _FAIL).append(msg)
    print(("  PASS " if cond else "  FAIL ") + msg + (("  <- " + str(detail)) if detail and not cond else ""))


def main():
    pkg = json.load(open(os.path.join(ROOT, "package.json"), encoding="utf-8"))

    print("== A 声明面（随仓库提供，不再靠安装器注入）")
    cl = (pkg.get("dsh") or {}).get("client") or {}
    ok(cl.get("platform") == "web", "A1 dsh.client.platform == web", cl.get("platform"))
    ok(cl.get("immediately") is True, "A2 dsh.client.immediately == true")
    want = {"@deepseek-ai/dsh-client-ui-renderer",
            "@deepseek-ai/dsh-client-ui-layout",
            "@deepseek-ai/dsh-client-ui-sidebar"}
    ok(set(cl.get("inject") or []) == want,
       "A3 inject 三项齐全（renderer/layout/sidebar）", cl.get("inject"))
    ok((pkg.get("exports") or {}).get("./client") == "./lib/client.js",
       "A4 exports 的 ./client 指向 lib/client.js",
       (pkg.get("exports") or {}).get("./client"))

    ts = open(os.path.join(ROOT, "src", "index.ts"), encoding="utf-8").read()
    # 控制台挂载入口经历过 installConsoleWeb → mountConsoleWeb 的命名演进；
    # 守卫验证「源文件有同名 import + 调用」，不把具体入口名误当成协议。
    console_entry = next((name for name in ("mountConsoleWeb", "installConsoleWeb")
                          if re.search(r"import\s*\{[^}]*\b" + re.escape(name) + r"\b[^}]*\}\s*from", ts)
                          and re.search(r"\b" + re.escape(name) + r"\s*\(", ts)), None)
    ok(console_entry is not None,
       "A5 接线写在**源** src/index.ts（重新 build 不会丢）", console_entry)
    ok(console_entry is not None,
       "A6 import 与调用都在位", console_entry)

    print("== B 分发面（npm 包要带上安装器与静态资源）")
    files = pkg.get("files") or []
    for item in ("ui", "web", "CHANGELOG.md", "README.md", "README.en.md"):
        ok(item in files, "B1 files 含 " + item, files[-8:])
    ok("README.ru.md" not in files and not os.path.exists(os.path.join(ROOT, "README.ru.md")),
       "B1a 文档仅保留中英文 README，不发布俄文 README")

    integrity_update = os.path.join(ROOT, "scripts", "update_ui_integrity.py")
    ok(os.path.isfile(integrity_update), "B1b integrity.json 源侧更新脚本存在")
    scr = pkg.get("scripts") or {}
    ok("update_ui_integrity.py" in str(scr.get("build", ""))
       and "update_ui_integrity.py" in str(scr.get("prepublishOnly", "")),
       "B1c build 和 prepublishOnly 自动从 payload 重算 integrity 哈希")
    ok("update_ui_integrity.py --check" in str(scr.get("gate", "")),
       "B1d gate 对陈旧完整性清单 fail-closed")
    if os.path.isfile(integrity_update):
        import update_ui_integrity
        probe = tempfile.mkdtemp(prefix="uiintegrity_")
        try:
            shutil.copytree(os.path.join(ROOT, "ui", "minimal", "payload"),
                            os.path.join(probe, "ui", "minimal", "payload"))
            os.makedirs(os.path.join(probe, "ui", "minimal"), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, "ui", "minimal", "integrity.json"),
                         os.path.join(probe, "ui", "minimal", "integrity.json"))
            victim = os.path.join(probe, "ui", "minimal", "payload", "web", "app.js")
            # Seed the isolated probe manifest from the exact current payload snapshot.
            seeded, _ = update_ui_integrity.regenerate(Path(probe), check=False)
            ok(seeded, "B1g0 integrity 负例临时树基线可生成")
            good, _ = update_ui_integrity.regenerate(Path(probe), check=True)
            ok(good, "B1g 完整性负例夹具初始哈希为绿")
            # CRLF must fail closed in both check and write modes; never bless a
            # platform-specific digest into the manifest.
            app_bytes = open(victim, "rb").read()
            manifest_path = os.path.join(probe, "ui", "minimal", "integrity.json")
            manifest_bytes = open(manifest_path, "rb").read()
            with open(victim, "wb") as fh:
                fh.write(app_bytes.replace(bytes([10]), bytes([13, 10])))
            bad, detail = update_ui_integrity.regenerate(Path(probe), check=True)
            ok(not bad and "CRLF payload files are not allowed" in detail,
               "B1g1 CRLF payload must fail --check closed", detail)
            bad, detail = update_ui_integrity.regenerate(Path(probe), check=False)
            ok(not bad and "CRLF payload files are not allowed" in detail
               and open(manifest_path, "rb").read() == manifest_bytes,
               "B1g2 --write must not bless CRLF or modify the manifest", detail)
            with open(victim, "wb") as fh:
                fh.write(app_bytes)

            with open(victim, "ab") as fh:
                fh.write(b"\n/* mutation */")
            bad, detail = update_ui_integrity.regenerate(Path(probe), check=True)
            ok(not bad and "web/app.js" in detail,
               "B1h payload 哈希变异必须使 --check 转红", detail)
            update_ui_integrity.regenerate(Path(probe), check=False)
            extra = os.path.join(probe, "ui", "minimal", "payload", "unlisted-probe.txt")
            with open(extra, "w", encoding="utf-8") as fh:
                fh.write("probe")
            bad, detail = update_ui_integrity.regenerate(Path(probe), check=True)
            ok(not bad and "unlisted payload files" in detail and "unlisted-probe.txt" in detail,
               "B1i 新增 payload 文件未登记必须转红", detail)
            os.remove(extra)
            manifest_path = os.path.join(probe, "ui", "minimal", "integrity.json")
            with open(manifest_path, encoding="utf-8") as fh:
                manifest = json.load(fh)
            manifest["files"].append({"path": "missing-probe.txt", "sha256": "0" * 64})
            with open(manifest_path, "w", encoding="utf-8") as fh:
                json.dump(manifest, fh)
            bad, detail = update_ui_integrity.regenerate(Path(probe), check=True)
            ok(not bad and "manifest files absent from payload" in detail and "missing-probe.txt" in detail,
               "B1j 清单多余条目必须转红", detail)
            manifest["files"].append({"path": "../outside.txt", "sha256": "0" * 64})
            with open(manifest_path, "w", encoding="utf-8") as fh:
                json.dump(manifest, fh)
            bad, detail = update_ui_integrity.regenerate(Path(probe), check=True)
            ok(not bad and "invalid manifest path" in detail,
               "B1k 清单路径穿越必须在扫描前拒绝", detail)
            manifest["files"].pop()
            manifest["files"].append(dict(manifest["files"][0]))
            with open(manifest_path, "w", encoding="utf-8") as fh:
                json.dump(manifest, fh)
            bad, detail = update_ui_integrity.regenerate(Path(probe), check=True)
            ok(not bad and "duplicate manifest path" in detail,
               "B1l 清单重复路径必须 fail-closed", detail)
        finally:
            shutil.rmtree(probe, ignore_errors=True)

    app = open(os.path.join(ROOT, "ui", "minimal", "payload", "web", "app.js"),
               encoding="utf-8").read()
    ok("const LANGS = ['zh', 'en', 'ru']" in app
       and "const DEFAULT_LANG = 'zh'" in app
       and "LANGS.includes(saved) ? saved : DEFAULT_LANG" in app,
       "B1e 多语言 UI 使用单一 locale 白名单，默认中文并恢复 RU 偏好")
    ok("setLang(nextLang())" in app and "const RU = {" in app,
       "B1f 语言按钮循环可扩展 locale 且俄语留在 UI 字典")

    print("== B2 跨面一致性（2026-10-27 双单元复核指出的系统性漏项）")
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import workspace_index
    root_files = set(getattr(workspace_index, "ROOT_FILES", {}) or {})
    top_level = [f for f in files if "/" not in str(f) and not str(f).startswith(".")]
    top_files = [f for f in top_level
                 if os.path.isfile(os.path.join(ROOT, str(f)))]   # 只查文件；目录归 DIR_ROLES
    missing_reg = [f for f in top_files if f not in root_files]
    ok(not missing_reg,
       "B2a package.json::files 的根级项都在 workspace_index.ROOT_FILES 登记",
       ("未登记：", missing_reg))
    ok("CHANGELOG.md" in root_files,
       "B2b CHANGELOG.md 已登记工作区结构面（本 PR 曾因此双红）")

    print("== C 构建面（产物由脚本生成，构建链自动带）")
    scr = pkg.get("scripts") or {}
    ok("build_ui.py" in str(scr.get("build", "")),
       "C1 build 链末尾包含 build_ui", scr.get("build"))
    ok("build_ui.py" in str(scr.get("prepublishOnly", "")),
       "C2 prepublishOnly 包含 build_ui（发布前必生成）", scr.get("prepublishOnly"))
    for name in ("build", "prepare", "prepublishOnly", "build:ui"):
        command = str(scr.get(name, ""))
        ok("node ui/minimal/payload/build-ui.mjs" in command,
           "C2a " + name + " 先从 payload/web 生成 bundle", command)
        bundle_at = command.find("node ui/minimal/payload/build-ui.mjs")
        hash_at = command.find("scripts/update_ui_integrity.py")
        ok(hash_at >= 0 and bundle_at < hash_at,
           "C2b " + name + " 在 bundle 源生成后刷新完整性清单", command)
    ok(os.path.exists(os.path.join(ROOT, "scripts", "build_ui.py")),
       "C3 scripts/build_ui.py 存在")

    print("== D 幂等与 --check 语义（临时目录，不污染仓库）")
    import build_ui
    tmp = tempfile.mkdtemp(prefix="uiwire_")
    r1 = build_ui.build(root=tmp)
    ok(r1.get("error") is None and r1["written"],
       "D1 首次铺文件成功", r1.get("error") or len(r1["written"]))
    r2 = build_ui.build(root=tmp)
    ok(r2["written"] == [] and r2["skipped"],
       "D2 幂等：第二次零写入、全部跳过",
       ("写入", len(r2["written"]), "跳过", len(r2["skipped"])))
    rc1 = build_ui.main(["--root", tmp, "--check"])
    ok(rc1 == 0, "D3 --check 对已同步树返回 0", rc1)
    victim = os.path.join(tmp, "web", "index.html")
    if os.path.exists(victim):
        os.remove(victim)
    rc2 = build_ui.main(["--root", tmp, "--check"])
    ok(rc2 == 1, "D4 --check 发现缺文件返回 1（fail-closed）", rc2)
    shutil.rmtree(tmp, ignore_errors=True)

    print("== E 与最终用户安装器的口径一致")
    inst = os.path.join(ROOT, "ui", "minimal", "install.ps1")
    src = open(inst, encoding="utf-8", errors="replace").read() if os.path.exists(inst) else ""
    ok("./lib/client.js" in src,
       "E1 install.ps1 注入目标与仓库声明一致（./lib/client.js）")
    ok("pkg.dsh" in src and "client" in src,
       "E2 install.ps1 仍可为无接线的旧插件包补齐（面向最终用户）")

    print()
    print("UI 接线纳入仓库守卫：%d 通过 / %d 失败" % (len(_PASS), len(_FAIL)))
    if _FAIL:
        for f in _FAIL:
            print("  -", f)
    return 0 if not _FAIL else 1


if __name__ == "__main__":
    raise SystemExit(main())