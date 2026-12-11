"""Two streaming passes keep original timing and avoid buffering a clip in RAM."""
import hashlib
import json
import logging
import os
from collections import defaultdict
from fractions import Fraction
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
import shutil

import av

from .db import STORE, database
from .detection import Detector, Tracks, weights


def set_state(pid, state, progress=0, message=None, metadata=None):
    with database() as db:
        db.execute("UPDATE projects SET vision_status=?,vision_progress=?,vision_error=?,vision_meta=? WHERE id=?",
                   (state, progress, message, json.dumps(metadata), pid))


def frames(path):
    with av.open(str(path), format={"mp4":"mov","webm":"matroska"}[path.suffix[1:]],
                 options={"protocol_whitelist":"file"}) as media:
        first = None
        last = None
        for index, frame in enumerate(media.decode(video=0)):
            if frame.pts is None:
                continue
            absolute = frame.pts * frame.time_base
            if first is None:
                first = absolute
            time = absolute-first
            if last is not None and time <= last:
                raise ValueError("Video timestamps must increase.")
            if time > 120 or index > 36000:
                raise ValueError("Decoded clip exceeds processing limits.")
            last = time
            yield index, time, frame


def signature(image):
    import cv2
    thumb = cv2.resize(image,(64,36),interpolation=cv2.INTER_AREA)
    hist = cv2.calcHist([thumb],[0,1,2],None,[8,8,8],[0,256]*3)
    return thumb, cv2.normalize(hist,hist,norm_type=cv2.NORM_L1)


def cut(prev, current):
    import cv2
    return prev is not None and cv2.compareHist(prev[1],current[1],cv2.HISTCMP_BHATTACHARYYA) > .48 and cv2.absdiff(prev[0],current[0]).mean() > 26


def draw(image, records):
    import cv2
    for r in records:
        x,y,right,bottom = map(round,r["bbox"])
        colour = (30,220,245) if r["class"] == "ball" else {"unknown":(210,210,210),"A":(120,235,120),"B":(242,155,65)}[r["team"]]
        label = (r["track_id"] or r["class"]) + (" "+r["team"] if r["team"] in {"A","B"} else "")
        cv2.rectangle(image,(x,y),(right,bottom),colour,1)
        cv2.putText(image,label,(x,max(10,y-2)),cv2.FONT_HERSHEY_SIMPLEX,.35,colour,1,cv2.LINE_AA)


@contextmanager
def scratch_space(folder):
    scratch = folder / ("work-" + uuid4().hex)
    scratch.mkdir()
    try:
        yield scratch
    finally:
        shutil.rmtree(scratch)


def process(pid, ext, duration):
    try:
        set_state(pid,"processing")
        from .jerseys import assignment, jersey, palette
        path = weights()
        if not path or not path.is_file():
            raise ValueError("Configure YOLO_WEIGHTS with a local checkpoint.")
        detector = Detector(path)
        folder = STORE / pid
        source = folder / ("clip."+ext)
        with av.open(str(source),format={"mp4":"mov","webm":"matroska"}[ext],options={"protocol_whitelist":"file"}) as media:
            rate = media.streams.video[0].average_rate or Fraction(25)
        samples = defaultdict(list)
        counts = {"person":0,"ball":0}
        nframes = 0
        shot, previous = 1, None
        trackers = Tracks(float(rate))
        with scratch_space(folder) as tmp:
            with (tmp/"raw").open("w") as raw:
                for index,t,frame in frames(source):
                    image = frame.to_ndarray(format="bgr24")
                    current = signature(image)
                    if cut(previous,current):
                        shot += 1
                        trackers = Tracks(float(rate))
                    previous = current
                    detections = trackers.associate(detector.detect(image), detector.classes, shot)
                    for r in detections:
                        counts[r["class"]] += 1
                        if r["class"] == "person":
                            feature = jersey(image,r["bbox"])
                            r["feature"] = feature
                            key = r["track_id"]
                            if key and feature and (key in samples or len(samples)<512) and len(samples[key])<16:
                                samples[key].append(feature)
                    row = {"frame_index":index,"seconds":float(t),"shot":shot,"width":frame.width,
                           "height":frame.height,"detections":detections}
                    raw.write(json.dumps(row)+"\n")
                    nframes += 1
                    if index%10==0:
                        set_state(pid,"processing",min(74,int(75*float(t)/duration)))
            if not nframes:
                raise ValueError("No timestamped frames.")
            centers = palette(samples)
            with (tmp/"raw").open() as raw, (tmp/"tracking.jsonl").open("w") as out, av.open(str(tmp/"annotated.mp4"),"w",options={"movflags":"+faststart"}) as target:
                stream = target.add_stream("libx264",rate=rate)
                stream.pix_fmt = "yuv420p"
                stream.options = {"preset":"veryfast","crf":"21","bf":"0"}
                timebase = Fraction(1,90000)
                stream.codec_context.time_base = timebase
                for line, (index,t,frame) in zip(raw,frames(source),strict=True):
                    row = json.loads(line)
                    if row["frame_index"] != index or row["seconds"] != float(t):
                        raise ValueError("Frame alignment changed during encoding.")
                    image = frame.to_ndarray(format="bgr24")
                    for r in row["detections"]:
                        feature = r.pop("feature",None)
                        r["team"],r["team_score"] = assignment(feature,centers) if r["class"]=="person" else (None,None)
                    draw(image,row["detections"])
                    if index == 0 or not stream.codec_context.is_open:
                        stream.width,stream.height = frame.width + frame.width%2,frame.height + frame.height%2
                    annotated = av.VideoFrame.from_ndarray(image,format="bgr24")
                    if annotated.width != stream.width or annotated.height != stream.height:
                        import cv2
                        image = cv2.copyMakeBorder(image,0,frame.height%2,0,frame.width%2,cv2.BORDER_CONSTANT)
                        annotated = av.VideoFrame.from_ndarray(image,format="bgr24")
                    annotated.pts,annotated.time_base = round(t/timebase),timebase
                    for packet in stream.encode(annotated):
                        target.mux(packet)
                    out.write(json.dumps(row,separators=(",",":"))+"\n")
                    if index%30==0:
                        set_state(pid,"processing",min(99,75+int(25*float(t)/duration)))
                for packet in stream.encode():
                    target.mux(packet)
            for name in ("annotated.mp4","tracking.jsonl"):
                os.replace(tmp/name,folder/name)
        with path.open("rb") as f:
            digest = hashlib.file_digest(f,"sha256").hexdigest()
        with source.open("rb") as f:
            source_digest = hashlib.file_digest(f,"sha256").hexdigest()
        set_state(pid,"ready",100,metadata={"model":path.name,"sha256":digest,"source_sha256":source_digest,"frames":nframes,"shots":shot,
                  "detections":counts,"image_size":detector.size,"confidence":detector.threshold,"device":detector.device,
                  "palette_lab":centers.tolist() if centers is not None else None})
    except Exception as exc:
        logging.exception("Vision job failed: %s",pid)
        set_state(pid,"failed",message=f"{type(exc).__name__}: {str(exc)[:300]}")

