# bench6 四格补测：同形态中英对照（结果与脚本）

> 这份目录补上 [`bench6-100-zh-en`](../../../../data/benchmarks/bench6-100-zh-en/) 缺的一格：
> 原题集只有两套词面——`question_zh`（中文关键词串）与 `question_en`（英文自然问句），
> **语言与查询形态混在一起**；本目录补出「中文自然问句」与「英文关键词串」，使四格可分离。

## 1 结论（hit@1，n=100）

| 臂 | zh_kw | zh_nat | en_nat | en_kw |
|---|---:|---:|---:|---:|
| 词法（无跨语桥接） | 20.0% | **1.0%** | 49.0% | 54.0% |
| 向量（跨语嵌入） | **90.0%** | 66.0% | 73.0% | 59.0% |

**语言×形态 交互（差中差）**：词法 **−14.0pt**，向量 **−38.0pt**。

三句话：

1. **没有跨语桥接时，中文查询会崩**：词法臂中文自然问句 hit@1 只有 1.0%，英文自然问句 49.0%——同库同题差 48pt，方向是英文更好；
2. **有跨语桥接时，中文关键词反超**：向量臂 zh_kw 90.0% 对 en_kw 59.0%；但中文自然问句只有 66.0%，低于英文 73.0%；
3. 因此「中文提升」的来源是**跨语桥接资源 × 查询形态**，不是中文这门语言更容易检索。

## 2 口径与边界（引用数字前必读）

1. 池 = bench6 `pool.jsonl` 的 **137 条 gold turn，池内零干扰** → 全部指标是**上界**，不是端到端记忆能力；
2. 语料侧**只有英文原文 + 说话人**，不含任何中文注写；灵枢在 bench6 主表的 99.0% 走的是「字级原子映射」这条桥接路径，本目录**未复刻该表**，两者不可直接相减；
3. `zh_nat.json` 由 LLM 机器翻译生成，**未人工校对**；`en_kw.json` 由固定规则抽取（小写、去停用词、去重、取前 5 词）；
4. 向量臂只用一个嵌入模型（缺省 `text-embedding-qwen3-embedding-4b`），未测第二族嵌入；
5. 词法臂的「无桥接」是**下界**，不代表中文检索能力上限。

## 3 文件

| 文件 | 说明 |
|---|---|
| `run_4forms.py` | 四格实验脚本（只依赖标准库；向量臂需 `numpy` 与 `/embeddings` 端点） |
| `zh_nat.json` | 100 条英文问句的中文自然问句译文（**新增形态**） |
| `en_kw.json` | 100 条英文关键词串（**新增形态**） |
| `result_4forms.json` | 四格 × 两臂的 hit@1 / hit@5 / MRR 与交互项（本目录数字的来源） |

## 4 复现

```bash
# 词法臂（无需任何外部服务）
python docs/benchmarks/results/bench6_4forms/run_4forms.py

# 向量臂（需要 OpenAI 兼容 /embeddings 端点）
EMB_BASE=http://127.0.0.1:1234/v1 EMB_MODEL=text-embedding-qwen3-embedding-4b \
  python docs/benchmarks/results/bench6_4forms/run_4forms.py
```

脚本从 `data/benchmarks/bench6-100-zh-en/{questions.jsonl,pool.jsonl}` 读题，结果写回本目录 `result_4forms.json`。

## 5 与仓内其它材料的关系

| 材料 | 关系 |
|---|---|
| [`data/benchmarks/bench6-100-zh-en/`](../../../../data/benchmarks/bench6-100-zh-en/) | 本补测的题集与六家主表 |
| [`docs/eval/横评_六家100题中英双查_v1.0.md`](../../../eval/横评_六家100题中英双查_v1.0.md) | 六家 zh−en 全为正的主表（本补测解释其来源） |
| [`docs/eval/第三方验证报告_LoCoMo_灵枢_.md`](../../../eval/第三方验证报告_LoCoMo_灵枢_.md) | 500 题上逐位复现 96.8/99.8/99.8，并指出增益来自中文表示层 |
| [`md_cg/semantic/REPRODUCE.md`](../../../../md_cg/semantic/REPRODUCE.md) | 桥接路线（臂②）与英文直接（臂③）的原始口径 |

## 6 许可

本目录的 `zh_nat.json` / `en_kw.json` 派生自 bench6（其上游为 LoCoMo，**CC BY-NC 4.0**），
因此同样按 **CC BY-NC 4.0** 提供：署名上游、非商业使用。
