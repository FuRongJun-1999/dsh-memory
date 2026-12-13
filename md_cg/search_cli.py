# -*- coding: utf-8 -*-
"""只读检索 CLI · 把 MdCGOS.search 的关键词/标签召回暴露到 shell。

用法:
    python -X utf8 -m md_cg.search_cli <store_dir> <query> [--tag <值>]... [--k N] [--json]

约定: 只打开既有记忆库 (目录不存在即报错, 绝不创建), 不提供任何写入口;
每个命中按库层返回顺序打印节点 id 与完整记录, 随后原样打印库层自带的检索
meta (tags_scope / tags_coverage / scanned / tags_any_disabled 等), 不自行重算。
"""
from __future__ import annotations

import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from md_cg.mdcos import MdCGOS  # noqa: E402

USAGE = ('用法: python -X utf8 -m md_cg.search_cli <store_dir> <query> '
         '[--tag <值>]... [--k N] [--json]')


def _fail(msg):
    print(msg, file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


def _hit_record(hit):
    """库层命中可能是 (record, ...) 元组, 也可能是 record 本身 (见 test_search_tag_prefilter)。"""
    return hit[0] if isinstance(hit, tuple) else hit


def _rec_id(rec):
    return rec.get('id') if isinstance(rec, dict) else None


def _parse(argv):
    """手工解析 (不抛 SystemExit): 返回 ((store_dir, query, tags, k, as_json), None) 或 (None, 错误消息)。"""
    tags, positional, k, as_json = [], [], 5, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--tag':
            if i + 1 >= len(argv):
                return None, '--tag 需要一个标签值'
            tags.append(argv[i + 1])
            i += 2
        elif a.startswith('--tag=') and len(a) > len('--tag='):
            tags.append(a[len('--tag='):])
            i += 1
        elif a == '--k':
            if i + 1 >= len(argv):
                return None, '--k 需要一个整数'
            try:
                k = int(argv[i + 1])
            except ValueError:
                return None, '--k 需要一个整数, 收到: %r' % (argv[i + 1],)
            i += 2
        elif a.startswith('--k='):
            try:
                k = int(a[len('--k='):])
            except ValueError:
                return None, '--k 需要一个整数'
            i += 1
        elif a == '--json':
            as_json = True
            i += 1
        elif a.startswith('-'):
            return None, '未知参数: %s' % a
        else:
            positional.append(a)
            i += 1
    if len(positional) < 2:
        return None, '需要 <store_dir> <query> 两个位置参数'
    if len(positional) > 2:
        return None, '多余的位置参数: %r (query 请用引号包成一个参数)' % (positional[2],)
    if k < 1:
        return None, '--k 必须 >= 1'
    return (positional[0], positional[1], tags, k, as_json), None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '-h' in argv or '--help' in argv:
        print(USAGE)
        return 0
    parsed, err = _parse(argv)
    if parsed is None:
        return _fail('参数错误: %s' % err)
    store_dir, query, tags, k, as_json = parsed
    if not os.path.isdir(store_dir):
        return _fail('记忆库目录不存在 (本 CLI 只读, 不创建): %s' % store_dir)
    cg = MdCGOS(store_dir, actor='search_cli')
    if tags:
        hits, meta = cg.search(query, k=k, tags_any=tags)
    else:
        hits, meta = cg.search(query, k=k)
    records = [_hit_record(h) for h in (hits or [])]
    if as_json:
        print(json.dumps({'hits': records, 'meta': meta or {}},
                         ensure_ascii=False, default=str))
        return 0
    tag_note = json.dumps(tags, ensure_ascii=False) if tags else '无'
    print('命中 %d 条 (k=%d, tags_any=%s)' % (len(records), k, tag_note))
    for rec in records:
        print('[id] %s' % _rec_id(rec))
        print(json.dumps(rec, ensure_ascii=False, default=str))
    print('meta: %s' % json.dumps(meta or {}, ensure_ascii=False, default=str))
    return 0


if __name__ == '__main__':
    sys.exit(main())
