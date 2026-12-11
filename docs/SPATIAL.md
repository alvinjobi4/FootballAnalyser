# Calibrated spatial analysis

Open a project with completed tracking. The spatial panel follows original or annotated playback, including seeks. Green and blue indicate inferred team A and B, and grey indicates unknown kit. Choose a team or an individual track to inspect observations.

## Manual calibration

Open **Calibrate pitch landmarks** and select a source evidence frame. Supply the actual pitch length and width in metres. Choose a pitch corner as the origin, with x along the length and y along the width. Enter the known ground coordinates of identifiable line intersections or other fixed ground-plane landmarks. Keep this convention across calibrations.

Click at least four well-spread fit points around the visible area of interest, followed by two independent check points. The final two entries are reserved for validation. Each click is normalized relative to the displayed image and converted to decoded-frame pixels on the server. Use **Validate calibration** to save. A successful submission at the same anchor replaces the previous fit. A rejected submission leaves the saved fit intact. Remove a saved fit if its landmarks or dimensions are suspect.

The backend rejects duplicate points, insufficient fit area, singular or unstable geometry, and fit or held-out errors above one metre. It extends validity forward from the anchor only while the shot and dimensions stay constant and at least four distributed landmark patches remain stationary. At least 75% of usable patches must agree within 1.5 pixels at normalized correlation of 0.88 or higher. Insufficient texture can limit validity to the annotated frame. Recalibrate from another evidence frame after a pan, zoom or cut.

## Reading the panel

- Track positions use the bottom centre of confirmed person boxes. Metric positions require a validated frame, an unclipped lower box edge and a footpoint inside both the fit-point hull and the known pitch. The map omits unsupported points.
- Width is the cross-pitch extent and depth is the lengthwise extent of mapped visible players assigned to a team. Mean nearest-player spacing averages each mapped player's distance to their closest mapped teammate. At least two mapped teammates are required.
- The heatmap counts observations in a 20 by 13 grid over the preceding three seconds in the same shot and calibration interval. Cell intensity scales to the largest count in that window. Variable frame rates affect counts. The heatmap measures sampling density, not time in possession.
- Trails connect consecutive source-frame observations of one track. Select a visible player to see their observed path length and mean speed over a continuous calibrated interval of up to three seconds. A missing observation or a time step over half a second terminates the distance window.
- Image-space mode shows fractions of the camera view and disables metre-based coordinates, team shape, distance and speed. Its trails can include apparent movement caused by a moving camera.

## Evidence and limits

Human landmark identity and measured pitch dimensions are inputs. Agreement on two unused points cannot establish that the operator identified markings correctly or ruled out lens distortion. Repetitive textures can mask camera motion, while occlusion can invalidate a stationary shot early. A bounding-box footpoint approximates ground contact. Detector jitter, fragmented IDs and kit mistakes affect distance, speed and shape. These features describe only mapped visible players. The browser holds the short clip's spatial timeline in memory.

## Verification

Run the frontend build before the suites, from the repository root:

```powershell
npm.cmd --prefix frontend run build
.\.venv\Scripts\python -m unittest discover -s tests -v
node scripts/verify_spatial.mjs
```

The browser check requires Windows Edge, the installed local YOLO checkpoint and the Xiph soccer.mp4 fixture from Phase 2 verification. It uses a temporary database, API server and browser profile. It creates a 30-frame test clip with real players, artificial fixed markers and a controlled eight-pixel camera shift at frame 15. Marker coordinates define test geometry only. The script uploads the clip, waits for live YOLO and ByteTrack, enters the calibration through the browser, seeks through the clip and checks the rendered pitch, trails, heatmap and image-space fallback. Separate unit checks use a known projective transform and independent points. Match-specific positional accuracy still requires independently surveyed landmarks and player positions.

