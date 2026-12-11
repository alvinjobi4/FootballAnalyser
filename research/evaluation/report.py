"""Persist actual run rows and plot only observed metrics."""
import csv
import json
from collections import defaultdict
from pathlib import Path

from .metrics import score


def write_report(results_path: Path, annotations, reviews, output: Path):
    results = json.loads(results_path.read_text(encoding="utf-8"))["results"]
    references = {(a["clip_id"], a["question_id"]): a for a in annotations}
    rows = []
    for result in results:
        reference = references[result["clip_id"], result["question_id"]]
        review = reviews.get((result["run_id"], result["question_id"]))
        rows.append({"run_id": result["run_id"], "clip_id": result["clip_id"],
                     "question_id": result["question_id"], "question_type": result["question_type"],
                     "arm": result["arm"], "model": result["model"],
                     **score(result, reference, review)})
    output.mkdir(parents=True, exist_ok=True)
    (output / "metrics.json").write_text(json.dumps({"metrics": rows}, indent=2), encoding="utf-8")
    if rows:
        with (output / "metrics.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return rows


def chart(rows, output: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fields = ("tactical_accuracy", "factual_correctness", "unsupported_claim_rate",
              "evidence_grounding_accuracy", "timestamp_iou", "answerability_correct",
              "latency_seconds", "input_tokens", "output_tokens", "estimated_usd")
    by_arm = defaultdict(list)
    for row in rows:
        by_arm[row["arm"]].append(row)
    charted = []
    for metric in fields:
        observed = [(arm, [r[metric] for r in records if r.get(metric) is not None])
                    for arm, records in sorted(by_arm.items())]
        observed = [(arm, values) for arm, values in observed if values]
        if not observed:
            continue
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.bar([arm for arm, _ in observed], [sum(values)/len(values) for _, values in observed])
        for i, (_, values) in enumerate(observed):
            ax.text(i, sum(values)/len(values), f"n={len(values)}", ha="center", va="bottom")
        ax.set_ylabel(metric.replace("_", " "))
        ax.set_title(f"Observed {metric.replace('_', ' ')}")
        ax.tick_params(axis="x", labelrotation=18)
        fig.tight_layout()
        target = output / f"{metric}.png"
        fig.savefig(target, dpi=160)
        plt.close(fig)
        charted.append(target.name)
    return charted
