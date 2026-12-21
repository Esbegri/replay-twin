"""Collect recent high-rated ranked 1v1 Arabia games.

The endpoints are the undocumented ones the game itself uses. They need no key,
so be polite: one request at a time, a pause between requests, everything cached.

    python -m twin.collect --players 100 --limit 300 --min-rating 2000
"""
import argparse
import http.client
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://aoe-api.worldsedgelink.com/community/leaderboard/"
REPLAY = "https://aoe.ms/replay/"
RM_1V1_BOARD = 3
RM_1V1_MATCH = 6
DATA = Path(__file__).resolve().parent.parent / "data"


WAITS = (5, 15, 30, 60, 120)             # seconds before each retry
NETWORK_ERRORS = (OSError, http.client.HTTPException)   # URLError and timeouts are OSErrors


def fetch(url, params, timeout=30):
    """GET with patience: short outages and busy servers are waited out, a 404 is not."""
    for wait in (*WAITS, None):
        try:
            return fetch_once(url, params, timeout)
        except NETWORK_ERRORS as e:
            code = getattr(e, "code", None)
            if wait is None or (code is not None and code != 429 and code < 500):
                raise
            print(f"{type(e).__name__} {code or ''}, trying again in {wait} s", flush=True)
            time.sleep(wait)


def fetch_once(url, params, timeout):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": "replay-twin/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def top_profiles(count):
    ids = []
    while len(ids) < count:
        page = json.loads(fetch(API + "getLeaderBoard2", {
            "title": "age2", "leaderboard_id": RM_1V1_BOARD, "sortBy": 1,
            "start": len(ids) + 1, "count": min(100, count - len(ids))}))
        got = [m["profile_id"] for g in page["statGroups"] for m in g["members"]]
        if not got:
            break
        ids += got
    return ids[:count]


def select(match, map_name, min_rating):
    """Return a compact record if the match is one we want, else None."""
    members = match.get("matchhistorymember", [])
    if match["matchtype_id"] != RM_1V1_MATCH or match["mapname"] != map_name or len(members) != 2:
        return None
    if min(m["oldrating"] for m in members) < min_rating:
        return None
    if sorted(m["outcome"] for m in members) != [0, 1]:
        return None
    return {
        "id": match["id"], "map": match["mapname"],
        "start": match["startgametime"], "end": match["completiontime"],
        "players": [{"profile_id": m["profile_id"], "rating": m["oldrating"],
                     "civ": m["civilization_id"], "won": m["outcome"] == 1} for m in members],
    }


def spread(matches, limit):
    """Pick newest first, one per top player in turn, so no player dominates."""
    queues, seen, out = {}, set(), []
    for m in sorted(matches, key=lambda m: -m["end"]):
        for p in m["players"]:
            queues.setdefault(p["profile_id"], []).append(m)
    while queues and len(out) < limit:
        for pid in list(queues):
            while queues[pid] and queues[pid][0]["id"] in seen:
                queues[pid].pop(0)
            if not queues[pid]:
                del queues[pid]
                continue
            m = queues[pid].pop(0)
            seen.add(m["id"])
            out.append(m)
            if len(out) == limit:
                break
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--players", type=int, default=100)
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--min-rating", type=int, default=2000)
    ap.add_argument("--map", default="Arabia.rms")
    ap.add_argument("--pause", type=float, default=0.5)
    a = ap.parse_args()
    raw = DATA / "replays"
    raw.mkdir(parents=True, exist_ok=True)

    found = {}
    ids = top_profiles(a.players)
    for i in range(0, len(ids), 10):
        body = json.loads(fetch(API + "getRecentMatchHistory", {
            "title": "age2", "profile_ids": json.dumps(ids[i:i + 10])}, timeout=60))
        for m in body.get("matchHistoryStats", []):
            rec = select(m, a.map, a.min_rating)
            if rec:
                found[rec["id"]] = rec
        time.sleep(a.pause)
    chosen = spread(found.values(), a.limit)
    print(f"{len(ids)} players, {len(found)} matching games, downloading {len(chosen)}", flush=True)

    index_path = DATA / "matches.json"
    index = {}
    if index_path.exists():
        index = {m["id"]: m for m in json.loads(index_path.read_text("utf-8"))}
    failed = 0
    for n, m in enumerate(chosen, 1):
        path = raw / f"{m['id']}.zip"
        if not path.exists():
            blob = b""
            for p in m["players"]:   # the other player's copy is the fallback
                try:
                    blob = fetch(REPLAY, {"gameId": m["id"], "profileId": p["profile_id"]})
                except NETWORK_ERRORS:
                    blob = b""
                time.sleep(a.pause)
                if blob[:2] == b"PK":
                    break
            if blob[:2] != b"PK":
                failed += 1
                continue
            path.write_bytes(blob)
        index[m["id"]] = m
        if n % 25 == 0 or n == len(chosen):
            index_path.write_text(json.dumps(list(index.values())), "utf-8")
            print(f"{n}/{len(chosen)} done, {failed} unavailable", flush=True)
    index_path.write_text(json.dumps(list(index.values())), "utf-8")


if __name__ == "__main__":
    main()
