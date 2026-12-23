"""Measure DocQuery end to end: upload the corpus, ask every question, score the answers.

    .venv/bin/python eval/run_eval.py                 # the 50 reported questions
    .venv/bin/python eval/run_eval.py --split dev     # the 20 used while tuning

It drives the real HTTP routes against a throwaway SQLite database, so your own data is untouched.
"""
import argparse
import json
import os
import pathlib
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scoring  # noqa: E402
from textpdf import text_to_pdf  # noqa: E402

PDF_DOCS = {"annual_report_2025", "lake_study"}   # uploaded as PDF so that path is tested too


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=["test", "dev"], default="test")
    ap.add_argument("--app-root", default=str(HERE.parent), help="folder holding backend/ (to score another version)")
    ap.add_argument("--out", default=None, help="results JSON path (default eval/results/<split>.json)")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    tmp = tempfile.TemporaryDirectory()
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp.name}/eval.db"
    os.environ["USE_PG_VECTOR"] = "0"
    os.environ["REDIS_URL"] = "redis://localhost:1/0"   # caching off: every question reaches the LLM
    sys.path.insert(0, args.app_root)

    from fastapi.testclient import TestClient
    from backend.app import db, models
    from backend.app.main import app

    items = [json.loads(line) for line in (HERE / "questions.jsonl").read_text().splitlines()]
    items = [i for i in items if i["split"] == args.split]

    with TestClient(app) as client:
        token = client.post("/signup", json={"email": "eval@example.com", "password": "EvalPassword1"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        for path in sorted((HERE / "corpus").glob("*.txt")):
            pdf = path.stem in PDF_DOCS
            data = text_to_pdf(path.read_text()) if pdf else path.read_bytes()
            resp = client.post("/upload", headers=headers, files={"file": (path.stem + (".pdf" if pdf else ".txt"), data)})
            resp.raise_for_status()

        def ask(item):
            started = time.time()
            resp = client.post("/query", headers=headers, json={"query": item["question"]})
            resp.raise_for_status()
            return item, resp.json(), time.time() - started

        started = time.time()
        with ThreadPoolExecutor(args.workers) as pool:
            replies = list(pool.map(ask, items))
        elapsed = time.time() - started

        session = db.SessionLocal()
        content = {c.id: " ".join(c.content.split()) for c in session.query(models.DocumentChunk)}
        session.close()

    results = []
    for item, body, seconds in replies:
        if "LLM is not" in body["answer"] or "LLM could not" in body["answer"]:
            sys.exit(f"No LLM answer for {item['id']}; is the model running?\n{body['answer'][:200]}")
        passages = [(s["filename"], content.get(s["chunk_id"], "")) for s in body["sources"]]
        found = [any(e["file"] == f and e["quote"] in c for f, c in passages) for e in item["evidence"]]
        results.append({
            "id": item["id"], "type": item["type"], "question": item["question"], "answer": body["answer"],
            "correct": scoring.is_correct(item, body["answer"]),
            "retrieved": all(found) if found else None, "seconds": round(seconds, 2),
        })

    groups = defaultdict(list)
    for r in results:
        groups[r["type"]].append(r["correct"])
    right, total = sum(r["correct"] for r in results), len(results)
    low, high = scoring.wilson(right, total)
    hits = [r["retrieved"] for r in results if r["retrieved"] is not None]
    summary = {
        "split": args.split, "model": os.environ.get("LLM_MODEL") or os.environ.get("OPENAI_MODEL") or "app default",
        "correct": right, "total": total, "accuracy": round(right / total, 3), "ci95": [round(low, 3), round(high, 3)],
        "retrieval_hit_rate": round(sum(hits) / len(hits), 3), "chunks_in_corpus": len(content),
        "mean_seconds": round(sum(r["seconds"] for r in results) / total, 2),
        "by_type": {k: f"{sum(v)}/{len(v)}" for k, v in groups.items()},
    }
    out = pathlib.Path(args.out) if args.out else HERE / "results" / f"{args.split}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "results": results}, indent=2) + "\n")

    for r in results:
        if not r["correct"]:
            print(f"WRONG {r['id']} [{r['type']}] retrieved={r['retrieved']}\n  Q: {r['question']}\n  A: {r['answer'][:300]}")
    print(json.dumps(summary, indent=2))
    print(f"\nAccuracy {right}/{total} = {right / total:.0%} (95% CI {low:.0%}-{high:.0%}), {elapsed:.0f}s")


if __name__ == "__main__":
    main()
