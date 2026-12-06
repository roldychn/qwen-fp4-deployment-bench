"""Summarize paired results and publish clean row-level metrics without answer keys."""

import hashlib
import json
import math
import re
import statistics as st
import sys
from pathlib import Path
from collections import defaultdict

from run import grade
from suite import suite


def median(values):
    return round(st.median(values), 3) if values else None


def mcnemar(a, b):
    n = a + b
    return (
        min(1, 2 * sum(math.comb(n, j) for j in range(min(a, b) + 1)) / 2**n)
        if n
        else 1
    )


def summarize(root, output):
    cases = {c["id"]: c for c in suite()}
    groups = defaultdict(list)
    for c in cases.values():
        groups[c["group"]].append(c["id"])
    data = {}
    public = []
    for model in ["workstation", "spark"]:
        raw = [
            json.loads(s) for s in (root / f"{model}.jsonl").read_text().splitlines()
        ]
        rows = {r["id"]: r for r in raw}
        assert len(rows) == len(raw) == len(cases) and set(rows) == set(cases)
        for k, r in rows.items():
            c = cases[k]
            if c["kind"] in ("number", "choice") and not r.get("error"):
                r["pass"] = grade(c, r)
            usage = r.get("usage", {})
            record = {
                key: r.get(key)
                for key in (
                    "id",
                    "group",
                    "model",
                    "pass",
                    "finish",
                    "ttft_s",
                    "wall_s",
                    "decode_s",
                )
            }
            record.update(
                prompt_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                reasoning_observed=bool(r.get("reasoning_chars")),
                answer_sha256=hashlib.sha256(r.get("text", "").encode()).hexdigest(),
                error=(
                    re.match(r"HTTP \d{3}", r["error"]).group()
                    if re.match(r"HTTP \d{3}", r.get("error", ""))
                    else ("request or grader error" if r.get("error") else None)
                ),
            )
            prompt_spec = {
                "messages": c["messages"],
                "tools": c.get("tools", []),
                "thinking": c.get("thinking", False),
                "max_tokens": c["cap"],
            }
            packed = json.dumps(
                prompt_spec, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode()
            record["request_sha256"] = hashlib.sha256(packed).hexdigest()
            if c["kind"] == "tool":
                record["submitted_calls"] = r.get("calls", [])
            elif c["kind"] != "code" and "text" in r:
                lines = r["text"].strip().splitlines()
                record["answer_tail"] = lines[-1][:160] if lines else ""
            if c["kind"] == "json":
                content = r.get("text", "").strip()
                fence = re.fullmatch(
                    r"```(?:json)?\s*\n(.*?)\n?```", content, re.I | re.S
                )
                try:
                    decoded = json.loads(fence.group(1) if fence else content)
                    if c["group"] == "Long-context two-key retrieval" and isinstance(
                        decoded, list
                    ):
                        decoded = [
                            int(x) if isinstance(x, str) and x.isdecimal() else x
                            for x in decoded
                        ]
                    record["format_tolerant_pass"] = decoded == c["expected"]
                except (ValueError, TypeError):
                    record["format_tolerant_pass"] = False
            public.append(record)
        data[model] = rows
    results = {}
    for group, ids in list(groups.items()) + [("All", list(cases))]:
        ws = data["workstation"]
        sp = data["spark"]
        both = sum(ws[k]["pass"] and sp[k]["pass"] for k in ids)
        a = sum(ws[k]["pass"] for k in ids)
        b = sum(sp[k]["pass"] for k in ids)
        results[group] = dict(
            n=len(ids),
            workstation=a,
            spark=b,
            both=both,
            ws_only=a - both,
            spark_only=b - both,
        )
        if group.startswith(("GSM8K", "BBH ", "MMLU-Pro ", "HumanEval", "MATH L4-5")):
            results[group]["exact_unadjusted_p"] = mcnemar(a - both, b - both)
    perf_results = {}
    perf_rows = []
    for model in data:
        perf = [
            json.loads(s)
            for s in (root / f"{model}-perf.jsonl").read_text().splitlines()
            if s
        ]
        for task in sorted(set(r["workload"] for r in perf) - {"warmup"}):
            selected = [r for r in perf if r["workload"] == task]
            assert len(selected) == 4
            for r in selected:
                u = r["usage"]
                perf_rows.append(
                    dict(
                        model=model,
                        task=task,
                        order=r["repetition"],
                        ttft_s=r["ttft_s"],
                        wall_s=r["wall_s"],
                        output_tokens=u["completion_tokens"],
                        prompt_tokens=u["prompt_tokens"],
                        finish=r["finish"],
                        decode_tok_s=(u["completion_tokens"] - 1) / r["decode_s"],
                    )
                )
            grp = [x for x in perf_rows if x["model"] == model and x["task"] == task]
            perf_results.setdefault(task, {})[model] = {
                k: median([r[k] for r in grp])
                for k in ["ttft_s", "wall_s", "decode_tok_s", "output_tokens"]
            }
    output.mkdir(exist_ok=True, parents=True)
    budget = []
    selected = {
        r["id"]
        for rows in data.values()
        for r in rows.values()
        if r.get("finish") == "length"
    }
    for model in data:
        path = root / f"{model}-budget.jsonl"
        if not path.exists():
            continue
        rows = [json.loads(l) for l in path.read_text().splitlines()]
        assert len(rows) == len(selected) and {r["id"] for r in rows} == selected
        for r in rows:
            budget.append(
                dict(
                    model=model,
                    id=r["id"],
                    cap=r["cap"],
                    first_cap=cases[r["id"]]["cap"],
                    first_pass=data[model][r["id"]]["pass"],
                    first_finish=data[model][r["id"]].get("finish"),
                    answer_sha256=hashlib.sha256(
                        r.get("text", "").encode()
                    ).hexdigest(),
                    request_or_grader_error=bool(r.get("error")),
                    rerun_pass=r["pass"],
                    finish=r.get("finish"),
                    tokens=r.get("usage", {}).get("completion_tokens"),
                )
            )
    if budget:
        (output / "budget-check.json").write_text(json.dumps(budget, indent=2) + "\n")
    for name, val in [
        ("scores", results),
        ("performance", perf_results),
        ("performance-runs", perf_rows),
    ]:
        (output / (name + ".json")).write_text(
            json.dumps(val, ensure_ascii=False, indent=2) + "\n"
        )
    (output / "items.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in public)
    )


if __name__ == "__main__":
    summarize(Path(sys.argv[1]), Path(sys.argv[2]))
