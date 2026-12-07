# -*- coding: utf-8 -*-
"""bench6 四格实验：同形态中英对照（zh_kw / zh_nat / en_nat / en_kw）。

用途：补上 bench6 横评缺的一格——原题集只有「中文关键词串」与「英文自然问句」两套词面，
      语言与查询形态混在一起；本脚本补出「中文自然问句」与「英文关键词串」，使四格可分离。

输入（相对本目录）：
  ../questions.jsonl   bench6 原题（100 题，含 question_zh / question_en / evidence_turns）
  ../pool.jsonl        bench6 被检索池（137 条 gold turn）
  zh_nat.json          本实验新增：英文问句的中文自然问句译文（随本目录提供）
输出（写到本目录）：
  result_4forms.json   四格 × 两臂的 hit@1 / hit@5 / MRR 与交互项

两臂：
  lex  字符 bigram + 英文词 Jaccard（无跨语桥接）
  vec  向量嵌入余弦（需自备 OpenAI 兼容 /embeddings 端点）

环境变量：
  EMB_BASE  /embeddings 端点基址（如 http://127.0.0.1:1234/v1），缺省跳过向量臂
  EMB_KEY   端点密钥（可为空）
  EMB_MODEL 嵌入模型名（缺省 text-embedding-qwen3-embedding-4b）

诚实边界：见 README.md「口径与边界」一节。
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH6 = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "data", "benchmarks", "bench6-100-zh-en"))
QUESTIONS = os.path.join(BENCH6, "questions.jsonl")
POOL = os.path.join(BENCH6, "pool.jsonl")
ZH_NAT = os.path.join(HERE, "zh_nat.json")
OUT = os.path.join(HERE, "result_4forms.json")

CJK = re.compile(r"[\u3400-\u9fff]+")
WORD = re.compile(r"[A-Za-z0-9']+")


def tokens(text):
    """中文取单字 + 相邻二元组；英文取小写词。"""
    out = []
    for run in CJK.findall(text):
        out.extend(run)
        out.extend(run[i:i + 2] for i in range(len(run) - 1))
    out.extend(WORD.findall(text.lower()))
    return out


def jaccard(a, b):
    """集合 Jaccard（这里是余弦式的几何平均归一，口径与仓内词法臂一致）。"""
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    return len(sa & sb) / math.sqrt(len(sa) * len(sb))


def first_rank(qtoks, docs, want, topk=20):
    scored = []
    for i, d in enumerate(docs):
        s = jaccard(qtoks, d)
        if s > 0:
            scored.append((s, i))
    scored.sort(key=lambda t: (-t[0], t[1]))
    for rank, (_, i) in enumerate(scored[:topk], 1):
        if i in want:
            return rank
    return 0


def summarize(ranks, topk=5):
    n = len(ranks)
    return {
        "hit@1": sum(1 for r in ranks if r == 1) / n,
        "hit@5": sum(1 for r in ranks if 0 < r <= topk) / n,
        "mrr": sum((1.0 / r if r else 0.0) for r in ranks) / n,
    }


def embed(texts, base, key, model):
    import numpy as np
    out = []
    for i in range(0, len(texts), 32):
        batch = texts[i:i + 32]
        req = urllib.request.Request(
            base.rstrip("/") + "/embeddings",
            data=json.dumps({"model": model, "input": batch}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + (key or "")},
        )
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out.extend(item["embedding"] for item in data["data"])
    v = np.array(out, dtype="float32")
    return v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-9, None)


def load():
    with open(QUESTIONS, encoding="utf-8") as f:
        questions = [json.loads(line) for line in f if line.strip()]
    with open(POOL, encoding="utf-8") as f:
        pool = [json.loads(line) for line in f if line.strip()]
    with open(ZH_NAT, encoding="utf-8") as f:
        zh_nat = json.load(f)
    with open(os.path.join(HERE, "en_kw.json"), encoding="utf-8") as f:
        en_kw = json.load(f)
    return questions, pool, zh_nat, en_kw


def main():
    questions, pool, zh_nat, en_kw = load()
    docs = [tokens(p["text"] + " " + p.get("speaker", "")) for p in pool]
    cells = {
        "zh_kw": [q["question_zh"] for q in questions],
        "zh_nat": zh_nat,
        "en_nat": [q["question_en"] for q in questions],
        "en_kw": en_kw,
    }
    result = {"corpus": "bench6 pool.jsonl (137 gold turns, English text only)", "n": len(questions), "arms": {}}

    lex = {}
    for name, queries in cells.items():
        ranks = [
            first_rank(tokens(q), docs, {j for j, p in enumerate(pool) if p["id"] in set(item["evidence_turns"])})
            for q, item in zip(queries, questions)
        ]
        lex[name] = summarize(ranks)
        print("lex %-7s hit@1 %5.1f%%  hit@5 %5.1f%%  MRR %.4f"
              % (name, 100 * lex[name]["hit@1"], 100 * lex[name]["hit@5"], lex[name]["mrr"]))
    result["arms"]["lex"] = lex

    base = os.environ.get("EMB_BASE", "")
    if base:
        model = os.environ.get("EMB_MODEL", "text-embedding-qwen3-embedding-4b")
        key = os.environ.get("EMB_KEY", "")
        import numpy as np
        pool_vec = embed([p["text"] + " " + p.get("speaker", "") for p in pool], base, key, model)
        vec = {}
        for name, queries in cells.items():
            qv = embed(list(queries), base, key, model)
            sim = qv @ pool_vec.T
            ranks = []
            for i, item in enumerate(questions):
                want = set(item["evidence_turns"])
                rank = 0
                for pos, idx in enumerate(np.argsort(-sim[i])[:20], 1):
                    if pool[int(idx)]["id"] in want:
                        rank = pos
                        break
                ranks.append(rank)
            vec[name] = summarize(ranks)
            print("vec %-7s hit@1 %5.1f%%  hit@5 %5.1f%%  MRR %.4f"
                  % (name, 100 * vec[name]["hit@1"], 100 * vec[name]["hit@5"], vec[name]["mrr"]))
        result["arms"]["vec"] = vec
    else:
        print("EMB_BASE 未设置：跳过向量臂（词法臂结果仍完整）")

    for arm, cell in result["arms"].items():
        interaction = ((cell["zh_nat"]["hit@1"] - cell["en_nat"]["hit@1"])
                       - (cell["zh_kw"]["hit@1"] - cell["en_kw"]["hit@1"]))
        result["arms"][arm]["interaction_hit1"] = interaction
        print("%s 语言×形态 交互（差中差）hit@1: %+.1f pt" % (arm, 100 * interaction))

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("结果已写入", OUT)


if __name__ == "__main__":
    sys.exit(main())
