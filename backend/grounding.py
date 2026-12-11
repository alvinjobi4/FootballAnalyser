"""Question-driven retrieval. Claim text and timestamps are rendered from measured facts."""
import json
import re

from . import spatial

VERSION = "grounding-1"
LIMITS = {
    "event": "The available tracks cannot establish completed passes, possession, player intentions or causal tactical explanations.",
    "shape": "Shape requires reliable pitch calibration and two mapped players assigned to the same team. Off-screen players are excluded.",
    "motion": "Image displacement includes camera motion and tracking error. It does not measure distance run.",
    "ball": "A sports-ball candidate can be a false detection. It does not establish possession.",
    "people": "Temporary person tracks can include officials and spectators. Counts apply to the cited frames.",
    "overview": "Selected observations cover visible subjects. Tactical intent and off-screen activity remain uncertain.",
    "unsupported": "This question requires evidence outside the available measurements."
}


def intent(question):
    text = question.lower()
    patterns = [
        ("event", r"possession|pass(?:es|ing|ed)?\b|scor(?:e|ing)|opportunit|intent|why\b|recommend|should|could|formation|press(?:ing)?\b|transition|overlap|off.the.ball|creat.*space"),
        ("unsupported", r"jersey number|player name|named|identity|who (?:is|was)|how fast|speed|how far"),
        ("shape", r"width|wide|spread|compact|spacing|space|depth|shape|gap"),
        ("ball", r"\bball\b"),
        ("motion", r"mov(?:e|ing)|run(?:ning)?|displac|traject|motion"),
        ("people", r"player|people|person|track|count"),
        ("overview", r"sequence|summar|observ|happen|pattern|overview|describe")
    ]
    return next((name for name,pattern in patterns if re.search(pattern,text)),"unsupported")


def window(question, focus, duration):
    if focus is not None:
        return max(0,focus-1.5),min(duration,focus+1.5),focus
    interval=re.search(r"\b(?:from|between)\s+(\d+(?:\.\d+)?)\s*(?:s(?:econds?)?)?\s*(?:to|and|-)\s*(\d+(?:\.\d+)?)\s*(?:s\b|seconds?\b)",question.lower())
    if interval:
        return float(interval[1]),min(duration,float(interval[2])),None
    matches = re.findall(r"(?<![\d:])(?:(\d{1,2}):([0-5]\d(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:s\b|seconds?\b))",question.lower())
    times = [int(m)*60+float(s) if m else float(t) for m,s,t in matches]
    if len(times)>=2:
        return times[0],min(duration,times[1]),None
    if times:
        return max(0,times[0]-.5),min(duration,times[0]+.5),times[0]
    return 0,duration,None


def fact(kind, subject, value, unit, text, support, start=None):
    return dict(kind=kind,subject=subject,value=value,unit=unit,text=text,support=support,start=start)


def retrieve(project, folder, calibrations, question, focus, tracking_path=None):
    mode = intent(question)
    lo,hi,target = window(question,focus,project["duration"])
    kit = re.search(r"\bteam\s+([ab])\b",question,re.I)
    team = kit[1].upper() if kit else None
    track = re.search(r"\bs\d+-person-\d+\b",question.lower())
    candidates = {}
    if mode in {"event","unsupported"} or project["vision_status"]!="ready" or lo>hi:
        return mode,[]
    path = tracking_path or folder/"tracking.jsonl"
    spatial_rows = spatial.timeline(path,calibrations,project["vision_meta"].get("source_sha256"))
    previous = {}
    with path.open() as raw:
        for line,row in zip(raw,spatial_rows,strict=True):
            t,i = row["time"],row["index"]
            if t>hi:
                break
            if t<lo:
                continue
            record=json.loads(line)
            people = [p for p in row["players"] if (not team or p["team"]==team) and (not track or p["id"].lower()==track[0])]
            ids = [p["id"] for p in people]
            facts = []
            if mode in {"people","overview"}:
                label = (" assigned to Team "+team) if team else ""
                if track:
                    label += " matching "+track[0]
                facts.append(fact("track_count",team or (track[0] if track else "visible"),len(ids),"tracks",
                                  f"The tracker returned {len(ids)} confirmed person tracks{label} in this frame.",ids))
            if mode in {"ball","overview"} and not team and not track:
                balls = [d for d in record["detections"] if d["class"]=="ball"]
                if balls:
                    best = max(balls,key=lambda d:d["confidence"])
                    score = best["confidence"]
                    x,y,r,b=best["bbox"]
                    cx=round(50*(x+r)/record["width"],1)
                    cy=round(50*(y+b)/record["height"],1)
                    facts.append(fact("ball_detection","ball",score,"detector score",
                                      f"The sports-ball candidate was centred {cx}% across and {cy}% down the image (detector score {score:.2f}).",[best]))
            if mode in {"shape","overview"} and not track:
                for kit,shape in (row["metrics"] or {}).items():
                    if team and kit!=team:
                        continue
                    support = [p for p in people if p["team"]==kit and p["pitch"] is not None]
                    for field,label in [("width_m","width"),("depth_m","depth"),("nearest_m","mean nearest-teammate spacing")]:
                        requested={v for k,v in [("width","width_m"),("wide","width_m"),("depth","depth_m"),("spacing","nearest_m")] if k in question.lower()}
                        if mode=="shape" and requested and field not in requested:
                            continue
                        value=shape[field]
                        facts.append(fact(field,kit,value,"m",f"The {len(support)} mapped Team {kit} tracks had a {label} of {value:.2f} m.",support))
            current = {}
            if mode=="motion":
                for p in people:
                    pid=p["id"]
                    start=previous.get(pid)
                    if not start or start["last"]!=i-1 or start["shot"]!=row["shot"] or t-start["seconds"]>1:
                        start=dict(frame_index=i,seconds=t,xy=p["image"],shot=row["shot"])
                    current[pid]=dict(start,last=i)
                    if t-start["seconds"]>=.4:
                        dx,dy=[round((a-b)*100,2) for a,b in zip(p["image"],start["xy"])]
                        value,unit,direction=(dx,"image width","right" if dx>=0 else "left") if abs(dx)>=abs(dy) else (dy,"image height","down" if dy>=0 else "up")
                        facts.append(fact("image_displacement",pid,abs(value),"% "+unit,
                                          f"{pid} shifted {abs(value):.2f}% of the {unit} {direction} between the cited frames.",
                                          [start["xy"],p["image"]],dict(frame_index=start["frame_index"],seconds=start["seconds"])))
                previous=current
            if not facts:
                continue
            if mode=="motion":
                facts.sort(key=lambda f:-f["value"])
            rank = -abs(t-target) if target is not None else (facts[0]["value"] if mode in {"motion","ball","people"} else len(facts))
            bucket=(row["shot"],int(t))
            if bucket in candidates and candidates[bucket][0]>=rank:
                continue
            candidates[bucket]=(rank,dict(frame_index=i,seconds=t,shot=row["shot"],calibration=row["calibration"],facts=facts[:1] if mode=="motion" else facts[:8],
                                           detections=[d for d in record["detections"] if d["track_id"] in ids][:32],
                                           size=[record["width"],record["height"]]))
    selected=[]
    for _,e in sorted(candidates.values(),key=lambda pair:-pair[0]):
        if all(abs(e["seconds"]-other["seconds"])>=.65 or e["shot"]!=other["shot"] for other in selected):
            selected.append(e)
        if len(selected)==(3 if mode=="motion" else 4):
            break
    selected.sort(key=lambda e:e["seconds"])
    for before,after in zip(selected,selected[1:]):
        if mode!="shape" or before["shot"]!=after["shot"] or before["calibration"]!=after["calibration"]:
            continue
        for f in list(after["facts"]):
            prior=next((x for x in before["facts"] if x["kind"]==f["kind"] and x["subject"]==f["subject"]),None)
            if prior is None or {p["id"] for p in prior["support"]}!={p["id"] for p in f["support"]}:
                continue
            delta=round(f["value"]-prior["value"],2)
            if not delta:
                continue
            label={"width_m":"width","depth_m":"depth","nearest_m":"mean nearest-teammate spacing"}[f["kind"]]
            direction="increased" if delta>0 else "decreased"
            after["facts"].insert(0,fact("change_"+f["kind"],f["subject"],delta,"m",
                  f"Visible Team {f['subject']} {label} {direction} by {abs(delta):.2f} m between the two frames.",
                  [prior,f],dict(frame_index=before["frame_index"],seconds=before["seconds"])))
    for e in selected:
        e["id"]=f'{project["id"]}:V{e["frame_index"]}'
        for f in e["facts"]:
            f["id"]=f'{e["id"]}:{f["kind"]}:{f["subject"]}'
            if f["start"]:
                f["id"] += f':from{f["start"]["frame_index"]}'
    return mode,sorted(selected,key=lambda e:e["seconds"])


def proposal(e,f):
    return dict(fact_id=f["id"],kind=f["kind"],subject=f["subject"],unit=f["unit"],value=f["value"],seconds=e["seconds"])


def validate(picks,evidence):
    lookup={f["id"]:(e,f) for e in evidence for f in e["facts"]}
    accepted=[]
    seen=set()
    for pick in picks:
        if not isinstance(pick,dict) or not isinstance(pick.get("fact_id"),str):
            continue
        key=pick["fact_id"]
        if key not in lookup or key in seen:
            continue
        e,f=lookup[key]
        if type(pick.get("value")) not in (int,float) or type(pick.get("seconds")) not in (int,float) or pick!=proposal(e,f):
            continue
        seen.add(key)
        accepted.append(dict(id=e["id"],fact_id=key,frame_index=e["frame_index"],seconds=e["seconds"],
                             start=f["start"],category="Detector observation" if f["kind"]=="ball_detection" else "Measured feature",
                             text=f["text"],shot=e["shot"],value=f["value"],unit=f["unit"]))
    return accepted,len(picks)-len(accepted)

