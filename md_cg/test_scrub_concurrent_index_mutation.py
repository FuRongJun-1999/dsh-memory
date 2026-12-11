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
    ok(rep.get("partial") is True and rep.get("ok") is False,
       "C4 audit 预算已过 ⇒ partial=True，且不给出健康通过")
    ok(rep.get("n_checked") == 0, "C4 预算已过 ⇒ 未检查任何节点（n_checked=%s）" % rep.get("n_checked"))
    dec = _scrub.decontaminate(cg, ids, dry_run=False, deadline=time.time() - 1)
    ok(dec["partial"] and not dec["ok"] and dec["applied"] == 0,
       "C4 去污染超时不报告成功，不执行处置")
    out = _scrub.sweep(cg, dry_run=True, max_seconds=0.001)
    ok(out.get("partial") is True and out.get("ok") is False,
       "C4 sweep max_seconds 极小 ⇒ partial=True，且不给出健康通过")
    ok("elapsed_s" in out, "C4 sweep 回报 elapsed_s=%s" % out.get("elapsed_s"))
    sm = _scrub.summary(cg)
    last = sm.get("last_partial_sweep") or {}
    ok(sm["partial_sweeps"] == 1 and last.get("partial") is True,
       "C4 摘要单列预算截断轮并保留检查进度")
    ok(sm["sweeps"] == 0 and sm["failed_sweeps"] == 0 and sm["last_sweep"] is None,
       "C4 截断轮不计入完整轮或异常轮")


def case_c4_expired_budget_skips_unstarted_phases():
    from unittest.mock import patch

    root = tempfile.mkdtemp(prefix="scrub-guard-budget-phases-")
    cg = MdCG(root)
    _mk(cg, 2)
    clock = [100.0]
    original_sample = _scrub.sample

    def slow_sample(*args, **kwargs):
        result = original_sample(*args, **kwargs)
        clock[0] = 103.0
        return result

    with (patch.object(_scrub.time, "time", side_effect=lambda: clock[0]),
          patch.object(_scrub, "sample", side_effect=slow_sample),
          patch.object(_scrub, "associate", return_value={"related": []}) as assoc,
          patch.object(_scrub, "_access", wraps=_scrub._access) as access,
          patch.object(_scrub, "calibrate", return_value={"ok": True}) as calibrate):
        result = _scrub.sweep(cg, max_seconds=1, apply_calibration=True)
    ok(result["partial"] and result["audit"]["n_checked"] == 0,
       "C4b 抽样用尽预算时明确保留部分结果")
    ok(not assoc.called and not calibrate.called,
       "C4b 截止后不启动联想或校准写回")
    ok(access.call_count == 1, "C4b 截止后不再打开体检的全库访问统计")


def case_c4_lexical_budget():
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as root:
        cg = MdCG(root)
        ids = _mk(cg, 8)
        clock = [100.0]
        original_get = cg.get
        reads = []

        def slow_get(nid, **kwargs):
            if kwargs.get("probe") is False:
                reads.append(nid)
                clock[0] += 1
            return original_get(nid, **kwargs)

        with (patch.object(_scrub.time, "time", side_effect=lambda: clock[0]),
              patch.object(cg, "get", side_effect=slow_get)):
            result = _scrub.associate(cg, ids[0], deadline=102.0)
        ok(result["partial"] and not result["ok"] and len(reads) == 2,
           f"C4c 联想逐项检查截止时间，实际读取 {len(reads)} 个词法候选")
        clock[0] = 100.0
        reads.clear()
        with (patch.object(_scrub.time, "time", side_effect=lambda: clock[0]),
              patch.object(cg, "get", side_effect=slow_get)):
            rep = _scrub.audit(cg, ids[:1], deadline=102.0)
        ok(rep["partial"] and rep["n_checked"] == 0 and len(reads) == 2,
           f"C4c 线性查重到期中止，实际读取 {len(reads)} 个候选")
        with patch.object(_scrub, "associate", side_effect=[
                {"related": []}, {"related": [], "partial": True}]):
            rep = _scrub.audit(cg, ids[:2])
        ok(rep["partial"] and not rep["ok"] and rep["n_checked"] == 1
           and all(issue["node_id"] == ids[0] for issue in rep["issues"]),
           "C4c 联想中断时只计入已完成检查的节点")


def case_c5_parent_index_reuse_equals_compute():
    """C5 等价性：父索引「一次算好复用」与「每次按需计算」结果必须一致。

    361 行的性能改动让 sweep 把 parents_index 算一次、传给每个被审节点的
    associate。这条改动没有行为契约测试——若复用路径与计算路径给出不同近邻，
    巡检结论就会悄悄漂移。C5 直接把两条路径的 related 集合逐项对比。
    """
    root = tempfile.mkdtemp(prefix="scrub-guard-c5-")
    cg = MdCG(root)
    ids = _mk(cg, 40)
    # 让父索引**真的非空**（空索引下两个路径都一样，比了也没意义）：
    # parents_index 从节点 frontmatter 的 edges 取 part_of 关系（child, parent）。
    for i in range(4, 12):
        try:
            cg.add(ids[i], "# 功能名：%s\n\n挂在 %s 下的子节点" % (ids[i], ids[i % 4]),
                   edges=[{"relation_type": "part_of", "target": ids[i % 4]}],
                   override=True)
        except Exception as exc:
            print("  INFO 造父子边失败: %s" % exc)
    from . import subgraph
    pmap = subgraph.parents_index(cg)
    ok(bool(pmap), "C5 前置：父索引非空（%d 个 parent 项），否则等价性无从谈起" % len(pmap))
    same = []
    for nid in ids[:8]:
        a1 = _scrub.associate(cg, nid, hops=2, lexical=True, pmap=pmap)
        a2 = _scrub.associate(cg, nid, hops=2, lexical=True, pmap=None)
        same.append((nid, a1.get("related") == a2.get("related"),
                     len(a1.get("related") or []), len(a2.get("related") or [])))
    bad = [s for s in same if not s[1]]
    ok(not bad, "C5 复用父索引与按需计算给出同一 related（比对 %d 个节点，差异 %s）"
       % (len(same), bad or "无"))


def case_c6_pmap_avoids_recompute():
    """C6 成本契约：调用方给了 pmap，associate **不得**再算一遍父索引。

    为什么 C5 不够：C5 比的是 related 集合，而实测把 pmap 改成 {}（等于不复用）
    C5 依然通过——因为 subgraph.expand 已经把同一批父节点收进来了，pmap 对
    related 是冗余的。也就是说 C5 对「复用」本身没有判别力，只能证明
    「两条路径结论一致」。C6 直接盯成本：把 parents_index 换成会抛异常的替身，
    传 pmap 时必须不抛（没重算），不传时必须抛（确实会算）。
    """
    root = tempfile.mkdtemp(prefix="scrub-guard-c6-")
    cg = MdCG(root)
    ids = _mk(cg, 20)
    from . import subgraph
    pmap = subgraph.parents_index(cg)
    orig = subgraph.parents_index
    calls = {"n": 0}

    def counted(_cg):
        calls["n"] += 1
        return orig(_cg)

    # 注意：associate 里那段层级展开整体包在 try/except Exception 里，
    # 替身**抛异常会被静默吞掉**（实测），所以这里只能数调用次数，不能靠抛。
    try:
        subgraph.parents_index = counted
        calls["n"] = 0
        _scrub.associate(cg, ids[0], hops=2, lexical=False, pmap=pmap)
        ok(calls["n"] == 0, "C6 传 pmap ⇒ 未重算父索引（实测调用 %d 次）" % calls["n"])
        try:
            del cg._subgraph_parents
        except Exception:
            pass
        calls["n"] = 0
        _scrub.associate(cg, ids[0], hops=2, lexical=False, pmap=None)
        ok(calls["n"] >= 1, "C6 不传 pmap ⇒ 会重算父索引（实测调用 %d 次，对照成立）" % calls["n"])
    finally:
        subgraph.parents_index = orig


def main():
    print("== C1 负向对照（缺陷机制）==")
    case_c1_live_iterator_raises()
    print("== C2 修复正例（并发写者）==")
    case_c2_snapshot_survives_concurrent_writer()
    print("== C3 sweep 端到端 ==")
    case_c3_sweep_records_success()
    print("== C4 时间预算 ==")
    case_c4_budget_returns_partial()
    case_c4_expired_budget_skips_unstarted_phases()
    case_c4_lexical_budget()
    print("== C5 父索引复用等价性 ==")
    case_c5_parent_index_reuse_equals_compute()
    print("== C6 父索引复用成本契约 ==")
    case_c6_pmap_avoids_recompute()
    print()
    if FAILS:
        print("FAILED", len(FAILS), json.dumps(FAILS, ensure_ascii=False))
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
