"""Measure search quality. `dev` was used for tuning; `test` was not."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from riail.search import Index


def evaluate(index, data, split):
    top1 = top3 = answered = 0
    misses = []
    for question, reg, gold in data[split]:
        out = index.ask(question)
        found = [(r["regulation"], r["article"]) for r in index.search(question)[0]]
        want = {(reg, a) for a in gold}
        top1 += bool(found) and found[0] in want
        ok = bool(want & set(found[:3]))
        top3 += ok
        answered += out["answered"]
        if not ok or not out["answered"]:
            misses.append((question, out["coverage"], found[:3]))
    outside = data[split + "_out_of_scope"]
    wrong = [q for q in outside if index.ask(q)["answered"]]
    n = len(data[split])
    return {"questions": n, "right_article_first": top1, "right_article_in_top_3": top3,
            "answered": answered, "out_of_scope": len(outside),
            "correctly_refused": len(outside) - len(wrong)}, misses, wrong


if __name__ == "__main__":
    data = json.loads((Path(__file__).parent / "questions.json").read_text("utf-8"))
    index = Index.load()
    for split in sys.argv[1:] or ["dev", "test"]:
        scores, misses, wrong = evaluate(index, data, split)
        print(split, json.dumps(scores))
        for m in misses:
            print("  missed:", *m)
        for q in wrong:
            print("  should have refused:", q, index.ask(q)["coverage"])
