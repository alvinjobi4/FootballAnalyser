import asyncio
import hashlib
import json
import logging
import os
import shutil
import av
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import providers, vision, spatial, grounding
from .evidence_images import images_for
from .db import STORE, database, initialize
from .video import INTERVAL, analyze, inspect_clip


@asynccontextmanager
async def lifespan(app):
    initialize()
    with ThreadPoolExecutor(max_workers=1) as pool:
        app.state.pool = pool
        with database() as db:
            for row in db.execute("SELECT id,ext,duration FROM projects WHERE status IN ('processing','queued')"):
                pool.submit(analyze, *row)
            for row in db.execute("SELECT id,ext,duration FROM projects WHERE vision_status IN ('queued','processing')"):
                pool.submit(vision.process, *row)
        yield


app = FastAPI(title="TactiVision AI", lifespan=lifespan)
allowed_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS","http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "test"])
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins,
                   allow_methods=["GET","POST","DELETE"],allow_headers=["Content-Type"])


@app.middleware("http")
async def protect_local_api(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.method in {"POST", "DELETE", "PUT", "PATCH"}:
        origin = request.headers.get("origin")
        same_origin = f"{request.url.scheme}://{request.headers.get('host', '')}"
        if origin is not None and origin not in allowed_origins and origin != same_origin:
            return JSONResponse({"detail": "Untrusted request origin."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def project(pid):
    with database() as db:
        row = db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if row is None:
        raise HTTPException(404,"Project not found.")
    return dict(dict(row),vision_meta=json.loads(row["vision_meta"] or "null"), frames=json.loads(row["frames"]))


@app.get("/api/settings")
def settings():
    provider = providers.configured()
    return {"provider":provider.model if provider else None,"interval":INTERVAL}


@app.get("/api/projects")
def projects():
    with database() as db:
        return [dict(r) for r in db.execute("SELECT id,name,status,progress,duration,created,vision_status,vision_progress FROM projects ORDER BY created DESC,rowid DESC")]


@app.post("/api/projects",status_code=202)
async def upload(request: Request, name: str = Query(min_length=1,max_length=180)):
    name = Path(name.replace("\\","/")).name
    ext = Path(name).suffix[1:].lower()
    if ext not in {"mp4","webm"}:
        raise HTTPException(415,"Choose an MP4 or WebM clip.")
    pid = uuid4().hex
    folder = STORE / pid
    folder.mkdir()
    path = folder / ("clip." + ext)
    try:
        size = 0
        with path.open("wb") as dest:
            async for chunk in request.stream():
                size += len(chunk)
                if size > 128 * 1024**2:
                    raise HTTPException(413,"Upload exceeds 128 MiB.")
                await asyncio.to_thread(dest.write, chunk)
        try:
            duration = await asyncio.to_thread(inspect_clip,path,ext)
        except (ValueError, OSError, av.FFmpegError) as exc:
            raise HTTPException(422,"Invalid or unsupported video. Use H.264 MP4 or VP8/VP9 WebM, up to 120 seconds and 4K.") from exc
        checkpoint = vision.weights()
        run_vision = checkpoint is not None and checkpoint.is_file()
        with database() as db:
            db.execute("INSERT INTO projects(id,name,ext,duration,vision_status) VALUES(?,?,?,?,?)",
                       (pid,name,ext,duration,"queued" if run_vision else "unprocessed"))
    except BaseException:
        shutil.rmtree(folder)
        raise
    request.app.state.pool.submit(analyze,pid,ext,duration)
    if run_vision:
        request.app.state.pool.submit(vision.process,pid,ext,duration)
    return project(pid)


@app.get("/api/projects/{pid}")
def detail(pid: str):
    return project(pid)


@app.post("/api/projects/{pid}/vision",status_code=202)
def queue_vision(pid: str, request: Request):
    if not vision.weights() or not vision.weights().is_file():
        raise HTTPException(409,"Install vision dependencies and configure a local YOLO_WEIGHTS checkpoint.")
    with database() as db:
        cursor = db.execute("UPDATE projects SET vision_status='queued',vision_progress=0,vision_error=NULL WHERE id=? AND vision_status IN ('failed','unprocessed')",(pid,))
        if cursor.rowcount:
            db.execute("DELETE FROM calibrations WHERE project=?", (pid,))
            row = db.execute("SELECT ext,duration FROM projects WHERE id=?",(pid,)).fetchone()
    if cursor.rowcount:
        request.app.state.pool.submit(vision.process,pid,*row)
    return project(pid)


def vision_file(pid, name, media_type):
    if project(pid)["vision_status"] != "ready":
        raise HTTPException(409,"Vision results are not ready.")
    return FileResponse(STORE / pid / name,media_type=media_type)


@app.get("/api/projects/{pid}/annotated")
def annotated(pid: str):
    return vision_file(pid,"annotated.mp4","video/mp4")


@app.get("/api/projects/{pid}/tracking")
def tracking(pid: str):
    return vision_file(pid,"tracking.jsonl","application/x-ndjson")


class CalibrationResult(BaseModel):
    start: int
    end: int
    shot: int
    check_errors_m: list[float]
    inputs: spatial.Calibration


def saved_calibrations(pid):
    with database() as db:
        rows = db.execute("SELECT payload FROM calibrations WHERE project=? ORDER BY start",(pid,))
        return [json.loads(row[0]) for row in rows]


@app.get("/api/projects/{pid}/calibrations",response_model=list[CalibrationResult])
def get_calibrations(pid: str):
    project(pid)
    return saved_calibrations(pid)


@app.post("/api/projects/{pid}/calibrations",response_model=CalibrationResult)
def save_calibration(pid: str, body: spatial.Calibration):
    p = project(pid)
    if p["vision_status"]!="ready":
        raise HTTPException(409,"Tracking must finish first.")
    try:
        cal = spatial.calibrate(STORE/pid,p,body)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    with database() as db:
        if not db.execute("INSERT OR REPLACE INTO calibrations SELECT id,?,? FROM projects WHERE id=?",
                          (cal["start"],json.dumps(cal),pid)).rowcount:
            raise HTTPException(404,"Project was deleted.")
    return cal


@app.delete("/api/projects/{pid}/calibrations/{start}")
def remove_calibration(pid: str,start: int):
    with database() as db:
        if not db.execute("DELETE FROM calibrations WHERE project=? AND start=?",(pid,start)).rowcount:
            raise HTTPException(404,"Calibration not found.")
    return {"removed":start}


@app.get("/api/projects/{pid}/spatial")
def spatial_timeline(pid: str):
    from fastapi.responses import StreamingResponse
    p = project(pid)
    if p["vision_status"]!="ready":
        raise HTTPException(409,"Tracking must finish first.")
    rows = spatial.timeline(STORE/pid/"tracking.jsonl",saved_calibrations(pid),p["vision_meta"].get("source_sha256"))
    return StreamingResponse((json.dumps(row,separators=(",",":"))+"\n" for row in rows),
                             media_type="application/x-ndjson")


@app.get("/api/projects/{pid}/video")
def video(pid: str):
    p = project(pid)
    return FileResponse(STORE / pid / ("clip."+p["ext"]),media_type="video/"+p["ext"])


@app.get("/api/projects/{pid}/frames/{fid}")
def frame(pid: str,fid: str):
    if fid not in {f["id"] for f in project(pid)["frames"]}:
        raise HTTPException(404,"Frame not found.")
    return FileResponse(STORE / pid / (fid+".jpg"),media_type="image/jpeg")


@app.get("/api/projects/{pid}/evidence-frames/{index}")
def evidence_image(pid: str,index: int):
    from fastapi.responses import Response
    p=project(pid)
    if index<0 or index>36000:
        raise HTTPException(404,"Frame not found.")
    cache = STORE / pid / "evidence-cache" / f"{index}.jpg"
    if cache.is_file():
        return FileResponse(cache,media_type="image/jpeg",headers={"Cache-Control":"private, max-age=86400"})
    try:
        jpeg=images_for(STORE/pid/("clip."+p["ext"]),[index])[index]
    except ValueError as exc:
        raise HTTPException(404,"Frame not found.") from exc
    cache.parent.mkdir(exist_ok=True)
    temporary = cache.with_name(f"{index}-{uuid4().hex}.tmp")
    try:
        temporary.write_bytes(jpeg)
        os.replace(temporary, cache)
    finally:
        temporary.unlink(missing_ok=True)
    return Response(jpeg,media_type="image/jpeg",headers={"Cache-Control":"private, max-age=86400"})


class Question(BaseModel):
    question: str = Field(min_length=1,max_length=800)
    seconds: float | None = Field(default=None,ge=0)


@app.post("/api/projects/{pid}/questions")
def ask(pid: str, body: Question):
    p = project(pid)
    if p["status"] != "ready":
        raise HTTPException(409,"Wait for frame processing to finish.")
    question = body.question.strip()
    if not question or (body.seconds is not None and body.seconds > p["duration"]):
        raise HTTPException(422,"Provide a question and a time inside this clip.")
    provider = providers.configured()
    mode,evidence = grounding.retrieve(p,STORE/pid,saved_calibrations(pid),question,body.seconds)
    # Preserve exploratory visual Q&A for projects with keyframes only.
    visual_only = p["vision_status"]!="ready" and mode=="overview" and provider is not None
    frames = []
    if visual_only:
        lo,hi,target = grounding.window(question,body.seconds,p["duration"])
        frames=[f for f in p["frames"] if lo<=f["seconds"]<=hi]
        if len(frames)>4:
            frames=[frames[round(i*(len(frames)-1)/3)] for i in range(4)]
    model = provider.model if provider else "local-evidence"
    digest=hashlib.sha256(json.dumps([grounding.VERSION,question,body.seconds,mode,evidence,frames],
                                      sort_keys=True).encode()).hexdigest()
    key="grounded:"+digest
    with database() as db:
        saved=db.execute("SELECT body FROM answers WHERE project=? AND model=? AND question=?",(pid,model,key)).fetchone()
    if saved:
        return json.loads(saved[0])
    limitation=grounding.LIMITS[mode]
    answer=dict(observations=[],limitation=limitation,model=None,intent=mode,status="insufficient_evidence",
                evidence=evidence,usage={},rejected_claims=0,source_sha256=(p["vision_meta"] or {}).get("source_sha256"))
    if evidence:
        usage={}
        if provider:
            indices={e["frame_index"] for e in evidence}
            indices.update(f["start"]["frame_index"] for e in evidence for f in e["facts"] if f["start"])
            try:
                images=images_for(STORE/pid/("clip."+p["ext"]),indices)
                picks,usage=provider.select_claims(question,evidence,images)
            except Exception as exc:
                logging.warning("Grounded generation failed (%s)",type(exc).__name__)
                raise HTTPException(502,"The provider did not return a valid grounded response.") from exc
        else:
            picks=[grounding.proposal(e,e["facts"][0]) for e in evidence]
        claims,rejected=grounding.validate(picks,evidence)
        answer.update(observations=claims,rejected_claims=rejected,usage=usage,model=provider.model if provider else None,
                      status="supported" if claims else "insufficient_evidence")
    elif frames:
        try:
            result=provider.answer(pid,question,frames)
        except Exception as exc:
            raise HTTPException(502,"The visual provider could not return a valid response.") from exc
        # A matching image reference cannot verify model-authored prose.
        for o in result["observations"]:
            o["category"]="Visual interpretation - unverified"
        answer.update(result,status="visual_review" if result["observations"] else "insufficient_evidence")
        answer["limitation"]="Keyframe-only model interpretation. Visual meaning has not been independently verified."
    elif p["vision_status"]!="ready" and mode not in {"event","unsupported"}:
        answer["limitation"]="Completed tracking evidence is unavailable. "+limitation
    with database() as db:
        if db.execute("SELECT 1 FROM projects WHERE id=?",(pid,)).fetchone():
            db.execute("INSERT OR REPLACE INTO answers VALUES(?,?,?,?)",(pid,model,key,json.dumps(answer)))
    return answer


@app.delete("/api/projects/{pid}")
def delete(pid: str):
    with database() as db:
        cursor = db.execute("DELETE FROM projects WHERE id=? AND status NOT IN ('queued','processing') AND vision_status NOT IN ('queued','processing')",(pid,))
        if not cursor.rowcount:
            project(pid)
            raise HTTPException(409,"Wait for processing to finish before deleting.")
        db.execute("DELETE FROM calibrations WHERE project=?",(pid,))
        db.execute("DELETE FROM answers WHERE project=?",(pid,))
    shutil.rmtree(STORE / pid)
    return {"deleted":pid}


# Serve the built client on the same origin as its API.
from fastapi.staticfiles import StaticFiles
from .db import ROOT

client_dist = ROOT / "frontend" / "dist"
if client_dist.is_dir():
    app.mount("/", StaticFiles(directory=client_dist, html=True), name="workspace")

