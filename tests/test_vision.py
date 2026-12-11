import os
import unittest
from unittest.mock import patch

import numpy as np

from backend.jerseys import assignment, jersey, palette
from backend.vision import cut, signature


class VisionFeatures(unittest.TestCase):
    def test_shot_boundary(self):
        field = np.full((64,64,3),(20,120,40),np.uint8)
        sky = np.full_like(field,(210,180,90))
        self.assertFalse(cut(signature(field),signature(field+2)))
        self.assertTrue(cut(signature(field),signature(sky)))

    def test_unknown_and_manual(self):
        with patch.dict(os.environ,{"TEAM_COLOURS":"ff0000,0000ff"}):
            centers = palette({})
        red = jersey(np.full((64,32,3),(0,0,255),np.uint8),[0,0,32,64])
        self.assertEqual(assignment(red,centers)[0],"A")
        self.assertEqual(assignment(np.mean(centers,axis=0),centers),("unknown",None))
        self.assertIsNone(jersey(np.zeros((8,5,3)),[0,0,5,8]))
        self.assertEqual(assignment(None,centers),("unknown",None))

    def test_automatic_palette_needs_support(self):
        with patch.dict(os.environ,{"TEAM_COLOURS":""}):
            self.assertIsNone(palette({}))
            samples = {i:[[45,60 if i<3 else -40,10]] for i in range(6)}
            centers = palette(samples)
            self.assertIsNotNone(centers)
            self.assertNotEqual(assignment(samples[0][0],centers)[0],assignment(samples[3][0],centers)[0])



class VisionPipeline(unittest.TestCase):
    def test_cut_resets_and_variable_timestamps(self):
        import json
        import tempfile
        from fractions import Fraction
        from pathlib import Path

        import av
        from ultralytics.engine.results import Boxes
        from backend import db, vision

        # Controlled detections isolate association, cut handling and encoding.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(db,"STORE",root), patch.object(vision,"STORE",root):
                db.initialize()
                with db.database() as conn:
                    conn.execute("INSERT INTO projects(id,name,ext) VALUES('p','test','mp4')")
                folder = root/"p"
                folder.mkdir()
                path = folder/"clip.mp4"
                with av.open(str(path),"w") as out:
                    enc = out.add_stream("libx264",rate=25)
                    enc.width,enc.height = 96,64
                    enc.codec_context.time_base = Fraction(1,1000)
                    for idx,pts in enumerate([0,40,120,160]):
                        rgb = np.full((64,96,3),20 if idx<2 else 180,np.uint8)
                        f = av.VideoFrame.from_ndarray(rgb,format="rgb24")
                        f.time_base,f.pts = Fraction(1,1000),pts
                        for packet in enc.encode(f):
                            out.mux(packet)
                    for packet in enc.encode():
                        out.mux(packet)
                with patch.object(vision,"weights",return_value=path), patch.object(vision,"Detector") as factory:
                    detector = factory.return_value
                    detector.classes = {0:"person",32:"ball"}
                    detector.size,detector.threshold,detector.device = 640,.1,"cpu"
                    detector.detect.return_value = Boxes(np.array([[10,8,35,58,.9,0]],np.float32),(64,96))
                    vision.process("p","mp4",.2)
                with db.database() as conn:
                    row = conn.execute("SELECT vision_status,vision_error FROM projects").fetchone()
                    self.assertEqual(row[0],"ready",row[1])
                rows = [json.loads(line) for line in (folder/"tracking.jsonl").read_text().splitlines()]
                self.assertEqual([r["shot"] for r in rows],[1,1,2,2])
                ids = [r["detections"][0]["track_id"] for r in rows]
                self.assertEqual(ids[0],ids[1])
                self.assertNotEqual(ids[1],ids[2])
                with av.open(str(folder/"annotated.mp4")) as media:
                    self.assertEqual([round(f.time,3) for f in media.decode(video=0)],[0,.04,.12,.16])
