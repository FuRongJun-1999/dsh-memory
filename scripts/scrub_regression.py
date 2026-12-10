# -*- coding: utf-8 -*-
"""scrub 相关 Python 回归批量跑（第26轮固化）。

背景：第11–25轮改过 md_cg/scrub.py（活字典快照、预算、probe=False、父索引复用）
与 md_cg/mcp_server.py（预算透传）。这些改动的影响面不止 4 个专项套件——
仓里有 26 个 test_*.py 引用 scrub。本脚本按**发现式**扫描（不写死清单，
新增测试自动纳入），逐个跑并汇总，任一失败即非零退出。

用法：
  python -X utf8 scripts/scrub_regression.py            # 全跑
  python -X utf8 scripts/scrub_regression.py --filter p15   # 只跑名字含 p15 的
  python -X utf8 scripts/scrub_regression.py --timeout 300
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def discover() -> list[str]:
    found = []
    pkg = os.path.join(ROOT, "md_cg")
    for name in sorted(os.listdir(pkg)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        try:
            with open(os.path.join(pkg, name), "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        if re.search(r"\bscrub\b", text):
            found.append("md_cg." + name[:-3])
    return found


def run(mod: str, timeout: int) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONPATH"] = ROOT
    try:
        proc = subprocess.run([sys.executable, "-X", "utf8", "-m", mod], cwd=ROOT, shell=False,
                              env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT >%ds" % timeout
    return proc.returncode, ((proc.stdout or "") + (proc.stderr or "")).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--filter", default=None)
    ap.add_argument("--timeout", type=int, default=240)
    a = ap.parse_args()
    mods = discover()
    if a.filter:
        mods = [m for m in mods if a.filter in m]
    if not mods:
        print("没有发现 scrub 相关测试")
        return 1
    bad = []
    for m in mods:
        rc, tail = run(m, a.timeout)
        print("%-52s rc=%-3d %s" % (m, rc, "OK" if rc == 0 else "FAIL"))
        if rc != 0:
            bad.append(m)
            for line in tail.splitlines()[-6:]:
                print("    " + line[:160])
    print()
    print("跑了 %d 个，失败 %d 个" % (len(mods), len(bad)))
    if bad:
        print("失败清单:", bad)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
