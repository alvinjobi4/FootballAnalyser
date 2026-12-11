"""Manual planar calibration with independent checks and a bounded validity interval."""
import json
import itertools

from pydantic import BaseModel, Field, FiniteFloat

from .vision import frames


class Landmark(BaseModel):
    image: tuple[FiniteFloat, FiniteFloat]  # fractions of the source frame
    pitch: tuple[FiniteFloat, FiniteFloat]  # metres from chosen pitch corner


class Calibration(BaseModel):
    frame_id: str
    length: float = Field(ge=90, le=120)
    width: float = Field(ge=45, le=90)
    fit: list[Landmark] = Field(min_length=4, max_length=20)
    check: list[Landmark] = Field(min_length=2, max_length=10)


def solve(body, width, height):
    import cv2
    import numpy as np

    points = body.fit + body.check
    image = np.array([p.image for p in points],np.float64)
    pitch = np.array([p.pitch for p in points],np.float64)
    if np.any(image < 0) or np.any(image > 1) or np.any(pitch < 0) or np.any(pitch > [body.length,body.width]):
        raise ValueError("Landmarks must be inside the image and pitch.")
    image *= [width-1,height-1]
    for values, minimum in [(image,4),(pitch,1)]:
        if any(np.linalg.norm(a-b)<minimum for a,b in itertools.combinations(values,2)):
            raise ValueError("Use distinct fit and check landmarks.")
    n = len(body.fit)
    hull = cv2.convexHull(image[:n].astype("float32"))
    if cv2.contourArea(hull)<width*height*.035:
        raise ValueError("Spread the fit landmarks over more of the visible pitch.")
    matrix,_ = cv2.findHomography(image[:n],pitch[:n],0)
    if matrix is None or np.linalg.matrix_rank(matrix)<3:
        raise ValueError("Degenerate landmark geometry.")
    homogeneous = np.c_[image,np.ones(len(image))] @ matrix.T
    denominators = homogeneous[:,2]
    if np.min(denominators)*np.max(denominators)<=0 or np.min(np.abs(denominators))<1e-8:
        raise ValueError("Unstable projection across landmarks.")
    mapped = homogeneous[:,:2]/denominators[:,None]
    errors = np.linalg.norm(mapped-pitch,axis=1)
    if max(errors[:n])>1 or max(errors[n:])>1:
        raise ValueError("A fit or independent check landmark is more than one metre off.")
    return matrix,hull,errors[n:].tolist()


def patches(gray, points):
    import numpy as np

    height,width = gray.shape
    result = []
    for landmark in points:
        x,y = np.rint(np.array(landmark.image)*[width-1,height-1]).astype(int)
        if min(x,y,width-1-x,height-1-y)<7:
            continue
        template = gray[y-6:y+7,x-6:x+7].copy()
        if template.std()>=12:
            result.append((x,y,template))
    return result


def stationary(gray, references):
    import cv2
    import numpy as np

    h,w = gray.shape
    support = []
    for x,y,template in references:
        left,top = max(0,x-14),max(0,y-14)
        area = gray[top:y+15,left:x+15]
        scores = cv2.matchTemplate(area,template,cv2.TM_CCOEFF_NORMED)
        _,score,_,(dx,dy) = cv2.minMaxLoc(scores)
        if score>=.88 and np.hypot(left+dx+6-x,top+dy+6-y)<=1.5:
            support.append([x,y])
    if len(support)<4 or len(support)<len(references)*.75:
        return False
    return cv2.contourArea(cv2.convexHull(np.array(support,np.float32)))>=.03*w*h


def calibrate(folder, project, body):
    anchor = next((f for f in project["frames"] if f["id"]==body.frame_id),None)
    if anchor is None:
        raise ValueError("Select a source evidence frame.")
    start = anchor["frame_index"]
    with (folder/"tracking.jsonl").open() as rows:
        for line in rows:
            row = json.loads(line)
            if row["frame_index"]==start:
                break
        else:
            raise ValueError("No tracking frame at this landmark time.")
        width,height,shot = row["width"],row["height"],row["shot"]
        matrix,hull,errors = solve(body,width,height)
        end = start
        references = []
        for index,_,frame in frames(folder/("clip."+project["ext"])):
            if index<start:
                continue
            if index!=start:
                line = next(rows,None)
                if not line:
                    break
                row = json.loads(line)
            if row["shot"]!=shot or row["frame_index"]!=index or (frame.width,frame.height)!=(width,height):
                break
            gray = frame.to_ndarray(format="gray")
            if index==start:
                references = patches(gray,body.fit+body.check)
            elif not stationary(gray,references):
                break
            end = index
    return dict(start=start,end=end,shot=shot,matrix=matrix.tolist(),hull=hull.tolist(),
                check_errors_m=errors,inputs=body.model_dump(),source=project["vision_meta"].get("source_sha256"))


def map_feet(detection,cal):
    import cv2
    import numpy as np

    x1,_,x2,y = detection["bbox"]
    x = (x1+x2)/2
    if cv2.pointPolygonTest(cal["polygon"],(x,y),False)<0:
        return None
    v = cal["transform"] @ [x,y,1]
    if abs(v[2])<1e-8:
        return None
    xy = v[:2]/v[2]
    if np.any(xy<0) or np.any(xy>[cal["inputs"]["length"],cal["inputs"]["width"]]):
        return None
    return xy.round(3).tolist()


def visible_shape(players):
    import numpy as np

    result = {}
    for team in ("A","B"):
        coords = np.array([p["pitch"] for p in players if p["team"]==team and p["pitch"] is not None])
        if len(coords)>=2:
            distances = np.linalg.norm(coords[:,None]-coords[None,:],axis=2)
            np.fill_diagonal(distances,np.inf)
            depth,width = np.ptp(coords,axis=0)
            result[team] = dict(players=len(coords),width_m=round(float(width),2),depth_m=round(float(depth),2),
                                nearest_m=round(float(distances.min(axis=1).mean()),2))
    return result


def timeline(path, calibrations, source):
    import numpy as np

    for cal in calibrations:
        cal["polygon"] = np.asarray(cal["hull"],np.float32)
        cal["transform"] = np.asarray(cal["matrix"])
    with path.open() as data:
        for line in data:
            row = json.loads(line)
            index = row["frame_index"]
            cal = next((c for c in reversed(calibrations) if c["start"]<=index and c["shot"]==row["shot"] and c["source"]==source),None)
            if cal and index>cal["end"]:
                cal = None
            players = []
            for detection in row["detections"]:
                if detection["class"]!="person" or not detection["track_id"]:
                    continue
                x,_,r,b = detection["bbox"]
                players.append(dict(id=detection["track_id"],team=detection["team"],
                                    image=[(x+r)/(2*row["width"]),b/row["height"]],
                                    pitch=map_feet(detection,cal) if cal and b<row["height"]-1 else None))
            yield dict(index=index,time=row["seconds"],shot=row["shot"],players=players,
                       calibration=cal["start"] if cal else None,
                       dimensions=[cal["inputs"]["length"],cal["inputs"]["width"]] if cal else None,
                       metrics=visible_shape(players) if cal else None)

