"""Four controlled evaluation arms over identical clips, questions and model settings."""
import base64
import hashlib
import json
import os
import time
from uuid import uuid4
from pathlib import Path

import av

from backend import grounding
from backend.evidence_images import images_for
from backend.providers import Gemini

ARMS = ("direct_video", "keyframes", "keyframes_tracking", "question_evidence")
SYSTEM = ("Return JSON with answer (string), abstained (boolean), citations "
          "(array of [start_seconds,end_seconds]), and limitation (string). "
          "Base every statement on the supplied material. Abstain when evidence is insufficient. "
          "Do not invent player identities, unseen actions, or exact events between samples.")


def info(path):
    with av.open(str(path)) as media:
        stream = media.streams.video[0]
        duration = float(stream.duration * stream.time_base) if stream.duration else float(media.duration / av.time_base)
        indices = [i for i, frame in enumerate(media.decode(video=0)) if frame.pts is not None]
    if not indices or duration <= 0:
        raise ValueError("Video has no timestamped frames.")
    return duration, indices


def selected_indices(indices, count=6):
    return sorted({indices[round(i * (len(indices) - 1) / (count - 1))] for i in range(count)})


def frame_parts(video, indices):
    images = images_for(video, indices)
    parts = []
    bytes_sent = 0
    with av.open(str(video)) as media:
        times = {i: float(frame.pts * frame.time_base) for i, frame in enumerate(media.decode(video=0)) if i in images}
    origin = min(times.values())
    for index in indices:
        raw = images[index]
        bytes_sent += len(raw)
        parts.extend([{"text": f"Source frame {index} at {times[index] - origin:.3f} seconds"},
                      {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(raw).decode()}}])
    return parts, bytes_sent


def tracking_excerpt(path, indices):
    if path is None:
        raise ValueError("Tracking JSONL is required for structured arms.")
    selected = set(indices)
    with path.open(encoding="utf-8") as stream:
        rows = []
        for line in stream:
            row = json.loads(line)
            if row["frame_index"] in selected:
                rows.append(row)
    if len(rows) != len(selected):
        raise ValueError("Tracking rows do not cover all selected frames.")
    return rows


def parse_response(payload, duration):
    parsed = json.loads(payload["candidates"][0]["content"]["parts"][-1]["text"])
    if not isinstance(parsed.get("answer"), str) or type(parsed.get("abstained")) is not bool:
        raise ValueError("Invalid response schema.")
    citations = parsed.get("citations", [])
    if not isinstance(citations, list) or any(not isinstance(c, list) or len(c) != 2 or
        any(type(t) not in (float, int) for t in c) or not 0 <= c[0] <= c[1] <= duration for c in citations):
        raise ValueError("Invalid citation intervals.")
    if parsed["abstained"]:
        parsed["answer"] = ""
        citations = []
    return parsed["answer"], parsed["abstained"], citations, parsed.get("limitation", "")


def run_arm(provider: Gemini, clip, question, arm, duration, indices, pricing):
    started = time.perf_counter()
    video = clip["video_path"]
    parts = [{"text": question["question"]}]
    sent_bytes = 0
    sent_frames = 0
    evidence = []
    if arm == "direct_video":
        raw = video.read_bytes()
        if len(raw) > 20 * 1024 * 1024:
            raise ValueError("Direct video exceeds the configured 20 MiB inline budget.")
        parts.append({"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(raw).decode()}})
        sent_bytes = len(raw)
    elif arm in {"keyframes", "keyframes_tracking"}:
        chosen = selected_indices(indices)
        visual, sent_bytes = frame_parts(video, chosen)
        parts.extend(visual)
        sent_frames = len(chosen)
        if arm == "keyframes_tracking":
            parts.append({"text": json.dumps(tracking_excerpt(clip["tracking_path"], chosen))})
    else:
        if clip["tracking_path"] is None:
            raise ValueError("Question-driven evidence needs tracking JSONL.")
        project = dict(id=clip["clip_id"], duration=duration, vision_status="ready",
                       vision_meta={"source_sha256": clip["source_sha256"]})
        folder = clip["tracking_path"].parent
        calibrations = []
        if clip.get("calibration_path"):
            calibrations = json.loads(clip["calibration_path"].read_text(encoding="utf-8"))
        mode, evidence = grounding.retrieve(project, folder, calibrations, question["question"],
                                            question.get("focus_seconds"), tracking_path=clip["tracking_path"])
        chosen = sorted({e["frame_index"] for e in evidence} |
                        {f["start"]["frame_index"] for e in evidence for f in e["facts"] if f["start"]})
        if len(chosen) > 6:
            chosen = chosen[:6]
            evidence = [e for e in evidence if e["frame_index"] in chosen]
        visual, sent_bytes = frame_parts(video, chosen) if chosen else ([], 0)
        parts.extend(visual)
        sent_frames = len(chosen)
        parts.append({"text": json.dumps({"intent": mode, "evidence": evidence})})
    if arm == "question_evidence":
        images = images_for(video, chosen) if chosen else {}
        picks, usage = provider.select_claims(question["question"], evidence, images)
        claims, rejected = grounding.validate(picks, evidence)
        answer = " ".join(claim["text"] for claim in claims)
        abstained = not claims
        intervals = [[claim["start"]["seconds"] if claim["start"] else claim["seconds"],
                      claim["seconds"]] for claim in claims]
        limitation = grounding.LIMITS[mode]
    else:
        payload = provider.generate(SYSTEM, parts)
        answer, abstained, intervals, limitation = parse_response(payload, duration)
        usage = payload.get("usageMetadata", {})
        rejected = None
    estimate = None
    if pricing:
        a, b = pricing
        if usage.get("promptTokenCount") is not None and usage.get("candidatesTokenCount") is not None:
            estimate = round((usage["promptTokenCount"] * a + usage["candidatesTokenCount"] * b) / 1_000_000, 8)
    return dict(answer=answer, abstained=abstained, intervals=intervals, limitation=limitation,
                usage=usage, estimated_usd=estimate, latency_seconds=round(time.perf_counter()-started, 4),
                input_bytes=sent_bytes, image_frames=sent_frames,
                prompt_characters=len(SYSTEM)+sum(len(p.get("text", "")) for p in parts),
                evidence_ids=[e["id"] for e in evidence], rejected_claims=rejected)


def run(clips, questions, provider, output: Path, pricing=None):
    by_id = {clip["clip_id"]: clip for clip in clips}
    if len(by_id) != len(clips):
        raise ValueError("Clip IDs must be unique.")
    if any(q["clip_id"] not in by_id for q in questions):
        raise ValueError("Annotation references an unknown clip.")
    if len({q["question_id"] for q in questions}) != len(questions):
        raise ValueError("Question IDs must be unique.")
    # Validate every input before the first external model request.
    prepared = {}
    fingerprint = hashlib.sha256(json.dumps([questions, provider.model, pricing, ARMS],sort_keys=True).encode())
    for clip in clips:
        video = clip["video_path"]
        if video.suffix.lower() != ".mp4" or video.stat().st_size > 20 * 1024 * 1024:
            raise ValueError("Each direct-video clip must be an MP4 no larger than 20 MiB.")
        tracking = clip.get("tracking_path")
        if tracking is None or not tracking.is_file():
            raise ValueError("All four arms require tracking JSONL for every clip.")
        duration, indices = info(video)
        tracking_excerpt(tracking, selected_indices(indices))
        if clip.get("calibration_path"):
            if not isinstance(json.loads(clip["calibration_path"].read_text(encoding="utf-8")), list):
                raise ValueError("Calibrations must be a JSON array.")
        with video.open("rb") as stream:
            clip["source_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
        for path in (tracking, clip.get("calibration_path")):
            if path:
                with path.open("rb") as stream:
                    fingerprint.update(hashlib.file_digest(stream, "sha256").digest())
        fingerprint.update(clip["source_sha256"].encode())
        fingerprint.update(json.dumps([clip["clip_id"],clip["match_id"],clip["split"]]).encode())
        prepared[clip["clip_id"]] = duration, indices
    output.mkdir(parents=True, exist_ok=True)
    destination = output / "results.json"
    signature = fingerprint.hexdigest()
    if destination.exists():
        saved = json.loads(destination.read_text(encoding="utf-8"))
        if saved.get("input_sha256") != signature:
            raise ValueError("Existing results use different inputs or model; choose a new output directory.")
        results = saved["results"]
    else:
        results = []
    completed = {(r["question_id"],r["arm"]) for r in results}
    for q in questions:
        clip = by_id[q["clip_id"]]
        duration, indices = prepared[q["clip_id"]]
        for arm in ARMS:
            if (q["question_id"],arm) in completed:
                continue
            result = run_arm(provider, clip, q, arm, duration, indices, pricing)
            results.append(dict(run_id=f'{clip["clip_id"]}:{arm}', clip_id=clip["clip_id"],
                                match_id=clip["match_id"], split=clip["split"], question_id=q["question_id"],
                                question_type=q["question_type"], arm=arm, model=provider.model, **result))
            temporary = destination.with_name("results-" + uuid4().hex + ".tmp")
            try:
                temporary.write_text(json.dumps({"input_sha256": signature, "results": results}, indent=2), encoding="utf-8")
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
    return results
