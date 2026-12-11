"""Score selected manual boxes in the Xiph Soccer CIF sequence (zero-based indices)."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def iou(a,b):
    intersection = max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    area = lambda box: (box[2]-box[0])*(box[3]-box[1])
    return intersection/(area(a)+area(b)-intersection)


def score(path):
    labels = json.loads((Path(__file__).resolve().parents[1]/"research/soccer-cif-reference.json").read_text())["frames"]
    counts, matched, assignments = Counter(), Counter(), Counter()
    tracks = defaultdict(list)
    with path.open() as source:
        for line in source:
            row = json.loads(line)
            objects = list(row["detections"])
            for identity,kind,box,kit in labels.get(str(row["frame_index"]),[]):
                counts[kind] += 1
                candidates = [o for o in objects if o["class"]==kind]
                best = max(candidates,key=lambda o:iou(o["bbox"],box),default=None)
                if best and iou(best["bbox"],box)>=.5:
                    objects.remove(best)
                    matched[kind] += 1
                    tracks[identity].append(best["track_id"])
                    if kit:
                        assignments[(kit,str(best["team"]))] += 1
    return {"labeled":dict(counts),"matched_at_iou_0.5":dict(matched),
            "same_id_pairs":sum(len(v)==2 and v[0] is not None and v[0]==v[1] for v in tracks.values()),
            "labeled_pairs":5,"matched_kit_assignments":{"/".join(k):v for k,v in assignments.items()}}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tracking",type=Path)
    print(json.dumps(score(parser.parse_args().tracking),indent=2))

