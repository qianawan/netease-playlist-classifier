#!/usr/bin/env python3
"""Validate and merge per-batch classification results, then export.

Usage:
    python3 merge_and_export.py [--tracks tracks.json]
                                [--classified batches/ | classified.json]
                                [--outdir out]

--classified accepts either a directory containing batch-*-classified.json
files or a single classified.json. Validation: total count must match the
track list, sequence numbers must be exactly 1..N with no gaps or
duplicates, and every language/genre/confidence value must be in the
allowed set. Any problem is reported and nothing is exported.

Outputs in --outdir:
    classified.json   merged classification
    summary.md        language / genre distributions + cross table
    classified.csv    one row per song (UTF-8 with BOM, opens in Excel)
    classified.xlsx   same, with filters (only if openpyxl is installed)
"""

import argparse
import collections
import csv
import datetime
import glob
import json
import os
import sys

LANGUAGES = ["华语", "粤语", "英语", "日语", "韩语", "其他语言", "纯音乐"]
GENRES = ["流行", "R&B·Soul", "爵士", "民谣·独立", "摇滚", "电子·舞曲",
          "说唱·嘻哈", "古风·国风", "动漫·游戏·影视OST", "古典·纯音乐", "其他"]
CONFIDENCES = ["高", "中", "低"]


def load_classified(path: str) -> list[dict]:
    if os.path.isdir(path):
        files = sorted(glob.glob(os.path.join(path, "batch-*-classified.json")))
        if not files:
            raise SystemExit(f"no batch-*-classified.json found in {path}")
    else:
        files = [path]
    rows = []
    for file in files:
        with open(file, encoding="utf-8") as f:
            rows.extend(json.load(f))
    return rows


def validate(rows: list[dict], expected: int) -> None:
    errors = []
    if len(rows) != expected:
        errors.append(f"count mismatch: {len(rows)} classified vs {expected} tracks")
    ns = sorted(r["n"] for r in rows)
    if ns != list(range(1, expected + 1)):
        missing = sorted(set(range(1, expected + 1)) - set(ns))
        dupes = [n for n, c in collections.Counter(ns).items() if c > 1]
        errors.append(f"sequence numbers not exactly 1..{expected}; missing={missing[:10]} dupes={dupes[:10]}")
    for r in rows:
        if r.get("language") not in LANGUAGES:
            errors.append(f"n={r.get('n')}: bad language {r.get('language')!r}")
        if r.get("genre") not in GENRES:
            errors.append(f"n={r.get('n')}: bad genre {r.get('genre')!r}")
        if r.get("confidence") not in CONFIDENCES:
            errors.append(f"n={r.get('n')}: bad confidence {r.get('confidence')!r}")
        if len(errors) > 20:
            break
    if errors:
        print("validation failed:", file=sys.stderr)
        for e in errors:
            print(" -", e, file=sys.stderr)
        raise SystemExit(1)


def distribution(title: str, counter: collections.Counter, total: int) -> list[str]:
    lines = [f"## {title}", "", "| 类别 | 首数 | 占比 |", "|---|---:|---:|"]
    for key, count in counter.most_common():
        lines.append(f"| {key} | {count} | {count / total:.1%} |")
    lines.append("")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tracks", default="tracks.json")
    parser.add_argument("--classified", default="batches", help="directory of batch-*-classified.json, or one classified.json")
    parser.add_argument("--outdir", default="out")
    args = parser.parse_args()

    with open(args.tracks, encoding="utf-8") as f:
        tracks = json.load(f)
    rows = load_classified(args.classified)
    validate(rows, len(tracks))
    rows.sort(key=lambda r: r["n"])
    by_n = {r["n"]: r for r in rows}
    os.makedirs(args.outdir, exist_ok=True)

    with open(os.path.join(args.outdir, "classified.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)

    total = len(rows)
    lines = [f"# 歌单分类统计（共 {total} 首）", ""]
    lines += distribution("语言分布", collections.Counter(r["language"] for r in rows), total)
    lines += distribution("曲风分布", collections.Counter(r["genre"] for r in rows), total)
    lines += distribution("分类把握", collections.Counter(r["confidence"] for r in rows), total)
    genres = [g for g, _ in collections.Counter(r["genre"] for r in rows).most_common()]
    langs = [l for l, _ in collections.Counter(r["language"] for r in rows).most_common()]
    cross = collections.Counter((r["language"], r["genre"]) for r in rows)
    lines += ["## 语言 × 曲风交叉表", "",
              "| 语言＼曲风 | " + " | ".join(genres) + " | 合计 |",
              "|---|" + "---:|" * (len(genres) + 1)]
    for lang in langs:
        cells = [str(cross.get((lang, g), 0)) for g in genres]
        lines.append(f"| {lang} | " + " | ".join(cells) + f" | {sum(cross.get((lang, g), 0) for g in genres)} |")
    lines.append("")
    with open(os.path.join(args.outdir, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    header = ["序号", "歌名", "歌手", "专辑", "语言", "曲风", "分类把握", "发行年份", "网易云链接"]
    table = []
    for t in tracks:
        c = by_n[t["n"]]
        year = ""
        if t.get("publishTime"):
            year = datetime.datetime.fromtimestamp(t["publishTime"] / 1000, datetime.UTC).year
        table.append([t["n"], t["name"], " / ".join(t["artists"]), t.get("album") or "",
                      c["language"], c["genre"], c["confidence"], year,
                      f"https://music.163.com/song?id={t['id']}"])
    with open(os.path.join(args.outdir, "classified.csv"), "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(table)

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("openpyxl not installed; skipped xlsx (pip install openpyxl to enable)")
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "全部歌曲"
        ws.append(header)
        for row in table:
            ws.append(row)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:I{len(table) + 1}"
        for i, width in enumerate([8, 42, 30, 34, 10, 20, 10, 10, 38], 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="C20C0C")
            cell.alignment = Alignment(horizontal="center")
        for row in ws.iter_rows(min_row=2, max_row=len(table) + 1, min_col=9, max_col=9):
            for cell in row:
                cell.hyperlink = cell.value
                cell.font = Font(color="0563C1", underline="single", size=9)
        wb.save(os.path.join(args.outdir, "classified.xlsx"))

    print(f"ok: {total} songs -> {args.outdir}/ (classified.json, summary.md, classified.csv"
          + (", classified.xlsx)" if os.path.exists(os.path.join(args.outdir, "classified.xlsx")) else ")"))


if __name__ == "__main__":
    main()
