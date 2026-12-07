# -*- coding: utf-8 -*-
"""bench6 四格实验 · 字级原子映射臂（灵枢桥接路线的最小复刻）。

doc 侧   = normalize_en(英文正文 + 说话人)
query 侧 = 中文逐字 → char_atoms_clean.json 的英文短语 → normalize_en（zh_kw / zh_nat）
           英文原样 → normalize_en（en_nat / en_kw）
打分     = Jaccard（对称归一），全池排序，前 20 命中即算

与 `run_4forms.py` 的区别：那一支是**无桥接**词法臂（英文词 + 汉字 bigram 直接比），
本支是**有桥接**臂（中文查询经字级原子表搬进英文表示空间）。两臂之差即"桥接"的净效应。

诚实边界：
  1) 本脚本只复刻 REPRODUCE.md 记载的字级原子路线；bench6 主表中灵枢 99.0% 的适配器
     代码未随仓库发布，故本脚本结果**不等于**主表那行，两者不可互相代替；
  2) 池为 137 条全 gold、零干扰 → 指标是上界；
  3) 字级原子缺字回落空串，等价于该字不参与匹配。
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
BENCH6 = os.path.join(ROOT, "data", "benchmarks", "bench6-100-zh-en")

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from md_cg.mdcg import normalize_en  # noqa: E402

CHAR_ATOMS = os.path.join(ROOT, "md_cg", "lexicon", "char_atoms_clean.json")


def load_lexicon():
    with open(CHAR_ATOMS, encoding="utf-8") as f:
        raw = json.load(f)
    return {ch: str((v or {}).get("en") or "") for ch, v in (raw.get("lexicon") or {}).items()}


def zh_map_en(text, lexicon):
    """中文逐字映射到英文短语；非中文字符原样保留，最后统一 normalize_en。"""
    parts = []
    for ch in (text or ""):
        parts.append(lexicon.get(ch, "") if "\u4e00" <= ch <= "\u9fff" else ch)
    return normalize_en(" ".join(parts))


def tokens(text, bridged, lexicon):
    return set((zh_map_en(text, lexicon) if bridged else normalize_en(text)).split())


def main():
    lexicon = load_lexicon()
    print("字级原子库：%d 字" % len(lexicon))
    with open(os.path.join(BENCH6, "questions.jsonl"), encoding="utf-8") as f:
        questions = [json.loads(line) for line in f if line.strip()]
    with open(os.path.join(BENCH6, "pool.jsonl"), encoding="utf-8") as f:
        pool = [json.loads(line) for line in f if line.strip()]
    with open(os.path.join(HERE, "zh_nat.json"), encoding="utf-8") as f:
        zh_nat = json.load(f)
    with open(os.path.join(HERE, "en_kw.json"), encoding="utf-8") as f:
        en_kw = json.load(f)

    docs = [tokens(p["text"] + " " + p.get("speaker", ""), False, lexicon) for p in pool]
    cells = {
        "zh_kw": ([q["question_zh"] for q in questions], True),
        "zh_nat": (zh_nat, True),
        "en_nat": ([q["question_en"] for q in questions], False),
        "en_kw": (en_kw, False),
    }

    result = {"arm": "lingshu_char_atoms", "corpus": "bench6 pool.jsonl (137 gold turns, English text only)", "cells": {}}
    for name, (queries, bridged) in cells.items():
        ranks = []
        for item, qs in zip(questions, queries):
            want = set(item["evidence_turns"])
            qt = tokens(qs, bridged, lexicon)
            scored = []
            for i, d in enumerate(docs):
                inter = len(qt & d)
                if not inter:
                    continue
                scored.append((inter / (len(qt | d) or 1), pool[i]["id"], i))
            scored.sort(key=lambda t: (-t[0], t[1]))
            rank = 0
            for pos, (_, _, i) in enumerate(scored[:20], 1):
                if pool[i]["id"] in want:
                    rank = pos
                    break
            ranks.append(rank)
        n = len(ranks)
        by_qtype = {}
        for item, r in zip(questions, ranks):
            by_qtype.setdefault(item["qtype"], []).append(r)
        result["cells"][name] = {
            "hit@1": sum(1 for r in ranks if r == 1) / n,
            "hit@5": sum(1 for r in ranks if 0 < r <= 5) / n,
            "mrr": sum((1.0 / r if r else 0.0) for r in ranks) / n,
            "by_qtype": {
                qt: {"n": len(g), "hit@1": sum(1 for r in g if r == 1) / len(g)}
                for qt, g in sorted(by_qtype.items())
            },
        }
        cell = result["cells"][name]
        print("atoms %-7s hit@1 %5.1f%%  hit@5 %5.1f%%  MRR %.4f  (bridged=%s)"
              % (name, 100 * cell["hit@1"], 100 * cell["hit@5"], cell["mrr"], bridged))

    c = result["cells"]
    result["interaction_hit1"] = ((c["zh_nat"]["hit@1"] - c["en_nat"]["hit@1"])
                                  - (c["zh_kw"]["hit@1"] - c["en_kw"]["hit@1"]))
    print("atoms 语言×形态 交互（差中差）hit@1: %+.1f pt" % (100 * result["interaction_hit1"]))

    out = os.path.join(HERE, "result_4forms_atoms.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("结果已写入", out)


if __name__ == "__main__":
    main()
