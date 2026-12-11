# Research evaluation

Phase 5 provides four experimental arms. Direct video sends the whole MP4 to the same Gemini model. Keyframes sends six uniformly sampled source JPEGs. Keyframes plus tracking sends those same images with matching JSONL detections. Question evidence uses the application retriever and validates selected typed claims. Each arm uses the same clip, question, model, temperature and JSON response mode. The direct video arm has a 20 MiB upload limit. Input bytes, image count, prompt characters, provider token usage and latency are logged per response so input budget differences remain visible.

Create a licensed local manifest following `research/manifest.example.json` and independently annotated questions following `research/questions.example.json`. The `manual`, `soccernet`, `soccernet_gsr` and `soccertrack_v2` adapters use local files only. The dataset indexer lists MP4 files from an already extracted licensed dataset. Supply tracking JSONL for the two structured arms. The question evidence arm can also load saved calibration records. A match must belong to one split. Keep each dataset's own ground truth and licensing conditions with its files.

```powershell
python -m research.evaluation index soccernet D:\licensed-soccernet D:\licensed-soccernet\manifest.json
python -m research.evaluation run research\manifest.json research\questions.json research\results --execute-paid
python -m research.evaluation review-template research\results\results.json research\reviews.json
python -m research.evaluation report research\results\results.json research\questions.json research\reviews.json research\results
```

The runner only contacts Gemini when `--execute-paid` is supplied. Set `GEMINI_API_KEY` and `GEMINI_MODEL` in the local `.env`. Supply both pricing flags to estimate USD from provider token counts. Before any provider call, the runner checks all videos, the 20 MiB direct-video budget, tracking coverage for sampled frames and calibration files. It records hashes of questions, model, pricing, source videos, tracking and calibrations. Results are written atomically after each response. Repeating the same command with unchanged inputs resumes missing arms; changed inputs require a new output directory. A provider response may still be billed if the process stops before it is saved. Write generated manifests at the dataset root, and use local MP4 clips with tracking JSONL for all four arms.

The review template requires a human reviewer to score tactical accuracy, factual correctness, unsupported claims and citation entailment. Missing reviews produce `null` values. Answerability, appropriate abstention, interval overlap, latency and token usage are computed automatically. Charts are generated only for metrics with observed values and label each arm's sample size. No experimental scores or charts have been produced by this implementation. Full tracking metrics require labeled trajectories and a dedicated matching protocol.

For labeled tracking frames, supply JSONL with `frame_index` and `persons`, each containing a stable `id` and an `bbox` in source pixels. Run `python -m research.evaluation tracking predictions.jsonl ground_truth.jsonl` to compute frame box matches at IoU 0.5, false positives, misses, ID switches and MOTA. Unlabeled frames are excluded. These results must be reported with the labeled frame count and annotation coverage.
