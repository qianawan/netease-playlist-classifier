#!/usr/bin/env python3
"""Fetch all tracks of a NetEase Cloud Music playlist.

Usage:
    python3 fetch_playlist.py <playlist_id> [--out tracks.json] [--delay 0.5]

How it works:
    1. GET /api/v6/playlist/detail?id=<id>&n=10000  -> playlist.trackIds
       (the older /api/playlist/detail only returns the first 1000 tracks,
       and its offset parameter is ignored, so it cannot page through
       a large "liked songs" playlist.)
    2. GET /api/song/detail/?ids=[...] in batches of 200
       (the endpoint silently caps a response at about 201 songs,
       so larger batches would lose tracks without any error.)

Resume: fetched song details are cached in "<out>.cache.json"; re-running
the same command skips songs that are already cached.

Note: these are unofficial web endpoints. Use them gently (the default
delay is there for a reason), only for your own playlists, and respect
the platform's terms of service.
"""

import argparse
import json
import os
import sys
import time
import urllib.request

BASE = "https://music.163.com"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": BASE + "/"}


def get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_track_ids(playlist_id: str) -> tuple[str, list[int]]:
    data = get_json(f"{BASE}/api/v6/playlist/detail?id={playlist_id}&n=10000")
    playlist = data.get("playlist") or {}
    ids = [item["id"] for item in playlist.get("trackIds") or []]
    if not ids:
        raise SystemExit(f"No tracks found for playlist {playlist_id}: {str(data)[:200]}")
    return playlist.get("name", ""), ids


def fetch_details(ids: list[int], cache_path: str, delay: float, batch: int) -> dict:
    cache: dict[str, dict] = {}
    if os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            cache = json.load(f)
        print(f"cache: {len(cache)} songs already fetched")
    todo = [i for i in ids if str(i) not in cache]
    for start in range(0, len(todo), batch):
        chunk = todo[start:start + batch]
        url = f"{BASE}/api/song/detail/?ids=[{','.join(map(str, chunk))}]"
        data = get_json(url)
        songs = data.get("songs") or []
        for song in songs:
            cache[str(song["id"])] = song
        print(f"{start + len(chunk)}/{len(todo)} fetched (got {len(songs)})")
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
        if delay:
            time.sleep(delay)
    return cache


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("playlist_id", help="numeric playlist id, e.g. from music.163.com/#/playlist?id=XXXX")
    parser.add_argument("--out", default="tracks.json", help="output file (default: tracks.json)")
    parser.add_argument("--delay", type=float, default=0.5, help="seconds between requests (default: 0.5)")
    parser.add_argument("--batch", type=int, default=200, help="songs per detail request, keep <= 200 (default: 200)")
    args = parser.parse_args()
    if args.batch > 200:
        print("warning: batch > 200 may silently drop songs; capping at 200", file=sys.stderr)
        args.batch = 200

    name, ids = fetch_track_ids(args.playlist_id)
    print(f"playlist: {name} ({len(ids)} tracks)")
    cache = fetch_details(ids, args.out + ".cache.json", args.delay, args.batch)

    tracks = []
    missing = []
    for n, tid in enumerate(ids, 1):
        song = cache.get(str(tid))
        if song is None:
            missing.append(tid)
            continue
        tracks.append({
            "n": n,
            "id": tid,
            "name": song.get("name"),
            "artists": [a.get("name") for a in song.get("artists", [])],
            "album": (song.get("album") or {}).get("name"),
            "publishTime": song.get("publishTime"),
            "duration": song.get("duration"),
        })
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(tracks, f, ensure_ascii=False, indent=1)
    print(f"wrote {len(tracks)} tracks to {args.out}")
    if missing:
        print(f"warning: {len(missing)} tracks had no detail response: {missing[:10]}", file=sys.stderr)


if __name__ == "__main__":
    main()
