import argparse
import json
from dataclasses import asdict
from pathlib import Path

from . import compare_parsed
from .link import link_files
from .normalize import parse


def main():
    parser = argparse.ArgumentParser(description="Score international address pairs offline.")
    commands = parser.add_subparsers(dest="command", required=True)
    pair = commands.add_parser("compare", help="Explain a single pair")
    pair.add_argument("left")
    pair.add_argument("right")
    pair.add_argument("--country", default="")
    pair.add_argument("--left-country", default="")
    pair.add_argument("--right-country", default="")
    files = commands.add_parser("link", help="Score every pair across two id,address CSVs")
    for arg in ("left", "right", "output"):
        files.add_argument(arg, type=Path)
    for command in (pair, files):
        command.add_argument(
            "--prior", type=float, default=0.5, help="Expected match fraction among candidate pairs"
        )
    args = parser.parse_args()
    if not 0 < args.prior < 1:
        parser.error("--prior must be strictly between 0 and 1")
    if args.command == "compare":
        try:
            left = parse(args.left, args.left_country or args.country)
            right = parse(args.right, args.right_country or args.country)
        except ValueError as exc:
            parser.error(str(exc))
        comparison = compare_parsed(left, right)
        result = asdict(comparison)
        result["confidence"] = comparison.confidence_at(args.prior)
        result["prior"] = args.prior
        result["left"] = asdict(left) if left else None
        result["right"] = asdict(right) if right else None
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        try:
            link_files(args.left, args.right, args.output, prior=args.prior)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))


if __name__ == "__main__":
    main()
