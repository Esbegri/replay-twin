# Replay Twin

Give it your Age of Empires II: Definitive Edition replay and it finds the ranked
games that were played most like yours, then shows where you differ from the
players who won them.

**[Try it in your browser](https://esbegri.github.io/replay-twin/)**. Your replay is read on your computer and never uploaded.

```text
python -m twin.search find game.aoe2record --player 1
```

## How it works

1. `twin.collect` picks recent 1v1 Arabia games between players rated 1800 and up and downloads their replays, slowly and only once (about an hour for 1,100).
2. `twin-extract` (Rust) reads replays in parallel and writes one JSON line per game.
3. `twin.search` compares units, buildings, technologies and age-up times every two minutes, for you and your opponent.

## Set up

Needs Rust, Python 3.11+ and `pip install numpy`.

```bash
cd extractor && cargo build --release && cd ..
python -m twin.collect --players 900 --limit 1100 --min-rating 1800
python -m twin.search build
```

## Web page

`web/` is a static page that does the same search in the browser. The Rust reader runs
there as WebAssembly, so a replay never leaves the visitor's computer.

```bash
rustup target add wasm32-unknown-unknown
cd extractor && cargo rustc --release --lib --crate-type cdylib --target wasm32-unknown-unknown && cd ..
cp extractor/target/wasm32-unknown-unknown/release/twin_extract.wasm web/
python -m twin.export_web
python -m http.server 5520 --directory web
```

`node tests/parity.mjs <replay>...` checks that the page and the Python tool agree.

## Is it any good?

`python -m twin.evaluate` checks the search against facts it never sees. Matches
between a player's own games are excluded.

On 1,096 games (918 players, rated 1800 and up, collected December 2026):

| Check | Similar games | Baseline |
|---|---|---|
| Same civilization among the 5 nearest (civilization is not an input) | 12.0% | 1.9% by chance |
| Error predicting minute 20 from the first 12 minutes | 0.465 | 0.675 using the average game |

The prediction helps for scouts (47% lower error), archers (32%), extra town centers (32%)
and villagers (25%), and hardly for knights or farms (1-4%).

Replay parsing is checked event by event against the independent
[mgz](https://github.com/happyleavesaoc/aoc-mgz) parser with `tests/crosscheck_mgz.py`.

## Limits

- A replay stores commands, not outcomes. Units ordered are not always units made, and resources and fights are not known.
- Age-up times are read from the game's own announcements, in any language. Games that lack them are left out of the index.
- 1v1 only. The index holds Arabia games.
- A difference from the winners is a place to look, not proof of why they won.
- The match and replay services are undocumented and can change.
- Downloaded replays stay on your machine and are not part of this repository.

## Credits

Replay parsing by [aoe2rec](https://github.com/aoe2ct/aoe2rec). Names from the [mgz](https://github.com/happyleavesaoc/aoc-mgz) project's reference data.

Age of Empires II: Definitive Edition © Microsoft Corporation. Replay Twin was created under
Microsoft's "[Game Content Usage Rules](https://www.xbox.com/en-US/developers/rules)" using assets
from Age of Empires II: Definitive Edition, and it is not endorsed by or affiliated with Microsoft.
