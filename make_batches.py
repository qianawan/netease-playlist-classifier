#!/usr/bin/env python3
"""Split tracks.json into text batches for LLM classification.

Usage:
    python3 make_batches.py [--input tracks.json] [--outdir batches] [--size 500]

Each batch file has one song per line:

    序号 | 歌名 | 歌手 | 专辑

Feed one batch file plus prompts/classify_prompt.md to any LLM, and save
its JSON answer as batches/batch-XX-classified.json. Repeat per batch;
batches are independent and can be classified in parallel.
"""

import argparse
import json
import os


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default="tracks.json")
    parser.add_argument("--outdir", default="batches")
    parser.add_argument("--size", type=int, default=500, help="songs per batch (default: 500)")
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as f:
        tracks = json.load(f)
    os.makedirs(args.outdir, exist_ok=True)
    for i in range(0, len(tracks), args.size):
        chunk = tracks[i:i + args.size]
        path = os.path.join(args.outdir, f"batch-{i // args.size + 1:02d}.txt")
        with open(path, "w", encoding="utf-8") as f:
            for t in chunk:
                f.write(f"{t['n']} | {t['name']} | {'/'.join(t['artists'])} | {t.get('album') or ''}\n")
        print(path, len(chunk), f"({chunk[0]['n']}-{chunk[-1]['n']})")


if __name__ == "__main__":
    main()
