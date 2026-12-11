import argparse
import json
import os
from pathlib import Path
from dotenv import load_dotenv

from backend.providers import Gemini
from .annotations import load, load_reviews, review_template
from .datasets import import_directory, load_manifest
from .report import chart, write_report
from .runner import run
from .tracking import evaluate


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="TactiVision research evaluation")
    sub = parser.add_subparsers(dest="action", required=True)
    scan = sub.add_parser("index")
    scan.add_argument("dataset", choices=["soccernet", "soccernet_gsr", "soccertrack_v2"])
    scan.add_argument("root", type=Path)
    scan.add_argument("output", type=Path)
    execute = sub.add_parser("run")
    execute.add_argument("manifest", type=Path)
    execute.add_argument("annotations", type=Path)
    execute.add_argument("output", type=Path)
    execute.add_argument("--execute-paid", action="store_true")
    execute.add_argument("--input-usd-per-million", type=float)
    execute.add_argument("--output-usd-per-million", type=float)
    review = sub.add_parser("review-template")
    review.add_argument("results", type=Path)
    review.add_argument("output", type=Path)
    report = sub.add_parser("report")
    report.add_argument("results", type=Path)
    report.add_argument("annotations", type=Path)
    report.add_argument("reviews", type=Path)
    report.add_argument("output", type=Path)
    track = sub.add_parser("tracking")
    track.add_argument("predictions", type=Path)
    track.add_argument("ground_truth", type=Path)
    args = parser.parse_args()
    if args.action == "index":
        print(f"Indexed {import_directory(args.dataset, args.root, args.output)} local clips")
    elif args.action == "run":
        if not args.execute_paid:
            parser.error("Live API requests require --execute-paid")
        if not os.getenv("GEMINI_API_KEY") or not os.getenv("GEMINI_MODEL"):
            parser.error("Configure GEMINI_API_KEY and GEMINI_MODEL")
        clips = load_manifest(args.manifest)
        questions = load(args.annotations)
        pricing = None
        if args.input_usd_per_million is not None or args.output_usd_per_million is not None:
            if args.input_usd_per_million is None or args.output_usd_per_million is None:
                parser.error("Supply both pricing rates")
            pricing = args.input_usd_per_million, args.output_usd_per_million
        rows = run(clips, questions, Gemini(os.environ["GEMINI_MODEL"], os.environ["GEMINI_API_KEY"]), args.output, pricing)
        print(f"Completed {len(rows)} actual requests")
    elif args.action == "review-template":
        review_template(args.results, args.output)
    elif args.action == "tracking":
        print(json.dumps(evaluate(args.predictions, args.ground_truth), indent=2))
    else:
        rows = write_report(args.results, load(args.annotations), load_reviews(args.reviews), args.output)
        print(json.dumps({"rows": len(rows), "charts": chart(rows, args.output)}))


if __name__ == "__main__":
    main()
