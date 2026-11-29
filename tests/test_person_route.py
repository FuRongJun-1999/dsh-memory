# -*- coding: utf-8 -*-
"""人物增强层红/绿样本：只验证接线、作用域、歧义和证据边界。"""
from __future__ import annotations

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from md_cg.mdcos import MdCGOS
from md_cg.person_route import classify_query


def _add(cg, node_id, text, *, session="s1", created_at=1700000000.0,
         tags=None, valid_until=None, derived_from=None):
    kwargs = {
        "layer": "knowledge",
        "session": session,
        "created_at": created_at,
        "tags": tags or ["domain:diary"],
        "consistency": False,
    }
    if valid_until is not None:
        kwargs["valid_until"] = valid_until
    if derived_from is not None:
        kwargs["derived_from"] = derived_from
    cg.add(node_id, text, **kwargs)


def _profile(cg, node_id, name, source_id, *, kind="role", session="s1",
             created_at=1700000000.0, valid_until=None):
    source = cg.get(source_id) or {}
    snippet = " ".join(str(source.get("content") or "").split())[:60]
    if not snippet:
        snippet = f"{name} 事件记录"
    card = f"# 功能名：{kind}资料：{name}\n- 2020-01-01 | {snippet}（来源 {source_id}）"
    _add(cg, node_id, card, session=session, created_at=created_at,
         tags=[f"{kind}:{name}", "profile"], valid_until=valid_until)


def test_classifier_green_and_red_samples():
    good = classify_query(
        "沈知夏参加会议的原始记录",
        profile_names={"沈知夏": ("profile-role-沈知夏",)},
    )
    assert good["route"] == "profile_assist"
    assert good["event_hits"]
    assert good["profile_ids"] == ["profile-role-沈知夏"]
    assert good["identity_hits"] == ["沈知夏"]

    place = classify_query(
        "海棠市会议的签到表", place_names={"海棠市": ("profile-place-海棠市",)}
    )
    assert place["route"] == "profile_assist"
    assert place["identity_hits"] == ["海棠市"]

    self_bound = classify_query(
        "我主持会议的签到表", self_role_names={"沈知夏": ("profile-role-沈知夏",)}
    )
    assert self_bound["route"] == "profile_assist"
    assert self_bound["identity_hits"] == ["沈知夏"]
    self_ambiguous = classify_query(
        "我主持会议的签到表",
        self_role_names={"沈知夏": ("profile-role-沈知夏",),
                         "林之遥": ("profile-role-林之遥",)},
    )
    assert self_ambiguous["route"] == "baseline"
    assert self_ambiguous["identity_hits"] == []

    # 无显式自指配置时，普通可见角色目录不能替代用户身份配置。
    self_unconfigured = classify_query(
        "我主持会议的签到表", role_names={"王磊": ("profile-role-王磊",)}
    )
    assert self_unconfigured["route"] == "baseline"
    assert self_unconfigured["identity_hits"] == []
    assert "bound_self" not in self_unconfigured["reasons"]

    # 纯代词、技术词和只有名词关联都不能猜人物。
    assert classify_query("他最近在哪工作", ["沈知夏"])["route"] == "baseline"
    assert classify_query("Python代码怎么测试", ["沈知夏"])["route"] == "baseline"
    assert classify_query("哪些项目相关", ["沈知夏"])["route"] == "baseline"

    # 同一字面名对应两个资料卡时保留歧义，不硬路由。
    ambiguous = classify_query(
        "张三参加会议",
        profile_names={"张三": ("profile-role-张三-a", "profile-role-张三-b")},
    )
    assert ambiguous["ambiguous"] is True
    assert ambiguous["route"] == "baseline"
    assert set(ambiguous["profile_ids"]) == {
        "profile-role-张三-a", "profile-role-张三-b"
    }

    # 技术否决不能被通用连接词“和”绕过。
    mixed_technical = classify_query(
        "张三和 Python 代码怎么测试",
        profile_names={"张三": ("profile-role-张三",)},
    )
    assert mixed_technical["route"] == "baseline"
    assert "technical_veto" in mixed_technical["reasons"]

    # 重叠姓名优先最长完整命中，不能把“张三”卡误带入“张三丰”。
    longest = classify_query(
        "张三丰参加会议",
        profile_names={
            "张三": ("profile-role-张三",),
            "张三丰": ("profile-role-张三丰",),
        },
    )
    assert longest["route"] == "profile_assist"
    assert longest["profile_ids"] == ["profile-role-张三丰"]
    assert longest["person_hits"] == ["张三丰"]

    # role/person 同名但不同 id 不合并为唯一身份。
    split_identity = classify_query(
        "李四参加会议",
        profile_names={"李四": ("profile-role-李四", "profile-person-李四")},
        role_names={"李四": ("profile-role-李四",)},
    )
    assert split_identity["ambiguous"] is True
    assert split_identity["route"] == "baseline"


def test_person_assist_round_trip_and_navigation_evidence_boundary():
    root = tempfile.mkdtemp(prefix="person_route_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n1", "张三在2020年参加会议，记录了他的发言", created_at=1700000000.0)
    _profile(cg, "profile-role-张三", "张三", "n1")

    out = cg.recall("张三参加会议的原始记录", budget_tokens=4000, k=20,
                    person_assist=1, session="s1")
    meta = out.get("meta") or {}
    assert (meta.get("person_route") or {}).get("route") == "profile_assist"
    nav = set(meta.get("profile_navigation_ids") or [])
    evidence = set(meta.get("profile_evidence_ids") or [])
    assert "profile-role-张三" in nav
    assert "n1" in evidence
    assert not any(x.startswith("profile-") for x in evidence)
    assert nav.isdisjoint(evidence)
    assert meta.get("profile_evidence_is_original") is True
    pack = out.get("pack") or []
    pack_ids = {str(x.get("id") or "") for x in pack}
    assert "profile-role-张三" not in pack_ids
    assert "n1" in pack_ids
    assert any("张三在2020年参加会议" in str(x.get("content") or "") for x in pack)


def test_nonperson_query_and_low_confidence_fallback():
    root = tempfile.mkdtemp(prefix="person_fallback_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n1", "张三参加会议，会议记录在这里")
    _profile(cg, "profile-role-张三", "张三", "n1")

    out = cg.recall("Python代码怎么测试", budget_tokens=2000, k=10,
                    person_assist=1, session="s1")
    meta = out.get("meta") or {}
    route = meta.get("person_route") or {}
    assert route.get("route") == "baseline"
    # 技术/非人物问句不进入人物导航，也不把不相关人物卡带入证据。
    assert meta.get("profile_navigation_ids") == []
    assert meta.get("profile_evidence_ids") == []

    opted_out = cg.recall("张三参加会议", budget_tokens=2000, k=10,
                         person_assist=0, session="s1")
    opted_out_meta = opted_out.get("meta") or {}
    assert "person_route" not in opted_out_meta
    assert "profile_navigation_ids" not in opted_out_meta
    assert "profile_evidence_ids" not in opted_out_meta
    assert "person_hot_ids" not in opted_out_meta


def test_scope_time_validity_and_cross_session_are_fail_closed():
    root = tempfile.mkdtemp(prefix="person_scope_")
    cg = MdCGOS(root, actor="test")
    # 跨会话人物：查询 s1 不得从 s2 卡或源节点取证。
    _add(cg, "n2", "李四参加会议", session="s2", created_at=1700000000.0)
    _profile(cg, "profile-role-李四", "李四", "n2", session="s2")
    out = cg.recall("李四参加会议", budget_tokens=3000, k=10,
                    person_assist=1, session="s1")
    meta = out.get("meta") or {}
    assert (meta.get("person_route") or {}).get("route") == "baseline"
    # s1 对 s2 人物卡不可见：导航和证据都必须为空。
    assert meta.get("profile_navigation_ids") == []
    assert meta.get("profile_evidence_ids") == []

    # 同一查询在正确会话中应能正向命中，跨会话才应被拒。
    out_same = cg.recall("李四参加会议", budget_tokens=3000, k=10,
                         person_assist=1, session="s2")
    same_meta = out_same.get("meta") or {}
    assert (same_meta.get("person_route") or {}).get("route") == "profile_assist"
    assert "n2" in set(same_meta.get("profile_evidence_ids") or [])

    # 事件日期写在卡里不替代记录时间：观察窗在 2020 时，2023 的记录不可见。
    _add(cg, "n3", "王五在2020-01-01参加会议", created_at=1700000000.0)
    _profile(cg, "profile-role-王五", "王五", "n3", created_at=1700000000.0)
    out2 = cg.recall("王五参加会议", budget_tokens=3000, k=10,
                     person_assist=1, session="s1",
                     start_time=1577836800.0, end_time=1609459200.0,
                     time_axis="observed")
    meta2 = out2.get("meta") or {}
    assert "n3" not in set(meta2.get("profile_evidence_ids") or [])

    # 明确过期的卡和源节点不能由人物路由绕过。
    _add(cg, "n4", "赵六参加会议", created_at=1700000000.0, valid_until=1.0)
    _profile(cg, "profile-role-赵六", "赵六", "n4", valid_until=1.0)
    out3 = cg.recall("赵六参加会议", budget_tokens=3000, k=10,
                     person_assist=1, session="s1", validity=True)
    meta3 = out3.get("meta") or {}
    assert "n4" not in set(meta3.get("profile_evidence_ids") or [])


def test_derived_source_is_not_original_evidence():
    root = tempfile.mkdtemp(prefix="person_derived_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n1", "张三参加会议，派生前的原始记录")
    _add(cg, "d1", "张三参加会议，摘要记录", derived_from="n1")
    _profile(cg, "profile-role-张三", "张三", "d1")
    out = cg.recall("张三参加会议", budget_tokens=4000, k=20,
                    person_assist=1, session="s1")
    meta = out.get("meta") or {}
    assert (meta.get("person_route") or {}).get("route") == "profile_assist"
    assert "d1" not in set(meta.get("profile_evidence_ids") or [])
    assert "d1" not in {str(x.get("id") or "") for x in (out.get("pack") or [])}


def test_default_person_assist_remains_off():
    root = tempfile.mkdtemp(prefix="person_default_off_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n1", "张三参加会议")
    _profile(cg, "profile-role-张三", "张三", "n1")
    old = os.environ.pop("MDCG_PERSON_PROFILE_ASSIST", None)
    try:
        out = cg.recall("张三参加会议", budget_tokens=2000, k=10, session="s1")
    finally:
        if old is not None:
            os.environ["MDCG_PERSON_PROFILE_ASSIST"] = old
    meta = out.get("meta") or {}
    assert "person_route" not in meta
    assert "profile_navigation_ids" not in meta
    assert "profile_evidence_ids" not in meta
    assert "person_hot_ids" not in meta

def test_query_conditioned_candidates_change():
    root = tempfile.mkdtemp(prefix="person_query_conditioned_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n1", "张三参加会议", created_at=1700000000.0)
    _profile(cg, "profile-role-张三", "张三", "n1")
    person = cg.recall("张三参加会议", budget_tokens=3000, k=10,
                       person_assist=1, session="s1")
    tech = cg.recall("Python代码怎么测试", budget_tokens=3000, k=10,
                     person_assist=1, session="s1")
    pmeta = person.get("meta") or {}
    tmeta = tech.get("meta") or {}
    assert pmeta.get("profile_navigation_ids")
    assert not tmeta.get("profile_navigation_ids")
    assert pmeta.get("profile_navigation_ids") != tmeta.get("profile_navigation_ids")
