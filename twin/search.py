"""Find the ranked games that were played most like yours.

    python -m twin.search build                     index the collected replays
    python -m twin.search find game.aoe2record --player 1
"""
import argparse
import json
import sys

import numpy as np

from .features import AGES, CATEGORIES, DATA, GRID, INDEX, extract, sides

MIN_GAME = 10 * 60_000
AGE_UP_TIME = 5 * 60_000                  # longer than any age-up takes
OPPONENT_WEIGHT = 0.35
WEIGHTS = np.ones(len(CATEGORIES))
for _name, _w in {"villager": 2, "farm": 1.5, "town center": 2, "feudal": 2, "castle age": 2, "wall": .5, "house": .5}.items():
    WEIGHTS[INDEX[_name]] = _w


def ages_known(g):
    """A few replays lack one player's age-up announcements; that player would look stuck in the Dark Age."""
    arrived = {(player, ident) for _, player, kind, ident, *_ in g["events"] if kind == "age"}
    return all((player, ident - 99) in arrived for t, player, kind, ident, *_ in g["events"]
               if kind == "research" and ident in AGES and t < g["duration_ms"] - AGE_UP_TIME)


def load():
    path = DATA / "games.jsonl"
    if not path.exists():
        sys.exit("No index yet. Run: python -m twin.collect, then python -m twin.search build")
    matches = {str(m["id"]): m for m in json.loads((DATA / "matches.json").read_text("utf-8"))}
    pairs = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            if g["duration_ms"] >= MIN_GAME and g["file"] in matches and ages_known(g):
                pair = sides(g, matches[g["file"]])
                if pair:
                    pairs.append(pair)
    return pairs


class Index:
    def __init__(self, pairs):
        self.me = [p[i] for p in pairs for i in (0, 1)]
        self.opponent = [p[1 - i] for p in pairs for i in (0, 1)]
        self.mine = np.sqrt(np.array([r["curves"] for r in self.me]))      # sqrt: 0 to 3 knights matters more than 30 to 33
        self.theirs = np.sqrt(np.array([r["curves"] for r in self.opponent]))
        self.length = np.array([r["duration"] for r in self.me])
        self.mean = self.mine.mean(0)
        self.scale = np.maximum(self.mine.std(0), 0.25)

    def distances(self, me, opponent, horizon=GRID[-1]):
        """Average gap over the minutes both games reached; inf if they overlap too little."""
        reach = min(me["duration"], horizon)
        a, b = np.sqrt(me["curves"]), np.sqrt(opponent["curves"])
        gap = (np.abs(self.mine - a) / self.scale + OPPONENT_WEIGHT * np.abs(self.theirs - b) / self.scale)
        per_time = np.einsum("nct,c->nt", np.minimum(gap, 4), WEIGHTS) / (WEIGHTS.sum() * (1 + OPPONENT_WEIGHT))
        shared = (GRID <= reach) & (GRID[None, :] <= self.length[:, None])
        count = shared.sum(1)
        wanted = max(1, (GRID <= reach).sum())
        d = (per_time * shared).sum(1) / np.maximum(count, 1)
        d[count < 0.8 * wanted] = np.inf
        return d

    def nearest(self, me, opponent, k=5, horizon=GRID[-1], keep=None):
        d = self.distances(me, opponent, horizon)
        d[[r["game"] == me["game"] for r in self.me]] = np.inf
        d[d < 1e-9] = np.inf             # the same game under another file name
        if keep is not None:
            d[~keep] = np.inf
        order = [i for i in np.argsort(d) if np.isfinite(d[i])][:k]
        return [(i, d[i]) for i in order]


def clock(ms):
    return "-" if ms is None or not np.isfinite(ms) else f"{int(ms) // 60000}:{int(ms) // 1000 % 60:02d}"


def compare(index, me, hits):
    """Where you differ from the winners among the closest games: (label, you, them)."""
    twins = [index.me[i] for i, _ in hits if index.me[i]["won"]]
    if len(twins) < 5:
        return [], len(twins)
    rows = []
    for name in ("Feudal Age", "Castle Age", "Imperial Age", "first town center", "Double-Bit Axe", "Horse Collar", "Wheelbarrow"):
        ref = [t["times"][name] for t in twins if name in t["times"]]
        if len(ref) >= 0.6 * len(twins):
            mid = float(np.median(ref))
            got = me["times"].get(name)
            if got is None and me["duration"] < mid:
                continue
            rows.append((name, clock(got), clock(mid)))
    for minute in (10, 16, 20):
        at = np.searchsorted(GRID, minute * 60_000)
        if me["duration"] < GRID[at]:
            continue
        pool = [t for t in twins if t["duration"] >= GRID[at]]
        if len(pool) < 5:
            continue
        for cat in ("villager", "farm", "town center"):
            you = int(me["curves"][INDEX[cat], at])
            them = int(np.median([t["curves"][INDEX[cat], at] for t in pool]))
            if you or them:
                rows.append((f"{cat}s ordered by {minute}:00", you, them))
    return rows, len(twins)


def find(args):
    games, log = extract([args.replay])
    if not games:
        sys.exit(f"Could not read the replay. {log}")
    pair = sides(games[0])
    if not pair:
        sys.exit("Only 1v1 games are supported for now.")
    if args.player not in [p["player"] for p in pair]:
        sys.exit(f"--player must be one of {[p['player'] for p in pair]}")
    pair.sort(key=lambda p: p["player"] != args.player)
    me, opponent = pair
    index = Index(load())
    keep = np.array([r["rating"] is not None and r["rating"] >= args.min_rating for r in index.me])
    print(f"You: {me['civ']} vs {opponent['civ']}, {clock(me['duration'])}, "
          f"{'won' if me['won'] else 'lost' if me['won'] is False else 'result unknown'}")
    print(f"Searching {len(index.me) // 2} games\n\nClosest games")
    print(f"  {'gap':>5}  {'match':<11}{'player':<9}{'rating':<8}{'civs':<30}{'length':<8}result")
    hits = index.nearest(me, opponent, args.top, keep=keep)
    for i, d in hits:
        r, o = index.me[i], index.opponent[i]
        print(f"  {d:5.2f}  {r['game']:<11}{r['player']:<9}{r['rating']:<8}{r['civ'] + ' vs ' + o['civ']:<30}"
              f"{clock(r['duration']):<8}{'won' if r['won'] else 'lost'}")
    rows, n = compare(index, me, index.nearest(me, opponent, 25, keep=keep))
    if rows:
        print(f"\nYou against the {n} winners among the 25 closest games (median)")
        for name, you, them in rows:
            print(f"  {name:<34}{you!s:>8}{them!s:>8}")
        print("\nA difference is a place to look, not proof of why the game was won.")


def build(_):
    games, log = extract([DATA / "replays"])
    with (DATA / "games.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for g in games:
            f.write(json.dumps(g, separators=(",", ":")) + "\n")
    print(log)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    sub.add_parser("build").set_defaults(run=build)
    f = sub.add_parser("find")
    f.add_argument("replay")
    f.add_argument("--player", type=int, default=1)
    f.add_argument("--top", type=int, default=5)
    f.add_argument("--min-rating", type=int, default=0)
    f.set_defaults(run=find)
    a = ap.parse_args()
    a.run(a)


if __name__ == "__main__":
    main()
