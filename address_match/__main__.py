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
    args = parser.parse_args()
    if args.command == "compare":
        try:
            left = parse(args.left, args.left_country or args.country)
            right = parse(args.right, args.right_country or args.country)
        except ValueError as exc:
            parser.error(str(exc))
        result = asdict(compare_parsed(left, right))
        result["left"] = asdict(left) if left else None
        result["right"] = asdict(right) if right else None
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        try:
            link_files(args.left, args.right, args.output)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))


if __name__ == "__main__":
    main()
