# -*- coding: utf-8 -*-
"""人物增强的热层、实体别名、视图与Secure边界专项回归。"""
from __future__ import annotations

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from md_cg import entities, hottier
from md_cg.mdcos import MdCGOS, MdCGSecure
from md_cg.person_route import classify_query
from md_cg.security import Principal


def _add(cg, node_id, text, *, session="s1", created_at=1700000000.0,
         tags=None, importance=0.5, role=None, content_kind="text",
         sensitivity=None, derived_from=None, valid_until=None):
    kwargs = {
        "layer": "knowledge", "session": session, "created_at": created_at,
        "tags": tags or ["domain:diary"], "importance": importance,
        "content_kind": content_kind, "consistency": False,
    }
    if role is not None:
        kwargs["role"] = role
    if sensitivity is not None:
        kwargs["sensitivity"] = sensitivity
    if derived_from is not None:
        kwargs["derived_from"] = derived_from
    if valid_until is not None:
        kwargs["valid_until"] = valid_until
    cg.add(node_id, text, **kwargs)


def _profile(cg, node_id, name, source_id, *, kind="role", session="s1",
             role=None, sensitivity=None):
    source = cg.get(source_id) or {}
    snippet = " ".join(str(source.get("content") or "").split())[:60]
    card = f"# 功能名：{kind}资料：{name}\n- 2020-01-01 | {snippet}（来源 {source_id}）"
    _add(cg, node_id, card, session=session, tags=[f"{kind}:{name}", "profile"],
         role=role, sensitivity=sensitivity)


def _meta(out):
    return out.get("meta") or {}


def test_hot_tier_adds_only_visible_original_person_evidence():
    root = tempfile.mkdtemp(prefix="person_hot_route_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_profile_source", "张三在2020年参加会议并记录议题", importance=0.9)
    _profile(cg, "profile-role-张三", "张三", "n_profile_source")
    _add(cg, "n_hot_only", "张三参加会议后保存了原始签到表", importance=0.95)
    _add(cg, "n_other", "李四参加会议并保存签到表", importance=0.95)
    hottier.build(cg)

    out = cg.recall("张三参加会议的签到表", budget_tokens=5000, k=20,
                    person_assist=1, session="s1")
    meta = _meta(out)
    assert "n_hot_only" in set(meta.get("person_hot_ids") or [])
    assert "n_hot_only" in set(meta.get("profile_evidence_ids") or [])
    assert "n_other" not in set(meta.get("person_hot_ids") or [])
    assert meta.get("profile_evidence_is_original") is True
    pack_ids = {str(x.get("id") or "") for x in out.get("pack") or []}
    assert "n_hot_only" in pack_ids
    assert "profile-role-张三" not in pack_ids


def test_unconfirmed_alias_does_not_route_confirmed_alias_does():
    # 当前主线实体模块只提供确定性抽取，不提供 alias 持久化 API；
    # 因此只验分类器对未登记表面名的保守回退，并保留已登记名的正向路径。
    assert classify_query(
        "A. Smith参加会议", profile_names={"张三": ("profile-role-张三",)}
    )["route"] == "baseline"
    confirmed = classify_query(
        "张三参加会议", profile_names={"张三": ("profile-role-张三",)}
    )
    assert confirmed["route"] == "profile_assist"
    assert confirmed["profile_ids"] == ["profile-role-张三"]


def test_view_filter_excludes_hidden_profile_before_classification():
    root = tempfile.mkdtemp(prefix="person_view_scope_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_hidden", "沈知夏参加会议并记录内容", role="user")
    _profile(cg, "profile-role-沈知夏", "沈知夏", "n_hidden", role="tool-output")
    _add(cg, "n_visible", "林之遥参加会议并记录内容", role="user")
    _profile(cg, "profile-role-林之遥", "林之遥", "n_visible", role="user")

    hidden = cg.recall("沈知夏参加会议", budget_tokens=3000, k=10,
                       person_assist=1, session="s1", view="main")
    assert (_meta(hidden).get("person_route") or {}).get("route") == "baseline"
    assert not _meta(hidden).get("profile_navigation_ids")
    assert "n_hidden" not in set(_meta(hidden).get("profile_evidence_ids") or [])

    visible = cg.recall("林之遥参加会议", budget_tokens=3000, k=10,
                        person_assist=1, session="s1", view="main")
    assert (_meta(visible).get("person_route") or {}).get("route") == "profile_assist"
    assert "n_visible" in set(_meta(visible).get("profile_evidence_ids") or [])


def test_secure_principal_session_cannot_be_overridden_by_query_session():
    root = tempfile.mkdtemp(prefix="person_secure_scope_")
    key = b"person-route-test-key-32-bytes!!"
    writer = MdCGSecure(root, principal=Principal(
        actor="person-test", clearance="secret", session="s2"), master_key=key)
    _add(writer, "n_private", "顾言参加了私密会议", session="s2",
         sensitivity="private", importance=0.9)
    _profile(writer, "profile-role-顾言", "顾言", "n_private", session="s2",
             sensitivity="private")

    reader = MdCGSecure(root, principal=Principal(
        actor="person-test", clearance="secret", session="s1"), master_key=key)
    # Query-supplied session is a filter request, not a replacement principal.
    out = reader.recall("顾言参加私密会议", budget_tokens=3000, k=10,
                        person_assist=1, session="s2")
    meta = _meta(out)
    assert "profile-role-顾言" not in set(meta.get("profile_navigation_ids") or [])
    assert "n_private" not in set(meta.get("profile_evidence_ids") or [])
    assert "profile-role-顾言" not in {str(x.get("id") or "") for x in out.get("pack") or []}


def test_fact_relation_and_object_terms_require_person_linked_original_span():
    root = tempfile.mkdtemp(prefix="person_relation_object_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_person_fact", "张三负责海风项目，李四是他的同事")
    _profile(cg, "profile-role-张三", "张三", "n_person_fact")
    _add(cg, "n_unrelated_fact", "王五负责海风项目并与李四合作")
    _profile(cg, "profile-role-王五", "王五", "n_unrelated_fact")

    object_out = cg.recall("张三负责哪个项目", budget_tokens=3000, k=20,
                           person_assist=1, session="s1")
    assert "n_person_fact" in set(_meta(object_out).get("profile_evidence_ids") or [])
    assert "n_unrelated_fact" not in set(_meta(object_out).get("profile_evidence_ids") or [])

    relation = classify_query(
        "张三的同事关系记录", profile_names={"张三": ("profile-role-张三",)})
    assert relation["route"] == "profile_assist"
    assert relation["relation_hits"]
    relation_out = cg.recall("张三的同事关系记录", budget_tokens=3000, k=20,
                             person_assist=1, session="s1")
    assert "n_person_fact" in set(_meta(relation_out).get("profile_evidence_ids") or [])


def test_repeated_card_excerpt_is_not_accepted_as_unique_original_span():
    root = tempfile.mkdtemp(prefix="person_span_unique_")
    cg = MdCGOS(root, actor="test")
    text = "张三参加会议并记录议题。"
    _add(cg, "n_repeated", text + text)
    repeated = text.strip()
    card = ("# 功能名：role资料：张三\n"
            f"- 2020-01-01 | {repeated}（来源 n_repeated）")
    _add(cg, "profile-role-张三", card, tags=["role:张三", "profile"])

    out = cg.recall("张三参加会议", budget_tokens=3000, k=10,
                    person_assist=1, session="s1")
    assert "n_repeated" not in set(_meta(out).get("profile_evidence_ids") or [])
    assert _meta(out).get("profile_evidence_is_original") is not True



def test_multi_turn_fact_evidence_keeps_distinct_source_node_ids():
    root = tempfile.mkdtemp(prefix="person_multi_turn_evidence_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_when", "张三参加会议的日期是2020年10月1日")
    _add(cg, "n_where", "张三参加的会议在海棠市举行")
    card = ("# 功能名：role资料：张三\n"
            "- 2020-10-01 | 张三参加会议的日期是2020年10月1日（来源 n_when）\n"
            "- 2020-10-01 | 张三参加的会议在海棠市举行（来源 n_where）")
    _add(cg, "profile-role-张三", card, tags=["role:张三", "profile"])

    out = cg.recall("张三参加会议的日期和地点", budget_tokens=4000, k=20,
                    person_assist=1, session="s1")
    ids = set(_meta(out).get("profile_evidence_ids") or [])
    assert {"n_when", "n_where"} <= ids
    assert "profile-role-张三" not in ids
    pack_ids = {str(x.get("id") or "") for x in out.get("pack") or []}
    assert {"n_when", "n_where"} <= pack_ids
    assert _meta(out).get("profile_evidence_is_original") is True


def test_stale_and_corrected_person_records_are_both_preserved_for_review():
    root = tempfile.mkdtemp(prefix="person_correction_evidence_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_old", "张三后来搬到海棠市工作", created_at=1700000000.0)
    _add(cg, "n_corrected", "更正：张三后来搬到海岚市工作", created_at=1700003600.0)
    card = ("# 功能名：role资料：张三\n"
            "- 2021-01-01 | 张三后来搬到海棠市工作（来源 n_old）\n"
            "- 2024-01-01 | 更正：张三后来搬到海岚市工作（来源 n_corrected）")
    _add(cg, "profile-role-张三", card, tags=["role:张三", "profile"])

    out = cg.recall("张三后来搬到哪里工作，是否有更正", budget_tokens=4000, k=20,
                    person_assist=1, session="s1")
    ids = set(_meta(out).get("profile_evidence_ids") or [])
    # 两条原始记录保留并列供检查；检索层不擅自把更正升级为已确认事实。
    assert {"n_old", "n_corrected"} <= ids
    assert _meta(out).get("profile_evidence_is_original") is True



def test_hot_cache_candidates_respect_session_visibility():
    root = tempfile.mkdtemp(prefix="person_hot_scope_cache_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_scope_source", "郑明参加会议后记录了议程", session="s1", importance=0.9)
    _profile(cg, "profile-role-郑明", "郑明", "n_scope_source", session="s1")
    _add(cg, "n_hot_s1", "郑明参加会议后保存了公开签到表", session="s1", importance=0.95)
    _add(cg, "n_hot_s2", "郑明参加会议后保存了另一会话的私有签到表", session="s2", importance=0.99)
    hot_meta = hottier.build(cg)
    hot = hottier.load(root)
    assert hot_meta and hot and {"n_hot_s1", "n_hot_s2"} <= set(hot.get("nodes") or {})

    out = cg.recall("郑明参加会议的签到表", budget_tokens=4000, k=20,
                    person_assist=1, session="s1")
    meta = _meta(out)
    hot_ids = set(meta.get("person_hot_ids") or [])
    evidence_ids = set(meta.get("profile_evidence_ids") or [])
    assert "n_hot_s1" in hot_ids and "n_hot_s1" in evidence_ids
    assert "n_hot_s2" not in hot_ids and "n_hot_s2" not in evidence_ids


def test_person_assist_default_off_preserves_mainline_pack_order():
    root = tempfile.mkdtemp(prefix="person_default_off_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_person", "张三参加会议并记录议题", importance=0.95)
    _profile(cg, "profile-role-张三", "张三", "n_person")
    old = os.environ.pop("MDCG_PERSON_PROFILE_ASSIST", None)
    try:
        baseline = cg.recall("张三参加会议", budget_tokens=3000, k=10, session="s1")
        explicit_off = cg.recall("张三参加会议", budget_tokens=3000, k=10,
                                 session="s1", person_assist=0)
    finally:
        if old is not None:
            os.environ["MDCG_PERSON_PROFILE_ASSIST"] = old
    assert [(x.get("id"), x.get("content")) for x in baseline.get("pack", [])] == [
        (x.get("id"), x.get("content")) for x in explicit_off.get("pack", [])]
    baseline_meta = baseline.get("meta", {})
    assert not any(key in baseline_meta for key in (
        "person_route", "person_route_fallback", "person_hot_ids",
        "profile_navigation_ids", "profile_evidence_ids",
        "profile_evidence_is_original"))


def test_strict_person_slot_navigation_never_enters_pack():
    root = tempfile.mkdtemp(prefix="person_no_slot_pack_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_person", "张三的全名是张三", importance=0.95)
    _profile(cg, "profile-role-张三", "张三", "n_person")
    out = cg.recall("张三的全名", budget_tokens=3000, k=10,
                    session="s1", person_assist=1)
    assert (_meta(out).get("person_route") or {}).get("route") == "profile_assist"
    assert "profile-role-张三" in set(_meta(out).get("profile_navigation_ids") or [])
    assert all(not str(x.get("id") or "").startswith("profile-")
               for x in out.get("pack", []))


def test_strict_person_candidates_reject_retired_and_expired_sources():
    root = tempfile.mkdtemp(prefix="person_lifecycle_filter_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_retired", "张三参加会议并记录退役事实", importance=0.99)
    _profile(cg, "profile-role-张三", "张三", "n_retired")
    # Use the service's canonical lifecycle marker on the indexed source node.
    cg.index["nodes"]["n_retired"]["lifecycle_state"] = "archived"
    retired = cg.recall("张三参加会议", budget_tokens=3000, k=10, session="s1",
                        person_assist=1)
    assert "n_retired" not in set(_meta(retired).get("profile_evidence_ids") or [])
    assert "n_retired" not in {str(x.get("id") or "") for x in retired.get("pack", [])}

    _add(cg, "n_expired", "张三参加会议并记录过期事实", importance=0.99,
         valid_until=1700000100.0)
    _profile(cg, "profile-role-张三", "张三", "n_expired")
    expired = cg.recall("张三参加会议", budget_tokens=3000, k=10, session="s1",
                        validity=True, now=1700001000.0, person_assist=1)
    assert "n_expired" not in set(_meta(expired).get("profile_evidence_ids") or [])
    assert "n_expired" not in {str(x.get("id") or "") for x in expired.get("pack", [])}


def test_hot_tier_uses_unique_self_role_identity_anchor():
    root = tempfile.mkdtemp(prefix="person_hot_self_anchor_")
    old = os.environ.get("MDCG_ROLE_USER")
    os.environ["MDCG_ROLE_USER"] = "张三"
    try:
        cg = MdCGOS(root, actor="test")
        _add(cg, "n_self_profile", "张三主持了社区会议并记录议题")
        _profile(cg, "profile-role-张三", "张三", "n_self_profile")
        _add(cg, "n_self_hot", "张三主持了每周例会并保存原始签到表", importance=0.99)
        hottier.build(cg)

        out = cg.recall("我主持的会议签到表", budget_tokens=5000, k=20,
                        person_assist=1, session="s1")
        meta = _meta(out)
        assert (meta.get("person_route") or {}).get("route") == "profile_assist"
        assert "张三" in set((meta.get("person_route") or {}).get("identity_hits") or [])
        assert "n_self_hot" in set(meta.get("person_hot_ids") or [])
        assert "n_self_hot" in set(meta.get("profile_evidence_ids") or [])
    finally:
        if old is None:
            os.environ.pop("MDCG_ROLE_USER", None)
        else:
            os.environ["MDCG_ROLE_USER"] = old


def test_single_visible_role_does_not_bind_self_without_configuration():
    root = tempfile.mkdtemp(prefix="person_hot_unconfigured_self_")
    old = os.environ.get("MDCG_ROLE_USER")
    os.environ.pop("MDCG_ROLE_USER", None)
    try:
        cg = MdCGOS(root, actor="test")
        _add(cg, "source-other", "王磊主持社区会议并保存签到表原件")
        _profile(cg, "profile-role-王磊", "王磊", "source-other")

        out = cg.recall("我主持会议的签到表", budget_tokens=5000, k=20,
                        person_assist=1, session="s1")
        meta = _meta(out)
        route = meta.get("person_route") or {}
        assert route.get("route") == "baseline"
        assert "bound_self" not in set(route.get("reasons") or [])
        assert "王磊" not in set(route.get("identity_hits") or [])
        assert "profile-role-王磊" not in set(meta.get("profile_navigation_ids") or [])
        assert "source-other" not in set(meta.get("profile_evidence_ids") or [])
    finally:
        if old is None:
            os.environ.pop("MDCG_ROLE_USER", None)
        else:
            os.environ["MDCG_ROLE_USER"] = old


def test_hot_tier_uses_explicit_place_identity_anchor():
    root = tempfile.mkdtemp(prefix="person_hot_place_anchor_")
    cg = MdCGOS(root, actor="test")
    _add(cg, "n_place_profile", "张三在海棠市参加会议并记录议题")
    _profile(cg, "profile-place-海棠市", "海棠市", "n_place_profile", kind="place")
    _add(cg, "n_place_hot", "会议在海棠市举行，主办方保存原始签到表", importance=0.99)
    _add(cg, "n_other_place_hot", "会议在海岚市举行，主办方保存另一份签到表", importance=0.99)
    hottier.build(cg)

    out = cg.recall("海棠市会议的签到表", budget_tokens=5000, k=20,
                    person_assist=1, session="s1")
    meta = _meta(out)
    assert (meta.get("person_route") or {}).get("route") == "profile_assist"
    assert "海棠市" in set((meta.get("person_route") or {}).get("identity_hits") or [])
    assert "n_place_hot" in set(meta.get("person_hot_ids") or [])
    assert "n_place_hot" in set(meta.get("profile_evidence_ids") or [])
    assert "n_other_place_hot" not in set(meta.get("person_hot_ids") or [])
