"""Two-colour appearance model in CIE Lab. Scores are heuristic margins."""
import os

import cv2
import numpy as np
from sklearn.cluster import DBSCAN


def jersey(image, box):
    x, y, right, bottom = box
    w, h = right-x, bottom-y
    if w < 7 or h < 14:
        return None
    crop = image[max(0,int(y+.18*h)):int(y+.5*h), max(0,int(x+.25*w)):int(x+.75*w)]
    if not crop.size:
        return None
    lab = cv2.cvtColor(crop.astype(np.float32)/255, cv2.COLOR_BGR2LAB).reshape(-1,3)
    center = np.median(lab, axis=0)
    if np.median(np.linalg.norm(lab-center, axis=1)) > 25:
        return None
    return center.round(2).tolist()


def palette(samples):
    manual = os.getenv("TEAM_COLOURS", "").strip()
    if manual:
        colours = [bytes.fromhex(v.strip().removeprefix("#")) for v in manual.split(",")]
        if len(colours) != 2 or any(len(v) != 3 for v in colours):
            raise ValueError("TEAM_COLOURS requires two comma-separated hex RGB colours.")
        rgb = np.array([list(v) for v in colours],np.float32).reshape(1,2,3)/255
        return cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB)[0]
    if len(samples) < 6:
        return None
    points = np.array([np.median(v,axis=0) for v in samples.values()])
    if len(np.unique(points,axis=0)) < 2:
        return None
    # Discount illumination and allow outliers to remain outside both kits.
    weighted = points * [0.5, 1, 1]
    groups = DBSCAN(eps=9, min_samples=2).fit_predict(weighted)
    labels, counts = np.unique(groups[groups >= 0], return_counts=True)
    if len(labels) < 2:
        return None
    dominant = labels[np.argsort(-counts, kind="stable")[:2]]
    centers = np.array([np.median(points[groups == label], axis=0) for label in dominant])
    if np.linalg.norm((centers[0]-centers[1]) * [0.5, 1, 1]) < 18:
        return None
    return centers[np.argsort(centers[:,0])]


def assignment(feature, centers):
    if feature is None or centers is None:
        return "unknown", None
    distances = np.linalg.norm((centers-feature)*[0.5,1,1],axis=1)
    best, other = np.argsort(distances)
    margin = 1 - distances[best]/max(1,distances[other])
    if distances[best] > 15 or margin < .35:
        return "unknown", None
    return ("A","B")[best], round(float(margin),3)

