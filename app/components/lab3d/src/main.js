import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { buildCar, buildMini, miniShared, TYRE } from "./car.js";
import { stats, moments, fmtLap, ordinal } from "./analysis.js";
import { makeRace, TYRES } from "./race.js";
import { hotspots, systems, stripSvg, traceSvg } from "./hotspots.js";

const $ = (id) => document.getElementById(id), root = $("lab"), V = (x, y, z) => new THREE.Vector3(x, y, z);
const clamp = (v, a, b) => Math.min(Math.max(v, a), b), mix = (a, b, t) => a + (b - a) * t;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const S = { scene: "car", t: 0, playing: !matchMedia("(prefers-reduced-motion: reduce)").matches, rate: 1, cam: "orbit", color: "speed", aero: 0, xray: 0, explode: 0, open: null, tour: null, sys: "all", A: null, B: null, follow: "A" };
let P = null, colA = "#3671c6", colB = "#fff", dirty = 20;
const poke = (n = 12) => { dirty = Math.max(dirty, n); };

// ------------------------------------------------------------------ renderer
let R;
try { R = new THREE.WebGLRenderer({ canvas: $("gl"), antialias: true, alpha: true, powerPreference: "high-performance" }); }
catch (e) { $("msg").hidden = false; $("msg").innerHTML = "<p>This page needs WebGL, which this browser has turned off.<br>Try another browser, or turn on hardware acceleration in its settings.</p>"; throw e; }
R.toneMapping = THREE.NeutralToneMapping; R.toneMappingExposure = 1.0; R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFShadowMap;
const env = (() => {                                          // a dark studio with soft boxes, so paint reads as paint
  const s = new THREE.Scene(), panel = (w, h, i, x, y, z, c = "#ffffff") => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(i), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
  s.add(new THREE.Mesh(new THREE.SphereGeometry(20, 32, 16), new THREE.ShaderMaterial({ side: THREE.BackSide, vertexShader: "varying float h;void main(){h=normalize(position).y;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}", fragmentShader: "varying float h;void main(){vec3 c=mix(vec3(.035,.035,.045),vec3(.17,.175,.21),smoothstep(-.1,.7,h));gl_FragColor=vec4(c,1.);}" })));
  panel(12, 2.2, 7, 0, 9, 3.5); panel(12, 1.2, 5, 0, 8.5, -4); panel(9, 2.6, 2.6, 2, 4, 11, "#dfe8ff"); panel(9, 2, 2.2, -3, 3.5, -11, "#bcd0ff"); panel(2.4, 5, 2.4, 13, 4, 2); panel(2, 4, 1.6, -13, 4, -2);
  return new THREE.PMREMGenerator(R).fromScene(s, 0.02).texture;
})();
const cam = new THREE.PerspectiveCamera(34, 1, 0.1, 12000), ctl = new OrbitControls(cam, R.domElement);
ctl.enableDamping = true; ctl.dampingFactor = 0.08; ctl.addEventListener("change", () => poke(4)); ctl.addEventListener("start", () => { fly = null; S.grab = true; });
let fly = null;                                              // running camera move
function flyTo(pos, target, ms = 1100) { fly = { p0: cam.position.clone(), t0: ctl.target.clone(), p1: pos, t1: target, k: 0, ms }; if (ms === 0) { cam.position.copy(pos); ctl.target.copy(target); fly = null; } poke(); }

function lights(scene, big) {
  scene.environment = env; scene.environmentIntensity = 1.0;
  const key = new THREE.DirectionalLight("#ffffff", 2.1); key.position.set(3, 7, 4); scene.add(key);
  const rim = new THREE.DirectionalLight("#a9c4ff", 0.9); rim.position.set(-6, 3, -5); scene.add(rim);
  if (!big) { key.castShadow = true; key.shadow.mapSize.set(2048, 2048); Object.assign(key.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: 1, far: 18 }); key.shadow.bias = -0.0004; key.shadow.normalBias = 0.015; key.shadow.radius = 5; }
}
const cv = (w, h, f) => { const c = document.createElement("canvas"); c.width = w; c.height = h; f(c.getContext("2d"), w, h); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; };
const blob = cv(256, 128, (g, w, h) => { g.save(); g.scale(1, h / w); const r = g.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2); r.addColorStop(0, "rgba(0,0,0,.85)"); r.addColorStop(0.55, "rgba(0,0,0,.5)"); r.addColorStop(1, "rgba(0,0,0,0)"); g.fillStyle = r; g.fillRect(0, 0, w, w); g.restore(); });

// ------------------------------------------------------------------ scene 1: the car
const carScene = new THREE.Scene(); lights(carScene, false);
const hero = buildCar({}); carScene.add(hero.group);
{
  const sh = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.ShadowMaterial({ opacity: 0.42 })); sh.rotation.x = -Math.PI / 2; sh.receiveShadow = true; carScene.add(sh);
  const b = new THREE.Mesh(new THREE.PlaneGeometry(6.6, 2.7), new THREE.MeshBasicMaterial({ map: blob, transparent: true, depthWrite: false })); b.rotation.x = -Math.PI / 2; b.position.set(0, 0.004, 0); carScene.add(b);
}
// rolling road: dashes that pass underneath at the car's real speed
const road = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.9, 0.035).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: "#8a8a99", transparent: true, opacity: 0.35, depthWrite: false }), 84);
carScene.add(road); let roadX = 0; const M4 = new THREE.Matrix4();
function layRoad() { let k = 0; for (let l = 0; l < 7; l++) for (let i = 0; i < 12; i++) { const z = (l - 3) * 1.45, x = ((i * 1.9 + (l % 2) * 0.95 - roadX) % 22.8 + 22.8) % 22.8 - 11.4; const f = clamp(1 - Math.hypot(x, z * 1.6) / 11, 0, 1); road.setMatrixAt(k++, M4.makeScale(f, 1, f).setPosition(x, 0.002, z)); } road.instanceMatrix.needsUpdate = true; }

// ------------------------------------------------------------------ scenes 2 and 3: the circuit
const trackScene = new THREE.Scene(); lights(trackScene, true);
let T = null, carA, carB, minis = null, mshare = null;
const SPEED = ["#4a2a8c", "#b3286b", "#f4693c", "#ffe48c"].map((c) => new THREE.Color(c)), GEAR = ["#2b3f8f", "#3a63b8", "#3f8fc9", "#46b5b8", "#6fce96", "#b2dd74", "#eadf5f", "#ffb84a"].map((c) => new THREE.Color(c));
const ramp = (c, t, o) => { const f = clamp(t, 0, 0.9999) * (c.length - 1), i = Math.floor(f); return o.copy(c[i]).lerp(c[i + 1], f - i); };

function dispose(o) { o.traverse((m) => { m.geometry?.dispose(); if (m.material) (Array.isArray(m.material) ? m.material : [m.material]).forEach((x) => x.dispose()); }); o.removeFromParent(); }
const K = 4;                                                  // mesh points per telemetry sample
function buildTrack() {
  if (T) dispose(T.group);
  const curve = new THREE.CatmullRomCurve3(P.x.slice(0, -1).map((x, i) => V(x, 0, -P.y[i])), true, "centripetal"), m = P.x.length - 1, n = m * K + 1, X = [], Z = [], g = new THREE.Group(), tan = [], tmp = V(0, 0, 0);
  for (let i = 0; i < n; i++) { curve.getPoint((i % (n - 1)) / (n - 1), tmp); X.push(tmp.x); Z.push(tmp.z); }
  for (let i = 0; i < n; i++) { const a = i === 0 ? n - 2 : i - 1, b = i === n - 1 ? 1 : i + 1; const d = V(X[b] - X[a], 0, Z[b] - Z[a]).normalize(); tan.push(d); }
  const ribbon = (w0, w1, y, mat, colors) => {
    const p = [], idx = [], c = [];
    for (let i = 0; i < n; i++) { const s = V(-tan[i].z, 0, tan[i].x); p.push(X[i] + s.x * w0, y, Z[i] + s.z * w0, X[i] + s.x * w1, y, Z[i] + s.z * w1); if (colors) for (let k = 0; k < 2; k++) c.push(1, 1, 1); if (i) { const a = 2 * i - 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } }
    const b = new THREE.BufferGeometry(); b.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); if (colors) b.setAttribute("color", new THREE.Float32BufferAttribute(c, 3)); b.setIndex(idx);
    const m = new THREE.Mesh(b, mat); m.frustumCulled = false; g.add(m); return m;
  };
  const flat = (c, o = 1, off = 0) => new THREE.MeshBasicMaterial({ toneMapped: false, color: c, side: THREE.DoubleSide, transparent: o < 1, opacity: o, polygonOffset: true, polygonOffsetFactor: off, polygonOffsetUnits: off * 4 });
  ribbon(-13, 13, -0.06, flat("#23232d", 1, 3)); ribbon(-7.2, 7.2, -0.03, flat("#e9e9ee", 1, 2)); ribbon(-6.8, 6.8, 0, flat("#30303b", 1, 1));
  const line = ribbon(-0.45, 0.45, 0.03, new THREE.MeshBasicMaterial({ toneMapped: false, vertexColors: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -8 }), true);
  const wide = ribbon(-6.8, 6.8, 0.03, new THREE.MeshBasicMaterial({ toneMapped: false, vertexColors: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -8 }), true); wide.geometry.setAttribute("color", line.geometry.attributes.color);
  // the curtain: speed as height, beside the track
  const p = [], c = [], idx = [], a = [];
  for (let i = 0; i < n; i++) { const s = V(-tan[i].z, 0, tan[i].x); for (const y of [0, 1]) { p.push(X[i] + s.x * 11, y, Z[i] + s.z * 11); c.push(1, 1, 1, y ? 0.92 : 0.12); } if (i) { const k = 2 * i - 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); } }
  const wg = new THREE.BufferGeometry(); wg.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); wg.setAttribute("color", new THREE.Float32BufferAttribute(c, 4)); wg.setIndex(idx);
  const wall = new THREE.Mesh(wg, new THREE.MeshBasicMaterial({ toneMapped: false, vertexColors: true, transparent: true, side: THREE.DoubleSide, depthWrite: false })); wall.frustumCulled = false; wall.renderOrder = 2; g.add(wall);
  // start line
  const chk = cv(64, 16, (q) => { for (let i = 0; i < 16; i++) for (let j = 0; j < 4; j++) { q.fillStyle = (i + j) % 2 ? "#fff" : "#111"; q.fillRect(i * 4, j * 4, 4, 4); } }); chk.magFilter = THREE.NearestFilter;
  const sl = new THREE.Mesh(new THREE.PlaneGeometry(13.6, 3.4), new THREE.MeshBasicMaterial({ toneMapped: false, map: chk, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -16 })); sl.rotation.set(-Math.PI / 2, 0, Math.atan2(-tan[0].z, tan[0].x) + Math.PI / 2); sl.position.set(X[0], 0.05, Z[0]); g.add(sl);
  // ground dots, for a sense of speed and scale
  const ext = Math.max(Math.max(...X) - Math.min(...X), Math.max(...Z) - Math.min(...Z)), dots = [], near = [];
  for (let x = -ext * 0.8; x <= ext * 0.8; x += ext / 46) for (let z = -ext * 0.8; z <= ext * 0.8; z += ext / 46) dots.push(x, -0.4, z);
  for (let i = 0; i < n; i += 2 * K) for (const o of [-16, 16]) near.push(X[i] - tan[i].z * o, 0.5, Z[i] + tan[i].x * o);
  const pts = (arr, size, col, att) => { const b = new THREE.BufferGeometry(); b.setAttribute("position", new THREE.Float32BufferAttribute(arr, 3)); const m = new THREE.Points(b, new THREE.PointsMaterial({ size, color: col, sizeAttenuation: att, transparent: true, opacity: 0.6 })); g.add(m); return m; };
  pts(dots, 1.6, "#4a4a5a", false); pts(near, 0.5, "#c9c9d6", true);
  trackScene.add(g); T = { group: g, X, Z, tan, n, line, wide, wall, ext, wallH: ext * 0.085 }; T.wall.scale.y = T.wallH;
}
function paintTrack() {
  const n = T.n, a = S.A, b = S.B, lc = T.line.geometry.attributes.color, wc = T.wall.geometry.attributes.color, wp = T.wall.geometry.attributes.position, o = new THREE.Color(), A = new THREE.Color(colA), B = new THREE.Color(colB), even = new THREE.Color("#6d6d7b");
  for (let i = 0; i < n; i++) {
    const j = Math.round(i / K), v = at(a.v, i / K); let h = v / 350;
    if (S.color === "speed") ramp(SPEED, (v - 60) / 270, o);
    else if (S.color === "pedals") o.set(a.br[j] ? "#ff4b3e" : a.th[j] >= 98 ? "#3ddc84" : a.th[j] > 5 ? "#ffc53d" : "#8a8a99");
    else if (S.color === "gear") o.copy(GEAR[clamp(a.g[j], 1, 8) - 1]);
    else { const d = v - at(b.v, i / K); h = 0.12 + Math.min(Math.abs(d) / 35, 1) * 0.8; o.copy(Math.abs(d) < 2 ? even : d > 0 ? A : B); }
    for (let k = 0; k < 2; k++) { lc.setXYZ(2 * i + k, o.r, o.g, o.b); wc.setXYZ(2 * i + k, o.r, o.g, o.b); } wp.setY(2 * i + 1, h);
  }
  lc.needsUpdate = wc.needsUpdate = wp.needsUpdate = true; T.wall.geometry.computeBoundingSphere();
}
const px = (q) => at(T.X, q * K), pz = (q) => at(T.Z, q * K);
const at = (arr, q) => { const i = Math.min(Math.floor(q), arr.length - 2), u = q - i; return arr[i] + (arr[i + 1] - arr[i]) * u; };
function idx(d, t) { const a = d.t, n = a.length - 1; if (t <= 0) return 0; if (t >= a[n]) return n; let lo = 0, hi = n; while (hi - lo > 1) { const m = (lo + hi) >> 1; a[m] <= t ? (lo = m) : (hi = m); } return lo + (t - a[lo]) / Math.max(a[hi] - a[lo], 1e-6); }
const tanAt = (q0) => { const q = q0 * K, i = Math.min(Math.floor(q), T.n - 2); return T.tan[i].clone().lerp(T.tan[i + 1], q - i).normalize(); };
function place(obj, q, off, k) { const d = tanAt(q); obj.position.set(px(q) - d.z * off, 0.02, pz(q) + d.x * off); obj.rotation.y = Math.atan2(-d.z, d.x); obj.scale.setScalar(k); }

// ------------------------------------------------------------------ data in
function ink(hex) { const c = new THREE.Color(hex); return 0.3 * c.r + 0.59 * c.g + 0.11 * c.b > 0.28 ? "#15151e" : "#ffffff"; }
function pickColors() {
  colA = S.A.color; const a = new THREE.Color(colA), b = new THREE.Color(S.B.color);
  colB = Math.hypot(a.r - b.r, a.g - b.g, a.b - b.b) < 0.22 ? "#f4f4f6" : S.B.color;          // teammates share a colour: the second one turns white
  root.style.setProperty("--a", colA); root.style.setProperty("--b", colB);
}
function setDrivers(a, b) {
  S.A = P.drivers.find((d) => d.code === a) || P.drivers[0];
  S.B = P.drivers.find((d) => d.code === b && d !== S.A) || P.drivers.find((d) => d !== S.A);
  pickColors(); $("selA").value = S.A.code; $("selB").value = S.B.code;
  hero.setLivery(colA, S.A.code, S.A.num); hero.setTyre(S.A.tyre);
  if (carA) { carA.setLivery(colA, S.A.code, S.A.num); carA.setTyre(S.A.tyre); carB.setLivery(colB, S.B.code, S.B.num); carB.setTyre(S.B.tyre); }
  if (T) paintTrack();
  S.moments = moments(P, S.A, S.B); spots(); $("ka").textContent = S.A.code; $("kb").textContent = S.B.code;
  hudShell(); traces(); titles(); if (S.scene === "race" && race && carA) { dress(); flagNow = undefined; spotPins.forEach((x) => { x.e.style.display = "none"; }); } if (S.open) card(); tools(); poke(30);
}
function load(p) {
  const same = P && P.id === p.id; P = p; P.drivers.forEach((d) => { d.s ??= stats(P, d); });
  const opts = P.drivers.map((d, i) => `<option value="${esc(d.code)}">${i + 1}. ${esc(d.code)}</option>`).join(""); $("selA").innerHTML = $("selB").innerHTML = opts;
  if (!same) { S.t = 0; S.tour = null; closeCard(); buildTrack(); if (minis) { minis.forEach((m) => { dispose(m.g); m.e.remove(); }); minis = null; } }
  loadRace();
  setDrivers(S.A?.code, S.B?.code); if (S.scene !== "car") enter(S.scene, true); poke(40);
}

// ------------------------------------------------------------------ labels
const pins = $("pins"); let carPins = [], tags = {}, spotPins = [];
function pin(cls, html, onClick) { const e = document.createElement("div"); e.className = "pin " + cls; e.innerHTML = html; if (onClick) e.querySelector("button").onclick = onClick; pins.appendChild(e); return e; }
for (const h of hotspots) { const e = pin("", `<button>${h.label}</button>`, () => openSpot(h.id)); e.style.setProperty("--up", h.up + "px"); carPins.push({ h, e, p: V(...h.at) }); }
tags.A = pin("tag big l", "<span></span>"); tags.B = pin("tag big r", "<span></span>");
function spots() { spotPins.forEach((s) => s.e.remove()); spotPins = S.moments.filter((m) => m.tag).map((m, i) => ({ m, e: pin(i % 2 ? "spot dn" : "spot", `<button>${esc(m.tag)}</button>`, () => { S.tour = S.moments.indexOf(m); tourStep(); }) })); }
const vp = V(0, 0, 0);
function put(e, v, show = true, dim = false) {
  vp.copy(v).project(cam); const on = show && vp.z < 1 && Math.abs(vp.x) < 1.05 && Math.abs(vp.y) < 1.05;
  e.style.display = on ? "" : "none"; if (on) { e.style.transform = `translate(${((vp.x + 1) / 2) * W}px,${((1 - vp.y) / 2) * HH}px)`; e.classList.toggle("dim", dim); }
}

// ------------------------------------------------------------------ scenes, titles, tools
const HOME = { p: V(5.6, 2.5, 5.6), t: V(0.05, 0.36, 0) };
const homeCar = () => { const k = clamp(1.5 / Math.min(cam.aspect, 1.5), 1, 2.4); return [HOME.t.clone().add(HOME.p.clone().sub(HOME.t).multiplyScalar(k)), HOME.t.clone()]; };
/** Overview camera: turn the view to the angle at which this circuit fills the free part of the screen best. */
function homeTrack() {
  const uw = clamp((W - (W > 900 ? 500 : 30)) / W, 0.3, 1), uh = clamp((HH - 330) / HH, 0.3, 1), tv = Math.tan((34 * Math.PI) / 360), tilt = 0.8; let best = null;
  for (let deg = -90; deg < 90; deg += 5) {
    const f = (deg * Math.PI) / 180, c = Math.cos(f), q = Math.sin(f); let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
    for (let i = 0; i < T.n; i += 3 * K) { const x = T.X[i] * c - T.Z[i] * q, z = T.X[i] * q + T.Z[i] * c; x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z); }
    const d = Math.max((x1 - x0) / (2 * tv * cam.aspect * uw), ((z1 - z0) * Math.sin(tilt) + T.wallH) / (2 * tv * uh)) + (z1 - z0) * 0.3;
    if (!best || d < best.d * 0.985) { const x = (x0 + x1) / 2, z = (z0 + z1) / 2; best = { d, f, t: V(x * c + z * q, 0, -x * q + z * c) }; }
  }
  const { d, f, t } = best; return [V(t.x + Math.sin(f) * Math.cos(tilt) * d, Math.sin(tilt) * d, t.z + Math.cos(f) * Math.cos(tilt) * d), t];
}
function enter(s, instant) {
  if (s === "race" && !race) s = "car"; const was = S.scene; if (was !== s && (s === "race" || was === "race")) { S.t = 0; if (was === "race") leaveRace(); setRate(s === "race" ? 10 : 1); } S.scene = s; root.dataset.scene = s; if (was !== s) { S.tour = null; closeCard(); }
  document.querySelectorAll("#tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.s === s));
  if (s !== "car" && T) {
    if (!carA) { carA = buildCar({ internals: false, shadows: false }); carB = buildCar({ internals: false, shadows: false }); trackScene.add(carA.group, carB.group); setDrivers(S.A.code, S.B.code); }
    if (s === "grid" && !minis) { mshare ??= miniShared(); minis = P.drivers.map((d, i) => { const g = buildMini(d.color, mshare); trackScene.add(g); const e = pin("tag", `<span>${esc(d.code)}</span>`); e.style.setProperty("--c", d.color); e.style.setProperty("--ink", ink(d.color)); return { d, g, e, i }; }); }
  }
  if (minis && was === "grid" && s !== "grid") minis.forEach((m) => { m.e.style.display = "none"; });
  if (s === "race") enterRace();
  setCam("orbit"); const [p, t] = s === "car" ? homeCar() : homeTrack(); flyTo(p, t, 0);
  $("tower").hidden = s !== "grid" && s !== "race"; $("feed").hidden = s !== "race"; $("tower").classList.toggle("race", s === "race"); $("hud").hidden = false; hudShell(); titles(); tools(); traces(); poke(40);
}
function titles() {
  if (!P) return; if (S.scene === "race") return raceTitle(true); const ses = P.session === "Q" ? "qualifying" : "race"; $("kick").textContent = `${P.year} ${P.circuit}, ${ses}`;
  const d = S.B.lap - S.A.lap, w = Math.abs(d).toFixed(3);
  if (S.scene === "car") { $("h1").textContent = "Inside the car"; $("sub").textContent = `Replaying ${S.A.name}'s fastest lap. Pick a part to see what it does and what the data says.`; }
  else if (S.scene === "lap") { $("h1").textContent = d === 0 ? `${S.A.code} and ${S.B.code} are level` : `${d > 0 ? S.A.code : S.B.code} is faster by ${w} s`; $("sub").textContent = `Both fastest laps, started together. Wall height is ${S.color === "gap" ? "the speed difference" : S.A.code + "'s speed"}.`; }
  else { $("h1").textContent = `${P.drivers.length} fastest laps, one start`; $("sub").textContent = `Every driver's best ${ses} lap run at the same time. Click a name to follow it.`; }
}
const seg = (name, key, opts, cur) => `<div class="seg" role="group" aria-label="${name}"><span>${name}</span>${opts.map(([v, l]) => `<button data-k="${key}" data-v="${v}" aria-pressed="${String(cur) === String(v)}">${l}</button>`).join("")}</div>`;
function legend() {
  if (S.color === "speed") return `<div class="seg leg">60<i style="background:linear-gradient(90deg,#4a2a8c,#b3286b,#f4693c,#ffe48c)"></i>330 km/h</div>`;
  const k = S.color === "pedals" ? [["#3ddc84", "Full throttle"], ["#ffc53d", "Part throttle"], ["#ff4b3e", "Braking"]] : S.color === "gear" ? GEAR.map((c, i) => ["#" + c.getHexString(), i + 1]) : [[colA, S.A.code + " faster"], [colB, S.B.code + " faster"], ["#6d6d7b", "Within 2 km/h"]];
  return `<div class="seg leg">${k.map(([c, l]) => `<em><u style="background:${c}"></u>${l}</em>`).join("")}</div>`;
}
function tools() {
  if (!P) return; let h = "";
  if (S.scene === "car") h = `<div class="seg"><button data-k="tour" aria-pressed="false">Guided tour</button></div>` + seg("Show", "sys", systems, S.sys) + seg("Wings", "aero", [[0, "Corner mode"], [1, "Straight mode"]], S.aero) + seg("Skin", "xray", [[0, "Painted"], [1, "X-ray"]], S.xray) + `<div class="seg"><span>Take apart</span><input id="ex" type="range" min="0" max="1" step="0.01" value="${S.explode}" aria-label="Take the car apart"></div>`;
  else if (S.scene === "race") h = `<div class="seg" role="group" aria-label="Jump to"><span>Jump to</span>${[["pass", "Next pass"], ["pit", "Next stop"], ["flag", "Next flag"], ["start", "Start"]].filter(([k]) => k !== "flag" || race.race.zones.length).map(([k, l]) => `<button data-k="jump" data-v="${k}">${l}</button>`).join("")}</div>` + seg("Camera", "cam", [["orbit", "Overview"], ["heli", "Helicopter"], ["chase", "Chase"]], S.cam);
  else {
    const cams = [["orbit", "Overview"], ["chase", "Chase"], ["onboard", "Onboard"], ["heli", "Helicopter"]];
    h = (S.scene === "lap" ? `<div class="seg"><button data-k="tour" aria-pressed="false">Walk me through the lap</button></div>` : "") + legend() + seg("Color", "color", [["speed", "Speed"], ["pedals", "Pedals"], ["gear", "Gear"], ["gap", "Who's faster"]].slice(0, S.scene === "grid" ? 3 : 4), S.color) + seg("Camera", "cam", cams, S.cam) + (S.scene === "lap" && S.cam !== "orbit" ? seg("Follow", "follow", [["A", S.A.code], ["B", S.B.code]], S.follow) : "");
  }
  $("tools").innerHTML = h;
}
$("tools").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return; const { k, v } = b.dataset;
  if (k === "tour") { S.tour = 0; return tourStep(); }
  if (k === "jump") return jump(v); if (k === "cam") { setCam(v); if (S.scene === "race") setRate(v === "orbit" ? 10 : 2); } else if (k === "color") { S.color = v; paintTrack(); titles(); } else if (k === "follow") S.follow = v; else if (k === "sys") { S.sys = v; S.xray = v === "power" ? 1 : 0; S.explode = 0; S.tour = null; closeCard(); const g = SYSCAM[v]; g ? flyTo(...near(g)) : flyTo(...homeCar()); } else S[k] = +v;
  tools(); poke(90);
});
$("tools").addEventListener("input", (e) => { if (e.target.id === "ex") { const k = (1 + 0.32 * +e.target.value) / (1 + 0.32 * S.explode); S.explode = +e.target.value; cam.position.sub(ctl.target).multiplyScalar(k).add(ctl.target); poke(90); } });
const SYSCAM = { aero: [V(4.6, 2.2, 5.0), V(0.05, 0.3, 0)], power: [V(-3.6, 2.4, 3.7), V(-0.85, 0.32, 0)], chassis: [V(4.4, 1.8, 4.2), V(0.45, 0.35, 0)], data: [V(2.6, 2.1, 3.4), V(-0.4, 0.55, 0)] };
const near = ([p, t]) => { const n = clamp(1.4 / Math.min(cam.aspect, 1.4), 1, 2.2); return [t.clone().add(p.clone().sub(t).multiplyScalar(n)), t.clone()]; };
function setCam(c) {
  const was = S.cam; S.cam = c; ctl.enabled = c === "orbit"; cam.fov = c === "onboard" ? 62 : c === "chase" ? 46 : 34; frameUp(); snap = true;
  if (c === "orbit" && was !== "orbit" && T) { const [p, t] = homeTrack(); cam.up.set(0, 1, 0); flyTo(p, t, 0); }
}
document.querySelectorAll("#tabs button").forEach((b) => (b.onclick = () => enter(b.dataset.s)));
$("selA").onchange = (e) => setDrivers(e.target.value, e.target.value === S.B.code ? S.A.code : S.B.code);
$("selB").onchange = (e) => setDrivers(e.target.value === S.A.code ? S.B.code : S.A.code, e.target.value);
if (!document.fullscreenEnabled) $("full").hidden = true;
$("full").onclick = () => (document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen());

// ------------------------------------------------------------------ cards and tours
function closeCard() { $("card").hidden = true; S.open = null; frameUp(); carPins.forEach((c) => c.e.classList.remove("on")); }
function openSpot(id, fromTour) {
  const h = hotspots.find((x) => x.id === id); if (!fromTour) S.tour = null; S.open = { h }; if (S.sys !== "all" && S.sys !== h.sys) S.sys = h.sys; S.xray = h.xray ? 1 : 0; S.explode = h.explode || 0; S.aero = h.aero || 0; if ((h.id === "brakes" || h.id === "light") && S.A.s.big) S.t = S.A.t[(S.A.s.big.a + S.A.s.big.b) >> 1];
  carPins.forEach((c) => c.e.classList.toggle("on", c.h === h)); tools(); card(); const n = h.near ? 1 : clamp(1.4 / Math.min(cam.aspect, 1.4), 1, 1.8), t = V(...h.look);
  flyTo(t.clone().add(V(...h.cam).sub(t).multiplyScalar(n)), t); poke(120);
}
function facts(rows) { return rows?.length ? `<div class="facts"><span class="h">This lap</span><span class="h a">${esc(S.A.code)}</span><span class="h b">${esc(S.B.code)}</span>${rows.map(([l, a, b]) => `<span>${l}</span><b>${a}</b><b>${b}</b>`).join("")}</div>` : ""; }
function card() {
  const c = $("card"), o = S.open; if (!o) return; const list = S.scene === "car" ? hotspots : S.moments; const i = S.tour;
  let title, body, rows, src = "", mid = "";
  if (o.h) { const x = o.h.info(P, S.A, S.B); title = o.h.label; body = x.text; rows = x.rows;
    if (x.specs) mid += `<h3>${P.year < 2026 ? "2026 rules and figures" : "Rules and figures"}</h3><dl>${x.specs.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join("")}</dl>`;
    if (x.trace) mid += `<h3>${x.trace[1]} over the lap</h3>${traceSvg(S.A, S.B, colA, colB, x.trace[0])}`;
    if (x.strip) { const q = stripSvg(P, S.A, S.B, colA, colB, x.strip), f = x.strip.fmt; mid += `<h3>${x.strip.label}, all drivers</h3>${q.svg}`; rows = [...(rows || []), [x.strip.label, f(S.A.s[x.strip.k]), f(S.B.s[x.strip.k])], ["Rank", q.rank(S.A), q.rank(S.B)]]; } if (o.h.src) src = `<p class="src">Source: ${o.h.src.map(([n, u]) => `<a href="${u}" target="_blank" rel="noopener">${n}</a>`).join(", ")}</p>`; }
  else { title = o.m.title; body = o.m.text; rows = o.m.rows; }
  c.innerHTML = `<div class="top"><span>${i == null ? "" : `${i + 1} of ${list.length}`}</span><button class="x" aria-label="Close">✕</button></div><h2>${esc(title)}</h2>${body.map((t) => `<p>${t}</p>`).join("")}${facts(rows)}${mid}${src}` +
    (i == null ? "" : `<div class="nx">${i ? `<button class="btn g" data-d="-1">Back</button>` : ""}<button class="btn" data-d="1">${i === list.length - 1 ? "Finish" : "Next"}</button></div>`);
  c.hidden = false; c.scrollTop = 0; frameUp();
  c.querySelector(".x").onclick = () => { S.tour = null; closeCard(); S.xray = S.explode = 0; tools(); if (S.scene === "car") flyTo(...homeCar()); poke(90); };
  c.querySelectorAll(".btn").forEach((b) => (b.onclick = () => { S.tour += +b.dataset.d; tourStep(); }));
}
function tourStep() {
  const list = S.scene === "car" ? hotspots : S.moments;
  if (S.tour >= list.length) { S.tour = null; closeCard(); S.xray = S.explode = 0; tools(); if (S.scene === "car") flyTo(...homeCar()); else { setCam("orbit"); tools(); S.playing = true; } poke(90); return; }
  if (S.scene === "car") return openSpot(list[S.tour].id, true);
  if (S.scene === "grid") enter("lap"); const m = S.moments[S.tour]; S.open = { m }; S.playing = false; S.t = S.A.t[m.i];
  if (S.cam !== "orbit") { setCam("orbit"); } tools(); card();
  const q = m.i, d = tanAt(q), p = V(px(q), 0, pz(q)), r = m.wide ? 620 : 210;
  if (m.home) flyTo(...homeTrack()); else flyTo(p.clone().add(V(-d.x * r * 0.75 + d.z * r * 0.5, r * 0.62, -d.z * r * 0.75 - d.x * r * 0.5)), p.clone().add(V(d.x * 25, 0, d.z * 25)), 1300); poke(120);
}

// ------------------------------------------------------------------ live readout, tower, timeline
let H = {}, towerEls = null;
function hudShell() {
  if (!P) return; if (S.scene === "race") return raceShell(); const one = (d, c, id) => `<div class="drv" style="--c:${c}"><div class="n"><b>${esc(d.code)}</b><span>${fmtLap(d.lap)}</span></div><div class="v"><b id="v${id}">0</b><small>km/h</small><span class="gr" id="g${id}">N</span></div><div class="mtr"><span>Throttle</span><div><i id="t${id}"></i></div><span>Brake</span><div class="bk"><i id="b${id}"></i></div></div></div>`;
  $("hud").innerHTML = one(S.A, colA, "A") + (S.scene === "lap" ? one(S.B, colB, "B") : ""); H = {}; for (const k of ["vA", "gA", "tA", "bA", "vB", "gB", "tB", "bB"]) H[k] = $(k);
  tags.A.querySelector("span").textContent = S.A.code; tags.A.style.setProperty("--c", colA); tags.A.style.setProperty("--ink", ink(colA)); tags.B.querySelector("span").textContent = S.B.code; tags.B.style.setProperty("--c", colB); tags.B.style.setProperty("--ink", ink(colB));
  towerEls = null; if (S.scene === "grid") { $("tower").innerHTML = P.drivers.map((d) => `<button class="row" data-c="${esc(d.code)}" style="--c:${d.color}"><span class="n"></span><i></i><b>${esc(d.code)}</b><span></span></button>`).join(""); towerEls = [...$("tower").children]; }
}
$("tower").addEventListener("click", (e) => { const r = e.target.closest(".row"); if (r && S.scene === "race") return follow(r.dataset.c); if (r) { setDrivers(r.dataset.c, r.dataset.c === S.B.code ? S.A.code : S.B.code); if (S.cam === "orbit") { setCam("heli"); tools(); } } });
function hud(id, d, q) { if (!H["v" + id]) return; const i = Math.round(q); H["v" + id].textContent = Math.round(at(d.v, q)); H["g" + id].textContent = d.g[i] || "N"; H["t" + id].style.transform = `scaleX(${at(d.th, q) / 100})`; H["b" + id].style.transform = `scaleX(${d.br[i] ? 1 : 0})`; }
const tl = $("tl"), tg = tl.getContext("2d"); let layer = null, delta = [];
function traces() {
  if (!P) return; const dpr = Math.min(devicePixelRatio || 1, 2), w = tl.clientWidth, h = tl.clientHeight; if (!w) return; tl.width = w * dpr; tl.height = h * dpr;
  layer = document.createElement("canvas"); layer.width = tl.width; layer.height = tl.height; const g = layer.getContext("2d"); g.scale(dpr, dpr); tl._d = dpr; if (S.scene === "race") return raceTrace(g, w); const n = S.A.v.length, x = (i) => 34 + (i / (n - 1)) * (w - 40), base = S.scene === "lap" ? 72 : 100, y = (v) => base - (v / 360) * (base - 4);
  g.font = '12px "Titillium Web"'; g.fillStyle = "#a9a9b4"; g.textBaseline = "middle"; g.strokeStyle = "#2c2c38"; g.lineWidth = 1;
  for (const v of [100, 200, 300]) { g.beginPath(); g.moveTo(34, y(v)); g.lineTo(w - 6, y(v)); g.stroke(); g.fillText(v, 4, y(v)); }
  if (S.scene === "car" || S.scene === "grid") { for (let i = 0; i < n; i++) if (S.A.br[i]) { g.fillStyle = "rgba(255,75,62,.16)"; g.fillRect(Math.round(x(i)), 2, Math.round(x(i + 1)) - Math.round(x(i)), base); } }
  const ln = (d, c, lw) => { g.strokeStyle = c; g.lineWidth = lw; g.lineJoin = "round"; g.beginPath(); d.v.forEach((v, i) => (i ? g.lineTo(x(i), y(v)) : g.moveTo(x(i), y(v)))); g.stroke(); };
  delta = S.B.t.map((t, i) => t - S.A.t[i]);                                 // > 0: A is ahead at this point of the lap
  if (S.scene === "lap") { ln(S.B, colB, 1.6); const m = Math.max(0.05, ...delta.map(Math.abs)), z = 90; g.fillStyle = "#a9a9b4"; g.fillText("Gap", 4, z);
    for (let i = 1; i < n; i++) { const d = delta[i]; g.fillStyle = d >= 0 ? colA : colB; const hh = (Math.abs(d) / m) * 12; g.fillRect(x(i - 1), d >= 0 ? z - hh : z, (w - 40) / (n - 1) + 0.6, Math.max(hh, 0.6)); } }
  ln(S.A, colA, 2.2); tl._x = x; tl._y = y; tl._d = dpr; $("tl").style.height = ""; document.querySelector(".kb").style.display = $("kb").style.display = S.scene === "lap" ? "" : "none";
}
function drawTl(qA) {
  if (!layer) return; tg.setTransform(1, 0, 0, 1, 0, 0); tg.clearRect(0, 0, tl.width, tl.height); tg.drawImage(layer, 0, 0); const d = tl._d; tg.scale(d, d); const x = tl._x(qA);
  tg.fillStyle = "#f4f4f6"; tg.fillRect(x - 0.75, 0, 1.5, 104); tg.beginPath(); tg.arc(x, tl._y(at(S.A.v, qA)), 4, 0, 7); tg.fill(); tl.setAttribute("aria-valuenow", Math.round((qA / (S.A.v.length - 1)) * 100));
}
const seek = (e) => { const r = tl.getBoundingClientRect(), f = clamp((e.clientX - r.left - 34) / (r.width - 40), 0, 1); S.t = S.scene === "race" ? f * race.race.end : at(S.A.t, f * (S.A.t.length - 1)); snap = true; poke(20); };
tl.addEventListener("pointerdown", (e) => { tl.setPointerCapture(e.pointerId); seek(e); tl.onpointermove = seek; }); tl.addEventListener("pointerup", () => (tl.onpointermove = null));
tl.addEventListener("keydown", (e) => { const k = { ArrowRight: 0.5, ArrowLeft: -0.5 }[e.key]; if (k) { S.t = clamp(S.t + k * (S.scene === "race" ? 20 : 1), 0, S.scene === "race" ? endT() : S.A.lap); snap = true; poke(20); e.preventDefault(); } });
$("play").onclick = () => { S.playing = !S.playing; if (S.playing && S.tour != null && S.scene !== "car") { S.tour = null; closeCard(); } if (S.playing && S.t >= endT()) S.t = 0; poke(); };
function setRate(r) { S.rate = r; $("rate").textContent = r + "×"; }
$("rate").onclick = () => setRate(S.scene === "race" ? { 1: 2, 2: 5, 5: 10, 10: 30, 30: 60, 60: 1 }[S.rate] || 10 : { 1: 2, 2: 4, 4: 0.25, 0.25: 0.5, 0.5: 1 }[S.rate] || 1);
const endT = () => (S.scene === "race" ? race.race.end : S.scene === "grid" ? P.drivers.at(-1).lap : S.scene === "lap" ? Math.max(S.A.lap, S.B.lap) : S.A.lap);

// ------------------------------------------------------------------ frame
/** Shift the picture so the subject sits in the free space above the timeline and beside an open card. */
function frameUp() { root.classList.toggle("open", !!S.open); cam.clearViewOffset(); const phone = W <= 720; cam.setViewOffset(W, HH, S.open && W > 900 ? -150 : 0, (S.cam !== "orbit" ? 110 : S.scene === "car" ? 26 : 62) + (phone ? (S.open ? 110 : 40) : 0), W, HH); cam.updateProjectionMatrix(); }
let W = 1, HH = 1, snap = true, hold = 0, sm = { aero: 0, xray: 0, explode: 0, wall: 1 }, dirS = V(1, 0, 0);
function size() { const w = root.clientWidth, h = root.clientHeight; if (!w || !h) return; W = w; HH = h;   // Streamlit opens the frame at zero height
  R.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); R.setSize(W, HH, false); cam.aspect = W / HH; frameUp(); traces(); if (hero0) fitName(); if ((S.scene === "car" || T) && S.tour == null && !S.open && S.cam === "orbit") { const [p, t] = S.scene === "car" ? homeCar() : homeTrack(); flyTo(p, t, 0); } poke(20); }
function wheelsTurn(c, v, dt) { for (const w of c.wheels) w.spin.rotation.z -= (v / 3.6 / w.rad) * dt * 0.35; }           // slowed so the eye can follow it
function brakes(c, on, dt) { c.discEdge.emissiveIntensity = c.discMat.emissiveIntensity = mix(c.discMat.emissiveIntensity, on ? 1.15 : 0, 1 - Math.exp(-dt * (on ? 5 : 1.4))); }
function frame(dt) {
  if (!P) return; const e = endT();
  if (S.playing) { S.t += dt * S.rate; if (S.t >= e && S.scene === "race") { S.t = e; S.playing = false; } else if (S.t >= e) { S.t = e; hold += dt; if (hold > 2.2) { hold = 0; S.t = 0; snap = true; } } else hold = 0; }
  const moving = S.playing && S.t < e, sdt = moving ? dt * S.rate : 0, qA = idx(S.A, S.t), qB = idx(S.B, S.t), vA = at(S.A.v, qA);
  let busy = moving || S.playing;
  for (const k of ["aero", "xray", "explode"]) { const d = S[k] - sm[k]; if (Math.abs(d) > 0.002) { sm[k] += d * (1 - Math.exp(-dt * 6)); busy = true; } else sm[k] = S[k]; }
  if (fly) { fly.k = Math.min(1, fly.k + (dt * 1000) / fly.ms); const u = fly.k < 0.5 ? 4 * fly.k ** 3 : 1 - (-2 * fly.k + 2) ** 3 / 2; cam.position.lerpVectors(fly.p0, fly.p1, u); ctl.target.lerpVectors(fly.t0, fly.t1, u); if (fly.k >= 1) fly = null; busy = true; }
  heroCam(dt); if (busy) poke(3); if (dirty-- <= 0) { dirty = 0; if (S.cam === "orbit") ctl.update(); return; }
  if (S.scene === "race") return raceFrame(dt, sdt);
  const carView = S.scene === "car";
  if (carView) {
    wheelsTurn(hero, vA, sdt); brakes(hero, S.A.br[Math.round(qA)], dt); hero.lightMat.emissiveIntensity = S.A.br[Math.round(qA)] ? 1.3 : 0.35; hero.setDash(vA, S.A.g[Math.round(qA)], at(S.A.rpm, qA)); if (hero.fire) hero.fire.emissiveIntensity = mix(hero.fire.emissiveIntensity, (at(S.A.th, qA) / 100) * 0.55, 1 - Math.exp(-dt * 2)); hero.setAero(sm.aero); hero.setXray(sm.xray); hero.setExplode(sm.explode * 0.8); hero.group.position.y = sm.explode * 0.36;
    if (hero.glow) hero.glow.emissiveIntensity = 0.15 + (at(S.A.th, qA) / 100) * 0.9; roadX += (vA / 3.6) * sdt * 0.35; layRoad(); road.visible = sm.explode < 0.05; hero.parts.driver.g.visible = !S.open?.h?.near; hero.parts.internals.g.visible = sm.xray > 0.02 || sm.explode > 0.02;
  } else if (T) {
    const d = cam.position.distanceTo(ctl.target), k = S.cam === "orbit" ? clamp(d / 62, 1, 26) : S.cam === "heli" ? 1.7 : 1, lap = S.scene === "lap", off = lap ? 1.7 * Math.max(1, k * 0.62) : 0;
    carA.group.visible = true; carB.group.visible = lap; place(carA.group, qA, lap ? -off : 0, k); place(carB.group, qB, off, k); wheelsTurn(carA, vA, sdt); wheelsTurn(carB, at(S.B.v, qB), sdt); brakes(carA, S.A.br[Math.round(qA)], dt); brakes(carB, S.B.br[Math.round(qB)], dt); carA.lightMat.emissiveIntensity = S.A.br[Math.round(qA)] ? 1.3 : 0.3; carB.lightMat.emissiveIntensity = S.B.br[Math.round(qB)] ? 1.3 : 0.3;
    if (S.cam === "onboard") { const f = lap && S.follow === "B", d = f ? S.B : S.A, q = f ? qB : qA; (f ? carB : carA).setDash(at(d.v, q), d.g[Math.round(q)], at(d.rpm, q)); }
    carA.parts.tcam.g.visible = !(S.cam === "onboard" && (!lap || S.follow === "A")); carB.parts.tcam.g.visible = !(S.cam === "onboard" && S.follow === "B");
    if (minis) minis.forEach((m) => { m.g.visible = !lap && m.d !== S.A; if (!lap) { m.q = idx(m.d, S.t); place(m.g, m.q, ((m.i % 3) - 1) * 2.1 * Math.max(1, k * 0.5), k * 0.9); } });
    const wt = S.cam === "orbit" ? (d < 700 ? 14 : T.wallH) : S.cam === "heli" ? 26 : 5; sm.wall = snap ? wt : mix(sm.wall, wt, 1 - Math.exp(-dt * 5)); T.wall.visible = true; T.wall.scale.y = sm.wall; T.wide.visible = S.cam === "orbit" && d > 480; T.line.visible = !T.wide.visible;
    if (S.cam !== "orbit") {
      const q = lap && S.follow === "B" ? qB : qA, o = lap ? (S.follow === "B" ? off : -off) : 0, dir = tanAt(q), p = V(px(q) - dir.z * o, 0, pz(q) + dir.x * o);
      const ahead = tanAt(Math.min(q + 2.2, S.A.t.length - 1.001)); snap ? dirS.copy(ahead) : dirS.lerp(ahead, 1 - Math.exp(-dt * 4.5 * Math.max(1, S.rate))).normalize();
      if (S.cam === "chase") { cam.position.set(p.x - dirS.x * 8.2, 2.7, p.z - dirS.z * 8.2); ctl.target.set(p.x + dirS.x * 7, 0.9, p.z + dirS.z * 7); }
      else if (S.cam === "onboard") { cam.position.set(p.x - dir.x * 0.62, 1.2, p.z - dir.z * 0.62); ctl.target.set(p.x + dirS.x * 14, 0.55, p.z + dirS.z * 14); }
      else { cam.position.set(p.x - dirS.x * 62, 58, p.z - dirS.z * 62); ctl.target.set(p.x + dirS.x * 14, 0, p.z + dirS.z * 14); }
      cam.lookAt(ctl.target);
    }
  }
  const dist = cam.position.distanceTo(ctl.target); cam.near = carView && S.open?.h?.near ? 0.03 : carView || S.cam === "onboard" || S.cam === "chase" ? 0.08 : Math.max(0.5, dist / 60); cam.far = carView ? 60 : Math.max(5000, dist * 5); cam.updateProjectionMatrix();
  if (S.cam === "orbit") ctl.update(); cam.updateMatrixWorld(); snap = false;
  // labels
  const wide = W > 720; for (const c of carPins) { const part = hero.parts[c.h.part], o = part ? part.g.position : null, w = o ? c.p.clone().add(o).add(hero.group.position) : c.p; put(c.e, w, carView && (S.open ? c.h === S.open.h : S.sys === "all" ? !!c.h.main : c.h.sys === S.sys) && (wide || !S.open), !S.open && c.h.side && Math.sign(cam.position.z) !== c.h.side && Math.abs(cam.position.z) > 1); }
  const lap = S.scene === "lap", up = S.cam === "orbit" ? clamp(dist / 62, 1, 26) * 1.5 : 1.35, tagOn = S.cam !== "onboard";
  put(tags.A, V(carA?.group.position.x || 0, up, carA?.group.position.z || 0), !carView && !!carA && tagOn); put(tags.B, V(carB?.group.position.x || 0, up, carB?.group.position.z || 0), lap && !!carB && tagOn);
  for (const s of spotPins) put(s.e, T ? V(px(s.m.i), 0, pz(s.m.i)) : vp, lap && S.cam === "orbit" && S.tour == null);
  if (S.scene === "grid" && minis) { minis.forEach((m) => put(m.e, V(m.g.position.x, up, m.g.position.z), m.d !== S.A && (S.cam !== "orbit" || m.i < 3))); tower(); }
  // readouts
  hud("A", S.A, qA); if (lap) hud("B", S.B, qB); $("clock").textContent = fmtLap(S.t); $("play").textContent = S.playing ? "❚❚" : "►";
  const n = S.A.t.length - 1; if (lap) { const g = at(delta, qA); $("gap").textContent = Math.abs(g) < 0.005 ? "Level" : `${g > 0 ? S.A.code : S.B.code} ahead by ${Math.abs(g).toFixed(2)} s`; } else $("gap").textContent = `${Math.round((qA / n) * (P.length || 0)).toLocaleString("en-US")} m`;
  if (carView && S.open) { const l = $("card").querySelector(".ph"); if (l) l.setAttribute("transform", `translate(${(qA / n) * 280} 0)`); }
  drawTl(qA); R.render(carView ? carScene : trackScene, cam);
}
// ------------------------------------------------------------------ the race: everyone, every lap
let race = null, rcars = null, rEls = null, rT = 0, flagNow, feedKey = "", seen = -1, lastOrder = null;
const FLAG = { sc: ["Safety car", "#ffc400"], vsc: ["Virtual safety car", "#ffc400"], red: ["Red flag", "#ff2d20"] };
function loadRace() {
  const btn = document.querySelector('#tabs [data-s="race"]'); btn.hidden = !P.race; if (rcars) { rcars.forEach((c) => { dispose(c.g); c.e.remove(); }); rcars = null; }
  race = P.race ? makeRace(P.race, P.drivers[0].t, P.lines, P.length || 5000) : null; if (race && !race.D.some((d) => d.code === S.F)) S.F = race.D[0].code;
}
function enterRace() {
  mshare ??= miniShared();
  rcars ??= race.D.map((d, i) => { const g = buildMini(d.color, mshare); trackScene.add(g); const e = pin("tag", `<span>${esc(d.code)}</span>`); e.style.setProperty("--c", d.color); e.style.setProperty("--ink", ink(d.color)); return { d, g, e, i, off: 0 }; });
  minis?.forEach((m) => { m.g.visible = false; m.e.style.display = "none"; }); carB.group.visible = false; for (const e of [...carPins, ...spotPins, { e: tags.B }]) e.e.style.display = "none";
  flagNow = undefined; feedKey = ""; seen = -1; dress();
}
function leaveRace() { rcars?.forEach((c) => { c.g.visible = false; c.e.style.display = "none"; }); setDrivers(S.A.code, S.B.code); root.style.removeProperty("--flag"); root.classList.remove("flagged"); }
/** The followed driver gets the detailed car. */
function dress() { const d = race.D.find((x) => x.code === S.F); carA.setLivery(d.color, d.code, d.num); tags.A.querySelector("span").textContent = d.code; tags.A.style.setProperty("--c", d.color); tags.A.style.setProperty("--ink", ink(d.color)); }
function follow(code, quiet) { S.F = code; dress(); hudShell(); traces(); snap = true; if (S.cam === "orbit" && !quiet) { setCam("heli"); setRate(2); tools(); } poke(30); }
function jump(k) {
  const now = S.t + 0.5, E = race.race.events, hit = { pass: (e) => e.k === "pass", pit: (e) => e.k === "pit", flag: (e) => e.k in FLAG }[k]; if (k === "start") S.t = 0;
  else { const lead = k === "flag" ? 3 : 6, e = E.find((x) => hit(x) && x.t - lead > now) || E.find(hit); if (!e) return; S.t = Math.max(0, e.t - lead); if (e.who) { S.F = e.who; dress(); hudShell(); traces(); if (S.cam === "orbit") setCam("heli"); setRate(1); } }
  S.playing = true; snap = true; feedKey = ""; tools(); poke(60);
}
function raceShell() {
  const d = race.D.find((x) => x.code === S.F);
  $("hud").innerHTML = `<div class="drv" style="--c:${d.color}"><div class="n"><b>${esc(d.name)}</b></div><div class="v"><b id="rp">P1</b><span class="gr" id="rl"></span></div><dl id="rd"></dl></div>`;
  $("tower").innerHTML = race.D.map((x) => `<button class="row" data-c="${esc(x.code)}" style="--c:${x.color}"><span class="n"></span><i></i><b>${esc(x.code)}</b><span></span><u></u></button>`).join(""); rEls = [...$("tower").children]; rT = 0; $("tower").classList.add("still");
}
let titleKey = "";
function raceTitle(force) {
  const o = lastOrder?.[0], over = S.t >= race.race.end, lap = clamp(Math.floor(o?.g ?? 0) + 1, 1, race.race.laps), z = race.zone(S.t), k = `${lap}${over}${z}`; if (!force && k === titleKey) return; titleKey = k;
  $("kick").textContent = `${P.year} ${P.circuit}, race`; $("h1").textContent = over ? `${race.D[0].name.split(" ").slice(1).join(" ") || race.D[0].code} wins` : `Lap ${lap} of ${race.race.laps}`;
  $("sub").textContent = over ? "The official result, including penalties." : z ? FLAG[z][0] + (z === "red" ? ". The replay skips the wait." : "") : "Click a driver to follow that car, or jump to the next pass.";
}
const gapText = (o, lead, t) => { const g = race.gap(o, lead, t); if (g === null) { const l = Math.max(1, o.done && lead.done ? lead.d.laps - o.d.laps : Math.floor(lead.g - o.g)); return `+${l} lap${l > 1 ? "s" : ""}`; } return "+" + g.toFixed(1); };
function raceReadout(O) {
  if (performance.now() - rT < 160) return; rT = performance.now(); const t = S.t, h = rEls[0].offsetHeight, lead = O[0], over = t >= race.race.end;
  $("tower").style.setProperty("--n", O.length);
  O.forEach((o, k) => { const e = rEls[o.i], c = e.children, y = race.tyre(o.d, o.g); e.style.transform = `translateY(${k * h}px)`; c[0].textContent = o.out ? "" : k + 1; e.classList.toggle("me", o.d.code === S.F); e.classList.toggle("off", o.out); e.classList.toggle("inpit", !!o.pit);
    c[3].textContent = o.out ? "Out" : o.pit ? "Pit" : k === 0 ? (over ? "Winner" : "Leader") : gapText(o, lead, t); c[4].style.background = y.k ? TYRES[y.k][1] : "transparent"; c[4].title = y.k ? TYRES[y.k][0] : ""; });
  if ($("tower").classList.contains("still")) requestAnimationFrame(() => requestAnimationFrame(() => $("tower").classList.remove("still")));
  const k = O.findIndex((o) => o.d.code === S.F), me = O[k], y = race.tyre(me.d, me.g), lap = Math.floor(Math.max(me.g, 0)), last = lap ? me.d.t[3 * lap] - me.d.t[3 * lap - 3] : 0, near = (o, a, b) => (!o || o.out || me.out ? "–" : `${o.d.code} ${gapText(b, a, t).slice(1)}${/lap/.test(gapText(b, a, t)) ? "" : " s"}`);
  $("rp").textContent = me.out ? "Out" : "P" + (k + 1); const g = me.d.grid, up = g ? g - (k + 1) : 0; $("rl").textContent = me.out || !g || !up ? "" : (up > 0 ? "▲" : "▼") + Math.abs(up);
  $("rd").innerHTML = [["Car ahead", near(O[k - 1], O[k - 1], me)], ["Car behind", near(O[k + 1], me, O[k + 1])], ["Tire", y.k ? `${TYRES[y.k][0]}, ${y.age} lap${y.age === 1 ? "" : "s"}` : "–"], ["Stops", me.d.pits.filter((p) => p.b <= t).length], ["Last lap", last > 0 ? fmtLap(last).slice(0, -2) : "–"], ["Started", g ? "P" + g : "Pit lane"]].map(([a, b]) => `<dt>${a}</dt><dd>${esc(b)}</dd>`).join("");
  // what just happened, newest first
  const E = race.race.events, i = E.findLastIndex((e) => e.t <= t), key = i + S.F; if (key !== feedKey) { feedKey = key;
    $("feed").innerHTML = E.slice(Math.max(0, i - 4), i + 1).reverse().map((e, j) => `<li class="${e.k}${j === 0 && i > seen ? " new" : ""}"><span>${lapAt(e.t)}</span>${esc(e.text)}</li>`).join(""); if (i === seen + 1 && E[i].who) { const r = rEls[race.D.findIndex((d) => d.code === E[i].who)]; r?.animate([{ background: "var(--c)" }, { background: "transparent" }], 1400); } seen = i; }
}
const lapAt = (t) => { const a = race.D[0].t; let l = 1; while (3 * l < a.length && a[3 * l] <= t) l++; return "L" + Math.min(l, race.race.laps); };
function flag(z) {
  if (z === flagNow) return; flagNow = z; const c = new THREE.Color(z ? FLAG[z][1] : "#8d8d9c"), a = T.line.geometry.attributes.color; for (let i = 0; i < a.count; i++) a.setXYZ(i, c.r, c.g, c.b); a.needsUpdate = true;
  root.classList.toggle("flagged", !!z); if (z) root.style.setProperty("--flag", FLAG[z][1]);
}
function raceFrame(dt, sdt) {
  const O = race.order(S.t), N = P.x.length - 1, d = cam.position.distanceTo(ctl.target), k = S.cam === "orbit" ? clamp(d / 62, 1, 26) : S.cam === "heli" ? 1.7 : 1, met = P.length || 5000; lastOrder = O; T.wall.visible = false; T.wide.visible = S.cam === "orbit" && d > 480; T.line.visible = !T.wide.visible;
  flag(race.zone(S.t)); let mine = null; const rank = new Map(O.map((o, i) => [o.i, i]));
  const frac = (g) => ((g % 1) + 1) % 1 * N;
  // lanes: a car close behind another moves over, so cars side by side never sit inside each other (the data has no lateral position)
  const near = (8 * Math.max(1, k * 0.8)) / met, live = O.filter((o) => !o.done && !o.pit).map((o) => ({ o, f: ((o.g % 1) + 1) % 1 })).sort((a, b) => b.f - a.f); let before = null; const lane = new Map();
  for (const x of live) { let l = 0; if (before && before.f - x.f < near) l = { 0: 1, 1: -1, "-1": 0 }[before.l]; if (before && l === 0 && before.f - x.f < near && before.p && before.p.l === 0) l = 1; const cur = { f: x.f, l, p: before }; if (before) before.p = null; lane.set(x.o.i, l); before = cur; }
  for (const c of rcars) {
    const o = O[rank.get(c.i)], me = c.d.code === S.F; if (o.done) { o.q = frac(o.g + Math.min(S.t - c.d.end, 25) * 0.004 * (o.d.out ? 0 : 1)); } else o.q = frac(o.g);
    const gone = o.done && S.t - c.d.end > (o.d.out ? 6 : 25), want = o.pit ? 9 : (lane.get(c.i) || 0) * 2.9; c.off = snap ? want : mix(c.off, want, 1 - Math.exp(-dt * 6)); c.show = !gone; c.g.visible = !me && !gone; if (!me) place(c.g, o.q, c.off * Math.max(1, k * 0.5), k * 0.9); else mine = { o, c };
  }
  const { o, c } = mine, q = o.q, v = o.done || o.pit ? 0 : ((race.where(o.d, S.t + 0.2).g - o.g) * met) / 0.2, off = c.off * Math.max(1, k * 0.5), ty = race.tyre(o.d, o.g).k;
  carA.group.visible = c.show || S.cam !== "orbit"; place(carA.group, q, off, k); wheelsTurn(carA, clamp(v * 3.6, 0, 360), sdt); if (ty && ty !== carA.ty) { carA.setTyre({ S: "SOFT", M: "MEDIUM", H: "HARD", I: "INTERMEDIATE", W: "WET" }[ty]); carA.ty = ty; } carA.lightMat.emissiveIntensity = flagNow ? 1.3 : 0.3; carA.parts.tcam.g.visible = true;
  if (S.cam !== "orbit") {
    const dir = tanAt(q), p = V(px(q) - dir.z * off, 0, pz(q) + dir.x * off), ahead = tanAt(Math.min(q + 2.2, N - 0.001)); snap ? dirS.copy(ahead) : dirS.lerp(ahead, 1 - Math.exp(-dt * 4.5 * Math.max(1, S.rate))).normalize();
    if (S.cam === "chase") { cam.position.set(p.x - dirS.x * 8.2, 2.7, p.z - dirS.z * 8.2); ctl.target.set(p.x + dirS.x * 7, 0.9, p.z + dirS.z * 7); } else { cam.position.set(p.x - dirS.x * 74, 66, p.z - dirS.z * 74); ctl.target.set(p.x + dirS.x * 14, 0, p.z + dirS.z * 14); }
    cam.lookAt(ctl.target);
  }
  const dist = cam.position.distanceTo(ctl.target); cam.near = S.cam === "chase" ? 0.08 : Math.max(0.5, dist / 60); cam.far = Math.max(5000, dist * 5); cam.updateProjectionMatrix(); if (S.cam === "orbit") ctl.update(); cam.updateMatrixWorld(); snap = false;
  const up = S.cam === "orbit" ? clamp(dist / 62, 1, 26) * 1.5 : 1.35;
  for (const x of rcars) put(x.e, V(x.g.position.x, up, x.g.position.z), x.show && x.d.code !== S.F && (S.cam === "orbit" ? rank.get(x.i) < 3 : x.g.position.distanceTo(cam.position) < 260));
  put(tags.A, V(carA.group.position.x, up * (S.cam === "orbit" ? 1.5 : 1.75), carA.group.position.z), carA.group.visible);
  raceTitle(); raceReadout(O); $("play").textContent = S.playing ? "❚❚" : "►"; const s = Math.floor(S.t); $("clock").textContent = `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`; $("gap").textContent = "";
  drawRaceTl(); R.render(trackScene, cam);
}
/** Everyone's position over the race, with flags as bands. Doubles as the time slider. */
function raceTrace(g, w) {
  const E = race.race.end, m = race.D.length, x = (t) => 34 + (t / E) * (w - 40), y = (p) => 5 + ((p - 1) / Math.max(m - 1, 1)) * 92; g.font = '12px "Titillium Web"'; g.textBaseline = "middle";
  for (const z of race.race.zones) { g.fillStyle = z.k === "red" ? "rgba(255,45,32,.4)" : "rgba(255,196,0,.2)"; g.fillRect(x(z.a), 0, Math.max(x(z.b) - x(z.a), 2), 102); }
  g.fillStyle = "#a9a9b4"; for (const p of [1, 10, 20]) if (p <= m) g.fillText("P" + p, 4, clamp(y(p), 8, 95));
  const line = (d, c, lw, a) => { g.strokeStyle = c; g.lineWidth = lw; g.globalAlpha = a; g.lineJoin = "round"; g.beginPath(); for (let l = 0; 3 * l < d.t.length; l++) { const p = race.rows[l]?.get(d.code); if (p) l ? g.lineTo(x(d.t[3 * l]), y(p)) : g.moveTo(x(0), y(p)); } g.stroke(); g.globalAlpha = 1; };
  const me = race.D.find((d) => d.code === S.F); for (const d of race.D) if (d !== me) line(d, d.color, 1.1, 0.5); line(me, "#15151e", 5.5, 1); line(me, me.color, 2.8, 1);
  for (const p of me.pits) { const at = race.rows[p.lap]?.get(me.code); if (at) { g.fillStyle = "#15151e"; g.strokeStyle = me.color; g.lineWidth = 2; g.beginPath(); g.arc(x(me.t[3 * p.lap]), y(at), 4, 0, 7); g.fill(); g.stroke(); } }
  tl._x = x; document.querySelector(".kb").style.display = $("kb").style.display = "none"; $("ka").textContent = `${me.code}, circles are pit stops`; root.style.setProperty("--a", me.color);
}
function drawRaceTl() { if (!layer) return; tg.setTransform(1, 0, 0, 1, 0, 0); tg.clearRect(0, 0, tl.width, tl.height); tg.drawImage(layer, 0, 0); tg.scale(tl._d, tl._d); tg.fillStyle = "#f4f4f6"; tg.fillRect(tl._x(S.t) - 0.75, 0, 1.5, 104); tl.setAttribute("aria-valuenow", Math.round((S.t / race.race.end) * 100)); }
let towerT = 0;
function tower() {
  if (!towerEls || performance.now() - towerT < 120) return; towerT = performance.now(); const n = S.A.t.length - 1;
  const o = P.drivers.map((d, i) => { const q = idx(d, S.t); return { d, i, q, done: S.t >= d.lap }; }).sort((a, b) => (a.done && b.done ? a.d.lap - b.d.lap : b.q - a.q || a.i - b.i)), L = o[0];
  o.forEach((r, k) => { const e = towerEls[r.i]; e.style.order = k; const c = e.children; c[0].textContent = k + 1; e.classList.toggle("me", r.d === S.A); c[3].textContent = k === 0 ? (L.done ? fmtLap(L.d.lap) : "Leader") : "+" + Math.max(0, r.done ? r.d.lap - L.d.lap : S.t - at(L.d.t, Math.min(r.q, n))).toFixed(L.done && r.done ? 3 : 2); });
}
// ------------------------------------------------------------------ landing hero
let hero0 = null, spinT = 0;
function heroMode(h) {
  hero0 = h; root.dataset.mode = "hero"; $("hero").hidden = $("herofg").hidden = false; $("hbig").textContent = h.name; $("hline").textContent = h.line; root.style.setProperty("--hink", ink(colA));
  if (h.next) { const d = Math.ceil((new Date(h.next.date + "T00:00:00") - Date.now()) / 864e5); $("hnext").textContent = d > 1 ? `Next race in ${d} days: ${h.next.name}` : d === 1 ? `Racing tomorrow: ${h.next.name}` : `Race day: ${h.next.name}`; } else $("hnext").textContent = "";
  ctl.enableZoom = ctl.enablePan = false; R.domElement.style.touchAction = "pan-y"; S.scene = "car"; fitName(); poke(60);
}
function fitName() { const b = $("hbig"); b.style.fontSize = "200px"; const k = (W * 0.985) / b.scrollWidth; b.style.fontSize = Math.min(200 * k, HH * 0.66) + "px"; }
$("hgo").onclick = () => post("streamlit:setComponentValue", { value: Date.now(), dataType: "json" });
function heroCam(dt) {                                         // a slow arc around the car; dragging takes over
  if (!hero0 || S.grab) return; spinT += dt; const a = 0.62 + Math.sin(spinT * 0.16) * 0.42, r = 7.0 * clamp(1.9 / cam.aspect, 0.95, 2.1), t = V(0.1, 0.92, 0);
  ctl.target.copy(t); cam.position.set(t.x + Math.cos(a) * r, 1.75 + Math.sin(spinT * 0.11) * 0.35, t.z + Math.sin(a) * r);
}
let last = 0; let loop = function (now) { requestAnimationFrame(loop); const dt = Math.min((now - last) / 1000, 0.1); last = now; frame(dt); };

// ------------------------------------------------------------------ Streamlit bridge (component protocol v1)
/** The view as short, stable words for the address. The moment on the lap is included only while paused. */
let stateN = 0, sentKey = "", seenKey = "";
function viewState() {
  const o = { n: stateN, show: S.scene, a: S.A.code, b: S.B.code };
  if (S.scene === "race") { o.a = S.F; delete o.b; if (S.cam !== "orbit") o.camera = S.cam; if (!S.playing && S.t > 0) o.t = S.t.toFixed(1); return o; }
  if (S.scene === "car") { if (S.open?.h) o.part = S.open.h.id; else { if (S.sys !== "all") o.system = S.sys; if (S.xray && S.sys !== "power") o.skin = "xray"; } }
  else { if (S.cam !== "orbit") o.camera = S.cam; if (S.color !== "speed") o.color = S.color; if (S.scene === "lap" && S.cam !== "orbit" && S.follow === "B") o.follow = "b"; }
  if (!S.playing && S.t > 0) o.t = S.t.toFixed(2);
  return o;
}
function applyState(q) {
  const has = (c) => P.drivers.some((d) => d.code === c); setDrivers(has(q.a) ? q.a : S.A.code, has(q.b) ? q.b : S.B.code);
  S.color = ["speed", "pedals", "gear", "gap"].includes(q.color) ? q.color : "speed"; paintTrack(); flagNow = undefined; S.follow = q.follow === "b" ? "B" : "A"; S.sys = "all"; S.xray = 0; S.explode = 0;
  enter(["car", "lap", "grid", "race"].includes(q.show) ? q.show : "car", true); if (S.scene === "race" && race.D.some((d) => d.code === q.a)) follow(q.a, true);
  if (S.scene === "car") { if (hotspots.some((h) => h.id === q.part)) openSpot(q.part); else { if (systems.some(([k]) => k === q.system)) { S.sys = q.system; S.xray = q.system === "power" ? 1 : 0; if (SYSCAM[S.sys]) flyTo(...near(SYSCAM[S.sys]), 0); } if (q.skin === "xray") S.xray = 1; } }
  else if (["chase", "onboard", "heli"].includes(q.camera) && !(S.scene === "race" && q.camera === "onboard")) { setCam(q.camera); if (S.scene === "race") setRate(2); }
  const t = parseFloat(q.t); if (t > 0) { S.t = Math.min(t, endT()); S.playing = false; snap = true; }
  titles(); tools(); poke(120);
}
setInterval(() => { if (!P || hero0 || !stateN) return; const k = JSON.stringify(viewState()); if (k === seenKey && k !== sentKey) { sentKey = k; post("streamlit:setComponentValue", { value: JSON.parse(k), dataType: "json" }); } seenKey = k; }, 350);
function post(type, d = {}) { parent.postMessage({ isStreamlitMessage: true, type, ...d }, "*"); }
addEventListener("message", (e) => { if (e.source !== parent || e.data?.type !== "streamlit:render") return; const a = e.data.args || {}; if (a.mode === "hero") S.cam = "orbit"; if (a.data && (!P || P.id !== a.data.id || P.stamp !== a.data.stamp)) load(a.data); if (a.mode === "hero" && a.hero) heroMode(a.hero); if (a.state && P && a.state.n !== stateN) { stateN = a.state.n; applyState(a.state); } post("streamlit:setFrameHeight", { height: a.height || 780 }); });
new ResizeObserver(size).observe(root); addEventListener("visibilitychange", () => poke(10)); Promise.all([...["600", "800"].map((w) => document.fonts.load(`${w} 40px "Saira Extra Condensed"`)), document.fonts.load('12px "Titillium Web"')]).then(() => { if (P) { setDrivers(S.A.code, S.B.code); } });
window.__lab = { follow, jump, setRate, get race() { return race; }, viewState, applyState, frameUp, heroMode, spin: (t) => { spinT = t; }, S, load, enter, openSpot, frame, setCam: (c) => { setCam(c); tools(); }, setDrivers, tour: (i) => { S.tour = i; tourStep(); }, stop: () => { loop = () => {}; }, cam, ctl, hero, R, poke, moments: () => S.moments, tools, paintTrack };
size(); enter("car", true); if (!window.__noloop) requestAnimationFrame(loop); post("streamlit:componentReady", { apiVersion: 1 });
