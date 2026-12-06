"""Four warmed repetitions per workload, one request in flight per tested instance."""

import argparse
import json
import random
from pathlib import Path
import requests
from run import generate

PROMPTS = {
    "math": "A rectangular garden has perimeter 160 and one side must border an existing wall. Only three sides need fencing, and 100 units of fencing are available. Analyze the constraints and show all feasible combinations for integer side lengths and which maximizes area. Explain in approximately 250 words.",
    "code": "Write a complete standalone Python implementation of a stable external merge sort on UTF-8 text records, using temporary files and heapq. Include a reproducible example. Aim for around 250 words of code and comments.",
    "prose": "Write a vivid 250-word story about a clock repairer who finds an inscription beneath a gear. Use dialogue and an unexpected ending.",
    "Chinese analysis": "用约三百个汉字给图书馆写一份周末排班分析。上午客流翻倍，下午亲子活动需要两人，现有四名员工，每人需要一次连续休息。给出时间表、一个取舍和一个应急方案。",
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("model")
    ap.add_argument("out")
    a = ap.parse_args()
    sess = requests.Session()
    sess.trust_env = False
    seq = list(PROMPTS) * 4
    random.Random(488).shuffle(seq)
    for i, key in enumerate(["warmup"] + seq):
        c = {
            "messages": [{"role": "user", "content": PROMPTS.get(key, "Say ready.")}],
            "cap": 512 if i else 16,
        }
        row = generate(sess, a.url, a.model, c)
        row.update(workload=key, repetition=i)
        with Path(a.out).open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
