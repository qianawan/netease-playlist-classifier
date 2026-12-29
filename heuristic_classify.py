#!/usr/bin/env python3
"""Baseline heuristic classifier (no LLM needed, rough but instant).

Usage:
    python3 heuristic_classify.py [--input tracks.json] [--out classified.json]

Language is guessed from the script used in the title/artist name
(kana -> 日语, hangul -> 韩语, han -> 华语, otherwise 英语), and genre
from a few keywords (soundtrack/OST/原声, piano/instrumental, 古风
artist list). Everything else falls back to 流行 with low confidence.

This is only a baseline: it cannot tell that a Japanese singer is
singing in English, or that a Latin-titled song is a Chinese ballad.
For a large, mixed library the LLM batch workflow in
prompts/classify_prompt.md is much more accurate. The output format is
identical, so both feed merge_and_export.py the same way.
"""

import argparse
import json
import re

GUFENG_ARTISTS = {"HITA", "双笙（陈元汐）", "双笙", "银临", "黄诗扶", "小曲儿", "司夏", "清弄", "蛋卷"}
OST_KEYWORDS = ["soundtrack", "ost", "original score", "原声", "配乐", "主题曲", "片尾曲", "op", "ed"]
INSTRUMENTAL_KEYWORDS = ["instrumental", "piano", "钢琴", "纯音乐", "bgm"]


def guess_language(track: dict) -> str:
    text = (track["name"] or "") + " " + " ".join(track["artists"])
    if re.search(r"[぀-ヿ]", text):
        return "日语"
    if re.search(r"[가-힯]", text):
        return "韩语"
    if re.search(r"[一-鿿]", text):
        return "华语"
    return "英语"


def guess_genre(track: dict) -> tuple[str, str]:
    text = ((track["name"] or "") + " " + (track.get("album") or "")).lower()
    if any(a in GUFENG_ARTISTS for a in track["artists"]):
        return "古风·国风", "中"
    if any(k in text for k in OST_KEYWORDS):
        return "动漫·游戏·影视OST", "中"
    if any(k in text for k in INSTRUMENTAL_KEYWORDS):
        return "古典·纯音乐", "低"
    return "流行", "低"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default="tracks.json")
    parser.add_argument("--out", default="classified.json")
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as f:
        tracks = json.load(f)
    rows = []
    for t in tracks:
        genre, confidence = guess_genre(t)
        rows.append({"n": t["n"], "language": guess_language(t),
                     "genre": genre, "confidence": confidence})
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print(f"wrote {len(rows)} baseline classifications to {args.out}")


if __name__ == "__main__":
    main()
