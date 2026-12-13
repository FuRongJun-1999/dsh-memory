# -*- coding: utf-8 -*-
"""显式 knowledge adoption 台账与七日热层候选（不改真源节点）。"""
from __future__ import annotations
import hashlib
import json
import math
import os
import time
from .fsutil import _ReentrantFileLock, append_jsonl

USAGE_LOG = "knowledge_usage.jsonl"
ADOPTED = "adopted"
DEFAULT_WINDOW_S = 7 * 86400
_REQUIRED = ("operation_id", "node_id", "usage_type", "actor", "session", "source")


def usage_log_path(root: str) -> str:
    return os.path.join(str(root or ""), USAGE_LOG)


def opt_in_usage_types(tags) -> tuple[str, ...]:
    """只认显式 usage_type:<非空> 标签；不从正文、查询或访问次数推断。"""
    if isinstance(tags, str):
        tags = [tags]
    out = []
    for raw in tags or ():
        text = str(raw or "").strip()
        if text.startswith("usage_type:"):
            value = text[len("usage_type:"):].strip()
            if value and value not in out:
                out.append(value)
    return tuple(out)


def _validate_event(value, lineno=None):
    where = f"第 {lineno} 行" if lineno else "事件"
    if not isinstance(value, dict) or value.get("action") != ADOPTED:
        raise ValueError(f"knowledge usage ledger {where} schema 非法")
    if any(not isinstance(value.get(k), str) or not value[k].strip() for k in _REQUIRED):
        raise ValueError(f"knowledge usage ledger {where} 缺必填字段")
    if isinstance(value.get("timestamp"), bool):
        raise ValueError(f"knowledge usage ledger {where} timestamp 非法")
    try:
        ts = float(value["timestamp"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"knowledge usage ledger {where} timestamp 非法") from exc
    if not math.isfinite(ts) or ts < 0:
        raise ValueError(f"knowledge usage ledger {where} timestamp 非法")
    return ts


def _read_events_unlocked(path: str):
    if not os.path.exists(path):
        return []
    events = []
    with open(path, encoding="utf8") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except Exception as exc:
                raise ValueError(f"knowledge usage ledger 损坏：第 {lineno} 行") from exc
            _validate_event(value, lineno)
            events.append(value)
    return events


def _read_events(path: str):
    # Readers use the exact same lock as writers, so they cannot observe a partial append.
    with _ReentrantFileLock(path, timeout=30.0):
        return _read_events_unlocked(path)


def _event(operation_id, node_id, usage_type, actor, session, source, timestamp):
    event = {"operation_id": operation_id, "node_id": node_id,
             "usage_type": usage_type, "actor": actor, "session": session,
             "source": source, "timestamp": timestamp, "action": ADOPTED}
    _validate_event(event)
    event["timestamp"] = float(timestamp)
    return event


def _latest_by_node_type(root: str):
    latest = {}
    for event in _read_events(usage_log_path(root)):
        key = (event["node_id"], event["usage_type"])
        ts = float(event["timestamp"])
        latest[key] = max(ts, latest.get(key, ts))
    return latest


def record_adoption(root: str, *, operation_id: str, node_id: str,
                    usage_type: str, actor: str, session: str,
                    source: str, timestamp=None) -> dict:
    """幂等追加一条显式采用；重复 operation_id 不重复写。"""
    timestamp_explicit = timestamp is not None
    ts = time.time() if timestamp is None else timestamp
    event = _event(operation_id, node_id, usage_type, actor, session, source, ts)
    path = usage_log_path(root)
    # One root ledger lock linearizes duplicate detection and append for every operation.
    # A per-operation lock would allow different IDs to acquire locks in opposite order.
    with _ReentrantFileLock(path, timeout=30.0):
        for old in _read_events_unlocked(path):
            if old.get("operation_id") == operation_id:
                keys = ("node_id", "usage_type", "actor", "session", "source")
                if any(old.get(k) != event.get(k) for k in keys):
                    raise ValueError("operation_id 已绑定不同 adoption 事件")
                if timestamp_explicit and old.get("timestamp") != event.get("timestamp"):
                    raise ValueError("operation_id 已绑定不同 adoption 时间戳")
                return {"ok": True, "deduped": True, "event": old}
        if not append_jsonl(path, event, durable=False, strict=True):
            raise OSError("knowledge usage ledger 写入失败")
    return {"ok": True, "deduped": False, "event": event}


def latest_adoption(root: str, node_id: str, usage_types, *, now=None, window_s=DEFAULT_WINDOW_S):
    allowed = set(usage_types or ())
    latest = _latest_by_node_type(root)
    vals = [latest[(node_id, usage_type)] for usage_type in allowed
            if (node_id, usage_type) in latest]
    if not vals:
        return None
    current = time.time() if now is None else float(now)
    if not math.isfinite(current) or current < 0:
        raise ValueError("当前时间非法")
    window = float(window_s)
    if not math.isfinite(window) or window < 0:
        raise ValueError("冷却窗口非法")
    last = max(vals)
    age = max(0.0, current - last)
    return {"last_adopted_at": last, "age_s": age, "hot": age < window}


def cooling_candidates(root: str, nodes: dict, *, now=None, window_s=DEFAULT_WINDOW_S):
    """显式 opt-in 节点按最后采用或 created_at 基准判定；缺证据/坏时钟保留热态。"""
    current = time.time() if now is None else float(now)
    window = float(window_s)
    if not math.isfinite(current) or current < 0 or not math.isfinite(window) or window < 0:
        raise ValueError("冷却时间参数非法")
    latest = _latest_by_node_type(root)
    out = []
    for node_id, rec in (nodes or {}).items():
        rec = rec or {}
        if rec.get("layer") != "knowledge":
            continue
        types = opt_in_usage_types(rec.get("tags") or ())
        if not types:
            continue
        stamps = [latest[(node_id, typ)] for typ in types if (node_id, typ) in latest]
        if stamps:
            baseline = max(stamps)
            baseline_kind = "adoption"
        else:
            raw_created = rec.get("created_at")
            if isinstance(raw_created, bool):
                continue
            try:
                baseline = float(raw_created)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(baseline) or baseline < 0:
                continue
            baseline_kind = "created_at"
        age = max(0.0, current - baseline)
        if age >= window:
            out.append({"node_id": node_id, "usage_types": list(types),
                        "last_used_at": baseline, "baseline": baseline_kind,
                        "age_s": age, "reversible": True,
                        "action": "cool_candidate"})
    return out
