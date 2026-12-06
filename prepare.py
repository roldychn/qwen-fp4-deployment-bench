"""Fetch public data, verify exact bytes, convert the official MMLU-Pro parquet locally."""

import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

URLS = {
    "gsm8k.jsonl": "https://raw.githubusercontent.com/openai/grade-school-math/3101c7d5072418e28b9008a6636bde82a006892c/grade_school_math/data/test.jsonl",
    "humaneval.gz": "https://raw.githubusercontent.com/openai/human-eval/b9453e8f1865df0a0057a1383767caa400acfbcf/data/HumanEval.jsonl.gz",
    "math500.jsonl": "https://huggingface.co/datasets/HuggingFaceH4/MATH-500/resolve/6e4ed1a2a79af7d8630a6b768ec859cb5af4d3be/test.jsonl",
    "mmlupro.parquet": "https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/resolve/b189ec765aa7ed75c8acfea42df31fdae71f97be/data/test-00000-of-00001.parquet",
}
for name in [
    "date_understanding",
    "logical_deduction_five_objects",
    "tracking_shuffled_objects_five_objects",
    "multistep_arithmetic_two",
]:
    URLS[name + ".json"] = (
        f"https://raw.githubusercontent.com/suzgunmirac/BIG-Bench-Hard/9ee07bd481feebf959a6b59d61ea57bdcf30964d/bbh/{name}.json"
    )

if __name__ == "__main__":
    import pyarrow.parquet as pq

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../data")
    args = ap.parse_args()
    root = Path(args.data)
    root.mkdir(exist_ok=True, parents=True)
    hashes = json.loads(Path(__file__).with_name("data-hashes.json").read_text())
    for name, url in URLS.items():
        dest = root / name
        if not dest.exists():
            with urllib.request.urlopen(url, timeout=60) as r:
                blob = r.read()
            if hashlib.sha256(blob).hexdigest() != hashes[name]:
                raise ValueError(name + " changed upstream")
            dest.write_bytes(blob)
        if hashlib.sha256(dest.read_bytes()).hexdigest() != hashes[name]:
            raise ValueError(name + " checksum mismatch")
    rows = pq.read_table(
        root / "mmlupro.parquet",
        columns=["question_id", "question", "options", "answer", "category"],
    ).to_pylist()
    (root / "mmlupro.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
