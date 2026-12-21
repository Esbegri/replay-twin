"""Turn one player's side of a game into numbers that describe how they played."""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
NAMES = json.loads((Path(__file__).parent / "names.json").read_text("utf-8"))

STEP, LAST = 2, 24                       # minutes
GRID = np.arange(4, LAST + 1, STEP) * 60_000

UNITS = {
    "villager": ["Villager"], "infantry": ["Militia"], "spear": ["Spearman"], "archer": ["Archer"],
    "skirmisher": ["Skirmisher"], "scout": ["Scout Cavalry"], "knight": ["Knight"],
    "camel": ["Camel Rider"], "eagle": ["Eagle Scout"], "cav archer": ["Cavalry Archer"], "monk": ["Monk"],
    "siege": ["Mangonel", "Battering Ram", "Scorpion", "Siege Tower"],
}
BUILDINGS = {
    "house": ["House"], "farm": ["Farm"], "lumber camp": ["Lumber Camp"], "mining camp": ["Mining Camp"],
    "barracks": ["Barracks"], "range": ["Archery Range"], "stable": ["Stable"], "blacksmith": ["Blacksmith"],
    "market": ["Market"], "town center": ["Town Center"], "castle": ["Castle"], "workshop": ["Siege Workshop"],
    "monastery": ["Monastery"], "tower": ["Watch Tower"], "wall": ["Palisade Wall", "Stone Wall", "Palisade Gate", "Gate"],
}
CATEGORIES = [*UNITS, "other unit", *BUILDINGS, "eco tech", "army tech", "feudal", "castle age", "imperial"]
INDEX = {c: i for i, c in enumerate(CATEGORIES)}
ECO_TECHS = {"Loom", "Double-Bit Axe", "Bow Saw", "Two-Man Saw", "Horse Collar", "Heavy Plow", "Crop Rotation",
             "Wheelbarrow", "Hand Cart", "Gold Mining", "Gold Shaft Mining", "Stone Mining", "Stone Shaft Mining"}
AGES = {101: "Feudal Age", 102: "Castle Age", 103: "Imperial Age"}

UNIT_OF = {n: c for c, names in UNITS.items() for n in names}
BUILDING_OF = {n: c for c, names in BUILDINGS.items() for n in names}


def category(kind, ident):
    if kind == "queue":
        return UNIT_OF.get(NAMES["units"].get(str(ident)), "other unit")
    if kind in ("build", "wall"):
        return BUILDING_OF.get(NAMES["units"].get(str(ident)))
    if kind == "research" and ident not in AGES:
        return "eco tech" if NAMES["techs"].get(str(ident)) in ECO_TECHS else "army tech"
    if kind == "age":
        return {2: "feudal", 3: "castle age", 4: "imperial"}[ident]
    return None


def curves(events, number):
    """Running total of every category at each minute mark: shape (categories, times)."""
    out, done = np.zeros((len(CATEGORIES), len(GRID))), set()
    for t, player, kind, ident, amount, *_ in events:
        if player != number:
            continue
        if kind == "research":           # clicking twice is still one technology
            if ident in done:
                continue
            done.add(ident)
        cat = category(kind, ident)
        if cat:
            out[INDEX[cat], GRID >= t] += amount
    return out


def times(events, number):
    """First time (ms) of the milestones people compare in reviews."""
    out = {}
    for t, player, kind, ident, _, *_ in events:
        if player != number:
            continue
        name = None
        if kind == "age":
            name = {2: "Feudal Age", 3: "Castle Age", 4: "Imperial Age"}[ident]
        elif kind == "research":
            name = NAMES["techs"].get(str(ident)) if ident not in AGES else None
        elif kind == "build":
            cat = category(kind, ident)
            name = f"first {cat}" if cat in ("barracks", "range", "stable", "blacksmith", "market", "castle", "monastery", "workshop", "town center") else None
        if name:
            out.setdefault(name, t)
    return out


def executable():
    exe = ROOT / "extractor" / "target" / "release" / ("twin-extract.exe" if sys.platform == "win32" else "twin-extract")
    if not exe.exists():
        sys.exit("Build the extractor first: cd extractor && cargo build --release")
    return str(exe)


def extract(paths, *flags):
    run = subprocess.run([executable(), *flags, *map(str, paths)], capture_output=True, encoding="utf-8")
    return [json.loads(line) for line in run.stdout.splitlines()], run.stderr.strip()


def match_id(name):
    """AgeIIDE_Replay_524179437 and 524179437 are the same game."""
    found = re.findall(r"\d{6,}", name)
    return found[-1] if found else name


def sides(game, match=None):
    """The two players of a 1v1 as comparable records. `match` adds rating and result."""
    if len(game["players"]) != 2:
        return []
    info = {p["profile_id"]: p for p in (match or {}).get("players", [])}
    resigned = {p["number"] for p in game["players"] if p["resigned"]}
    out = []
    for p in game["players"]:
        known = info.get(p["profile_id"], {})
        won = known.get("won")
        if won is None and len(resigned) == 1:
            won = p["number"] not in resigned
        out.append({
            "game": match_id(game["file"]), "player": p["number"], "profile": p["profile_id"],
            "civ": NAMES["civs"].get(str(p["civ"]), "?"), "rating": known.get("rating"), "won": won,
            "duration": game["duration_ms"], "curves": curves(game["events"], p["number"]),
            "times": times(game["events"], p["number"]),
        })
    return out
