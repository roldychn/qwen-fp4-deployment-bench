"""Seeded paired benchmark. Data files live in DATA (default ../data)."""

import base64
import gzip
import io
import json
import os
import random
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

DATA = Path(os.environ.get("DATA", "../data"))
SEED = 20261206
BBH = (
    "date_understanding",
    "logical_deduction_five_objects",
    "tracking_shuffled_objects_five_objects",
    "multistep_arithmetic_two",
)


def sample(items, n, name):
    return random.Random(str(SEED) + name).sample(list(enumerate(items)), n)


def case(group, ident, question, expected, kind="number", cap=768, **kwargs):
    return dict(
        group=group,
        id=f"{group}/{ident}",
        messages=[{"role": "user", "content": question}],
        expected=expected,
        kind=kind,
        cap=cap,
        **kwargs,
    )


def chart(i):
    rng = random.Random(82 + i)
    colors = ["blue", "green", "orange", "purple"]
    palette = ["#206ad3", "#11843b", "#f19018", "#853db2"]
    values = rng.sample(range(2, 13), 4)
    img = Image.new("RGB", (520, 340), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype("DejaVuSans.ttf", 18)
    for n in range(0, 13, 2):
        y = 290 - 19 * n
        draw.line((42, y, 500, y), fill="#c3c8cf")
        draw.text((5, y - 11), str(n), font=font, fill="black")
    for j, (name, val) in enumerate(zip(colors, values)):
        x = 64 + j * 109
        draw.rectangle((x, 290 - val * 19, x + 60, 290), fill=palette[j])
        draw.text((x, 298), name, font=font, fill="black")
    data = io.BytesIO()
    img.save(data, format="PNG")
    if i % 3 == 0:
        question = (
            "Which bar has the largest value? Return its English color name only."
        )
        expected = colors[values.index(max(values))]
        kind = "word"
    elif i % 3 == 1:
        question = "By how many units does the highest bar exceed the lowest? Return only an integer."
        expected = str(max(values) - min(values))
        kind = "number"
    else:
        question = (
            "Return only the sum of the blue and purple bar values as an integer."
        )
        expected = str(values[0] + values[3])
        kind = "number"
    return case(
        "Chart vision",
        i,
        [
            {"type": "text", "text": question},
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:image/png;base64,"
                    + base64.b64encode(data.getvalue()).decode()
                },
            },
        ],
        expected,
        kind,
        96,
    )


def suite():
    cases = []
    gsm = [json.loads(s) for s in (DATA / "gsm8k.jsonl").read_text().splitlines()]
    for idx, row in sample(gsm, 64, "gsm"):
        cases.append(
            case(
                "GSM8K",
                idx,
                row["question"]
                + "\nShow a brief calculation and end with FINAL: <number>.",
                row["answer"].split("#### ")[-1].replace(",", ""),
            )
        )
    for name in BBH:
        for idx, row in sample(
            json.loads((DATA / (name + ".json")).read_text())["examples"], 12, name
        ):
            opt = row["target"].startswith("(")
            cases.append(
                case(
                    "BBH " + name,
                    idx,
                    row["input"]
                    + "\nEnd with FINAL: "
                    + ("<option letter>." if opt else "<integer>."),
                    row["target"].strip("()"),
                    "choice" if opt else "number",
                )
            )
    maths = [json.loads(s) for s in (DATA / "math500.jsonl").read_text().splitlines()]
    ints = [
        r
        for r in maths
        if r["level"] >= 4
        and re.fullmatch(r"-?\d+", r["answer"])
        and "[asy]" not in r["problem"]
    ]
    for _, r in sample(ints, 16, "math"):
        q = r["problem"] + "\nEnd with FINAL: <integer>."
        for mode in [False, True]:
            cases.append(
                case(
                    "MATH L4-5 " + ("thinking" if mode else "direct"),
                    r["unique_id"],
                    q,
                    r["answer"],
                    cap=4096 if mode else 1024,
                    thinking=mode,
                )
            )
    code = [json.loads(line) for line in gzip.open(DATA / "humaneval.gz", "rt")]
    for _, r in sample(code, 32, "human"):
        cases.append(
            case(
                "HumanEval",
                r["task_id"],
                "Return the complete Python function with its signature. A single Python code block is allowed.\n"
                + r["prompt"],
                None,
                "code",
                1024,
                tests=r["test"],
                entry=r["entry_point"],
                prompt=r["prompt"],
            )
        )
    for i in range(16):
        rng = random.Random(9981 + i)
        rows = [
            (tag, rng.randint(1, 120), rng.randint(1, 98))
            for tag in ("青", "朱", "苍", "白", "紫", "黑")
        ]
        threshold = rng.randint(20, 75)
        items = sorted(
            (r for r in rows if r[2] >= threshold), key=lambda r: (-r[1], r[0])
        )
        expected = {"清单": [r[0] for r in items], "总量": sum(r[1] for r in items)}
        q = (
            f"下面每行依次是代号、数量、分数。保留分数大于等于{threshold}的行，数量从高到低，相同按代号 Unicode 升序。仅返回 JSON 对象，键“清单”为有序代号数组，“总量”为入选数量之和。\n"
            + "\n".join(f"{a} {b} {c}" for a, b, c in rows)
        )
        cases.append(
            case("Chinese structured instructions", i, q, expected, "json", 256)
        )
    for i in range(12):
        city = ["厦门", "杭州", "天津", "青岛"][i % 4]
        day = f"2027-03-{i + 1:02}"
        tool = "train_status" if i % 2 else "museum_hours"
        question = (
            "查询列车到站情况" if i % 2 else "查询博物馆开放时间"
        ) + f"，城市{city}，日期{day}。请使用合适的工具。"
        tools = [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": desc,
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "city": {"type": "string"},
                            "date": {"type": "string", "description": "ISO date"},
                        },
                        "required": ["city", "date"],
                    },
                },
            }
            for name, desc in [
                ("train_status", "查询指定城市的列车到站"),
                ("museum_hours", "查询指定城市的博物馆开放时间"),
            ]
        ]
        cases.append(
            case(
                "Native tool calls",
                i,
                question,
                {"name": tool, "arguments": {"city": city, "date": day}},
                "tool",
                256,
                tools=tools,
            )
        )
    for i in range(12):
        rng = random.Random(716 + i)
        items = rng.sample(range(100, 999), 4)
        c = case(
            "Multi-turn correction",
            i,
            "仅输出最终清单的 JSON 数组（整数），保留原顺序。",
            [items[3], items[1]],
            "json",
            128,
        )
        c["messages"] = [
            {
                "role": "user",
                "content": f"登记物品清单，顺序为 {items[0]}、{items[1]}、{items[2]}。",
            },
            {"role": "assistant", "content": "已记录。"},
            {"role": "user", "content": f"更正：末项删除，首项替换为 {items[3]}。"},
            {"role": "assistant", "content": "已更新。"},
            *c["messages"],
        ]
        cases.append(c)
    for count in (350, 1600, 5000):
        for depth in (0.08, 0.5, 0.92):
            rng = random.Random(f"{count}/{depth}")
            lines = [
                f"R{j:05} | batch {rng.randrange(100000, 999999)} | lane {rng.randrange(10, 99)}"
                for j in range(count)
            ]
            targets = [
                round((count - 1) * depth),
                round((count - 1) * ((depth + 0.37) % 1)),
            ]
            expected = [int(lines[j].split("batch ")[1].split(" ")[0]) for j in targets]
            q = (
                "Read this shipment ledger.\n"
                + "\n".join(lines)
                + "\nReturn only a JSON array with the two batch numbers for "
                + ", then ".join(f"R{j:05}" for j in targets)
                + "."
            )
            cases.append(
                case(
                    "Long-context two-key retrieval",
                    f"{count}-{depth}",
                    q,
                    expected,
                    "json",
                    128,
                )
            )
    cases.extend(chart(i) for i in range(12))
    knowledge = [
        json.loads(s) for s in (DATA / "mmlupro.jsonl").read_text().splitlines()
    ]
    for subject in (
        "math",
        "economics",
        "psychology",
        "business",
        "philosophy",
        "history",
    ):
        for _, r in sample(
            [r for r in knowledge if r["category"] == subject], 10, subject
        ):
            options = "\n".join(
                f"({chr(65 + j)}) {text}" for j, text in enumerate(r["options"])
            )
            q = r["question"] + "\n" + options + "\nEnd with FINAL: <option letter>."
            cases.append(
                case(
                    "MMLU-Pro " + subject,
                    r["question_id"],
                    q,
                    r["answer"],
                    "choice",
                    768,
                )
            )
    for i in range(12):
        rng = random.Random(1223 + i)
        city = rng.choice(["青岚", "白沙", "平湾"])
        old, new, other = rng.sample(range(120, 900), 3)
        ids = rng.sample(range(101, 999), 4)
        docs = [
            f"[{ids[0]}] 6月2日草案：{city}站调拨数量拟为{old}件。",
            f"[{ids[1]}] 6月4日签发生效单：{city}站最终调拨数量为{new}件。",
            f"[{ids[2]}] 6月5日聊天：有人建议把{city}站的数量调整到{other}件，尚未获批。",
            f"[{ids[3]}] 6月6日周报：海风站已签收{other}件。",
        ]
        rng.shuffle(docs)
        absent = i % 3 == 0
        q = (
            "Only signed approvals count. Use only these sources.\n"
            + "\n".join(docs)
            + "\nQuestion: What is the approved "
            + ("arrival time" if absent else "quantity")
            + f" for {city} station? Return exactly a JSON object with keys value and source. Use integer document IDs and integer quantities. If unsupported, both values must be null."
        )
        cases.append(
            case(
                "Bilingual grounded QA",
                i,
                q,
                {"value": None, "source": None}
                if absent
                else {"value": new, "source": ids[1]},
                "json",
                192,
            )
        )
    return cases
