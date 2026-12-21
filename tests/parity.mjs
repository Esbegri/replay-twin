// The web page and the Python tool must rank the same games the same way.
//   node tests/parity.mjs <replay>...
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { basename } from "node:path";
import { Index, loadReader, sides } from "../web/twin.js";

const data = JSON.parse(readFileSync("web/data.json", "utf8"));
const read = await loadReader(readFileSync("web/twin_extract.wasm"));
const index = new Index(data);
const files = process.argv.slice(2);
const python = JSON.parse(execFileSync("python", ["-c", `
import json, sys
from twin.features import extract, sides
from twin.search import Index, load
ix, out = Index(load()), []
for f in sys.argv[1:]:
    p = sides(extract([f])[0][0])
    for i in (0, 1):
        out.append({"times": p[i]["times"], "won": p[i]["won"], "hits": [[ix.me[j]["game"], ix.me[j]["civ"], float(d)] for j, d in ix.nearest(p[i], p[1 - i], 25)]})
print(json.dumps(out))`, ...files], { encoding: "utf8", maxBuffer: 1 << 26 }));
let bad = 0, n = 0;
for (const f of files) {
  const g = read(readFileSync(f)), s = sides(data, g), id = basename(f).match(/\d{6,}/g)?.at(-1);
  for (const i of [0, 1]) {
    const want = python[n++], got = index.nearest(s[i], s[1 - i], g.duration_ms, id, 25);
    const hits = got.length === want.hits.length && want.hits.every(([game, civ, d], k) => got[k].row.game === game && got[k].row.civ === civ && Math.abs(got[k].distance - d) < 1e-9);
    const times = Object.keys(want.times).length === Object.keys(s[i].times).length && Object.entries(want.times).every(([k, v]) => s[i].times[k] === v);
    if (!hits || !times || want.won !== s[i].won) { bad++; console.log("DIFFERENT", basename(f), i + 1, { hits, times }); }
  }
}
console.log(`${n} searches compared, ${bad} different`);
process.exit(bad ? 1 : 0);
