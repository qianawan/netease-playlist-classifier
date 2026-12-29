#!/usr/bin/env python3
"""Generate a browser-console script that builds the category playlists.

Usage:
    python3 make_console_script.py [--tracks tracks.json]
                                   [--classified out/classified.json]
                                   [--out build_playlists.js]
                                   [--dimensions genre,language]
                                   [--prefix 分类·]
                                   [--artist-playlists artist_playlists.json]

Why a console script? The NetEase web UI has no batch-add, and creating
playlists requires a logged-in session with a CSRF token. So instead of
handling anyone's credentials, this generates a self-contained JS file
that the account owner pastes into the DevTools console of an already
logged-in music.163.com page. It then, in that page's own session:

  * looks up the current user's uid (nothing is hard-coded),
  * reuses existing "分类·xxx" playlists instead of duplicating them,
  * creates missing ones via POST /api/playlist/create,
  * adds songs via GET /api/playlist/manipulate/tracks, 200 at a time
    (re-adding a song that is already there is a no-op),
  * optionally tops up existing artist playlists: --artist-playlists
    takes a JSON file mapping playlist name -> list of artist names,
    e.g. {"delray": ["Lana Del Rey"], "mj": ["Michael Jackson"]}.
    Songs by those artists that are in the classified list but missing
    from the named playlist get added.
"""

import argparse
import collections
import json

JS_TEMPLATE = r"""// NetEase category-playlist builder.
// Usage: open music.163.com while logged in, open the DevTools console
// (Cmd+Option+J on macOS), paste this whole file and press Enter.
// It creates/reuses the category playlists below and adds the songs in
// batches. Re-running it is safe: existing playlists are reused and
// duplicate songs are ignored by the server.
(async () => {
  const DATA = __DATA__;
  const csrf = (document.cookie.match(/__csrf=([^;]+)/) || [])[1] || '';
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  async function getJson(url) {
    const res = await fetch(url, {credentials: 'include'});
    return res.json();
  }
  async function postForm(path, params) {
    const body = new URLSearchParams({...params, csrf_token: csrf});
    const res = await fetch(path + '?csrf_token=' + csrf, {
      method: 'POST', credentials: 'include',
      headers: {'Content-Type': 'application/x-www-form-urlencoded'}, body
    });
    const text = await res.text();
    try { return JSON.parse(text); } catch { return {raw: text.slice(0, 300)}; }
  }
  async function addTracks(pid, ids, label) {
    let ok = 0;
    for (let i = 0; i < ids.length; i += 200) {
      const batch = ids.slice(i, i + 200);
      const r = await getJson('/api/playlist/manipulate/tracks?trackIds='
        + JSON.stringify(batch) + '&pid=' + pid + '&op=add');
      console.log(label, (i + batch.length) + '/' + ids.length, r.code, r.message || '');
      if (r.code === 200) ok += batch.length;
      await sleep(600);
    }
    return ok;
  }

  // Current user (no hard-coded uid; falls back to asking).
  let uid = null;
  try {
    const account = await getJson('/api/nuser/account/get');
    uid = account.profile && account.profile.userId;
  } catch (e) { /* fall through to prompt */ }
  if (!uid) uid = prompt('Could not detect your uid automatically. Enter your NetEase user id:');
  if (!uid) { console.log('aborted: no uid'); return; }

  const mine = await getJson('/api/user/playlist/?uid=' + uid + '&limit=1000');
  const byName = {};
  (mine.playlist || [])
    .filter(p => p.creator && String(p.creator.userId) === String(uid))
    .forEach(p => { byName[p.name] = p.id; });

  const results = [];
  for (const pl of DATA.create) {
    let pid = byName[pl.name];
    if (!pid) {
      const r = await postForm('/api/playlist/create', {name: pl.name, privacy: '0', type: 'NORMAL'});
      pid = r.playlist && r.playlist.id;
      console.log('create', pl.name, r.code, pid || r);
      if (!pid) { results.push([pl.name, 'create failed', JSON.stringify(r).slice(0, 200)]); continue; }
      await sleep(800);
    } else {
      console.log('reuse existing', pl.name, pid);
    }
    const ok = await addTracks(pid, pl.ids, pl.name);
    results.push([pl.name, pid, ok + '/' + pl.ids.length]);
  }

  // Optional: top up existing artist playlists with missing songs.
  for (const pl of DATA.artistPlaylists) {
    const pid = byName[pl.name];
    if (!pid) { results.push(['artist:' + pl.name, 'playlist not found', 'skipped']); continue; }
    const detail = await getJson('/api/v6/playlist/detail?id=' + pid + '&n=10000');
    const existing = new Set(((detail.playlist || {}).trackIds || []).map(x => x.id));
    const missing = pl.ids.filter(id => !existing.has(id));
    console.log('artist playlist', pl.name, 'missing', missing.length);
    const ok = missing.length ? await addTracks(pid, missing, 'top up ' + pl.name) : 0;
    results.push(['artist:' + pl.name, pid, ok + '/' + missing.length + ' added']);
  }

  console.table(results);
  console.log('done. Refresh the page to see the playlists.');
  alert('Category playlists are done. Refresh the page to see them.');
})();
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tracks", default="tracks.json")
    parser.add_argument("--classified", default="out/classified.json")
    parser.add_argument("--out", default="build_playlists.js")
    parser.add_argument("--dimensions", default="genre,language",
                        help="comma-separated: genre, language (default: both)")
    parser.add_argument("--prefix", default="分类·", help="playlist name prefix (default: 分类·)")
    parser.add_argument("--artist-playlists", default=None,
                        help='JSON file mapping existing playlist name -> [artist names] to top up')
    args = parser.parse_args()

    with open(args.tracks, encoding="utf-8") as f:
        tracks = json.load(f)
    with open(args.classified, encoding="utf-8") as f:
        classified = {r["n"]: r for r in json.load(f)}

    create = []
    for dim in [d.strip() for d in args.dimensions.split(",") if d.strip()]:
        if dim not in ("genre", "language"):
            raise SystemExit(f"unknown dimension: {dim} (use genre and/or language)")
        groups: dict[str, list[int]] = collections.defaultdict(list)
        for t in tracks:
            groups[classified[t["n"]][dim]].append(t["id"])
        for name, ids in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            create.append({"name": args.prefix + name, "ids": ids})

    artist_playlists = []
    if args.artist_playlists:
        with open(args.artist_playlists, encoding="utf-8") as f:
            mapping = json.load(f)
        for playlist_name, artists in mapping.items():
            ids = [t["id"] for t in tracks if any(a in artists for a in t["artists"])]
            artist_playlists.append({"name": playlist_name, "ids": ids})
            print(f"artist playlist {playlist_name!r}: {len(ids)} candidate songs by {artists}")

    data = {"create": create, "artistPlaylists": artist_playlists}
    js = JS_TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(js)
    total = sum(len(p["ids"]) for p in create)
    print(f"wrote {args.out}: {len(create)} playlists, {total} song entries")


if __name__ == "__main__":
    main()
