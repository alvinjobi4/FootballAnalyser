"""Automatic metrics never substitute for independent semantic judgments."""


def interval_iou(predicted, references):
    if not predicted or not references:
        return None
    scores = []
    for left, right in predicted:
        overlaps = []
        for a, b in references:
            union = max(right, b) - min(left, a)
            intersection = max(0, min(right, b) - max(left, a))
            overlaps.append(intersection / union if union > 0 else int(left == a))
        scores.append(max(overlaps))
    return sum(scores) / len(scores)


def score(result, annotation, review=None):
    answerable = annotation["answerable"]
    abstained = result["abstained"]
    predicted = result.get("intervals", [])
    references = annotation.get("intervals", [])
    localization = interval_iou(predicted, references)
    if localization is None and references:
        localization = 0
    metrics = {
        "appropriate_abstention": int(not answerable and abstained),
        "answerability_correct": int(abstained != answerable),
        "timestamp_iou": localization,
        "latency_seconds": result["latency_seconds"],
        "input_tokens": result.get("usage", {}).get("promptTokenCount"),
        "output_tokens": result.get("usage", {}).get("candidatesTokenCount"),
        "estimated_usd": result.get("estimated_usd"),
        "tactical_accuracy": None,
        "factual_correctness": None,
        "unsupported_claim_rate": None,
        "evidence_grounding_accuracy": None,
    }
    if review:
        metrics["tactical_accuracy"] = review["tactical_accuracy"]
        metrics["factual_correctness"] = review["factual_correctness"]
        if review["total_claims"]:
            metrics["unsupported_claim_rate"] = review["unsupported_claims"] / review["total_claims"]
        if review["total_citations"]:
            metrics["evidence_grounding_accuracy"] = review["grounded_citations"] / review["total_citations"]
    return metrics
