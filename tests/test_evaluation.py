import json
import tempfile
import unittest
from pathlib import Path

from research.evaluation.annotations import load, review_template
from research.evaluation.datasets import load_manifest
from research.evaluation.metrics import interval_iou, score
from research.evaluation.runner import ARMS, run
from research.evaluation.tracking import evaluate


ROOT = Path(__file__).resolve().parents[1]
VIDEO = ROOT / "storage/validation/soccer.mp4"
TRACKING = ROOT / "storage/validation/tracking.jsonl"


class TestProvider:
    model = "local-test-provider"

    def generate(self, prompt, parts):
        return {"candidates": [{"content": {"parts": [{"text": json.dumps({
            "answer": "", "abstained": True, "citations": [], "limitation": "Test transport"
        })}]}}], "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20}}

    def select_claims(self, question, evidence, images):
        return [], {"promptTokenCount": 30, "candidatesTokenCount": 5}


@unittest.skipUnless(VIDEO.is_file() and TRACKING.is_file(), "Local football fixture unavailable")
class EvaluationFlow(unittest.TestCase):
    def test_four_arms_and_missing_human_scores(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "storage") as directory:
            work = Path(directory)
            manifest = work / "manifest.json"
            manifest.write_text(json.dumps({"dataset": "manual", "clips": [{
                "clip_id": "local-football", "match_id": "m1", "split": "test",
                "video": str(VIDEO.relative_to(work)) if VIDEO.is_relative_to(work) else "video.mp4",
                "tracking": "detections.jsonl"
            }]}))
            import shutil
            shutil.copyfile(VIDEO, work / "video.mp4")
            shutil.copyfile(TRACKING, work / "detections.jsonl")
            clips = load_manifest(manifest)
            questions = [{"clip_id": "local-football", "question_id": "q1", "question_type": "event",
                          "question": "Who completed a pass?", "answerable": False, "intervals": []}]
            results = run(clips, questions, TestProvider(), work / "results")
            self.assertEqual(run(clips, questions, TestProvider(), work / "results"), results)
            self.assertEqual({r["arm"] for r in results}, set(ARMS))
            self.assertEqual(len(results), 4)
            self.assertTrue(all(r["abstained"] for r in results))
            self.assertTrue(all(r["estimated_usd"] is None for r in results))
            review_template(work / "results/results.json", work / "reviews.json")
            self.assertEqual(len(json.loads((work / "reviews.json").read_text())["reviews"]), 4)
            with self.assertRaisesRegex(ValueError, "different inputs"):
                run(clips, [dict(questions[0], question="Changed question")], TestProvider(), work / "results")

    def test_preflight_rejects_missing_tracking_without_provider_calls(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "storage") as directory:
            work = Path(directory)
            import shutil
            shutil.copyfile(VIDEO, work / "video.mp4")
            clip = {"clip_id":"c", "match_id":"m", "split":"test", "video_path":work / "video.mp4", "tracking_path":None}
            question = {"clip_id":"c", "question_id":"q", "question":"Where was the ball?", "question_type":"ball"}
            with self.assertRaisesRegex(ValueError, "tracking JSONL"):
                run([clip], [question], TestProvider(), work / "results")
            self.assertFalse((work / "results").exists())

    def test_metrics_and_tracking(self):
        self.assertEqual(interval_iou([[1, 3]], [[2, 4]]), 1 / 3)
        result = {"abstained": True, "intervals": [], "latency_seconds": 1, "usage": {}}
        metric = score(result, {"answerable": False, "intervals": []})
        self.assertEqual(metric["appropriate_abstention"], 1)
        self.assertIsNone(metric["factual_correctness"])
        with tempfile.TemporaryDirectory(dir=ROOT / "storage") as directory:
            truth = Path(directory) / "ground.jsonl"
            truth.write_text(json.dumps({"frame_index": 0, "persons": [
                {"id": "subject", "bbox": [49, 56, 137, 211]}]}) + "\n")
            metrics = evaluate(TRACKING, truth)
            self.assertEqual(metrics["matched"], 1)


class ManifestSafety(unittest.TestCase):
    def test_match_split_leakage(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "storage") as directory:
            root = Path(directory)
            (root / "a.mp4").write_bytes(b"fixture")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"dataset": "manual", "clips": [
                {"clip_id": "a", "match_id": "same", "split": "train", "video": "a.mp4"},
                {"clip_id": "b", "match_id": "same", "split": "test", "video": "a.mp4"}]}))
            with self.assertRaisesRegex(ValueError, "crosses"):
                load_manifest(manifest)
