// node race.test.mjs [payload.json]: without a file it uses a small made-up race. The replay must agree with the timing data at every line.
import { readFileSync } from "node:fs"; import { makeRace } from "./race.js";
function sample() {                                             // five cars, ten laps, one stop each, one retirement
  const n = 200, ref = Array.from({ length: n + 1 }, (_, i) => 90 * (i / n + 0.03 * Math.sin((i / n) * 4 * Math.PI)));
  const drivers = [..."ABCDE"].map((code, i) => { const t = [0], pits = []; let c = 0; for (let l = 1; l <= (i === 4 ? 6 : 10); l++) { const slow = l === 1 ? 3 + i : l === 4 + i ? 4 : l === 5 + i ? 18 : 0, base = 90 + i * 0.3; for (const s of [0.33, 0.33, 0.34]) t.push(c + (s === 0.34 ? base + slow : t.length % 3 === 1 ? base * 0.33 + (l === 5 + i ? 18 : 0) : base * 0.66 + (l === 5 + i ? 18 : 0))); c += base + slow; if (l === 4 + i && l < 10 && i < 4) pits.push({ lap: l, a: c - 8, b: c + 14, s: 2.5 }); }
    return { code, grid: i + 1, pos: i === 4 ? null : i + 1, out: i === 4, laps: i === 4 ? 6 : 10, gap: null, t, pits, tyre: "M".repeat(12), age: Array(12).fill(1) }; });
  return { lines: [0.33, 0.66], length: 5000, drivers: [{ t: ref }], race: { laps: 10, end: Math.max(...drivers.map((d) => d.t.at(-1))), drivers, zones: [], events: [] } };
}
const P = process.argv[2] ? JSON.parse(readFileSync(process.argv[2])) : sample(), R = makeRace(P.race, P.drivers[0].t, P.lines, P.length || 5000); let bad = 0; const fail = (m) => { bad++ < 10 && console.error(m); };
for (const d of R.D) {
  let last = -9; for (let t = 0; t <= d.end; t += 0.7) { const g = R.where(d, t).g; if (!(g >= last - 1e-9)) fail(`${d.code} goes backwards at ${t}`); last = g; if (!R.where(d, t).pit && t > 2) { const e = Math.abs(R.when(d, g) - t); if (e > 1.5 && !d.pits.some((p) => Math.abs(p.a - t) < 95 || Math.abs(p.b - t) < 95)) fail(`${d.code} when() is off by ${e.toFixed(2)} s at ${t.toFixed(0)}`); } }
  d.t.forEach((t, i) => { if (i && i < d.t.length - 1 && t > d.t[i - 1] && Math.abs(R.where(d, t).g - (Math.floor(i / 3) + [0, P.lines[0], P.lines[1]][i % 3])) > 1e-3) fail(`${d.code} is not on line ${i}`); });
}
for (let lap = 2; lap < P.race.laps; lap += 5) { const lead = R.D.filter((d) => d.t.length > 3 * lap).sort((a, b) => a.t[3 * lap] - b.t[3 * lap])[0], o = R.order(lead.t[3 * lap] + 1e-3)[0].d; if (o !== lead) fail(`leader after lap ${lap}: ${o.code}, not ${lead.code}`); }
const fin = R.order(P.race.end).filter((o) => o.d.pos).map((o) => o.d.pos); if (fin.some((p, i) => i && p < fin[i - 1])) fail("final order is not the official result");
console.log(bad ? `${bad} problems` : "ok"); process.exit(bad ? 1 : 0);
