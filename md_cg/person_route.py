# -*- coding: utf-8 -*-
"""人物相关查询的确定性路由判据。

本模块只做查询侧分类，不读库、不调用模型、不把资料卡当证据。
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping


# 事件词只用于“人物已明确”后的专项分类，不单独触发人物路由。
EVENT_WORDS = (
    "出生", "去世", "结婚", "离婚", "毕业", "入职", "离职", "参加",
    "出席", "会议", "事故", "案件", "获奖", "约定", "改期", "见面",
    "碰面", "搬到", "工作", "退休", "借用", "归还", "交付", "领取",
)
RELATION_WORDS = (
    # 只保留关系语义词；通用连接词“和/与/跟”不能作为关系证据。
    "父亲", "母亲", "爸", "妈", "父母", "同事", "朋友", "亲属", "家人",
    "上下级", "合作", "认识", "关系",
)
OBJECT_WORDS = (
    "相关", "关联", "涉及", "项目", "物品", "设备", "书", "画册", "钥匙",
    "相机", "饭盒", "药", "文件", "记录",
)
SELF_WORDS = ("我", "本人", "咱", "我的", "我们")
AMBIGUOUS_PRONOUNS = ("他", "她", "这个人", "那个人", "对方")
TECHNICAL_WORDS = (
    "python", "代码", "脚本", "命令", "sql", "正则", "路径", "url", "接口",
    "函数", "模块", "构建", "测试", "git", "配置", "json", "yaml",
)


def _norm(value: object) -> str:
    """只做字面归一；不做同义替换。"""
    text = unicodedata.normalize("NFKC", str(value or ""))
    return re.sub(r"\s+", "", text).casefold()


def _catalog(values: object) -> dict[str, tuple[str, ...]]:
    """把名称列表或 name -> id(s) 映射归一成稳定字典。"""
    out: dict[str, list[str]] = {}
    if isinstance(values, Mapping):
        items = values.items()
    else:
        items = ((x, str(x)) for x in (values or ()))
    for name, raw_ids in items:
        key = str(name or "").strip()
        if len(key) < 2:
            continue
        if isinstance(raw_ids, (list, tuple, set, frozenset)):
            ids = [str(x) for x in raw_ids if str(x or "").strip()]
        else:
            ids = [str(raw_ids)] if str(raw_ids or "").strip() else []
        bucket = out.setdefault(key, [])
        for ident in ids:
            if ident not in bucket:
                bucket.append(ident)
    return {k: tuple(v) for k, v in out.items()}


def _hits(query: str, catalog: dict[str, tuple[str, ...]]) -> tuple[list[str], list[str], bool]:
    # 先找到所有字面匹配区间；短名完全落在更长已知名称内部时忽略，
    # 但若短名在查询中另有独立出现，则仍保留（例如“张三和张三丰”）。
    occurrences: list[tuple[int, int, str, tuple[str, ...]]] = []
    for name, values in catalog.items():
        needle = _norm(name)
        if not needle:
            continue
        start = 0
        while True:
            pos = query.find(needle, start)
            if pos < 0:
                break
            occurrences.append((pos, pos + len(needle), name, tuple(values)))
            start = pos + 1
    kept: dict[str, list[tuple[int, int, tuple[str, ...]]]] = {}
    for start, end, name, values in occurrences:
        shadowed = any(
            other_name != name and other_end - other_start > end - start
            and other_start <= start and end <= other_end
            for other_start, other_end, other_name, _ in occurrences
        )
        if not shadowed:
            kept.setdefault(name, []).append((start, end, values))
    names = sorted(kept, key=lambda name: (-len(_norm(name)), name))
    ids: list[str] = []
    for name in names:
        for _, _, values in kept[name]:
            for ident in values:
                if ident not in ids:
                    ids.append(ident)
    # 同一个最终匹配名对应多个资料卡时，不猜人；不同显式名字可并列保留。
    ambiguous = any(len({ident for _, _, values in kept[name] for ident in values}) > 1
                    for name in names)
    return names, ids, ambiguous


def classify_query(
    query: str,
    profile_names=(),
    role_names=(),
    place_names=(),
    self_role_names=(),
) -> dict:
    """返回人物增强路由结果。

    只有明确人物名称/已配置自指角色能提供强人物信号。事件、关系、事实和
    名词词只在强人物信号存在时提供辅助分类；低置信、技术问句和歧义统一回退。
    """
    raw = str(query or "")
    q = _norm(raw)
    profiles = _catalog(profile_names)
    roles = _catalog(role_names)
    self_roles = _catalog(self_role_names)
    places = _catalog(place_names)
    person_hits, profile_ids, ambiguous = _hits(q, profiles)
    role_hits, role_ids, role_ambiguous = _hits(q, roles)
    place_hits, _place_ids, _ = _hits(q, places)
    for name in role_hits:
        if name not in person_hits:
            person_hits.append(name)
    for ident in role_ids:
        if ident not in profile_ids:
            profile_ids.append(ident)
    ambiguous = bool(ambiguous or role_ambiguous)

    self_hits = [word for word in SELF_WORDS if word in q]
    pronoun_hits = [word for word in AMBIGUOUS_PRONOUNS if word in q]
    event_hits = [word for word in EVENT_WORDS if word in q]
    relation_hits = [word for word in RELATION_WORDS if word in q]
    object_hits = [word for word in OBJECT_WORDS if word in q]
    technical_hits = [word for word in TECHNICAL_WORDS if word in q]

    # 自指只有在角色目录唯一时才可绑定；没有角色卡或角色不唯一就不猜。
    # 角色名不必出现在“我全名/我多大”这类问句里，但目录必须只有一个候选。
    _all_role_ids = sorted({ident for values in self_roles.values() for ident in values})
    self_bound = bool(self_hits and len(_all_role_ids) == 1 and not role_ambiguous)
    self_identity_hits = sorted(
        name for name, ids in self_roles.items()
        if self_bound and any(ident in set(_all_role_ids) for ident in ids)
    )
    if self_bound:
        role_ids = list(_all_role_ids)
    # 明确地点也是人物树的可用导航锚，但不会被伪装成人物命中。
    strong_person = bool(person_hits or place_hits or self_bound)
    if self_bound:
        for ident in role_ids:
            if ident not in profile_ids:
                profile_ids.append(ident)
    if pronoun_hits and not strong_person:
        ambiguous = True

    reasons: list[str] = []
    if person_hits:
        reasons.append("explicit_person")
    if self_bound:
        reasons.append("bound_self")
    if event_hits:
        reasons.append("person_event_terms")
    if relation_hits:
        reasons.append("person_relation_terms")
    if object_hits:
        reasons.append("person_object_terms")
    if technical_hits:
        reasons.append("technical_terms")
    if ambiguous:
        reasons.append("ambiguous_person")

    confidence = 0.0
    if strong_person:
        confidence = 0.82 if person_hits else 0.76
        confidence += min(0.12, 0.04 * len(event_hits))
        confidence += min(0.08, 0.04 * len(relation_hits))
        confidence += min(0.08, 0.04 * len(object_hits))
    # 技术词和人物名同时出现时仍要求明显的人物问法；否则回退。
    # 技术意图与人物名同现也不自动改写查询含义；此类查询始终回普通检索。
    if technical_hits:
        confidence = 0.0
        reasons.append("technical_veto")
    if ambiguous:
        confidence = 0.0
    confidence = round(min(1.0, confidence), 3)
    route = "profile_assist" if strong_person and confidence >= 0.70 and not ambiguous else "baseline"
    return {
        "route": route,
        "confidence": confidence,
        "ambiguous": bool(ambiguous),
        "person_hits": sorted(set(person_hits)),
        # 热层证据校验使用本次分类实际绑定的姓名/地点锚；自指须已唯一绑定。
        "identity_hits": sorted(set(person_hits) | set(place_hits) | set(self_identity_hits)),
        "profile_ids": sorted(set(profile_ids)),
        "place_ids": sorted(set(_place_ids)),
        "place_hits": sorted(set(place_hits)),
        "event_hits": event_hits,
        "relation_hits": relation_hits,
        "object_hits": object_hits,
        "self_hits": self_hits,
        "pronoun_hits": pronoun_hits,
        "technical_hits": technical_hits,
        "reasons": sorted(set(reasons)),
    }
