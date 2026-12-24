// Everything the page says about a lap is computed here from the telemetry.
export const fmtLap = (s) => { const m = Math.floor(s / 60), r = (s - m * 60).toFixed(3).padStart(6, "0"); return `${m}:${r}`; };
export const ordinal = (n) => n + (n % 100 > 10 && n % 100 < 14 ? "th" : ["th", "st", "nd", "rd"][n % 10] || "th");
const argmax = (a, f = (x) => x) => a.reduce((b, v, i) => (f(v) > f(a[b]) ? i : b), 0);

/** Runs of samples where ok(i) holds, joining gaps of up to `join` samples. */
function runs(n, ok, join = 1) {
  const out = []; let s = -1, l = -1;
  for (let i = 0; i < n; i++) if (ok(i)) { if (s < 0) s = i; else if (i - l > join + 1) { out.push([s, l]); s = i; } l = i; }
  if (s >= 0) out.push([s, l]); return out;
}
export function stats(P, d) {
  const n = d.t.length, m = (P.length || 5000) / (n - 1); let full = 0, brake = 0, shifts = 0;
  for (let i = 1; i < n; i++) { const dt = d.t[i] - d.t[i - 1]; if (d.th[i] >= 98) full += dt; if (d.br[i]) brake += dt; if (d.g[i] && d.g[i - 1]) shifts += Math.abs(d.g[i] - d.g[i - 1]); }
  const stops = runs(n, (i) => d.br[i], 2).map(([a, b]) => { const i0 = Math.max(a - 1, 0), i1 = Math.min(b + 1, n - 1); const v0 = Math.max(...d.v.slice(i0, a + 2)), v1 = Math.min(...d.v.slice(a, i1 + 1)); return { a, b, v0, v1, drop: v0 - v1, m: Math.round((b - a + 1) * m), s: d.t[b] - d.t[Math.max(a - 1, 0)] }; }).filter((s) => s.drop > 25);
  const flat = runs(n, (i) => d.th[i] >= 98, 1).map(([a, b]) => ({ a, b, m: Math.round((b - a) * m), s: d.t[b] - d.t[a] })).sort((x, y) => y.m - x.m)[0];
  return { full: (full / d.lap) * 100, brake: (brake / d.lap) * 100, shifts, top: Math.max(...d.v), min: Math.min(...d.v), rpm: Math.max(...d.rpm), stops, big: stops.reduce((a, b) => (b.drop > (a?.drop || 0) ? b : a), null), flat, avg: ((P.length || 0) / d.lap) * 3.6 };
}
/** Rank of a driver for one statistic among everyone in the session. */
export function rank(P, d, k, dir = -1) { const v = d.s[k]; return 1 + P.drivers.filter((x) => (dir < 0 ? x.s[k] > v + 1e-9 : x.s[k] < v - 1e-9)).length; }

export function moments(P, A, B) {
  const n = A.t.length, m = (P.length || 5000) / (n - 1), km = (i) => ((i * m) / 1000).toFixed(1), out = [], a = A.s, dl = B.t.map((t, i) => t - A.t[i]), D = B.lap - A.lap;
  const lead = D >= 0 ? A : B, trail = D >= 0 ? B : A, sp = (i) => [["Speed here", `${A.v[i]} km/h`, `${B.v[i]} km/h`]], sec = (x) => Math.abs(x).toFixed(3);
  out.push({ i: 0, home: true, title: "The lap in one look", text: [`${lead.name} did ${fmtLap(lead.lap)}${P.session === "Q" ? " in qualifying" : " in the race"}, ${sec(D)} s faster than ${trail.name}. The next steps show where the time comes from.`], rows: [["Lap time", fmtLap(A.lap), fmtLap(B.lap)], ["Average speed", `${a.avg.toFixed(0)} km/h`, `${B.s.avg.toFixed(0)} km/h`], ["Full throttle", `${a.full.toFixed(0)}%`, `${B.s.full.toFixed(0)}%`], ["Braking", `${a.brake.toFixed(0)}%`, `${B.s.brake.toFixed(0)}%`]] });
  const top = argmax(A.v), at = [];
  at.push({ i: top, tag: `${A.v[top]} km/h`, title: "Top speed", text: [`${A.code} peaks at ${A.v[top]} km/h, ${km(top)} km into the lap. ${B.code}'s own peak is ${B.s.top} km/h.`], rows: sp(top) });
  if (a.big) { const s = a.big, z = B.s.stops.find((q) => Math.abs(q.a - s.a) < 12); at.push({ i: s.a, tag: "Biggest stop", title: "The biggest stop", text: [`${A.code} goes from ${s.v0} to ${s.v1} km/h in about ${s.m} m and ${s.s.toFixed(1)} s.`, z ? (Math.abs(z.a - s.a) * m < 12 ? `${B.code} brakes at the same point, within the 10 m resolution of the data.` : `${B.code} brakes about ${Math.round((Math.abs(z.a - s.a) * m) / 10) * 10} m ${z.a > s.a ? "later" : "earlier"}.`) : ""].filter(Boolean), rows: z ? [["Speed before", s.v0, z.v0], ["Speed after", s.v1, z.v1]] : null }); }
  const lo = argmax(A.v, (v) => -v); at.push({ i: lo, tag: `${A.v[lo]} km/h`, title: "The slowest corner", text: [`The car drops to ${A.v[lo]} km/h in gear ${A.g[lo]}. Downforce does little here, so mechanical grip and a clean exit matter most.`], rows: [...sp(lo), ["Gear", A.g[lo], B.g[lo]]] });
  if (a.flat) at.push({ i: a.flat.a, tag: "Flat out", title: "The longest flat-out run", text: [`${A.code} holds full throttle for ${a.flat.m.toLocaleString("en-US")} m, or ${a.flat.s.toFixed(1)} s.`], rows: [["Longest run", `${a.flat.m} m`, `${B.s.flat?.m ?? 0} m`]] });
  // where each driver gains most, over a rolling 7% of the lap
  const w = Math.round(n * 0.07); let up = 0, dn = 0; const ch = (i) => dl[i + w] - dl[i];
  for (let i = 0; i + w < n; i++) { if (ch(i) > ch(up)) up = i; if (ch(i) < ch(dn)) dn = i; }
  const gain = (i, X, Y) => { const mid = i + (w >> 1); let vX = 0, vY = 0; for (let k = i; k <= i + w; k++) { vX += X.v[k]; vY += Y.v[k]; } return { i: mid, tag: `${X.code} gains`, title: `Where ${X.code} gains most`, text: [`${X.code} takes about ${Math.abs(ch(i)).toFixed(2)} s out of ${Y.code} between ${km(i)} and ${km(i + w)} km${vX - vY > w ? `, carrying ${((vX - vY) / (w + 1)).toFixed(0)} km/h more on average` : ""}.`, "Times are exact at the two sector lines and the finish, and estimates in between."], rows: sp(mid) }; };
  if (ch(up) > 0.05) at.push(gain(up, A, B)); if (ch(dn) < -0.05) at.push(gain(dn, B, A));
  at.sort((x, y) => x.i - y.i); out.push(...at);
  let cross = 0, side = 0; for (let i = 5; i < n; i++) if (Math.abs(dl[i]) > 0.05) { const q = Math.sign(dl[i]); if (side && q !== side) cross++; side = q; }   // ignore swaps inside the noise
  const pk = argmax(dl, Math.abs);
  out.push({ i: n - 1, home: true, title: "At the line", text: [`${lead.code} crosses first by ${sec(D)} s. The biggest gap on the lap was about ${Math.abs(dl[pk]).toFixed(2)} s to ${dl[pk] > 0 ? A.code : B.code}, ${km(pk)} km in.`, cross > 3 ? "They were so close that the lead kept changing." : ["The lead never clearly changed hands.", "The lead clearly changed hands once.", "The lead clearly changed hands twice.", "The lead clearly changed hands three times."][cross]], rows: [["Lap time", fmtLap(A.lap), fmtLap(B.lap)], ["Grid of this session", ordinal(P.drivers.indexOf(A) + 1), ordinal(P.drivers.indexOf(B) + 1)]] });
  return out;
}
