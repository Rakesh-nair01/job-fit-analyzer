"""Command line: python -m job_fit --jd job.txt --resume resume.txt [--out report.md] [--offline]"""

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
    args = p.parse_args(argv)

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
    return 0


if __name__ == "__main__":
    sys.exit(main())
