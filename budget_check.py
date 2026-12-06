"""Rerun the paired union of items capped on either deployment, with more room."""

import argparse
import json
from pathlib import Path
import requests
from run import generate, grade
from suite import suite

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("url", "model", "raw", "output"):
        parser.add_argument(arg)
    parser.add_argument(
        "--available",
        action="store_true",
        help="Start already-known capped pairs while the other host finishes the primary suite",
    )
    a = parser.parse_args()
    raw = Path(a.raw)
    data = [
        [json.loads(l) for l in (raw / (n + ".jsonl")).read_text().splitlines()]
        for n in ("workstation", "spark")
    ]
    lookup = {c["id"]: c for c in suite()}
    if not a.available:
        assert all(len(d) == len(lookup) for d in data)
    selected = {r["id"] for d in data for r in d if r.get("finish") == "length"}
    out = Path(a.output)
    done = (
        {json.loads(l)["id"] for l in out.read_text().splitlines()}
        if out.exists()
        else set()
    )
    sess = requests.Session()
    sess.trust_env = False
    for ident, c in lookup.items():
        if ident not in selected - done:
            continue
        c["cap"] = max(3072, c["cap"] * 2)
        row = {"id": ident, "model": a.model, "cap": c["cap"]}
        try:
            row.update(generate(sess, a.url, a.model, c))
            try:
                row["pass"] = grade(c, row)
            except (ValueError, TypeError):
                row["pass"] = False
        except (ValueError, requests.RequestException, RuntimeError) as exc:
            row.update(error=str(exc)[:120], **{"pass": False})
        with out.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(ident, row["pass"], row.get("finish"), flush=True)
