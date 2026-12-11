import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from backend import db, grounding, main, providers

FIXTURE = Path(__file__).resolve().parents[1]/"storage/validation"
SOURCE = "ddefa3da141cfa75f85445db7de9b5cba481968763e37e2fe60fbeeebf4024c3"


class Validation(unittest.TestCase):
    def test_rejects_changes_to_typed_claim(self):
        f=dict(id="e:width:A",kind="width",subject="A",value=5,unit="m",text="Measured width.",start=None)
        e=dict(id="e",seconds=2,frame_index=50,shot=1,facts=[f])
        valid=grounding.proposal(e,f)
        bad=[dict(valid,**change) for change in ({"unit":"km"},{"seconds":1},{"subject":"B"},{"value":7},
                                                 {"fact_id":"another-project"},{"text":"a completed pass"})]
        claims,rejected=grounding.validate([valid,*bad],[e])
        self.assertEqual(len(claims),1)
        self.assertEqual(rejected,len(bad))


@unittest.skipUnless((FIXTURE/"tracking.jsonl").is_file(),"Local Phase 2 football fixture unavailable")
class FootballEvidence(unittest.TestCase):
    def setUp(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(db,"STORE",folder))
        self.enterContext(patch.object(main,"STORE",FIXTURE.parent))
        self.enterContext(patch.object(providers,"configured",return_value=None))
        db.initialize()
        self.assertEqual(hashlib.sha256((FIXTURE/"soccer.mp4").read_bytes()).hexdigest(),SOURCE)
        with db.database() as conn:
            conn.execute("INSERT INTO projects(id,name,ext,vision_status,status,duration,vision_meta) VALUES(?,?,?,'ready','ready',10,?)",
                         ("validation","Xiph Soccer CIF","mp4",json.dumps(dict(source_sha256=SOURCE))))
        self.rows=[json.loads(line) for line in (FIXTURE/"tracking.jsonl").read_text().splitlines()]

    def ask(self,text,focus=None):
        return main.ask("validation",main.Question(question=text,seconds=focus))

    def test_actual_ball_motion_and_abstention(self):
        answer=self.ask("Where was the ball at 5 seconds?")
        self.assertEqual(answer["status"],"supported")
        for o in answer["observations"]:
            row=self.rows[o["frame_index"]]
            self.assertTrue(4.5<=o["seconds"]<=5.5)
            self.assertEqual(o["seconds"],row["seconds"])
            self.assertEqual(o["value"],max(d["confidence"] for d in row["detections"] if d["class"]=="ball"))
        motion=self.ask("Which tracks moved?",3)
        self.assertTrue(motion["observations"])
        for o in motion["observations"]:
            self.assertLess(o["start"]["seconds"],o["seconds"])
            self.assertEqual(self.rows[o["start"]["frame_index"]]["shot"],o["shot"])
        for q in ("Who completed the pass?","How wide was Team A?","Which player is named Messi?"):
            self.assertEqual(self.ask(q)["observations"],[])

    def test_calibration_changes_retrieval_and_cache(self):
        # Controlled geometry tests propagation only, not pitch accuracy for this camera.
        import numpy as np
        candidate=next(row for row in self.rows if sum(d["class"]=="person" and d["track_id"] is not None and
                       d["team"]=="A" and d["bbox"][3]<row["height"]-1 for d in row["detections"])>=2)
        t=candidate["seconds"]
        q="How wide was Team A?"
        self.assertEqual(self.ask(q,t)["status"],"insufficient_evidence")
        w,h=candidate["width"],candidate["height"]
        cal=dict(start=candidate["frame_index"],end=candidate["frame_index"],shot=candidate["shot"],source=SOURCE,
                 matrix=np.diag([105/w,68/h,1]).tolist(),hull=[[[0,0]],[[w,0]],[[w,h]],[[0,h]]],
                 inputs=dict(length=105,width=68))
        with db.database() as conn:
            conn.execute("INSERT INTO calibrations VALUES(?,?,?)",("validation",cal["start"],json.dumps(cal)))
        answer=self.ask(q,t)
        self.assertEqual(answer["status"],"supported")
        points=answer["evidence"][0]["facts"][0]["support"]
        width=max(p["pitch"][1] for p in points)-min(p["pitch"][1] for p in points)
        self.assertEqual(answer["observations"][0]["value"],round(width,2))
        self.assertEqual(answer["observations"][0]["seconds"],t)

    def test_multimodal_wire_validation_and_cache(self):
        # Use the unchanged source bytes with the server's immutable filename in isolated storage.
        import shutil
        data=Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder=data/"validation"
        folder.mkdir()
        shutil.copyfile(FIXTURE/"soccer.mp4",folder/"clip.mp4")
        shutil.copyfile(FIXTURE/"tracking.jsonl",folder/"tracking.jsonl")
        self.enterContext(patch.object(main,"STORE",data))
        self.enterContext(patch.object(providers,"configured",return_value=providers.Gemini("test-model","test-key")))
        def transport(url,**kwargs):
            parts=kwargs["json"]["contents"][0]["parts"]
            images=[base64.b64decode(p["inline_data"]["data"]) for p in parts if "inline_data" in p]
            self.assertTrue(0<len(images)<=6)
            self.assertTrue(all(image.startswith(b"\xff\xd8") for image in images))
            options=[json.loads(p["text"]) for p in parts if p.get("text","").startswith("{")]
            claim=options[0]["options"][0]["claim"]
            body=dict(claims=[claim,dict(claim,value=99),dict(claim,fact_id="absent")])
            return httpx.Response(200,request=httpx.Request("POST",url),json={"candidates":[{"content":{"parts":[{"text":json.dumps(body)}]}}]})
        with patch.object(httpx,"post",side_effect=transport) as remote:
            a=self.ask("Where is the ball?",1)
            self.assertEqual(a,self.ask("Where is the ball?",1))
            self.assertEqual(remote.call_count,1)
            self.assertEqual(a["rejected_claims"],2)
            self.assertEqual(len(a["observations"]),1)

