# Vision setup and evidence

Install the base and vision requirements in the same project environment. The pinned vision dependencies were exercised on Windows x64 with Python 3.14 and CPU inference. To enable detection, place the trusted [Ultralytics YOLO11n checkpoint](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt) at storage/models/yolo11n.pt, or set YOLO_WEIGHTS to its local path. Empty disables automatic tracking. Model weights and clips are excluded from source control. The application uses no download step during processing.

VISION_DEVICE defaults to cpu. GPU operation needs a matching CUDA-enabled PyTorch installation and has not been validated. VISION_IMAGE_SIZE controls inference resolution (640 by default), and VISION_CONFIDENCE controls the detector threshold (0.10). ByteTrack uses separate person and ball associations and a 0.25 new-track threshold. Low-score boxes may therefore appear without an ID. Higher detector thresholds discard evidence that ByteTrack could otherwise use.

New uploads start tracking when the checkpoint exists. Open an older clip and select **Run tracking** to process it. The workspace offers original and annotated playback, job progress and a tracking download. Retries are available after failure. Settings and checkpoints apply to future jobs. Re-upload to compare a new configuration with a completed run.

## Evidence contract

Each JSONL row describes one displayed source frame, including frames with zero detections. The fields include zero-based frame index, seconds relative to the first timestamped frame, dimensions in source pixels and one-based shot number. Each detection contains its class, detector confidence, xyxy pixel box, nullable track ID, team and nullable team score. Group consecutive rows by project and track ID to reconstruct image-space trajectories. A null ID means that ByteTrack did not confirm an association. The score belongs to the detector; association confidence is unavailable. The project metadata records the source and checkpoint SHA-256 hashes, model filename, image size, device, threshold, frame count, shot count, detection totals and estimated Lab palette.

Shot changes use spatial and colour-histogram differences. Rapid camera movement and lighting shifts can split tracks. Similar-looking cuts and gradual transitions can be missed. IDs are temporary and scoped to a class and shot. Spectators, coaches, officials and goalkeepers can all be detected as people. Missed detections, occlusion and small balls interrupt trajectories. Neither a detection count nor a count of IDs represents the number of distinct players.

Automatic kit estimation uses robust torso samples per track and density clustering in illumination-weighted CIE Lab space. At least six sampled tracks and two supported, separated clusters are required. TEAM_COLOURS optionally accepts two comma-separated RGB hex codes, in A,B order. Use colours sampled under match lighting. Unknown assignments indicate weak, conflicting or unavailable colour evidence. Scores express colour separation and have no probabilistic calibration. Background, kit patterns, camera angle and lighting can cause incorrect assignments, including for officials with similar clothing.

The H.264 overlay is silent. Use original playback for audio. Rendering uses the original frame index and playback-relative timestamps, with a 90 kHz encoding time base. Processing scans the entire clip twice and can run slower than playback on CPU. Coordinates remain in image space. No physical speed, possession, player identity or formation follows from these records.

## Reproduce verification

Build the frontend, then run the unittest suite as described in README.md. For the real clip check, start a separate local server with TACTI_STORAGE set to a fresh temporary directory and AI_PROVIDER=off. Use the [Xiph Soccer CIF source sequence](https://media.xiph.org/video/derf/y4m/soccer_cif.y4m) and run:

```powershell
.\.venv\Scripts\python scripts/verify_soccer.py storage/validation/soccer_cif.y4m --address http://127.0.0.1:8771
```

The script encodes the input for browser playback, uploads it, waits for the genuine vision job, downloads its output and compares every decoded presentation timestamp. It also scores selected hand-labeled objects from research/soccer-cif-reference.json. The annotations cover two short intervals in one clip and omit other visible subjects. They support a small localization and continuity check only. Full-sequence precision, recall, IDF1, jersey accuracy and generalization require independent, exhaustive annotations.

## Recorded Windows CPU run

On December 10, 2026 the built workspace processed the 10-second, 352 by 288, 30 fps Soccer CIF clip through the upload API. YOLO11n returned 1,190 person and 150 ball boxes over 300 frames. All 300 overlay timestamps matched the source exactly. The validation run took 51.64 seconds including polling and artifact retrieval. The source MP4 SHA-256 was ddefa3da141cfa75f85445db7de9b5cba481968763e37e2fe60fbeeebf4024c3. The checkpoint SHA-256 was 0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1.

At IoU 0.50, boxes matched all six labeled person instances and four labeled ball instances. Four of five labeled pairs retained the same non-null ID. The final classifier labeled 569 person observations A, 40 B and 581 unknown. Of six labeled red-kit observations, two received A and four were unknown. The clip showed one detected shot. A separate controlled variable-frame-rate regression verified that a cut resets IDs and retains irregular timestamps. Detection and overlay alignment passed this engineering gate. Team labels remain tentative and should be checked against the footage.

