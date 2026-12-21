import unittest
import urllib.error
from unittest import mock

import numpy as np

from twin import collect
from twin.collect import select, spread
from twin.features import GRID, INDEX, curves, sides, times
from twin.search import Index, ages_known


def match(i, a=1, b=2, **kw):
    m = {"id": i, "mapname": "Arabia.rms", "matchtype_id": 6, "startgametime": i, "completiontime": i + 1,
         "matchhistorymember": [{"profile_id": a, "oldrating": 2100, "civilization_id": 1, "outcome": 1},
                                {"profile_id": b, "oldrating": 2050, "civilization_id": 2, "outcome": 0}]}
    return {**m, **kw}


def game(name, shift=0, archers=10):
    ev = []
    for p in (1, 2):
        ev += [(60_000 * i + shift, p, "queue", 83, 1, 0, 0) for i in range(22)]
        ev += [(600_000 + shift, p, "age", 2, 1, 0, 0), (630_000, p, "build", 87, 1, 0, 0),
               (700_000 + shift, p, "queue", 4, archers, 0, 0)]
    return {"file": name, "duration_ms": 25 * 60_000, "events": ev,
            "players": [{"number": n, "profile_id": n, "civ": n, "resigned": n == 2} for n in (1, 2)]}


class Ages(unittest.TestCase):
    def test_game_without_an_announcement_is_left_out(self):
        click, arrive = [400_000, 2, "research", 101, 1], [530_000, 2, "age", 2, 1]
        self.assertTrue(ages_known({"duration_ms": 1_200_000, "events": [click, arrive]}))
        self.assertFalse(ages_known({"duration_ms": 1_200_000, "events": [click]}))
        self.assertTrue(ages_known({"duration_ms": 600_000, "events": [click]}))   # ended on the way up


class Collect(unittest.TestCase):
    def test_fetch_waits_out_an_outage_but_not_a_missing_file(self):
        gone = urllib.error.HTTPError("u", 404, "", {}, None)
        with mock.patch.object(collect.time, "sleep"), mock.patch("builtins.print"), \
             mock.patch.object(collect, "fetch_once", side_effect=[urllib.error.URLError("dns"), b"ok"]) as once:
            self.assertEqual(collect.fetch("u", {}), b"ok")
            self.assertEqual(once.call_count, 2)
            once.side_effect, once.call_count = gone, 0
            self.assertRaises(urllib.error.HTTPError, collect.fetch, "u", {})
            self.assertEqual(once.call_count, 1)

    def test_select_filters(self):
        self.assertTrue(select(match(1), "Arabia.rms", 2000)["players"][0]["won"])
        self.assertIsNone(select(match(1), "Arabia.rms", 2100))
        self.assertIsNone(select(match(1, mapname="Arena.rms"), "Arabia.rms", 0))
        self.assertIsNone(select(match(1, matchtype_id=0), "Arabia.rms", 0))

    def test_spread_shares_between_players_without_repeats(self):
        ms = [select(match(i, 1, 2), "Arabia.rms", 0) for i in range(10)]
        ms.append(select(match(0, 8, 9) | {"id": 99}, "Arabia.rms", 0))
        ids = [m["id"] for m in spread(ms, 4)]
        self.assertIn(99, ids)
        self.assertEqual(len(ids), len(set(ids)))


class Features(unittest.TestCase):
    def test_curves_count_only_what_happened_by_then(self):
        c = curves(game("a")["events"], 1)
        self.assertEqual(c[INDEX["villager"], np.searchsorted(GRID, 10 * 60_000)], 11)
        self.assertEqual(c[INDEX["archer"], 0], 0)
        self.assertEqual(c[INDEX["archer"], -1], 10)

    def test_repeated_research_counts_once(self):
        ev = [(1000, 1, "research", 202, 1, 0, 0)] * 3
        self.assertEqual(curves(ev, 1)[INDEX["eco tech"], -1], 1)

    def test_times_and_winner_from_resignation(self):
        g = game("a")
        self.assertEqual(times(g["events"], 1)["Feudal Age"], 600_000)
        self.assertEqual([s["won"] for s in sides(g)], [True, False])


class Search(unittest.TestCase):
    def test_nearest_is_the_most_alike_and_never_itself(self):
        pairs = [sides(game("same")), sides(game("near", 5000, 11)), sides(game("far", 90_000, 40))]
        index = Index(pairs)
        me, foe = pairs[0]
        hits = [index.me[i]["game"] for i, _ in index.nearest(me, foe, 4)]
        self.assertNotIn("same", hits)
        self.assertEqual(hits[0], "near")


if __name__ == "__main__":
    unittest.main()
