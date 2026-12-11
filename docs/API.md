# Local API
Open /docs on the backend for interactive schemas. POST /api/projects?name=clip.mp4 accepts raw video bytes and returns 202 with a project ID. The browser supplies the source filename as a display label. Poll GET /api/projects/{id} for progress, frames and errors. GET the video subresource with HTTP Range for playback or frames/{frame_id} for a JPEG. POST questions with question and optional seconds. Provider errors return 502. DELETE removes a completed or failed project. GET /api/projects lists history and GET /api/settings exposes public configuration.

## Vision endpoints
POST /api/projects/{id}/vision queues an existing project or retries a failed job. Repeating the request while queued, processing or ready reuses that job. GET /api/projects/{id} includes vision_status, vision_progress, vision_error and vision_meta. GET /api/projects/{id}/tracking streams newline-delimited JSON. GET /api/projects/{id}/annotated supports byte-range playback. Both artifact endpoints return 409 until ready.


## Spatial endpoints
GET /api/projects/{id}/calibrations lists saved inputs and validation diagnostics. POST to the same path with frame_id, length and width in metres, fit and check arrays. Each landmark carries image [x,y] fractions and pitch [x,y] metres. Invalid fits return 422. Accepted fits replace the calibration at that anchor. DELETE /api/projects/{id}/calibrations/{start} removes one anchor.

GET /api/projects/{id}/spatial returns one JSONL row per timestamped tracking frame. Each row contains the source index, time, shot, tracked player image coordinates and nullable pitch coordinates. Null calibration, dimensions and metrics indicate image space. An empty metrics object indicates calibrated geometry with insufficient visible team support.

## Grounded answers
POST /api/projects/{pid}/questions with question and optional seconds. Responses include intent, status, observations, evidence, limitations, model, usage and rejected_claims. Source frame indices and seconds are playback-relative. Motion references include start and end. GET /api/projects/{pid}/evidence-frames/{index} serves an exact source-frame JPEG. Exported responses retain the evidence snapshot used to produce the answer.

