"""Re-apply scoring.py to saved answers, without calling the LLM: python eval/rescore.py eval/results/test.json"""
import json
import pathlib
import sys
from collections import defaultdict

import scoring

HERE = pathlib.Path(__file__).resolve().parent
items = {i["id"]: i for i in map(json.loads, (HERE / "questions.jsonl").read_text().splitlines())}
for name in sys.argv[1:]:
    path = pathlib.Path(name)
    data = json.loads(path.read_text())
    groups = defaultdict(list)
    for r in data["results"]:
        r["correct"] = scoring.is_correct(items[r["id"]], r["answer"])
        groups[r["type"]].append(r["correct"])
    right, total = sum(r["correct"] for r in data["results"]), len(data["results"])
    data["summary"].update(
        correct=right, accuracy=round(right / total, 3), ci95=[round(x, 3) for x in scoring.wilson(right, total)],
        by_type={k: f"{sum(v)}/{len(v)}" for k, v in groups.items()})
    path.write_text(json.dumps(data, indent=2) + "\n")
    print(f"{path.name}: {right}/{total} {data['summary']['by_type']}")
