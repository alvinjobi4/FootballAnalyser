"""Exercise a running workspace with the Xiph reference clip and verify all output timestamps."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import time

import av
import httpx

from score_vision import score


def verify(source, address, directory):
    directory.mkdir(exist_ok=True,parents=True)
    clip = directory/"soccer.mp4"
    with av.open(str(source)) as media, av.open(str(clip),"w") as output:
        stream = media.streams.video[0]
        encoder = output.add_stream("libx264",rate=stream.average_rate)
        encoder.width,encoder.height,encoder.pix_fmt = stream.width,stream.height,"yuv420p"
        for frame in media.decode(stream):
            for packet in encoder.encode(frame):
                output.mux(packet)
        for packet in encoder.encode():
            output.mux(packet)
    with httpx.Client(base_url=address,timeout=120,trust_env=False) as client:
        with clip.open("rb") as body:
            r = client.post("/api/projects",params={"name":"Xiph Soccer CIF.mp4"},content=body)
        r.raise_for_status()
        base = "/api/projects/"+r.json()["id"]
        start = time.monotonic()
        while time.monotonic()-start < 1200:
            p = client.get(base).json()
            if p["vision_status"]=="ready":
                break
            if p["vision_status"] not in {"processing","queued"}:
                raise RuntimeError(p["vision_error"] or p["vision_status"])
            time.sleep(1)
        else:
            raise TimeoutError(base)
        for route, filename in [("annotated","annotated.mp4"),("tracking","tracking.jsonl")]:
            with client.stream("GET",base+"/"+route) as result, (directory/filename).open("wb") as dest:
                result.raise_for_status()
                for chunk in result.iter_bytes():
                    dest.write(chunk)
        with av.open(str(clip)) as original, av.open(str(directory/"annotated.mp4")) as annotated, (directory/"tracking.jsonl").open() as rows:
            timestamps = []
            teams = Counter()
            for f,g,row in zip(original.decode(video=0),annotated.decode(video=0),rows,strict=True):
                record = json.loads(row)
                timestamps.append(abs(f.pts*f.time_base-g.pts*g.time_base))
                assert abs(float(f.pts*f.time_base)-record["seconds"])<.0001
                for obj in record["detections"]:
                    if obj["class"]=="person":
                        teams[obj["team"]]+=1
            assert timestamps and max(timestamps)<=Fraction(1,90000)
        return {"project":base,"elapsed_seconds":round(time.monotonic()-start,2),"vision":p["vision_meta"],
                "max_timestamp_error_seconds":float(max(timestamps)),"person_kit_counts":teams,
                "reference":score(directory/"tracking.jsonl")}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("--address",default="http://127.0.0.1:8000")
    parser.add_argument("--output",type=Path,default=Path("storage/validation"))
    args = parser.parse_args()
    print(json.dumps(verify(args.source,args.address,args.output),indent=2))

