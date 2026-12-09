# -*- coding: utf-8 -*-
"""在一次性副本中只读预览 SQLite 与星汐 ZIP；不连接原库、不执行档案内容。"""
from __future__ import annotations
import base64
import io
import json
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

MEOW_LEVELS = ('soul', 'user', 'project', 'fact', 'lesson', 'topic', 'rules')
MAX_DB = 8 * 1024 * 1024
MAX_ZIP_EXPANDED = 32 * 1024 * 1024
PAGE = 50

def quote(value):
    return '"' + value.replace('"', '""') + '"'

def zip_preview(raw, offset, include_raw=False):
    if len(raw) > MAX_DB:
        raise ValueError('星汐档案 ZIP 不得超过 8 MB')
    result = []
    total = 0
    expanded = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        if len(infos) > 1000:
            raise ValueError('ZIP 文件数超过 1000，请按年份或子目录分批压缩')
        for info in infos:
            name = info.filename.replace('\\', '/')
            if info.is_dir():
                continue
            if name.startswith('/') or ':' in name or any(p in ('.', '..') for p in name.split('/')):
                raise ValueError('ZIP 中含越界路径，拒绝读取')
            if info.flag_bits & 1:
                raise ValueError('请先解密 ZIP，再选择解密后的档案')
            expanded += info.file_size
            if expanded > MAX_ZIP_EXPANDED:
                raise ValueError('ZIP 解压后超过 32 MB，请分批压缩')
            if info.file_size > 90 * 1024 or info.compress_size and info.file_size > info.compress_size * 100:
                raise ValueError('ZIP 中存在超大或异常压缩率文件，已停止读取')
            base = name.rsplit('/', 1)[-1]
            card = base.startswith('记忆卡') and base.lower().endswith('.md')
            diary = '/日记/' in '/' + name and base.lower().endswith('.md')
            raw_dialogue = include_raw and '/原始对话/' in '/' + name and base.lower().endswith(('.md', '.txt'))
            if not (card or diary or raw_dialogue):
                continue
            data = archive.read(info)
            content = data.decode('utf-8', errors='strict')
            if not content.strip():
                continue
            if total >= offset and len(result) < PAGE:
                date = next((part for part in name.split('/') if len(part) == 14 and part[4] == '-' and part[7] == '-'), '')
                result.append({'content': content, 'metadata': {'path': name, 'day': date, 'kind': 'diary' if diary else 'raw-conversation' if raw_dialogue else 'memory-card'}})
            total += 1
    return {'entries': result, 'formatDetected': 'xingxi-zip', 'truncated': total > offset + PAGE, 'offset': offset,
            'note': '仅选取记忆卡与日记；原始对话按你显式勾选后才导入，不导入拾星任务或账本。' if include_raw else '仅选取记忆卡与日记；原始对话、拾星任务和账本不导入。'}

def sqlite_preview(raw, payload, offset):
    if len(raw) > MAX_DB or not raw.startswith(b'SQLite format 3\x00'):
        raise ValueError('请选择不超过 8 MB 的 SQLite 数据库副本')
    with tempfile.TemporaryDirectory(prefix='lingshu-import-') as tmp:
        path = Path(tmp) / 'source.sqlite'
        path.write_bytes(raw)
        db = sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)
        try:
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            ticks = [0]
            def budget():
                ticks[0] += 1
                return ticks[0] > 10000
            db.set_progress_handler(budget, 1000)
            tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' LIMIT 101")]
            if len(tables) > 100:
                raise ValueError('表数超过 100，请先导出所需的表')
            schema = {table: [r[1] for r in db.execute('PRAGMA table_info(' + quote(table) + ')')] for table in tables}
            table, column = payload.get('table'), payload.get('column')
            meow = all(name in schema and {'id', 'content'} <= set(schema[name]) for name in MEOW_LEVELS)
            if not table and not column:
                return {'tables': schema, 'formatDetected': 'meow-memory' if meow else 'sqlite', 'note': '已识别喵记忆七层数据库，请选择要迁移的记忆层。' if meow else '仅读取所选副本，请选择数据表和正文列。'}
            if table not in schema:
                raise ValueError('表不存在，请从实际表名中选择')
            columns = set(schema[table])
            if meow and table in MEOW_LEVELS:
                optional = [c for c in ('id', 'title', 'content', 'importance', 'keywords', 'status', 'project', 'subcategory', 'goal', 'corrected', 'created_at', 'updated_at') if c in columns]
                if 'content' not in optional:
                    raise ValueError('所选喵记忆层缺少正文列')
                order = ' ORDER BY ' + quote('created_at') if 'created_at' in columns else ''
                sql = 'SELECT ' + ','.join(quote(c) for c in optional) + ' FROM ' + quote(table) + order + ' LIMIT ? OFFSET ?'
                rows = db.execute(sql, (PAGE + 1, offset)).fetchall()
                entries = []
                for row in rows[:PAGE]:
                    item = dict(zip(optional, row))
                    text = item.get('content')
                    if not isinstance(text, str) or not text.strip():
                        continue
                    if len(text.encode('utf-8')) > 90 * 1024:
                        raise ValueError('单条喵记忆超过 90 KB；该条未被截断，请先拆分')
                    metadata = {k: item[k] for k in optional if k != 'content' and item.get(k) is not None}
                    if isinstance(metadata.get('keywords'), str):
                        try: metadata['keywords'] = json.loads(metadata['keywords'])
                        except Exception: pass
                    metadata['level'] = table
                    entries.append({'content': text, 'metadata': metadata})
                return {'entries': entries, 'formatDetected': 'meow-memory', 'table': table, 'column': column, 'truncated': len(rows) > PAGE, 'offset': offset,
                        'note': '保留来源层、标题、项目、关键词、状态、重要度和时间；读取关闭后备份的副本。'}
            if not column:
                raise ValueError('请从当前数据表选择正文列')
            if column not in columns:
                raise ValueError('正文列不存在，请从实际字段选择')
            rows = db.execute('SELECT ' + quote(column) + ' FROM ' + quote(table) + ' LIMIT ? OFFSET ?', (PAGE + 1, offset)).fetchall()
            entries = []
            for row in rows[:PAGE]:
                value = row[0]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError('所选列包含空值或非文本，停止导入')
                if len(value.encode('utf-8')) > 20000:
                    raise ValueError('单条正文超过 90 KB，请先拆分')
                entries.append({'content': value, 'metadata': {'sourceTable': table, 'sourceColumn': column}})
            return {'entries': entries, 'formatDetected': 'sqlite', 'table': table, 'column': column, 'truncated': len(rows) > PAGE, 'offset': offset,
                    'note': '仅读取所选表和列，每页最多 50 行。'}
        finally:
            db.close()

def preview(payload):
    raw = base64.b64decode(payload.get('data', ''), validate=True)
    offset = payload.get('offset', 0)
    if not isinstance(offset, int) or isinstance(offset, bool) or not 0 <= offset <= 1000000:
        raise ValueError('预览页码无效')
    if payload.get('format') == 'zip':
        return zip_preview(raw, offset, payload.get('includeRaw') is True)
    return sqlite_preview(raw, payload, offset)

if __name__ == '__main__':
    try:
        print(json.dumps(preview(json.load(sys.stdin)), ensure_ascii=False))
    except Exception:
        print(json.dumps({'error': '只读预览失败：副本/压缩包无效、字段不兼容或超出资源限制。请关闭原插件后导出 SQLite backup，或从星汐选择记忆卡与日记档案。'}, ensure_ascii=False))
        sys.exit(1)
