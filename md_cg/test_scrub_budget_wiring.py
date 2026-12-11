# -*- coding: utf-8 -*-
"""A12 接线守卫：MCP 的 cg(op=scrub, action=sweep, max_seconds=N) 必须把预算真的传下去。

为什么单写这条（A9 的教训）：scrub.sweep(max_seconds=...) 自身行为已被 C4 用例覆盖，
但「MCP 分派层有没有把参数转成 kwargs」此前零覆盖——纯函数全绿而接线断掉时不会红。
本文件用替身记录 kwargs，只验接线。
"""
from __future__ import annotations

import os
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from md_cg import scrub as _scrub           # noqa: E402
from md_cg import mcp_server as _ms        # noqa: E402
from md_cg.sustain import SustainLoop      # noqa: E402

FAILS = []


def ok(cond, label):
    if cond:
        print("  PASS", label)
    else:
        FAILS.append(label)
        print("  FAIL", label)


class _FakeCG:
    root = "."


def _fake_sweep_result(partial=True):
    return {"ok": True, "partial": partial, "n_issues": 0, "n_high_medium": 0,
            "audit": {"partial": partial, "n_checked": 0, "issues": [],
                      "stats": {"checked": 0, "high": 0, "medium": 0, "low": 0}},
            "sample": {"n": 0, "sample": []}, "associate": {},
            "decontaminate": {"applied": 0, "already_handled": 0, "planned_dry_run": 0,
                              "checked_breakdown": {},
                              "audit": {"n_issues": 0, "issues": [], "n_checked": 0}},
            "calibration": {"ok": True, "verdict": "unknown"}, "t": 0}


def case_sweep_budget_passed():
    seen = {}
    orig = _scrub.sweep

    def fake(cg, **kw):
        seen.update(kw)
        return _fake_sweep_result()

    try:
        _scrub.sweep = fake
        _ms._scrub_call(_FakeCG(), {"action": "sweep", "max_seconds": 5})
    finally:
        _scrub.sweep = orig
    ok(seen.get("max_seconds") == 5,
       "S1 sweep 分支把 max_seconds=5 传成 kwarg（实测 " + repr(seen.get("max_seconds")) + "）")


def case_audit_budget_passed():
    seen = {}
    orig = _scrub.audit

    def fake(cg, node_ids=None, **kw):
        seen.update(kw)
        seen["node_ids"] = node_ids
        return {"ok": True, "n_checked": 0, "n_issues": 0, "issues": [],
                "by_kind": {}, "partial": True, "t": 0}

    try:
        _scrub.audit = fake
        _ms._scrub_call(_FakeCG(), {"action": "audit", "max_seconds": 7, "node_id": "x"})
    finally:
        _scrub.audit = orig
    ok("deadline" in seen, "S2 audit 分支传 deadline，而不是把 max_seconds 原样塞进 kwargs")
    ok(isinstance(seen.get("deadline"), float),
       "S3 deadline 是绝对时刻（float），实测 " + repr(seen.get("deadline")))


def case_tool_budget_defaults():
    with patch.object(_scrub, "sweep", return_value=_fake_sweep_result()) as sweep:
        for args in ({}, {"action": "sweep"}, {"action": "run", "max_seconds": None}):
            _ms._scrub_call(_FakeCG(), args)
            ok(sweep.call_args.kwargs["max_seconds"] == _scrub.DEFAULT_SWEEP_BUDGET_S,
               f"S4 缺省巡检预算与常驻一致 {args}")
        _ms._scrub_call(_FakeCG(), {"action": "sweep", "max_seconds": 0})
        ok(sweep.call_args.kwargs["max_seconds"] is None, "S4 显式 0 保留不限时入口")

    with patch.object(_ms.time, "time", return_value=100.0):
        for name, alias in (("audit", "check"), ("decontaminate", "repair")):
            with patch.object(_scrub, name) as run:
                _ms._scrub_call(_FakeCG(), {"action": name})
                ok(run.call_args.kwargs["deadline"] is None, f"S4 {name} 缺省不限时")
                _ms._scrub_call(_FakeCG(), {"action": alias, "max_seconds": 5})
                ok(run.call_args.kwargs["deadline"] == 105.0, f"S4 {alias} 显式预算透传")


def case_sustain_budget_and_status():
    with tempfile.TemporaryDirectory() as root:
        cg = _FakeCG()
        cg.root = root
        loop = SustainLoop(cg, d=root, auto_scrub=False)
        rep = _fake_sweep_result()
        rep.update(ok=False, dry_run=True, elapsed_s=45.0)
        rep["audit"].update(n_issues=0, n_checked=9)
        with patch.object(_scrub, "sweep", return_value=rep) as sweep:
            loop._tick_scrub()
        ok(sweep.call_args.kwargs.get("max_seconds") == _scrub.DEFAULT_SWEEP_BUDGET_S,
           "S5 常驻巡检传入预算")
        state = loop.status()["last_scrub"]
        ok(state["partial"] and not state["ok"] and state["n_checked"] == 9
           and state["elapsed_s"] == 45.0, "S6 常驻状态显式记录截断及已有检查数")


def main():
    print("== A12 预算接线 ==")
    case_sweep_budget_passed()
    case_audit_budget_passed()
    case_tool_budget_defaults()
    case_sustain_budget_and_status()
    print()
    if FAILS:
        print("FAILED", len(FAILS), FAILS)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
