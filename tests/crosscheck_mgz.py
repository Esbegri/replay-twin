"""Compare twin-extract with the independent `mgz` parser, event by event.

    python tests/crosscheck_mgz.py <replay folder> [max files]     (needs: pip install mgz)
"""
import io, json, struct, subprocess, sys, zipfile
from collections import Counter
from pathlib import Path
from mgz import fast
from mgz.fast import Action

EXE = Path(__file__).resolve().parent.parent / "extractor/target/release/twin-extract.exe"
KINDS = {Action.DE_QUEUE: "queue", Action.RESEARCH: "research", Action.BUILD: "build", Action.WALL: "wall",
         Action.BUY: "buy", Action.SELL: "sell"}

def reference(raw):
    f = io.BytesIO(raw)
    f.seek(struct.unpack("<I", raw[:4])[0])
    fast.meta(f)
    ms, out = 0, Counter()
    while True:
        try:
            op, data = fast.operation(f)
        except EOFError:
            return ms, out
        if op is fast.Operation.SYNC:
            ms += data[0]
        elif op is fast.Operation.ACTION and data[0] in KINDS:
            p = data[1]
            ident = p.get("unit_id", p.get("technology_id", p.get("building_id", p.get("resource_id"))))
            out[ms, p["player_id"], KINDS[data[0]], ident] += p.get("amount", 1) if data[0] is Action.DE_QUEUE else 1

files = sorted(p for p in Path(sys.argv[1]).iterdir() if p.suffix in (".zip", ".aoe2record"))[:int(sys.argv[2]) if len(sys.argv) > 2 else 5]
run = subprocess.run([str(EXE), *map(str, files)], capture_output=True, text=True)
print(run.stderr.strip())
games = {g["file"]: g for g in map(json.loads, run.stdout.splitlines())}
bad = 0
for p in files:
    raw = p.read_bytes()
    if raw[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(raw)); raw = z.read(z.namelist()[0])
    g = games.get(p.stem)
    if not g: bad += 1; continue
    ms, ref = reference(raw)
    mine = Counter()
    for t, pl, kind, i, n, *_ in g["events"]:
        if kind != "age": mine[t, pl, kind, i] += n if kind == "queue" else 1
    diff = sum((ref - mine).values()) + sum((mine - ref).values())
    bad += bool(diff or ms != g["duration_ms"])
    print(p.stem, "events", sum(ref.values()), "different", diff, "duration", ms, g["duration_ms"], "ages", [e[:2] + [e[3]] for e in g["events"] if e[2] == "age"][:6])
sys.exit(bool(bad))
