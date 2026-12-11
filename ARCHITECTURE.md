# Architecture
React and Vite proxy /api to a single local FastAPI process. SQLite stores project metadata, job state and cached answers. UUID directories hold immutable source bytes and sampled JPEGs. All paths derive from server IDs. One worker processes clips sequentially to bound CPU load. Interrupted jobs are recovered on startup.
 
Phase 1 accepts browser-compatible MP4/H.264 and WebM VP8/VP9. PyAV uses FFmpeg libraries bundled in its wheels for probing, sequential decoding and presentation timestamps. Frame time is relative to the first displayed frame. Downscale samples before storing or sending them. Prefer Python 3.12 for later PyTorch integration. CPU decoding needs no model weights. Variable timestamps, rotated footage, unusual codecs and camera motion require evaluation. One process and local trusted users only.
 
A provider boundary accepts a question and sampled frames. Gemini REST keeps credentials server-side. Answers cite frame IDs resolved to stored times. Typed tracking facts and numerical claims are checked against stored evidence; model-authored visual interpretation still needs human review. Pitch metrics require a validated calibration interval.

## Phase 2 vision jobs

The existing project UUID joins the immutable clip, keyframe evidence and vision artifacts. SQLite migrates existing rows to unprocessed. Upload queues a vision job if a local checkpoint exists. The single worker restores unfinished jobs on startup. The first streaming pass decodes presentation timestamps, detects people and sports balls, resets class-specific ByteTrack instances at detected shot changes and samples torso colours per track. The second pass joins detections by frame index and timestamp, assigns kit colours, and encodes H.264. Completed artifacts become accessible after both files are published. See docs/VISION.md for formats and limitations.


## Phase 3 spatial analysis

Calibration records in SQLite store original-frame fractions, pitch coordinates, confirmed dimensions, fit matrix, independent residuals, project source hash and validated frame interval. Spatial projection reads the immutable tracking JSONL. It preserves shot-scoped IDs, timestamps and frame indices. No detector rerun is required for legacy projects. The client selects the latest observation at or before the presented video time and resets rolling windows on calibration and shot boundaries. See docs/SPATIAL.md for reliability gates, measured features and field-validation limits.

## Question-driven evidence
The assistant joins tracking and calibrated spatial rows by frame, retrieves question-specific evidence, and decodes exact source images for multimodal review. Typed claim validation and server-owned text rendering sit between the provider and the user. The same selected observations power local answers, citation images, timeline navigation and JSON reports. See docs/GROUNDING.md.

