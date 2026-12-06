import argparse
import json
import os
import re
import subprocess
import time
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path

import requests
from suite import suite


def generate(session, url, model, c):
    req = dict(
        model=model,
        messages=c["messages"],
        temperature=0,
        top_p=1,
        max_tokens=c["cap"],
        stream=True,
        stream_options={"include_usage": True},
        chat_template_kwargs={"enable_thinking": c.get("thinking", False)},
    )
    if c.get("tools"):
        req.update(tools=c["tools"], tool_choice="auto")
    start = time.monotonic()
    content = []
    tools = {}
    first = last = None
    finish = None
    usage = {}
    reasoning_chars = 0
    with session.post(
        url.rstrip("/") + "/chat/completions", json=req, stream=True, timeout=(8, 240)
    ) as response:
        if not response.ok:
            raise RuntimeError(
                f"HTTP {response.status_code}: "
                + response.text[:200].split("data:image")[0]
            )
        for line in response.iter_lines(chunk_size=1):
            if not line.startswith(b"data: ") or line == b"data: [DONE]":
                continue
            event = json.loads(line[6:])
            usage = event.get("usage") or usage
            for choice in event.get("choices", []):
                delta = choice.get("delta") or {}
                txt = delta.get("content") or ""
                reason = delta.get("reasoning_content") or delta.get("reasoning") or ""
                calls = delta.get("tool_calls") or []
                if txt or reason or calls:
                    last = time.monotonic()
                    first = first or last
                content.append(txt)
                reasoning_chars += len(reason)
                for call in calls:
                    target = tools.setdefault(
                        call.get("index", 0), {"name": "", "arguments": ""}
                    )
                    func = call.get("function") or {}
                    for k in target:
                        target[k] += func.get(k) or ""
                finish = choice.get("finish_reason") or finish
    return dict(
        text="".join(content),
        calls=list(tools.values()),
        finish=finish,
        usage=usage,
        wall_s=time.monotonic() - start,
        ttft_s=first - start if first else None,
        decode_s=last - first if first else None,
        reasoning_chars=reasoning_chars,
    )


def code_pass(c, text):
    blocks = re.findall(
        r"\x60\x60\x60(?:python3?|py)?\s*\n(.*?)\x60\x60\x60", text, re.S | re.I
    )
    src = (blocks[0] if blocks else text).rstrip()
    if not re.search(r"^def " + re.escape(c["entry"]) + r"\s*\(", src, re.M):
        src = c["prompt"] + src
    program = src + "\n" + c["tests"] + "\ncheck(" + c["entry"] + ")\n"
    name = "paired-eval-" + uuid.uuid4().hex[:12]
    try:
        proc = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--name",
                name,
                "--network",
                "none",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--pids-limit",
                "16",
                "--memory",
                "128m",
                "--cpus",
                "1",
                "--user",
                "65534:65534",
                "-i",
                os.environ.get("EVAL_IMAGE", "python:3.11-alpine"),
                "python",
                "-I",
                "-B",
                "-",
            ],
            input=program,
            text=True,
            capture_output=True,
            timeout=8,
        )
        if proc.returncode in (125, 126, 127):
            raise RuntimeError("Docker runtime unavailable")
        return proc.returncode == 0
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return False


def grade(c, r):
    text = r["text"].strip()
    exp = c["expected"]
    kind = c["kind"]
    if kind == "code":
        return code_pass(c, text)
    if kind == "tool":
        return (
            len(r["calls"]) == 1
            and r["calls"][0]["name"] == exp["name"]
            and json.loads(r["calls"][0]["arguments"]) == exp["arguments"]
        )
    if kind == "json":
        return json.loads(text) == exp
    if kind == "word":
        return text.rstrip(".").strip().lower() == exp
    parts = re.split(r"(?i)\bFINAL\s*:", text)
    final = parts[-1].strip()
    boxed = re.findall(r"\\boxed\{([^{}]+)\}", final)
    if boxed:
        final = boxed[-1]
    elif len(parts) == 1:
        # Unmarked answers may only be a standalone value, never an intermediate calculation.
        final = final.splitlines()[-1] if final else ""
    final = final.strip(" *$\\()[]").strip().rstrip(".").strip(" *$\\()[]")
    if kind == "choice":
        return final.upper() == exp
    numeric = re.fullmatch(r"[+-]?(?:\d[\d,]*)(?:\.\d+)?", final)
    return bool(numeric) and Decimal(final.replace(",", "")) == Decimal(exp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("model")
    ap.add_argument("out")
    ap.add_argument("--group")
    args = ap.parse_args()
    out = Path(args.out)
    done = (
        {json.loads(line)["id"] for line in out.read_text().splitlines()}
        if out.exists()
        else set()
    )
    session = requests.Session()
    session.trust_env = False
    for c in suite():
        if c["id"] in done or args.group and not re.search(args.group, c["group"]):
            continue
        row = {"id": c["id"], "group": c["group"], "model": args.model}
        try:
            row.update(generate(session, args.url, args.model, c))
            try:
                row["pass"] = grade(c, row)
            except (ValueError, TypeError, InvalidOperation):
                row["pass"] = False
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            row.update(error=str(exc)[:240], **{"pass": False})
        with out.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(c["id"], row["pass"], row.get("finish", row.get("error", "")), flush=True)


if __name__ == "__main__":
    main()
