# -*- coding: utf-8 -*-
"""scrub 并发索引改尺寸守卫（2026-12，台账实证缺陷）。

缺陷（修复前，真实台账 _scrub.jsonl 记到 4 轮）：
    RuntimeError: dictionary changed size during iteration
    @ scrub.py:912 decontaminate <- scrub.py:840 audit <- scrub.py:457 associate

根因（读码定案，非猜测）：
  · MCP 服务主循环是单线程（mcp_server.py 的 for line in sys.stdin），
    但同进程还有守护线程 mdcg-warm / mdcg-reconcile / mdcg-search-job；
  · MdCG._stage 以 self.index["nodes"][node_id] = entry 原地写索引
    （mdcg.py:4975），删除面同理（:4988）；
  · scrub 的三处循环直接遍历 _nodes(cg) 返回的活字典，同时循环体内调
    cg.get(nid)——别处插入键即让迭代器抛错。
  · 后果：抽查→联想→去污染→校准 整链 100% 失败，
    summary 只剩 sweeps/failed_sweeps 各 1、decontaminated 恒 0，
    「主动遗忘」从未真正执行过一次。

本文件两条腿：
  C1 **负向对照**：活迭代器 + 插入键 ⇒ 必抛 RuntimeError（证明缺陷机制真实，
     不是"测试写得太温和"）；
  C2 **修复正例**：并发写者线程持续 add 新节点，主线程跑 associate / _pool_candidates
     / _apply_offset 的遍历面 ⇒ 不抛且结果非空。

运行：
    python -X utf8 -m md_cg.test_scrub_concurrent_index_mutation
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time

from . import scrub as _scrub
from .mdcg import MdCG

FAILS = []


def ok(cond, label):
    if cond:
        print("  PASS", label)
    else:
        FAILS.append(label)
        print("  FAIL", label)


def _mk(cg, n=60):
    for i in range(n):
        cg.add("n%03d" % i, "# 功能名：n%03d\n\n条件索引把生效条件结构化 %d" % (i, i))
    return ["n%03d" % i for i in range(n)]


def _writer(cg, stop, base=0):
    k = 0
    while not stop.is_set():
        cg.add("w%03d_%03d" % (base, k), "# 功能名：w\n\n并发写入节点 %d" % k)
        k += 1
        time.sleep(0.0002)


def case_c1_live_iterator_raises():
    """负向对照：不起进程、不猜——活字典迭代器遇插入键必抛。"""
    root = tempfile.mkdtemp(prefix="scrub-guard-c1-")
    cg = MdCG(root)
    _mk(cg, 5)
    nodes = _scrub._nodes(cg)
    it = iter(nodes)
    next(it)                       # 拿到第一个键
    cg.add("injected", "# 功能名：injected\n\n插入即改尺寸")
    try:
        next(it)
        ok(False, "C1 活迭代器 + 插入键 ⇒ 应抛 RuntimeError（实测未抛）")
    except RuntimeError as exc:
        ok("dictionary changed size during iteration" in str(exc),
           "C1 活迭代器 + 插入键 ⇒ RuntimeError（缺陷机制成立）: %s" % exc)


def case_c2_snapshot_survives_concurrent_writer():
    root = tempfile.mkdtemp(prefix="scrub-guard-c2-")
    cg = MdCG(root)
    ids = _mk(cg)
    stop = threading.Event()
    th = threading.Thread(target=_writer, args=(cg, stop), daemon=True)
    th.start()
    errs = []
    assoc_n = pool_n = 0
    try:
        for i in range(30):
            try:
                r = _scrub.associate(cg, ids[i % len(ids)], lexical=True, max_scan=1000)
                assoc_n += int(r.get("n") or 0)
            except RuntimeError as exc:
                errs.append("associate: %s" % exc)
                break
        try:
            pools = _scrub._pool_candidates(cg, now=time.time(),
                                            stale_days=30, unverified_days=7)
            pool_n = sum(len(v) for v in pools.values())
        except RuntimeError as exc:
            errs.append("pools: %s" % exc)
    finally:
        stop.set()
        th.join(2.0)
    ok(not errs, "C2 并发写者下 associate/_pool_candidates 不抛: %s" % (errs or "无"))
    ok(assoc_n > 0, "C2 联想结果非空（n_sum=%d）" % assoc_n)
    ok(pool_n > 0, "C2 抽样池非空（pool_sum=%d）" % pool_n)


def case_c3_sweep_records_success():
    """sweep 端到端：并发写者下仍记 ok:true，且 summary 不再累计失败轮。"""
    root = tempfile.mkdtemp(prefix="scrub-guard-c3-")
    cg = MdCG(root)
    ids = _mk(cg, 40)
    # 造一条确定的高/中级问题：同键不同值
    cg.add("dupA", "# 功能名：dupA\n\n阶段：进行中")
    cg.add("dupB", "# 功能名：dupB\n\n阶段：已完成")
    stop = threading.Event()
    th = threading.Thread(target=_writer, args=(cg, stop, 9), daemon=True)
    th.start()
    err = None
    try:
        rep = _scrub.sweep(cg, dry_run=True)
    except RuntimeError as exc:
        rep, err = None, "%s" % exc
    finally:
        stop.set()
        th.join(2.0)
    ok(err is None, "C3 sweep 并发下不抛 RuntimeError: %s" % (err or "无"))
    if rep:
        ok(True, "C3 sweep 返回 n_issues=%s" % rep.get("n_issues"))
    sm = _scrub.summary(cg)
    ok(sm.get("failed_sweeps") == 0 and sm.get("sweeps") >= 1,
       "C3 summary 记成功轮且零失败：sweeps=%s failed=%s"
       % (sm.get("sweeps"), sm.get("failed_sweeps")),)


def case_c4_budget_returns_partial():
    """时间预算：到期即收手并标 partial，不假装跑满、不静默丢结果。"""
    root = tempfile.mkdtemp(prefix="scrub-guard-c4-")
    cg = MdCG(root)
    ids = _mk(cg, 40)
    rep = _scrub.audit(cg, ids, deadline=time.time() - 1)   # 预算已过
    ok(bool(rep.get("partial")), "C4 audit 预算已过 ⇒ partial=True")
    ok(rep.get("n_checked") == 0, "C4 预算已过 ⇒ 未检查任何节点（n_checked=%s）" % rep.get("n_checked"))
    out = _scrub.sweep(cg, dry_run=True, max_seconds=0.001)
    ok(bool(out.get("partial")), "C4 sweep max_seconds 极小 ⇒ partial=True")
    ok("elapsed_s" in out, "C4 sweep 回报 elapsed_s=%s" % out.get("elapsed_s"))
    sm = _scrub.summary(cg)
    last = sm.get("last_sweep") or {}
    ok(last.get("partial") is True, "C4 台账 last_sweep.partial 可读（%s）" % last.get("partial"))


def main():
    print("== C1 负向对照（缺陷机制）==")
    case_c1_live_iterator_raises()
    print("== C2 修复正例（并发写者）==")
    case_c2_snapshot_survives_concurrent_writer()
    print("== C3 sweep 端到端 ==")
    case_c3_sweep_records_success()
    print("== C4 时间预算 ==")
    case_c4_budget_returns_partial()
    print()
    if FAILS:
        print("FAILED", len(FAILS), json.dumps(FAILS, ensure_ascii=False))
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
