# Evidence-grounded tactical assistant

Open a completed project and ask a question in **Tactical assistant**. Questions about visible tracks, ball candidates, movement, width, depth and spacing use different evidence. For example, ask “Where was the ball at 5 seconds?”, “Which tracks moved from 2 to 5 seconds?” or “How wide was Team A?”. Enable **Focus on the current playback time** to restrict the search to 1.5 seconds either side of the cursor. Clicking a reference or timeline diamond seeks the video. Interval claims link both endpoints. **Export evidence report** saves the question, response, measurements, supporting records and limitations as JSON.

## Retrieval and validation

The backend streams the project tracking record alongside its calibrated spatial timeline. It resolves time, kit and temporary track filters, ranks candidate frames within shot/second bins, and retrieves up to four separated moments. Motion uses up to three intervals. Grounded Gemini requests send JPEGs decoded from the exact cited source indices, including needed endpoints, plus bounding boxes, confidence, measurement options and provenance. No whole video is sent. With the provider disabled, the server presents locally computed claims. Set AI_PROVIDER=gemini, GEMINI_MODEL and GEMINI_API_KEY on the backend to enable external visual review.

The model selects and orders typed claim proposals or abstains. A proposal must exactly reproduce the retrieved fact ID, predicate, subject, value, unit and timestamp. Extra model prose is rejected. The server constructs the displayed sentence and reference times from the stored measurements. This constrained generation allows reproducible numerical checks and deliberately limits the range of answers. The report includes the source hash when available, frame indices, shot, calibration anchor, supporting records, rejected-claim count and provider usage when returned. Results are cached by project, model, question, playback focus, retrieval version and evidence contents.

Ball positions use detector-box centres as percentages from the left and top edges. Ball scores are detector outputs. Movement compares normalized image positions along the dominant image axis across consecutive observations of one ID in the same shot. Width, depth and spacing require calibrated visible team tracks. Cross-frame shape comparisons require the same mapped track IDs, team, calibration anchor and shot at both endpoints. Sampled moments do not establish a sequence-wide maximum, a pass, possession, defensive roles, or the cause of a scoring chance.

Intent routing uses English lexical patterns. Complex compound questions and paraphrases can retrieve imperfect evidence. Camera motion, mistaken tracks, kit assignments, missed detections and calibration errors carry through to the answer. Mechanical validation checks consistency with extracted evidence; it cannot certify a detector hit as a true ball. For older projects with keyframes only, general visual descriptions from a configured provider are explicitly labeled unverified. Run tracking to enable claim-level measurement checks.

## Verification

Build the frontend, run the backend test suite, then run the local Edge pipeline:

```powershell
npm.cmd --prefix frontend run build
.\.venv\Scripts\python -m unittest discover -s tests -v
node scripts/verify_spatial.mjs
```

The football regression uses the unchanged ten-second Xiph Soccer CIF MP4 and its real YOLO/ByteTrack output. It checks the source SHA-256, candidate confidence and timestamp against detection records, movement endpoints, abstention, calibration-sensitive caching and measured width under controlled test geometry. A test transport inspects the actual JPEG payload and deliberately proposes unsupported claims. The browser check processes a marked excerpt of the same football recording and verifies the displayed reference image and the resulting playback time. These checks use one recording and do not measure tactical accuracy on independent matches. Live Gemini quality and comparative baseline performance remain unevaluated.

