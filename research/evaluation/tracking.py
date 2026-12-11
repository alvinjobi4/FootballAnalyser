"""Frame-aligned box matching for labeled person tracks."""
import json
from pathlib import Path


def iou(a, b):
    overlap = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    union = area_a + area_b - overlap
    return overlap / union if union else 0


def evaluate(predictions: Path, ground_truth: Path, threshold=0.5):
    """Ground truth JSONL rows contain frame_index and persons [{id,bbox}]."""
    with predictions.open(encoding="utf-8") as source:
        predicted = {row["frame_index"]: row for row in map(json.loads, source)}
    totals = dict(ground_truth=0, matched=0, false_positives=0, false_negatives=0, id_switches=0)
    previous = {}
    with ground_truth.open(encoding="utf-8") as source:
        for row in map(json.loads, source):
            frame = predicted.get(row["frame_index"])
            if frame is None:
                raise ValueError("A labeled frame is absent from predictions.")
            truth = row["persons"]
            detections = [d for d in frame["detections"] if d["class"] == "person"]
            totals["ground_truth"] += len(truth)
            pairs = sorted(((iou(t["bbox"], d["bbox"]), ti, di) for ti, t in enumerate(truth)
                            for di, d in enumerate(detections)), reverse=True)
            used_t, used_d = set(), set()
            for overlap, ti, di in pairs:
                if overlap < threshold or ti in used_t or di in used_d:
                    continue
                used_t.add(ti)
                used_d.add(di)
                identity = truth[ti]["id"]
                observed = detections[di].get("track_id")
                if identity in previous and observed != previous[identity]:
                    totals["id_switches"] += 1
                previous[identity] = observed
            totals["matched"] += len(used_t)
            totals["false_negatives"] += len(truth) - len(used_t)
            totals["false_positives"] += len(detections) - len(used_d)
    count = totals["ground_truth"]
    totals["mota"] = (1 - (totals["false_negatives"] + totals["false_positives"] + totals["id_switches"]) / count) if count else None
    totals["detection_recall"] = totals["matched"] / count if count else None
    return totals
