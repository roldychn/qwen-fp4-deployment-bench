# Methods and reproduction

Each endpoint received the same input messages, image bytes, task order, token cap, tool schemas and chat-template thinking request for a given item. Service-specific tokenization and templates remain in effect. Each host handled one benchmark request at a time. Other normal activity on the hosts could continue. All prompts use public examples or deterministic generated data. Every item receives one generation. A wrong answer, a timeout, an unsupported modality, and an invalid tool call all count as failures in the end-to-end table. The item file distinguishes transport errors from returned answers.

## Sampling and scoring

| Family | Cases per deployment | Protocol |
|---|---:|---|
| GSM8K | 64 | Uniform seeded test sample. Zero-shot. Final numeric answer, up to 768 output tokens. |
| BIG-Bench Hard | 48 | 12 each from date understanding, five-object deduction, five-object tracking, and two-step multistep arithmetic. Final letter or number. |
| MATH-500 | 16 × 2 | Same 16 level 4–5 problems with integer gold answers and no Asymptote diagrams. Direct mode gets 1,024 output tokens and thinking mode 4,096. The comparison reflects this joint change in mode and budget. |
| HumanEval | 32 | One complete-function generation, up to 1,024 tokens. Pass if the program passes the original task's check function. A fenced block or plain code is accepted. The grader also accepts function-body completions. All 32 canonical solutions passed the same grader. |
| MMLU-Pro | 60 | Ten test questions per subject across math, economics, psychology, business, philosophy and history. Zero-shot with a final letter. |
| Chinese structured instructions | 16 | Filter rows, sort under two keys and sum quantities. Exact JSON fields, values and array order. |
| Bilingual grounded QA | 12 | Read Chinese draft, signed approval, later suggestion and irrelevant-site record. Answer an English question in JSON with value and evidence ID. Four questions lack supporting evidence and require two nulls. |
| Native tool calls | 12 | Choose one of two tools with auto tool choice. Match the actual API tool name and parsed arguments. Each prompt supplies a Chinese city and date. |
| Multi-turn correction | 12 | Fixed prior user and assistant turns, including an edit to an ordered list. Exact final JSON array. |
| Long-context retrieval | 9 | Three ledger sizes and three insertion depths. Retrieve two independently positioned batch IDs in order. Both IDs are required. Measured input token counts appear per item. |
| Chart vision | 12 | Read a PNG bar chart. Four each for maximum category, range, and sum of two bars. Charts use labeled axes and no numeric labels on the bars. |
| **Total** | **309** | **293 distinct inputs counting the 16 repeated MATH problems once.** |

Sampling uses a fixed seed and family name, or a fixed per-item seed for generated tasks. Fetching verifies SHA-256 checksums. Official test samples are known public data and training overlap is possible. The 309-case total weights families by their sample sizes and includes repeated MATH prompts. Task-specific results are more informative than a general capability ranking. Generated tasks test specific skills and often share templates. The experiment covers fixed multi-turn history and native function calling. It does not establish reliability on autonomous software projects or the full advertised context windows.

Temperature is zero and top-p is one. Model-specific generation defaults that are not set in the request are left to each deployment. Except for the thinking arm of MATH, the request sets `enable_thinking=false`. The published item file records whether the server actually emitted reasoning text. The scorer reads only the final answer channel or native tool calls. Numeric and choice scoring uses the explicit final answer when present, accepts a boxed answer, or checks a last-line answer. Raw format instructions are strict for the JSON tasks. For a truncated response the available final answer is scored normally. A partial calculation or unfinished reasoning alone does not earn credit.

## Speed measurements

Client-side streaming timing uses the workstation clock. The Spark client reaches its API across the LAN. The first nonempty content, reasoning or tool delta marks TTFT. Approximate decode tok/s uses (server-reported completion tokens minus one) divided by the interval from first to last content delta. Speculative token bursts, tokenizer differences and stop tokens can affect this estimate. Wall time includes HTTP and streaming overhead. Each of four prompts runs four times in a seeded interleaved order after one separate warm-up call. Output is capped at 512 tokens. Subsequent repetitions can use prefix caches. The median per prompt is reported. These are single-stream application measurements.

## Run

Python 3.11 or later, DejaVu Sans and Docker are required. Run from this repository root. `DATA` can override the default data location. The example uses one server at a time. Substitute each deployment's own URL and served alias.

```bash
python -m pip install -r requirements.txt
python prepare.py --data ../data
docker pull python:3.11-alpine
export EVAL_IMAGE=python@sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1
mkdir -p raw
python run.py "$WORKSTATION_BASE_V1" "$WORKSTATION_MODEL" raw/workstation.jsonl
python run.py "$SPARK_BASE_V1" "$SPARK_MODEL" raw/spark.jsonl
python perf.py "$WORKSTATION_BASE_V1" "$WORKSTATION_MODEL" raw/workstation-perf.jsonl
python perf.py "$SPARK_BASE_V1" "$SPARK_MODEL" raw/spark-perf.jsonl
python budget_check.py "$WORKSTATION_BASE_V1" "$WORKSTATION_MODEL" raw raw/workstation-budget.jsonl
python budget_check.py "$SPARK_BASE_V1" "$SPARK_MODEL" raw raw/spark-budget.jsonl
python summarize.py raw reproduced-results
```

The HumanEval container has no network or host mounts, runs as an unprivileged user, and has time, process and memory limits. The repository supplies prompts/generators, source checksums, item IDs, answer hashes, short answer tails, scores and timings. Upstream datasets retain their respective terms and are downloaded separately. The benchmark stores full visible generations locally and discards private reasoning text.

## Community and dataset references

The separate decode workloads and reporting convention follow a GB10 community comparison that timed math, code and free prose on one request at a time. Different runtimes and KV-cache settings limit direct comparisons to its published speeds. [GB10 community measurements](https://forums.developer.nvidia.com/t/391154)

The academic tasks use public data from [GSM8K](https://github.com/openai/grade-school-math), [BIG-Bench Hard](https://github.com/suzgunmirac/BIG-Bench-Hard), [MATH-500](https://huggingface.co/datasets/HuggingFaceH4/MATH-500), [HumanEval](https://github.com/openai/human-eval) and [MMLU-Pro](https://github.com/TIGER-AI-Lab/MMLU-Pro). The long-context task uses the length/depth principle explored in [RULER](https://github.com/NVIDIA/RULER). It is a custom two-key lookup task.

The item file also contains a secondary content check for JSON tasks. It removes a single enclosing Markdown code fence. For ledger IDs only, it also accepts equivalent quoted digit strings. It preserves order, field names and values. This helps readers distinguish missing facts from answers that would break a strict downstream parser. The primary score always uses the original strict JSON contract.

## Output-budget sensitivity

After the fixed-budget round, take the union of every item hitting its output cap on either endpoint. Rerun every selected item once on **both** deployments with the same sampling and thinking setting, increasing the cap to the greater of 3,072 tokens or twice the original limit. The primary table retains all initial scores. The follow-up reports what a caller with a larger output allowance would have observed. Selection is outcome-dependent and the follow-up is descriptive. Use `python budget_check.py "$BASE_V1" "$MODEL" raw raw/model-budget.jsonl` after both main files are complete.

For the individual public-data slices, the JSON summary includes an exploratory two-sided exact McNemar p-value based on discordant pairs. It has no multiplicity adjustment. The report draws conclusions from observed counts and paired wins. The pooled, partly repeated set has no pooled significance test.
