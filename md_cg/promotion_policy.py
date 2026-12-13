# -*- coding: utf-8 -*-
"""Knowledge promotion decision policy and fail-closed AI audit ledger."""
from __future__ import annotations
import math
import os
import time
from .fsutil import append_jsonl

MODES = ("user_confirm", "ai")
DECISIONS = ("approve", "reject", "defer")
AUDIT_LOG = "knowledge_promotion_decisions.jsonl"

def promotion_mode(config=None):
    """Read typed knowledgePromotion.mode; invalid values fail closed."""
    value = None
    if isinstance(config, dict):
        section = config.get("knowledgePromotion")
        if isinstance(section, dict):
            value = section.get("mode")
        if value is None:
            section = config.get("knowledge_promotion")
            if isinstance(section, dict):
                value = section.get("mode")
    return value if value in MODES else "user_confirm"

def audit_path(root):
    root_s = str(root or "").strip()
    if not root_s:
        raise ValueError("audit root 不能为空")
    return os.path.join(root_s, AUDIT_LOG)

def _clean(value, name):
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"{name} 不能为空")
    return text

def record_ai_decision(root, *, proposal_id, node_id, payload_hash, actor,
                       session, model, config_version, decision, reason,
                       usage_type=None, timestamp=None):
    """Durably append an independent AI decision; audit failure raises."""
    decision = _clean(decision, "decision")
    if decision not in DECISIONS:
        raise ValueError("decision 必须为 approve/reject/defer")
    event = {
        "action": "knowledge_promotion_decision",
        "proposal_id": _clean(proposal_id, "proposal_id"),
        "node_id": _clean(node_id, "node_id"),
        "payload_hash": _clean(payload_hash, "payload_hash"),
        "actor": _clean(actor, "actor"),
        "session": _clean(session, "session"),
        "model": _clean(model, "model"),
        "config_version": _clean(config_version, "config_version"),
        "decision": decision,
        "reason": _clean(reason, "reason"),
        "timestamp": time.time() if timestamp is None else timestamp,
    }
    if usage_type is not None:
        event["usage_type"] = _clean(usage_type, "usage_type")
    stamp = event["timestamp"]
    if (not isinstance(stamp, (int, float)) or isinstance(stamp, bool)
            or not math.isfinite(stamp) or stamp < 0):
        raise ValueError("timestamp 非法")
    if not append_jsonl(audit_path(root), event, durable=True, strict=True):
        raise OSError("AI 决策审计写入失败")
    return {"ok": True, "audited": True, "event": event}

def evaluate_ai_decision(root, **kwargs):
    """Record an AI decision only; never creates a write authorization."""
    try:
        result = record_ai_decision(root, **kwargs)
    except Exception:
        return {"recorded_decision": "defer", "audited": False,
                "fail_closed": True, "authorization": False}
    return {"recorded_decision": result["event"]["decision"], "audited": True,
            "fail_closed": False, "authorization": False}
