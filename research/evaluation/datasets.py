"""Explicit, local dataset manifests. No source video is downloaded or redistributed."""
import json
from pathlib import Path


def load_manifest(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("dataset") not in {"manual", "soccernet", "soccernet_gsr", "soccertrack_v2"}:
        raise ValueError("Unsupported dataset adapter.")
    root = path.parent.resolve()
    seen = set()
    clips = []
    for item in data["clips"]:
        clip_id = item["clip_id"]
        if clip_id in seen or not item.get("match_id") or not item.get("split"):
            raise ValueError("Clip IDs must be unique and carry a match ID and split.")
        seen.add(clip_id)
        video = (root / item["video"]).resolve()
        if not video.is_relative_to(root) or not video.is_file():
            raise ValueError(f"Missing or unsafe local video for {clip_id}.")
        tracking = None
        if item.get("tracking"):
            tracking = (root / item["tracking"]).resolve()
            if not tracking.is_relative_to(root) or not tracking.is_file():
                raise ValueError(f"Missing or unsafe tracking file for {clip_id}.")
        calibration = None
        if item.get("calibrations"):
            calibration = (root / item["calibrations"]).resolve()
            if not calibration.is_relative_to(root) or not calibration.is_file():
                raise ValueError(f"Missing or unsafe calibration file for {clip_id}.")
        clips.append(dict(item, video_path=video, tracking_path=tracking, calibration_path=calibration))
    match_splits = {}
    for clip in clips:
        previous = match_splits.setdefault(clip["match_id"], clip["split"])
        if previous != clip["split"]:
            raise ValueError("A match crosses evaluation splits.")
    return clips


def import_directory(dataset: str, root: Path, output: Path, split="test"):
    """Index licensed, locally extracted MP4s without asserting annotation availability."""
    if dataset not in {"soccernet", "soccernet_gsr", "soccertrack_v2"}:
        raise ValueError("Choose a supported dataset adapter.")
    root = root.resolve()
    output = output.resolve()
    if output.parent != root:
        raise ValueError("Write the manifest at the dataset root.")
    clips = []
    for video in sorted(root.rglob("*.mp4")):
        relative = video.relative_to(root)
        match = relative.parts[0] if len(relative.parts) > 1 else relative.stem
        clips.append(dict(clip_id=relative.with_suffix("").as_posix().replace("/", "__"),
                          match_id=match, split=split, video=relative.as_posix(), tracking=None))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"dataset": dataset, "clips": clips}, indent=2), encoding="utf-8")
    return len(clips)
