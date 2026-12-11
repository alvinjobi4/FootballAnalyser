import json
import logging
import math
import os

import av

from .db import STORE, database

MAX_SECONDS = 120
INTERVAL = max(0.5, min(30, float(os.getenv("FRAME_INTERVAL_SECONDS", "3"))))


def inspect_clip(path, ext):
    with av.open(str(path), format={"mp4": "mov", "webm": "matroska"}[ext],
                 options={"protocol_whitelist": "file"}) as media:
        stream = next(iter(media.streams.video), None)
        if not stream or stream.codec_context.name not in {"h264", "vp8", "vp9"}:
            raise ValueError("Supported video codecs are H.264, VP8 and VP9.")
        duration = (media.duration or 0) / av.time_base
        if not 0 < duration <= MAX_SECONDS:
            raise ValueError("Duration must be known and at most 120 seconds.")
        if not 0 < stream.width * stream.height <= 3840 * 2160:
            raise ValueError("Resolution exceeds the 4K limit.")
        return duration


def analyze(pid, ext, duration):
    folder = STORE / pid
    try:
        with database() as db:
            db.execute("UPDATE projects SET status='processing',progress=0 WHERE id=?", (pid,))
        frames = []
        origin = None
        due = 0
        with av.open(str(folder / ("clip." + ext)), format={"mp4":"mov","webm":"matroska"}[ext],
                     options={"protocol_whitelist":"file"}) as media:
            for index, frame in enumerate(media.decode(video=0)):
                if frame.time is None:
                    continue
                if origin is None:
                    origin = frame.time
                t = float(frame.time - origin)
                if not math.isfinite(t) or t > MAX_SECONDS or index > 36000:
                    raise ValueError("Decoded sequence exceeds processing limits.")
                if t < due:
                    continue
                key = f"F{len(frames) + 1:03d}"
                scale = min(1, 720 / max(frame.width, frame.height))
                frame.reformat(width=max(1, int(frame.width * scale)),
                               height=max(1, int(frame.height * scale))).to_image().save(folder / (key + ".jpg"))
                frames.append({"id":key,"seconds":round(t, 4),"frame_index":index})
                due = t + INTERVAL
                with database() as db:
                    db.execute("UPDATE projects SET progress=? WHERE id=?", (min(99, int(100*t/duration)), pid))
        if not frames:
            raise ValueError("No timestamped video frames could be decoded.")
        with database() as db:
            db.execute("UPDATE projects SET frames=?,status='ready',progress=100 WHERE id=?", (json.dumps(frames),pid))
    except Exception:
        logging.exception("Video analysis failed for %s", pid)
        with database() as db:
            db.execute("UPDATE projects SET status='failed',error=? WHERE id=?", ("Could not decode this clip. Re-export as H.264 MP4 and retry.",pid))

