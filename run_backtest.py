#!/usr/bin/env python3
"""Replay a file, or collect an explicit KRW universe via public quotation APIs."""

import argparse
import json
from pathlib import Path

from backend.core.backtest.engine import from_file
from backend.core.backtest.history import public_frames
from backend.core.data.repository import Repository
from backend.core.exchange.base import Quotes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/replay.json"))
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--collect", nargs="+", metavar="KRW-COIN")
    args = parser.parse_args()
    if args.days < 1:
        parser.error("days must be positive")
    if args.collect:
        repo = Repository(args.input.with_suffix(".candles.db"), "public", 0)
        quotes = Quotes()
        try:
            frames = public_frames(repo, quotes, args.collect, args.days)
        finally:
            quotes.client.close()
        with args.input.open("x") as out:
            json.dump(frames, out, allow_nan=False)
    print(json.dumps(from_file(args.input, args.days), allow_nan=False))


if __name__ == "__main__":
    main()
