// The search, ported from twin/features.py and twin/search.py. tests/parity.mjs keeps the two in step.

export async function loadReader(source) {
  const module = await WebAssembly.compile(source);
  // The parser's date library declares browser helpers it never calls here.
  const imports = {};
  for (const { module: m, name } of WebAssembly.Module.imports(module)) {
    (imports[m] ??= {})[name] = () => { throw new Error(`unexpected call: ${name}`); };
  }
  return (bytes) => {
    // A fresh instance per file: a parser crash cannot affect the next one.
    const { memory, twin_alloc, twin_read } = new WebAssembly.Instance(module, imports).exports;
    const at = twin_alloc(bytes.length);
    new Uint8Array(memory.buffer, at, bytes.length).set(bytes);
    const out = twin_read(at, bytes.length);
    const length = new DataView(memory.buffer).getUint32(out, true);
    const game = JSON.parse(new TextDecoder().decode(new Uint8Array(memory.buffer, out + 4, length)));
    if (game.error) throw new Error(game.error);
    return game;
  };
}

const MILESTONE_BUILDINGS = new Set(["barracks", "range", "stable", "blacksmith", "market", "castle", "monastery", "workshop", "town center"]);
const AGE_CATEGORY = { 2: "feudal", 3: "castle age", 4: "imperial" };
const AGE_NAME = { 2: "Feudal Age", 3: "Castle Age", 4: "Imperial Age" };

export function sides(data, game) {
  const index = Object.fromEntries(data.categories.map((c, i) => [c, i]));
  const quitters = game.players.filter((p) => p.resigned);
  return game.players.map((p) => {
    const curves = data.categories.map(() => data.grid.map(() => 0));
    const times = {}, done = new Set();
    for (const [t, player, kind, id, amount] of game.events) {
      if (player !== p.number) continue;
      const tech = kind === "research" ? data.techs[id] : null;
      let cat = null, name = null;
      if (kind === "queue") cat = data.units[id] ?? "other unit";
      else if (kind === "build" || kind === "wall") cat = data.buildings[id];
      else if (kind === "age") { cat = AGE_CATEGORY[id]; name = AGE_NAME[id]; }
      else if (kind === "research" && id !== 101 && id !== 102 && id !== 103) {
        cat = tech?.[1] ?? "army tech";
        name = tech?.[0];
      }
      if (kind === "build" && MILESTONE_BUILDINGS.has(cat)) name = `first ${cat}`;
      if (name && !(name in times)) times[name] = t;
      if (kind === "research") {
        if (done.has(id)) continue;
        done.add(id);
      }
      if (cat) data.grid.forEach((g, i) => { if (g >= t) curves[index[cat]][i] += amount; });
    }
    return {
      civ: data.civs[p.civ] ?? "Unknown", number: p.number, curves, times,
      won: quitters.length === 1 ? !p.resigned : null,
    };
  });
}

export class Index {
  constructor(data) {
    this.data = data;
    this.rows = data.games.flatMap((g) => [0, 1].map((i) => ({
      game: g.id, duration: g.duration, ...g.sides[i], opponent: g.sides[1 - i],
      a: g.sides[i].curves.map((c) => c.map(Math.sqrt)), b: g.sides[1 - i].curves.map((c) => c.map(Math.sqrt)),
    })));
    const n = this.rows.length;
    this.scale = data.categories.map((_, c) => data.grid.map((_, t) => {
      const mean = this.rows.reduce((s, r) => s + r.a[c][t], 0) / n;
      return Math.max(0.25, Math.sqrt(this.rows.reduce((s, r) => s + (r.a[c][t] - mean) ** 2, 0) / n));
    }));
  }

  nearest(me, opponent, duration, gameId, k) {
    const { grid, weights, opponentWeight: w } = this.data;
    const a = me.curves.map((c) => c.map(Math.sqrt)), b = opponent.curves.map((c) => c.map(Math.sqrt));
    const total = weights.reduce((x, y) => x + y) * (1 + w);
    const wanted = Math.max(1, grid.filter((g) => g <= Math.min(duration, grid.at(-1))).length);
    const hits = [];
    for (const row of this.rows) {
      if (row.game === gameId) continue;
      const count = grid.filter((g) => g <= duration && g <= row.duration).length;
      if (!count || count < 0.8 * wanted) continue;
      let sum = 0;
      for (let c = 0; c < weights.length; c++) for (let t = 0; t < count; t++) {
        const gap = (Math.abs(row.a[c][t] - a[c][t]) + w * Math.abs(row.b[c][t] - b[c][t])) / this.scale[c][t];
        sum += Math.min(gap, 4) * weights[c];
      }
      const distance = sum / total / count;
      if (distance >= 1e-9) hits.push({ row, distance });
    }
    return hits.sort((x, y) => x.distance - y.distance).slice(0, k);
  }
}

export function median(v) {
  const s = [...v].sort((a, b) => a - b), m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

export const clock = (ms) => ms == null ? "-" : `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;
