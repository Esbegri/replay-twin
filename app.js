import { Index, clock, loadReader, median, sides } from "./twin.js";

const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => Object.assign(document.createElement(tag), { textContent: text ?? "", className: cls ?? "" });
const AGES = ["Dark Age", "Feudal Age", "Castle Age", "Imperial Age"];
const METRICS = { villager: "Villagers", farm: "Farms", "town center": "Town centers", scout: "Scouts", archer: "Archers", skirmisher: "Skirmishers",
  spear: "Spearmen", infantry: "Militia line", knight: "Knights", siege: "Siege", "eco tech": "Economy techs", "army tech": "Military techs" };
const say = (text) => { $("status").textContent = text; };
let data, index, read, game;

$("agekey").append(...AGES.map((a, i) => {
  const s = el("span"), sw = el("i");
  sw.style.background = `var(--age${i + 1})`;
  s.append(sw, a);
  return s;
}));

async function start() {
  try {
    const [d, w] = await Promise.all(["data.json", "twin_extract.wasm"].map(async (u) => {
      const r = await fetch(u);
      if (!r.ok) throw new Error(`${u}: ${r.status}`);
      return u.endsWith("json") ? r.json() : r.arrayBuffer();
    }));
    data = d; index = new Index(d); read = await loadReader(w);
    $("about").textContent = `Compares with ${d.games.length.toLocaleString("en")} ranked 1v1 Arabia games between players rated ${d.minRating} and up. No player names are stored.`;
    say("");
  } catch (e) {
    console.error(e);
    say("The game list could not be loaded. Reload the page to try again.");
  }
}
const ready = start();

async function open(file) {
  await ready;
  if (!read) return;
  say(`Reading ${file.name}…`);
  await new Promise((r) => setTimeout(r, 30));
  let g;
  try {
    g = read(new Uint8Array(await file.arrayBuffer()));
  } catch (e) {
    console.error(e);
    return say("This file could not be read. Choose an .aoe2record from a recent version of the game.");
  }
  if (g.players.length !== 2) return say(`This replay has ${g.players.length} players. Only 1v1 games work for now.`);
  if (g.duration_ms < 4 * 60000) return say("This game ended before minute 4, which is too short to compare.");
  show({ id: file.name.match(/\d{6,}/g)?.at(-1), duration: g.duration_ms, sides: sides(data, g) }, file.name);
}

function show(g, label) {
  game = g;
  say(label);
  const pick = (i) => {
    [...$("who").querySelectorAll("button")].forEach((b, j) => b.setAttribute("aria-pressed", i === j));
    render(i);
  };
  $("who").replaceChildren(el("span", "Which player are you?"), ...g.sides.map((s, i) => {
    const b = el("button", `${s.civ}${g.sides[0].civ === g.sides[1].civ ? ` (player ${i + 1})` : ""}${s.won == null ? "" : s.won ? ", won" : ", lost"}`);
    b.type = "button";
    b.onclick = () => pick(i);
    return b;
  }));
  $("who").hidden = false;
  pick(0);
}

function lane(title, sub, side, duration, max, mine) {
  const row = el("div", "", mine ? "lane mine" : "lane"), head = el("div"), track = el("div", "", "track");
  head.append(el("b", title), el("small", sub));
  const starts = [0, side.times["Feudal Age"], side.times["Castle Age"], side.times["Imperial Age"]];
  const text = [];
  starts.forEach((from, i) => {
    if (from == null) return;
    const to = starts.slice(i + 1).find((x) => x != null) ?? duration;
    const s = el("div", "", "seg");
    s.style.cssText = `left:${from / max * 100}%;width:calc(${(to - from) / max * 100}% - 2px);background:var(--age${i + 1})`;
    s.title = `${AGES[i]} from ${clock(from)}`;
    if (i) text.push(`${AGES[i]} ${clock(from)}`);
    track.append(s);
  });
  track.setAttribute("role", "img");
  track.setAttribute("aria-label", text.join(", ") || "Stayed in the Dark Age");
  if (text.length) head.append(el("br"), el("small", text.map((t) => t.replace(" Age", "")).join(", ")));
  row.append(head, track);
  return row;
}

function render(i) {
  const me = game.sides[i], foe = game.sides[1 - i];
  const near = index.nearest(me, foe, game.duration, game.id, 25), top = near.slice(0, 5);
  $("result").hidden = !top.length;
  if (!top.length) return say("No game in the list is long enough to compare with this one.");
  $("summary").textContent = "Matched on units, buildings, technologies and age-up times for both players, not on civilization. A smaller gap means more alike.";
  const max = Math.max(game.duration, ...top.map((h) => h.row.duration));
  const result = (w) => w == null ? "" : w ? ", won" : ", lost";
  const axis = el("div", "", "lane scale"), ticks = el("div", "", "axis");
  for (let m = 0; m * 60000 <= max * 0.96; m += max > 45 * 60000 ? 20 : 10) {
    const s = el("span", `${m} min`);
    s.style.left = `${m * 60000 / max * 100}%`;
    ticks.append(s);
  }
  axis.append(el("div"), ticks);
  $("lanes").replaceChildren(
    lane(`You: ${me.civ}`, `vs ${foe.civ}, ${clock(game.duration)}${result(me.won)}`, me, game.duration, max, true),
    ...top.map(({ row, distance }) => lane(`${row.civ} (${row.rating})`, `vs ${row.opponent.civ}, ${clock(row.duration)}${result(row.won)}, gap ${distance.toFixed(2)}`, row, row.duration, max)),
    axis);
  compare(me, near.map((h) => h.row).filter((r) => r.won));
}

function table(target, head, rows) {
  const tr = (cells, tag) => { const r = el("tr"); r.append(...cells.map((c) => el(tag, c))); return r; };
  const h = el("thead"), b = el("tbody");
  h.append(tr(head, "th")); b.append(...rows.map((r) => tr(r, "td")));
  target.replaceChildren(h, b);
}

function compare(me, winners) {
  const enough = winners.length >= 5;
  $("chartcard").hidden = $("diffcard").hidden = !enough;
  $("pool").textContent = enough ? `Against the ${winners.length} winners among the 25 closest games.` : "Too few of the closest games were won to compare.";
  if (!enough) return;
  const rows = [];
  for (const name of ["Feudal Age", "Castle Age", "Imperial Age", "first town center", "Double-Bit Axe", "Horse Collar", "Wheelbarrow"]) {
    const ref = winners.filter((w) => name in w.times).map((w) => w.times[name]);
    if (ref.length < 0.6 * winners.length) continue;
    const mid = median(ref), mine = me.times[name];
    if (mine == null && game.duration < mid) continue;
    const gap = mine == null ? "not done" : Math.abs(mine - mid) < 1000 ? "same" : `${clock(Math.abs(mine - mid))} ${mine > mid ? "later" : "earlier"}`;
    rows.push([name === "first town center" ? "Extra town center" : name, clock(mine), clock(mid), gap]);
  }
  table($("diff"), ["First time", "You", "Winners", "Difference"], rows);

  const series = (cat) => {
    const c = data.categories.indexOf(cat);
    return data.grid.flatMap((t, i) => {
      const pool = winners.filter((w) => w.duration >= t);
      return t <= game.duration && pool.length >= 5 ? [{ t, you: me.curves[c][i], them: median(pool.map((w) => w.curves[c][i])) }] : [];
    });
  };
  const options = Object.entries(METRICS).filter(([c]) => series(c).some((p) => p.you || p.them));
  const before = $("metric").value;
  $("metric").replaceChildren(...options.map(([c, n]) => Object.assign(el("option", n), { value: c })));
  if (options.some(([c]) => c === before)) $("metric").value = before;
  $("metric").onchange = draw;
  $("chartcard").hidden = !options.length;
  if (options.length) draw();

  function draw() {
    const name = METRICS[$("metric").value], pts = series($("metric").value);
    const W = Math.max(280, $("plot").clientWidth), H = 240, L = 32, R = 12, T = 12, B = 28;
    const top = Math.max(4, ...pts.flatMap((p) => [p.you, p.them]));
    const step = [1, 2, 5, 10, 20, 50, 100, 200].find((s) => top / s <= 5) ?? 500, high = Math.ceil(top / step) * step;
    const t0 = pts[0].t, t1 = pts.at(-1).t;
    const x = (t) => t1 === t0 ? (L + W - R) / 2 : L + (t - t0) / (t1 - t0) * (W - L - R), y = (v) => H - B - v / high * (H - T - B);
    const line = (k) => pts.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p[k]).toFixed(1)}`).join("");
    let svg = `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true">`;
    for (let v = 0; v <= high; v += step) svg += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
    pts.forEach((p, i) => { if (i % (W < 480 ? 3 : 2) === 0) svg += `<text x="${x(p.t)}" y="${H - 6}" text-anchor="middle">${p.t / 60000}:00</text>`; });
    svg += `<line id="hair" y1="${T}" y2="${H - B}" stroke="var(--ink2)" visibility="hidden"/>`;
    for (const [k, c] of [["them", "--them"], ["you", "--you"]]) {
      svg += `<path d="${line(k)}" fill="none" stroke="var(${c})" stroke-width="2" stroke-linejoin="round"/><circle cx="${x(t1)}" cy="${y(pts.at(-1)[k])}" r="4" fill="var(${c})" stroke="var(--surface)" stroke-width="2"/>`;
    }
    const plot = $("plot"), tip = el("div", "", "tip");
    plot.innerHTML = svg + "</svg>";
    plot.append(tip);
    tip.hidden = true;
    plot.setAttribute("aria-label", `${name} ordered over time, you and the median winner. Use the arrow keys to read values.`);
    let at = pts.length - 1;
    const point = (i) => {
      at = Math.max(0, Math.min(pts.length - 1, i));
      const p = pts[at], hair = plot.querySelector("#hair");
      hair.setAttribute("x1", x(p.t)); hair.setAttribute("x2", x(p.t)); hair.setAttribute("visibility", "visible");
      tip.textContent = `${p.t / 60000}:00  You ${p.you}, winners ${p.them}`;
      tip.hidden = false;
      tip.style.left = `${Math.max(0, Math.min(W - tip.offsetWidth, x(p.t) + 10))}px`;
    };
    const leave = () => { tip.hidden = true; plot.querySelector("#hair").setAttribute("visibility", "hidden"); };
    plot.onpointermove = plot.onpointerdown = (e) => {
      const px = e.clientX - plot.getBoundingClientRect().left;
      point(pts.reduce((b, p, i) => Math.abs(x(p.t) - px) < Math.abs(x(pts[b].t) - px) ? i : b, 0));
    };
    plot.onpointerleave = plot.onblur = leave;
    plot.onkeydown = (e) => { if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); point(at + (e.key === "ArrowLeft" ? -1 : 1)); } };
    table($("charttable"), ["Minute", "You", "Winners"], pts.map((p) => [`${p.t / 60000}:00`, p.you, p.them]));
  }
  let timer;
  window.onresize = () => { clearTimeout(timer); timer = setTimeout(() => options.length && draw(), 150); };
}

$("file").onchange = (e) => { if (e.target.files[0]) open(e.target.files[0]); e.target.value = ""; };
$("example").onclick = async () => {
  await ready;
  if (!data) return;
  const g = data.games.find((g) => g.duration > 26 * 60000 && g.duration < 34 * 60000) ?? data.games[0];
  show(g, "Example: a game from the list");
};
for (const type of ["dragover", "dragleave", "drop"]) $("drop").addEventListener(type, (e) => {
  e.preventDefault();
  $("drop").classList.toggle("over", type === "dragover");
  if (type === "drop" && e.dataTransfer.files[0]) open(e.dataTransfer.files[0]);
});
