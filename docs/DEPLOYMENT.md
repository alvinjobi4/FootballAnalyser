# Local deployment and operations

TactiVision is a single-user, loopback-only research workspace. It has no user accounts, API authentication, upload quota or durable multi-worker queue. Do not bind Uvicorn to `0.0.0.0` or place it behind a public reverse proxy. Default host filtering accepts `localhost` and `127.0.0.1`; browser mutation requests from other origins are rejected. CORS_ORIGINS permits trusted development frontends, not API authentication.

## Start on Windows

Install Python 3.14 x64 and Node 24. In PowerShell from the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt
.\.venv\Scripts\python -m pip install -r backend/requirements-vision.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
Copy-Item .env.example .env
.\scripts\start.ps1
```

Open `http://127.0.0.1:8000`. Keep `.env`, `storage/`, source clips, tracking artifacts and evaluation outputs local. The `.gitignore` excludes common local media and secrets, but verify changes before sharing the directory. Set `YOLO_WEIGHTS` to a trusted local checkpoint to enable automatic tracking. Set `AI_PROVIDER=gemini`, `GEMINI_MODEL` and `GEMINI_API_KEY` only when you intend to send selected source frames to Gemini. Restart the backend after editing `.env`. Provider calls occur when questions are submitted, not during upload.

Use one backend process. The in-process worker serializes analysis jobs; multiple Uvicorn workers can duplicate work and corrupt job state. A restart recovers queued and processing jobs. A failed vision job can be retried from the clip page; previous calibration is cleared because the new tracks may differ. Back up `storage/projects.sqlite` together with project directories while the service is stopped. The evidence JPEG cache under each project is disposable. Monitor available disk space: each project stores the original clip, sampled frames, tracking JSONL and a silent annotated MP4.

## Verify before use

```powershell
npm.cmd --prefix frontend run build
.\.venv\Scripts\python -m unittest discover -s tests -v
```

The frontend build must precede the integration suite. Tests create temporary project storage and use a test provider; they do not require or call Gemini. For a real YOLO/ByteTrack clip check, follow [vision verification](VISION.md). Evaluation runs using `--execute-paid` can incur charges; see [research evaluation](EVALUATION.md).

For dependency advisory checks, run `npm.cmd --prefix frontend audit`. In an environment with `pip-audit` installed, run `.\.venv\Scripts\python -m pip_audit --local`. Keep the virtual environment's pip current before installing untrusted packages. These checks query current advisory databases and do not prove that the application or model outputs are secure.

## Operational limits

Uploads are limited to 128 MiB, 120 seconds, 4K, and H.264 MP4 or VP8/VP9 WebM. Vision can be slow on CPU and is not designed for full matches. The decoded evidence-frame cache reduces repeat seeks, but the first request for a late frame still scans from the start. The application has no storage eviction policy. Browser playback depends on installed codec support. Camera motion, occlusion, false detections, uncertain kit colours and missing pitch landmarks can make tactical observations unreliable; physical metrics are suppressed outside validated calibration intervals. Claim validation checks typed numerical facts and citations, not the truth of visual prose. No independent tactical benchmark or live Gemini quality assessment has been completed.
