"""Does "similar" mean anything? Two checks on facts the search never sees.

1. Civilization is not an input. If neighbours share it more often than chance,
   the search is picking up real play styles.
2. Neighbours are chosen from the first 12 minutes only. If they then predict what
   happened by minute 20 better than the overall average, the match is useful.
"""
import numpy as np

from .features import GRID, INDEX
from .search import Index, load


def main():
    index = Index(load())
    n, rng = len(index.me), np.random.default_rng(0)
    civ = np.array([r["civ"] for r in index.me])
    who = np.array([r["profile"] for r in index.me])
    same, chance, errors, base = [], [], [], []
    at = int(np.searchsorted(GRID, 20 * 60_000))
    cats = [INDEX[c] for c in ("villager", "archer", "knight", "scout", "farm", "town center")]
    late = index.length >= GRID[at]
    for i in range(n):
        others = who != who[i]           # never match a player with their own other games
        hits = [j for j, _ in index.nearest(index.me[i], index.opponent[i], 5, keep=others)]
        if hits:
            same.append(np.mean(civ[hits] == civ[i]))
            chance.append(np.mean(civ[others] == civ[i]))
        if late[i]:
            hits = [j for j, _ in index.nearest(index.me[i], index.opponent[i], 10, horizon=12 * 60_000, keep=others & late)]
            pool = others & late
            truth = index.mine[i][cats, at]
            errors.append(np.abs(index.mine[hits][:, cats, at].mean(0) - truth))
            base.append(np.abs(index.mine[pool][:, cats, at].mean(0) - truth))
    s, c = np.array(same), np.array(chance)
    boot = [np.mean(s[k]) / np.mean(c[k]) for k in (rng.integers(0, len(s), len(s)) for _ in range(2000))]
    print(f"{n // 2} games, {n} player sides, {len(set(who))} players")
    print(f"same civilization among 5 nearest: {s.mean():.1%}, by chance {c.mean():.1%}, "
          f"lift {s.mean() / c.mean():.1f}x (95% range {np.percentile(boot, 2.5):.1f}-{np.percentile(boot, 97.5):.1f})")
    e, b = np.array(errors).mean(0), np.array(base).mean(0)
    print(f"minute 20 predicted from the first 12 minutes ({len(errors)} sides): error {e.mean():.3f}, average guess {b.mean():.3f}, "
          f"{1 - e.mean() / b.mean():.0%} lower")
    for name, x, y in zip(("villager", "archer", "knight", "scout", "farm", "town center"), e, b):
        print(f"  {name:<12}{x:.3f} vs {y:.3f}  {1 - x / y:+.0%}")


if __name__ == "__main__":
    main()
