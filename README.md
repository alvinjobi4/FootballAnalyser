# TactiVision AI
A local football video research workspace. Upload a clip, review timestamped JPEG evidence, and ask a visual question across the clip or around the playback cursor. Answers link to source moments.

## Windows setup
Tested with Windows x64, Python 3.14 and Node 24. From the repository root run:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt
.\.venv\Scripts\python -m pip install -r backend/requirements-vision.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
Copy-Item .env.example .env
.\scripts\start.ps1
```

Open http://127.0.0.1:8000. API docs are at /docs. For frontend development run npm.cmd --prefix frontend run dev alongside the backend. Run .\.venv\Scripts\python -m unittest discover -s tests -v after building.

## Configuration
Uploads, playback, timestamp extraction and history run offline on CPU. PyAV wheels include FFmpeg. Keyframe extraction works without a pretrained model. For visual Q&A set AI_PROVIDER=gemini, GEMINI_API_KEY and GEMINI_MODEL in .env, then restart the server. Each submitted question can send up to six sampled frames to Google and incur charges. The same model/question/selected evidence reuses its cached response. Usage metadata is stored when returned. No automatic provider calls on upload. Model availability depends on your account. See [Gemini models](https://ai.google.dev/gemini-api/docs/models) and [generateContent](https://ai.google.dev/api/generate-content).

Set FRAME_INTERVAL_SECONDS (0.5–30), TACTI_STORAGE or CORS_ORIGINS on the server. Sampling settings apply to new projects. Use one backend process. Browser decoding depends on local codec support. Source timestamps are playback-relative. Limited temporal sampling can miss brief events. Evidence references are checked mechanically. Visual meaning and worded quantities still need human review. Keep the server on loopback: the API has no user authentication. See [deployment and operational limits](docs/DEPLOYMENT.md).

See ARCHITECTURE.md for decisions, IMPLEMENTATION_PLAN.md for phase gates, RESEARCH_METHODOLOGY.md for the evaluation protocol and docs/API.md for routes. Phase 2 adds tracking and annotated playback. See [vision setup and validation](docs/VISION.md). Phase 3 adds manual pitch calibration, synchronized maps and measured visible-team shape. See [spatial analysis](docs/SPATIAL.md). The research evaluation runner and evidence report export are implemented; independent large-scale tactical validation remains pending.


The [grounded assistant guide](docs/GROUNDING.md) covers question-driven retrieval, evidence checks, clickable video references, and evidence report export.

The [research evaluation guide](docs/EVALUATION.md) describes the four comparison methods, local dataset manifests, annotation review, metrics, and charts generated from actual runs.

