// The race replay's arithmetic: where every car is at any moment, from the times at which it crossed the timing lines.
const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
export const TYRES = { S: ["Soft", "#ff3b3b"], M: ["Medium", "#ffd12e"], H: ["Hard", "#f4f4f6"], I: ["Intermediate", "#43b02a"], W: ["Full wet", "#3a8dff"] };
const IN = 0.985, OUT = 0.02;                                    // where the pit lane leaves and rejoins the lap, roughly

function find(a, v) { let lo = 0, hi = a.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; a[m] <= v ? (lo = m) : (hi = m); } return lo; }

/** race: the server's payload. ref: the reference lap's clock at evenly spaced points. lines: the two sector lines. metres: lap length. */
export function makeRace(race, ref, lines, metres) {
  const n = ref.length - 1, L = [0, lines[0], lines[1], 1];
  const clock = (f) => { const q = clamp(f, 0, 1) * n, i = Math.min(Math.floor(q), n - 1); return ref[i] + (ref[i + 1] - ref[i]) * (q - i); };
  const spot = (t) => { const i = find(ref, clamp(t, 0, ref[n])); return clamp((i + (t - ref[i]) / Math.max(ref[i + 1] - ref[i], 1e-6)) / n, 0, 1); };
  /** Between two points of the lap, move the way the reference lap does. */
  const glide = (f0, f1, u) => { const a = clock(f0), b = clock(f1); return spot(a + (b - a) * clamp(u, 0, 1)); };
  const D = race.drivers; D.forEach((d) => { d.end = d.t.at(-1); d.pitBy = Object.fromEntries(d.pits.map((p) => [p.lap, p])); });

  /** {g: laps covered, done, pit} at time t. */
  function where(d, t) {
    if (t >= d.end) return { g: (d.t.length - 1) / 3, done: true, pit: null };
    if (t <= 0) return { g: -(8 * (d.grid || D.length) + 4) / metres, done: false, pit: null };
    const i = find(d.t, t), lap = Math.floor(i / 3), k = i % 3, t0 = d.t[i], t1 = d.t[i + 1], f0 = L[k], f1 = L[k + 1], u = (t - t0) / Math.max(t1 - t0, 1e-6);
    if (i === 0) { const g0 = -(8 * (d.grid || D.length) + 4) / metres; return { g: g0 + (f1 - g0) * (glide(0, f1, u ** 1.3) / f1), done: false, pit: null }; }   // from the grid, standing start
    const p = k === 2 ? d.pitBy[lap + 1] : k === 0 ? d.pitBy[lap] : null;
    if (p && k === 2 && p.a > t0) return t < p.a ? { g: lap + glide(f0, IN, (t - t0) / (p.a - t0)), done: false, pit: null } : { g: lap + IN + (1 - IN) * ((t - p.a) / Math.max(t1 - p.a, 1e-6)), done: false, pit: p };
    if (p && k === 0 && p.b < t1) return t < p.b ? { g: lap + OUT * ((t - t0) / Math.max(p.b - t0, 1e-6)), done: false, pit: p } : { g: lap + glide(OUT, f1, (t - p.b) / (t1 - p.b)), done: false, pit: null };
    return { g: lap + glide(f0, f1, u), done: false, pit: null };
  }
  /** When a driver was at a point of the race; the inverse of where(), used for gaps. */
  function when(d, g) {
    const f1 = L[1], g0 = -(8 * (d.grid || D.length) + 4) / metres; if (g <= g0) return 0;
    if (g < f1) return d.t[1] * (clock(((g - g0) / (f1 - g0)) * f1) / clock(f1)) ** (1 / 1.3);
    const lap = Math.min(Math.floor(g), Math.floor((d.t.length - 1) / 3)), f = g - lap; let k = f >= L[2] ? 2 : f >= L[1] ? 1 : 0; const i = 3 * lap + k;
    if (i >= d.t.length - 1) return d.end; const a = clock(L[k]), b = clock(L[k + 1]); return d.t[i] + (d.t[i + 1] - d.t[i]) * clamp((clock(f) - a) / (b - a), 0, 1);
  }
  /** Everyone at time t, in race order. After the finish: the official result, which includes penalties. */
  function order(t) {
    const all = D.map((d, i) => ({ d, i, ...where(d, t) })), over = t >= race.end - 1e-3;
    all.forEach((o) => { o.out = o.done && d_out(o.d); });
    return all.sort((a, b) => over ? (a.d.pos || 99) - (b.d.pos || 99) || b.g - a.g : a.out - b.out || (a.out ? b.d.end - a.d.end : b.g - a.g || a.d.end - b.d.end));
  }
  const d_out = (d) => d.out;
  function gap(o, lead, t) {
    if (o === lead) return 0; if (t >= race.end - 1e-3 && o.d.gap != null && lead.d.gap != null) return o.d.gap - lead.d.gap;        // official times, penalties included
    if (o.done && lead.done) return o.d.laps === lead.d.laps ? o.d.end - lead.d.end : null;
    return Math.floor(lead.g - o.g) >= 1 && t - when(lead.d, o.g) > 45 ? null : Math.max(0, (o.done ? o.d.end : t) - when(lead.d, o.g));
  }
  // running order at every finish line, for the chart under the picture
  const rows = []; for (let lap = 0; lap <= race.laps; lap++) { const on = D.filter((d) => d.t.length > 3 * lap).sort((a, b) => (lap ? a.t[3 * lap] - b.t[3 * lap] : (a.grid || 99) - (b.grid || 99))); on.forEach((d, i) => (rows[lap] ??= new Map()).set(d.code, i + 1)); }
  const zone = (t) => race.zones.filter((z) => t >= z.a && t < z.b).sort((a, b) => (b.k === "red") - (a.k === "red"))[0]?.k || null;
  return { race, D, where, when, order, gap, rows, zone, tyre: (d, g) => { const i = clamp(Math.floor(Math.max(g, 0)), 0, d.tyre.length - 1); return { k: d.tyre[i] === "-" ? null : d.tyre[i], age: d.age[i] || 0 }; } };
}
