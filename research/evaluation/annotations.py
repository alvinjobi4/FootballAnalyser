"""Annotation templates and independent reviewer decisions."""
import json
from pathlib import Path


def load(path: Path):
    rows = json.loads(path.read_text(encoding="utf-8"))["questions"]
    ids = set()
    for row in rows:
        key = (row["clip_id"], row["question_id"])
        if key in ids or not row["question"].strip():
            raise ValueError("Question IDs must be unique per clip and nonempty.")
        ids.add(key)
        if row.get("answerable") not in (True, False):
            raise ValueError("Annotate answerability explicitly.")
        for interval in row.get("intervals", []):
            if len(interval) != 2 or not 0 <= interval[0] <= interval[1]:
                raise ValueError("Invalid ground-truth interval.")
    return rows


def review_template(results: Path, output: Path):
    runs = json.loads(results.read_text(encoding="utf-8"))["results"]
    rows = []
    for run in runs:
        rows.append({"run_id": run["run_id"], "question_id": run["question_id"],
                     "reviewer": "", "tactical_accuracy": None, "factual_correctness": None,
                     "unsupported_claims": None, "total_claims": None,
                     "grounded_citations": None, "total_citations": None, "notes": ""})
    output.write_text(json.dumps({"reviews": rows}, indent=2), encoding="utf-8")


def load_reviews(path: Path):
    reviews = json.loads(path.read_text(encoding="utf-8"))["reviews"]
    decisions = {}
    for item in reviews:
        if not item["reviewer"].strip():
            continue
        key = (item["run_id"], item["question_id"])
        if key in decisions:
            raise ValueError("Adjudicate multiple reviewer records before scoring.")
        for field in ("tactical_accuracy", "factual_correctness"):
            if item[field] is not None and not 0 <= item[field] <= 1:
                raise ValueError("Accuracy judgments must be between zero and one.")
        for count, total in (("unsupported_claims", "total_claims"), ("grounded_citations", "total_citations")):
            if item[count] is not None and not 0 <= item[count] <= item[total]:
                raise ValueError("Invalid reviewed count.")
        decisions[key] = item
    return decisions
