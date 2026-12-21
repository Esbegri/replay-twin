"""Write web/data.json: the search index without any player identity.

    python -m twin.export_web
"""
import json

from .features import AGES, CATEGORIES, GRID, NAMES, ROOT, category
from .search import MIN_GAME, OPPONENT_WEIGHT, WEIGHTS, load


def side(r):
    return {"civ": r["civ"], "rating": r["rating"], "won": r["won"], "times": r["times"],
            "curves": r["curves"].astype(int).tolist()}


def main():
    pairs = load()
    ids = NAMES["units"]
    data = {
        "categories": CATEGORIES, "grid": GRID.tolist(), "weights": WEIGHTS.tolist(),
        "opponentWeight": OPPONENT_WEIGHT, "minGame": MIN_GAME,
        "units": {i: category("queue", i) for i in ids if category("queue", i) != "other unit"},
        "buildings": {i: category("build", i) for i in ids if category("build", i)},
        "techs": {i: [n, category("research", int(i))] for i, n in NAMES["techs"].items() if int(i) not in AGES},
        "civs": NAMES["civs"],
        "minRating": min(r["rating"] for p in pairs for r in p) // 100 * 100,
        "games": [{"id": a["game"], "duration": a["duration"], "sides": [side(a), side(b)]} for a, b in pairs],
    }
    path = ROOT / "web" / "data.json"
    path.write_text(json.dumps(data, separators=(",", ":")), "utf-8", newline="\n")
    print(f"{len(pairs)} games, {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
