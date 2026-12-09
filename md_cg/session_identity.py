# -*- coding: utf-8 -*-
"""#1119：UUID 只定位文件；会话头与原始事件决定身份，不读时钟或 mtime。"""
import io
import json
import math
from .session5 import locate_session_file, make_session5, is_session5, first_user_text





def read_prefix(path):
    try:
        import zstandard
    except ImportError:
        return None, [], "zstandard_missing"
    header, events = None, []
    try:
        with open(path, "rb") as source:
            with zstandard.ZstdDecompressor().stream_reader(source) as reader:
                with io.TextIOWrapper(reader, encoding="utf-8", errors="strict") as lines:
                    for line in lines:
                        if not line.strip():
                            continue
                        record = json.loads(line)
                        if record.get("type") == "session":
                            if header is not None:
                                return None, [], "duplicate_header"
                            header = record
                        else:
                            events.append(record)
                            if first_user_text(record) is not None:
                                break
    except Exception as exc:
        return None, [], "session_read_failed:" + type(exc).__name__
    return header, events, None


def resolve_identity(request):
    sid = request.get("id")
    if is_session5(sid):
        return {"session": sid}
    path, reason = locate_session_file(sid)
    if path:
        header, records, reason = read_prefix(path)
        if reason:
            return {"session": None, "reason": reason}
    elif reason in ("session_file_not_found", "sessions_root_not_found"):
        header, records = None, []
    else:
        return {"session": None, "reason": reason}
    live = request.get("header") or {}
    if not isinstance(live, dict):
        return {"session": None, "reason": "header_incomplete"}
    if header and live and any(header.get(k) != live.get(k) for k in ("id", "cwd", "createdAt")):
        return {"session": None, "reason": "header_conflict"}
    header = header or live
    expected = sid if str(sid).startswith("session-") else "session-" + str(sid)
    if header.get("id") not in (sid, expected):
        return {"session": None, "reason": "header_id_mismatch"}
    created, cwd = header.get("createdAt"), header.get("cwd")
    if (not isinstance(created, (int, float)) or isinstance(created, bool) or not math.isfinite(created)
            or created != int(created) or created < 1000000000000
            or not isinstance(cwd, str) or not cwd.strip()):
        return {"session": None, "reason": "header_incomplete"}
    events = {}
    for event in records + request.get("events", []):
        if not isinstance(event, dict):
            return {"session": None, "reason": "invalid_event"}
        seq = event.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq < 0:
            return {"session": None, "reason": "invalid_seq"}
        if seq in events and events[seq] != event:
            return {"session": None, "reason": "event_conflict"}
        events[seq] = event
    for want, seq in enumerate(sorted(events)):
        if want != seq:
            return {"session": None, "reason": "event_prefix_missing"}
        text = first_user_text(events[seq])
        if text is not None:
            try:
                result = make_session5("dsh", request.get("unit") or "agent", cwd, int(created / 1000), text)
            except (ValueError, TypeError, OverflowError):
                return {"session": None, "reason": "invalid_identity_fields"}
            if not is_session5(result):
                return {"session": None, "reason": "invalid_identity_fields"}
            return {"session": result}
    return {"session": None, "reason": "no_real_user_message"}


def main():
    import sys
    try:
        result = resolve_identity(json.load(sys.stdin))
    except Exception:
        result = {"session": None, "reason": "invalid_request"}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
