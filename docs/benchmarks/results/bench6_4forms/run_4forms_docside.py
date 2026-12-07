# -*- coding: utf-8 -*-
"""bench6 四格实验 · doc 侧对照（决定性一格）：

  A) 纯英文写入      ：pool.jsonl 的 text
  B) 中文层 + 英文原文：corpus567 的 zh_fields（identity/time/summary/terms）∪ text

查询侧四格不变（zh_kw / zh_nat / en_nat / en_kw）。若中文格随 doc 侧中文层大幅上升、
而英文格基本不动，则「中文提升」的承载者是**写入侧中文层**，不是查询语言。

与 `bench6_arms.py` 的关系：该模块的灵枢臂同样用 `corpus567` 行建库
（`corpus_by_id[t["id"]]`），本脚本是它的最小复刻；纯英文写入是它的缺省对照。

诚实边界：
  1) 池为 137 条全 gold、零干扰 → 上界；
  2) 中文层来自 locomo-zh-500 的 `zh_fields`（AI 摘要），其质量未被单独评测；
  3) 打分仍为字级原子 + Jaccard，未开条件桶/实体/图。
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
BENCH6 = os.path.join(ROOT, "data", "benchmarks", "bench6-100-zh-en")
CORPUS = os.path.join(ROOT, "data", "benchmarks", "locomo-zh-500", "corpus567.jsonl")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from md_cg.mdcg import normalize_en  # noqa: E402


def load_lexicon():
    path = os.path.join(ROOT, "md_cg", "lexicon", "char_atoms_clean.json")
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    return {ch: str((v or {}).get("en") or "") for ch, v in (raw.get("lexicon") or {}).items()}


def zh_map_en(text, lexicon):
    parts = [lexicon.get(ch, "") if "\u4e00" <= ch <= "\u9fff" else ch for ch in (text or "")]
    return normalize_en(" ".join(parts))


def doc_en(p):
    return set(normalize_en(p["text"] + " " + p.get("speaker", "")).split())


def doc_zh(p, corpus, lexicon):
    c = corpus.get(p["id"]) or {}
    zf = c.get("zh_fields") or {}
    blob = " ".join(str(zf.get(k) or "") for k in ("identity", "time", "summary", "terms"))
    blob += " " + str(c.get("zh") or "")
    return set(zh_map_en(blob, lexicon).split()) | doc_en(p)


def run(docs, queries, bridged, questions, pool, lexicon):
    ranks = []
    for item, qs in zip(questions, queries):
        want = set(item["evidence_turns"])
        qt = set((zh_map_en(qs, lexicon) if bridged else normalize_en(qs)).split())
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
    return {
        "hit@1": sum(1 for r in ranks if r == 1) / n,
        "hit@5": sum(1 for r in ranks if 0 < r <= 5) / n,
        "mrr": sum((1.0 / r if r else 0.0) for r in ranks) / n,
    }


def main():
    lexicon = load_lexicon()
    with open(os.path.join(BENCH6, "questions.jsonl"), encoding="utf-8") as f:
        questions = [json.loads(line) for line in f if line.strip()]
    with open(os.path.join(BENCH6, "pool.jsonl"), encoding="utf-8") as f:
        pool = [json.loads(line) for line in f if line.strip()]
    with open(os.path.join(HERE, "zh_nat.json"), encoding="utf-8") as f:
        zh_nat = json.load(f)
    with open(os.path.join(HERE, "en_kw.json"), encoding="utf-8") as f:
        en_kw = json.load(f)
    with open(CORPUS, encoding="utf-8") as f:
        corpus = {r["id"]: r for r in (json.loads(line) for line in f if line.strip())}

    cells = {
        "zh_kw": ([q["question_zh"] for q in questions], True),
        "zh_nat": (zh_nat, True),
        "en_nat": ([q["question_en"] for q in questions], False),
        "en_kw": (en_kw, False),
    }
    result = {"note": "doc 侧对照：纯英文 vs 中文层+英文；查询侧四格不变", "doc_sides": {}}
    builders = {
        "en_only": lambda p: doc_en(p),
        "zh_layer": lambda p: doc_zh(p, corpus, lexicon),
    }
    for side, build in builders.items():
        docs = [build(p) for p in pool]
        result["doc_sides"][side] = {}
        for name, (queries, bridged) in cells.items():
            cell = run(docs, queries, bridged, questions, pool, lexicon)
            result["doc_sides"][side][name] = cell
            print("%-9s %-7s hit@1 %5.1f%%  hit@5 %5.1f%%  MRR %.4f"
                  % (side, name, 100 * cell["hit@1"], 100 * cell["hit@5"], cell["mrr"]))

    for side, cellmap in result["doc_sides"].items():
        inter = ((cellmap["zh_nat"]["hit@1"] - cellmap["en_nat"]["hit@1"])
                 - (cellmap["zh_kw"]["hit@1"] - cellmap["en_kw"]["hit@1"]))
        result["doc_sides"][side]["interaction_hit1"] = inter
        print("%s 语言×形态 交互 hit@1: %+.1f pt" % (side, 100 * inter))

    out = os.path.join(HERE, "result_4forms_docside.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("结果已写入", out)


if __name__ == "__main__":
    main()
