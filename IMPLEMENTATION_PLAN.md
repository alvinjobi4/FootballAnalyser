# Implementation and acceptance
1. Foundation: upload a real supported clip, decode in a background worker, persist and reopen it, play original footage, seek to timestamped frames, ask questions through a configurable provider, abstain without evidence and cache valid answers. Pass API integration tests and frontend build. Live provider verification needs explicit credentials and opt-in.
2. Vision: benchmark YOLO and ByteTrack on annotated clips, inspect shot resets, uncertain jersey assignments and synchronized overlays.
3. Spatial intelligence: validate landmark mapping against held-out points, invalidate on camera movement and suppress metric outputs without reliable calibration.
4. Grounding: retrieve question-specific evidence, verify numerical claims, audit unsupported interpretations and export cited reports.
5. Evaluation: run four controlled arms with identical questions and model settings, persist actual scores, costs and latencies in CSV and JSON.
6. Refinement: profile CPU/GPU, test failure recovery, accessibility and browser playback, document deployment limits.

Proceed phase by phase. Full-match processing needs durable scheduling, chunking and storage quotas. GPU support depends on matched PyTorch/CUDA wheels. Do not install weights or call paid APIs during setup.

## Gate record, December 10, 2026
Phase 1 passed the production build and the foundation integration checks, including persistence, timestamped evidence, playback range requests and provider citation/cache behavior with a test provider. Live Gemini quality remains unverified. Phase 2 passed the build, seven automated tests and the real CPU soccer run documented in docs/VISION.md. The annotated clip and timestamped records were retrieved through the API. The selected-object benchmark is limited to one source clip. Phase 3 remains pending.


## Phase 3 acceptance
The production build, 11 automated tests and the local Edge pipeline check passed. Real YOLO and ByteTrack produced 95 tracked person observations in the 30-frame controlled video. The browser rendered calibrated positions through frame 14, then image-space positions with physical metrics disabled from the camera shift at frame 15. Known projective geometry, independent landmark rejection, visible-team shape and insufficient texture were checked separately. See docs/SPATIAL.md. Field accuracy remains unevaluated. Phase 4 remains pending.


## Phase 4 engineering verification
The production build, 15 automated tests and the Edge video-to-assistant check passed. Real football tracking records drove time-localized ball and movement answers. Tests rejected unsupported claim fields and verified calibration-sensitive caching and abstention. The multimodal integration used an inspected test transport with real source JPEGs. No cloud provider was configured for live evaluation. Research comparisons and held-out accuracy measurements remain pending.

## Phase 5 framework status

The four comparison runners, local dataset manifests, annotation review template, automatic and reviewed metrics, tracking scorer, per-request logs, CSV and JSON exports, and charts from observed values are implemented. The production frontend build and 18 automated tests passed. The four runners were exercised with real local football footage and a test provider. No live four-arm experiment or independent tactical annotation set has been completed. Comparative accuracy claims remain pending actual experiments and human review.

## Phase 6 audit, December 10, 2026

The frontend production build and 20 integration tests passed using temporary storage and test providers. The audit fixed malformed-video error handling, stale calibration on vision retry, repeat evidence-frame decoding, browser origin and host checks, evaluation preflight and resumable experiment logging, manifest calibration paths, and project status labels. Live `npm audit` and `pip-audit --local` found no known advisories after updating the local environment's pip to 26.3.1. The evaluation runner has not been exercised against a paid Gemini account. The local API has no user authentication and remains restricted to loopback. Full-match scheduling, storage quotas, independent field accuracy, held-out tactical review and GPU validation remain open.

