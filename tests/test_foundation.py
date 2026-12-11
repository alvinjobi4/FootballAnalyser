import asyncio
import io
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import httpx
from PIL import Image

from backend import db, main, video, providers


def encoded_clip():
    target = io.BytesIO()
    with av.open(target, "w", format="mp4") as out:
        stream = out.add_stream("libx264", rate=2)
        stream.width, stream.height, stream.pix_fmt = 96, 64, "yuv420p"
        for i in range(32):
            frame = av.VideoFrame.from_image(Image.new("RGB",(96,64),(i*5,80,20)))
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    return target.getvalue()


class Foundation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory(dir=Path.cwd() / "storage"))
        for module in (db,main,video,providers):
            self.enterContext(patch.object(module,"STORE",Path(folder)))
        self.enterContext(patch.object(video,"INTERVAL",3))
        self.enterContext(patch.dict(os.environ,{"AI_PROVIDER":"off","YOLO_WEIGHTS":""}))
        self.life = main.lifespan(main.app)
        await self.life.__aenter__()
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),base_url="http://test")

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.life.__aexit__(None,None,None)

    async def test_reject_invalid(self):
        for name, code in [("bad.exe",415),("bad.mp4",422)]:
            r = await self.client.post("/api/projects",params={"name":name},content=b"invalid")
            self.assertEqual(r.status_code,code)
        self.assertEqual((await self.client.get("/api/projects")).json(),[])
        rejected = await self.client.post("/api/projects",params={"name":"clip.mp4"},
                                          headers={"Origin":"https://untrusted.example"},content=b"invalid")
        self.assertEqual(rejected.status_code,403)
        self.assertEqual((await self.client.get("/api/projects",headers={"Host":"untrusted.example"})).status_code,400)

    async def test_full_clip_lifecycle(self):
        r = await self.client.post("/api/projects",params={"name":"../test.mp4"},content=encoded_clip())
        self.assertEqual(r.status_code,202,r.text)
        self.assertEqual(r.json()["name"],"test.mp4")
        base = "/api/projects/"+r.json()["id"]
        for _ in range(200):
            item = (await self.client.get(base)).json()
            if item["status"] == "ready":
                break
            await asyncio.sleep(.02)
        self.assertEqual([f["seconds"] for f in item["frames"]],[0,3,6,9,12,15])
        self.assertEqual((await self.client.get(base+"/video",headers={"Range":"bytes=0-31"})).status_code,206)
        self.assertEqual((await self.client.get(base+"/frames/F002")).headers["content-type"],"image/jpeg")
        first = await self.client.get(base+"/evidence-frames/6")
        second = await self.client.get(base+"/evidence-frames/6")
        self.assertEqual(first.status_code,200)
        self.assertEqual(first.content,second.content)
        self.assertTrue((db.STORE / item["id"] / "evidence-cache/6.jpg").is_file())
        self.assertEqual((await self.client.get(base+"/frames/F999")).status_code,404)
        q = {"question":"Describe this frame.","seconds":3}
        self.assertIsNone((await self.client.post(base+"/questions",json=q)).json()["model"])
        model = providers.Gemini("test-model","test")
        payload = '{"observations":[{"text":"Green surface","frame_id":"F002"},{"text":"Invalid","frame_id":"F999"}],"limitation":"Sampled images only."}'
        response = httpx.Response(200,request=httpx.Request("POST","https://test"),json={"candidates":[{"content":{"parts":[{"text":payload}]}}]})
        with patch.object(providers,"configured",return_value=model), patch.object(httpx,"post",return_value=response) as remote:
            for _ in range(2):
                result = (await self.client.post(base+"/questions",json=q)).json()
                self.assertEqual([v["seconds"] for v in result["observations"]],[3])
            self.assertEqual(remote.call_count,1)
        await self.life.__aexit__(None,None,None)
        self.life = main.lifespan(main.app)
        await self.life.__aenter__()
        self.assertEqual((await self.client.get(base)).json()["frames"],item["frames"])
        self.assertEqual((await self.client.delete(base)).status_code,200)
        self.assertEqual((await self.client.get(base)).status_code,404)

    async def test_built_client_and_api(self):
        page = await self.client.get("/")
        self.assertEqual(page.status_code,200,"Build frontend before running integration tests")
        import re
        asset = re.search(r'src="([^"]+\.js)"',page.text).group(1)
        bundle = await self.client.get(asset)
        self.assertEqual(bundle.status_code,200)
        self.assertIn("/api/",bundle.text)
        self.assertEqual((await self.client.get("/api/projects")).json(),[])

    async def test_vision_retry_clears_calibration_before_worker(self):
        created = await self.client.post("/api/projects",params={"name":"retry.mp4"},content=encoded_clip())
        self.assertEqual(created.status_code,202)
        pid = created.json()["id"]
        with db.database() as connection:
            connection.execute("INSERT INTO calibrations VALUES(?,?,?)",(pid,0,"{}"))
        checkpoint = db.STORE / "weights.pt"
        checkpoint.write_bytes(b"fixture")
        done = threading.Event()
        observed = {}
        def worker(*_):
            with db.database() as connection:
                observed["calibrations"] = connection.execute("SELECT COUNT(*) FROM calibrations WHERE project=?",(pid,)).fetchone()[0]
                observed["status"] = connection.execute("SELECT vision_status FROM projects WHERE id=?",(pid,)).fetchone()[0]
            done.set()
        with patch.object(main.vision,"weights",return_value=checkpoint), patch.object(main.vision,"process",side_effect=worker):
            response = await self.client.post(f"/api/projects/{pid}/vision")
            self.assertEqual(response.status_code,202)
            self.assertTrue(await asyncio.to_thread(done.wait,2))
        self.assertEqual(observed,{"calibrations":0,"status":"queued"})

