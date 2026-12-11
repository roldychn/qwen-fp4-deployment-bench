# Qwen3.8 Flash-Next on RTX PRO 6000 vs Qwen4-35B-A3B on one DGX Spark

[中文报告](README.zh-CN.md)

**December 6, 2026.** I ran 309 paired capability cases per deployment. The workstation passed **247/309** and the Spark passed **243/309** under the original output budgets. Both passed 222 of the same cases. 25 were unique wins for the workstation and 21 for the Spark.

Under the original output caps, Qwen4 answered 49/60 MMLU-Pro questions and all 48 BBH items correctly. Flash-Next scored 38/60 and 46/48 respectively. Flash-Next followed all 12 multi-turn corrections with valid JSON, versus 4/12 for Qwen4. Removing a single enclosing Markdown fence yielded all 12 correct lists on both. On bilingual evidence QA, the strict parser accepted 1/12 vs 0/12; removing that fence yielded 12/12 vs 5/12 with the correct value and evidence ID. Both returned the correct native tool name and arguments in 12/12 cases.

The clearest visual gap was reading values from bar charts. Both systems named the tallest bar in all four trials. Flash-Next also passed all eight range/sum questions. Qwen4 passed two of four ranges and none of four sums. On the harder integer math sample, both solved all 16 with thinking enabled and a 4,096-token allowance. HumanEval was close: 31 vs 30 of 32 programs passed the original tests.

The ledger was more discriminating than a single needle. With forgiving parsing, Flash-Next recovered both values in order on 8/9 prompts and Qwen4 on 2/9. A strict JSON integration would accept only 1/9 and 0/9 respectively. These are nine specific two-key lookups at three lengths, and the detailed table gives the evidence at each length.


![Accuracy by task and median single-stream decode throughput](results/comparison.png)

## What was tested

| | Workstation | DGX Spark |
|---|---|---|
| Checkpoint | [NVIDIA Qwen3.8-Flash-Next-FP4-Local](https://huggingface.co/nvidia/Qwen3.8-Flash-Next-FP4-Local/tree/b9ce18a6887e18c089fdea8509a33e63429a3300) | [RadixArk Qwen4-35B-A3B-NVFP4](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4/tree/7d83fac3c8f038eebf69d6373e332853fb5001a7) |
| Hardware | RTX PRO 6000 Blackwell Workstation Edition, 96 GB discrete GPU | GB10, 128 GB unified system |
| Serving | vLLM build `0.1.dev21830+g8244d1c44`, MTP 3, PLE host offload | SGLang `0.5.24.dev1+gcd1dc28`, RadixArk DFlash2 draft, PLE on device |
| KV cache / advertised context | FP8 / 262,144 | BF16 / 1,048,576 |
| Driver | 595.99.02 | 580.178.04 |

The Spark server reported a total KV token budget of 472,704 when queried. The API model limit and the available KV budget measure different things. Our longest actual inputs are reported below. Hardware, model architecture, serving engine, speculation and KV precision change together. These measurements describe the two installed systems. Isolating quantization loss would require the corresponding full-precision baselines.

## Capability results

| Task | Paired cases | Qwen3.8 / workstation | Qwen4 / Spark | Only Qwen3.8 / only Qwen4 |
|---|---:|---:|---:|---:|
| GSM8K | 64 | 60 | 62 | 1 / 3 |
| BIG-Bench Hard | 48 | 46 | 48 | 0 / 2 |
| MATH-500 hard integer subset, direct | 16 | 12 | 14 | 0 / 2 |
| Same MATH items, thinking | 16 | 16 | 16 | 0 / 0 |
| HumanEval, executable pass@1 | 32 | 31 | 30 | 2 / 1 |
| MMLU-Pro, six subjects | 60 | 38 | 49 | 2 / 13 |
| Chinese structured JSON | 16 | 6 | 2 | 4 / 0 |
| Bilingual evidence QA | 12 | 1 | 0 | 1 / 0 |
| Native tool calls | 12 | 12 | 12 | 0 / 0 |
| Multi-turn list correction | 12 | 12 | 4 | 8 / 0 |
| Long retrieval, strict JSON | 9 | 1 | 0 | 1 / 0 |
| Chart vision | 12 | 12 | 6 | 6 / 0 |
| **Total** | 309 | 247 | 243 | 25 / 21 |

There were **0 / 0 request or grader errors** and **25 / 3 capped responses**, in workstation / Spark order. Subject-level MMLU-Pro and BBH scores, sample IDs, answer hashes and timing details are in the [results directory](results/). Public test overlap with training is possible. Small task slices and repeated templates limit generalization.

**Formatting vs retrieval.** On the nine two-key ledger prompts, the workstation received 7,394–105,044 input tokens and the Spark 7,405–105,055. After allowing one enclosing Markdown fence and equivalent quoted numeric IDs, the correct values in order appeared in **8/9 vs 2/9**. For Chinese filtering and aggregation, allowing the fence alone gives **12/16 vs 5/16**. The table above retains the strict parser result.

| Ledger rows | Input tokens | Strict passes | Content passes | Median first content delta (s) |
|---:|---:|---:|---:|---:|
| 350 | 7,394 / 7,405 | 0/3 / 0/3 | 2/3 / 1/3 | 0.50 / 2.05 |
| 1600 | 33,644 / 33,655 | 0/3 / 0/3 | 3/3 / 1/3 | 2.02 / 9.46 |
| 5000 | 105,044 / 105,055 | 1/3 / 0/3 | 3/3 / 0/3 | 6.54 / 30.31 |

**Output-budget check.** At least one endpoint hit its cap on 26 distinct cases. Both reran that entire subset with a higher cap and identical thinking settings. Workstation **1/26 → 22/26**, Spark **17/26 → 16/26**. On MMLU-Pro, substituting only these reruns and retaining all uncapped pairs changes **38/60 vs 49/60** to **52/60 vs 47/60**. This is a selective-retry policy. The initial scores and the paired follow-up are both available in [budget-check.json](results/budget-check.json).

## Speed and responsiveness

Each cell lists **workstation / Spark**. One active benchmark stream per host, four repetitions per workload, client-side medians. Repeated prompts may hit the prefix cache. Output length, speculative acceptance and the workload all affect latency. The two hosts were available for normal use during the experiment.

| Workload | Decode tok/s | First content delta (s) | End-to-end (s) | Output tokens |
|---|---:|---:|---:|---:|
| math | 242.0 / 65.4 | 0.028 / 0.174 | 1.77 / 7.24 | 423 / 501.5 |
| code | 250.7 / 75.9 | 0.028 / 0.139 | 2.07 / 6.93 | 512 / 512 |
| prose | 196.8 / 38.2 | 0.028 / 0.173 | 2.30 / 10.21 | 448 / 381 |
| Chinese analysis | 152.2 / 55.1 | 0.027 / 0.109 | 1.12 / 5.34 | 168 / 269.5 |

The performance prompts measure timing only. We did not grade their writing style. [Per-run measurements](results/performance-runs.json)

## Reproduction

[Methods, exact task definitions and run commands](METHODOLOGY.md) · [Item-level data](results/items.jsonl) · [Source checksums](data-hashes.json) · [Published community comparison that motivated the workload split](https://forums.developer.nvidia.com/t/391154)
---

## Part of the Blackwell Local Agent Stack

This repository is part of a modular stack exploring how to amplify local and frontier agents on NVIDIA Blackwell ([overview](https://github.com/roldychn)):

- **Memory & Anti-Compaction (CPU / DGX Spark)**: [elephas](https://github.com/roldychn/elephas) — calibrated NVFP4 multimodal RAG, revision chains, `context_pack`, and compaction-drift repair over MCP
- **Local Model Serving & Eval**: [qwen-fp4-deployment-bench](https://github.com/roldychn/qwen-fp4-deployment-bench) — paired capability, long-context, vision & throughput measurements on DGX Spark and RTX PRO 6000
- **Observability**: [terminal-monitor](https://github.com/roldychn/terminal-monitor) — read-only terminal telemetry for local/remote GPUs, vLLM, and agent usage
- **Local Agents in Action**: [nightjar](https://github.com/roldychn/nightjar) (bounded local-model home-network watchman) · [sparky-artificial-life](https://github.com/roldychn/sparky-artificial-life) (continuous embodied experiment on DGX Spark)
