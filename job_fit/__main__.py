"""Command line.

    python -m job_fit --jd job.txt --resume resume.txt [--out report.md] [--offline]
    python -m job_fit --jd job.txt --resume resume.txt --prep --ctc 4160000 --currency INR [--company X]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .analyzer import analyze
from .report import to_markdown


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="job_fit", description="Score a resume against a job description.")
    p.add_argument("--jd", required=True, type=Path, help="job description text file")
    p.add_argument("--resume", required=True, type=Path, help="resume text file")
    p.add_argument("--out", type=Path, help="write the Markdown report here (default: print)")
    p.add_argument("--offline", action="store_true", help="use the keyword baseline (no API key needed)")
    p.add_argument("--model", help="Claude model to use (default: $JOBFIT_MODEL or claude-sonnet-5-5)")
    p.add_argument("--prep", action="store_true",
                   help="also research the company and write interview prep (needs an API key)")
    p.add_argument("--ctc", type=float, help="your current annual compensation (required with --prep)")
    p.add_argument("--currency", default="INR", help="currency of --ctc (default INR)")
    p.add_argument("--company", default="", help="company name (default: detected from the job description)")
    p.add_argument("--location", default="", help="your location, for salary data")
    p.add_argument("--prep-out", type=Path, help="write the interview prep here (default: print)")
    args = p.parse_args(argv)
    if args.prep and (args.offline or not args.ctc or args.ctc <= 0):
        p.error("--prep needs a positive --ctc and can't be combined with --offline")

    mode = "offline" if args.offline else "llm"
    if mode == "llm" and not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set. Set it, or run with --offline.", file=sys.stderr)
        return 2
    report = analyze(args.jd.read_text(encoding="utf-8"), args.resume.read_text(encoding="utf-8"),
                     mode=mode, model=args.model)
    markdown = to_markdown(report)
    if args.out:
        args.out.write_text(markdown, encoding="utf-8")
        print(f"Fit score {report.score:.0f}/100. Report written to {args.out}")
    else:
        print(markdown)
    if args.prep:
        from .prep import InterviewPrepper, prep_to_markdown
        prep = InterviewPrepper(**({"model": args.model} if args.model else {})).prepare(
            args.jd.read_text(encoding="utf-8"), args.resume.read_text(encoding="utf-8"),
            args.ctc, args.currency, args.company, args.location)
        prep_md = prep_to_markdown(prep)
        if args.prep_out:
            args.prep_out.write_text(prep_md, encoding="utf-8")
            print(f"Interview prep written to {args.prep_out}")
        else:
            print(prep_md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
