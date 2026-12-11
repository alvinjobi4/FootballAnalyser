"""Local-only YOLO inference and class-isolated Ultralytics ByteTrack association."""
import os
from pathlib import Path
from types import SimpleNamespace

from .db import ROOT, STORE


def weights():
    value = os.getenv("YOLO_WEIGHTS", "storage/models/yolo11n.pt")
    return (ROOT / value).resolve() if value else None


class Detector:
    def __init__(self, path: Path):
        os.environ.setdefault("YOLO_CONFIG_DIR",str(STORE / "ultralytics"))
        os.environ["YOLO_AUTOINSTALL"] = "false"
        os.environ["YOLO_OFFLINE"] = "true"
        from ultralytics import YOLO

        if not path.is_file():
            raise ValueError("Local YOLO checkpoint is missing.")
        self.model = YOLO(str(path), task="detect")
        supported = {"person": "person", "player": "person", "sports ball": "ball", "ball": "ball"}
        self.classes = {i: supported[name.lower()] for i, name in self.model.names.items()
                        if name.lower() in supported}
        if set(self.classes.values()) != {"person", "ball"}:
            raise ValueError("Checkpoint must include person/player and ball classes.")
        self.device = os.getenv("VISION_DEVICE", "cpu")
        self.threshold = float(os.getenv("VISION_CONFIDENCE", "0.10"))
        self.size = int(os.getenv("VISION_IMAGE_SIZE", "640"))
        if not 0 < self.threshold < 1 or not 160 <= self.size <= 1920:
            raise ValueError("Invalid VISION_CONFIDENCE or VISION_IMAGE_SIZE.")

    def detect(self, image):
        result = self.model.predict(image, classes=list(self.classes), device=self.device,
                                    conf=self.threshold, imgsz=self.size, verbose=False)[0]
        return result.boxes.cpu().numpy()


class Tracks:
    def __init__(self, rate):
        from ultralytics.trackers.byte_tracker import BYTETracker
        args = SimpleNamespace(track_high_thresh=0.25, track_low_thresh=0.1,
                               new_track_thresh=0.25, match_thresh=0.8,
                               track_buffer=max(2, round(rate)), fuse_score=True)
        self.trackers = {label: BYTETracker(args) for label in ("person", "ball")}

    def associate(self, boxes, classes, shot):
        records = []
        for label, tracker in self.trackers.items():
            batch = boxes[[classes[int(i)] == label for i in boxes.cls]] if len(boxes) else boxes
            tracks = tracker.update(batch)
            identities = {int(row[-1]): int(row[4]) for row in tracks}
            for i, (coords, score) in enumerate(zip(batch.xyxy, batch.conf)):
                identity = identities.get(i)
                records.append({"class": label, "bbox": coords.round(2).tolist(),
                                "confidence": round(float(score), 4),
                                "track_id": f"S{shot}-{label}-{identity}" if identity is not None else None})
        return records

