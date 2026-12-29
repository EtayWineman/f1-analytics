// A generic 2026-proportioned Grand Prix car, built entirely from code (no model files, no real team's design).
// Units are metres. +x is forward, +y is up, +z is the car's right-hand side.
import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

const V = (x, y, z) => new THREE.Vector3(x, y, z);
export const TYRE = { SOFT: "#ff3333", MEDIUM: "#ffd12e", HARD: "#f0f0f0", INTERMEDIATE: "#39b54a", WET: "#00aeef" };

// ---------------------------------------------------------------- geometry helpers
function spline(rows, key, t) {                       // Catmull-Rom through the section parameters
  const n = rows.length - 1, f = Math.min(Math.max(t, 0), 1) * n, i = Math.min(Math.floor(f), n - 1), u = f - i;
  const g = (k) => rows[Math.min(Math.max(k, 0), n)][key] ?? 0;
  const [a, b, c, d] = [g(i - 1), g(i), g(i + 1), g(i + 2)];
  return 0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u * u * u);
}

/** Loft super-elliptic cross-sections along x. Section: x, y, z (centre), w, h (half sizes), e (2 = ellipse, higher = boxier), u (undercut 0..1). */
function loft(rows, { rings = 48, seg = 44, caps = true } = {}) {
  const pos = [], uv = [], idx = [], sgn = Math.sign;
  for (let i = 0; i <= rings; i++) {
    const t = i / rings, s = {};
    for (const k of ["x", "y", "z", "w", "h", "e", "u"]) s[k] = spline(rows, k, t);
    const e = 2 / Math.max(s.e || 2.6, 1.6);
    for (let j = 0; j < seg; j++) {
      const a = (j / seg) * Math.PI * 2, c = Math.cos(a), n = Math.sin(a);
      const py = sgn(n) * Math.abs(n) ** e, pz = sgn(c) * Math.abs(c) ** e * (1 - (s.u || 0) * Math.max(0, -py));
      const X = s.x, Y = s.y + py * Math.max(s.h, 0.002), Z = (s.z || 0) + pz * Math.max(s.w, 0.002);
      pos.push(X, Y, Z); uv.push((X + 2.75) / 5.5, Y / 1.1);
    }
  }
  for (let i = 0; i < rings; i++) for (let j = 0; j < seg; j++) {
    const a = i * seg + j, b = i * seg + (j + 1) % seg, c = a + seg, d = b + seg;
    idx.push(a, b, c, b, d, c);
  }
  if (caps) for (const i of [0, rings]) {
    const k = pos.length / 3, s = i * seg; let y = 0, z = 0;
    for (let j = 0; j < seg; j++) { y += pos[(s + j) * 3 + 1] / seg; z += pos[(s + j) * 3 + 2] / seg; }
    pos.push(pos[s * 3], y, z); uv.push((pos[s * 3] + 2.75) / 5.5, y / 1.1);
    for (let j = 0; j < seg; j++) i ? idx.push(k, s + j, s + (j + 1) % seg) : idx.push(k, s + (j + 1) % seg, s + j);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}

/** A wing: a cambered aerofoil swept across span stations {z, x (leading edge), y, c (chord), a (angle in radians)}. */
function wing(st, { thick = 0.1, camber = 0.09, spans = 40 } = {}) {
  const prof = [], n = 12;
  const cam = (t) => -camber * 4 * t * (1 - t), th = (t) => thick * (1.48 * Math.sqrt(t) - 0.63 * t - 1.76 * t * t + 1.42 * t ** 3 - 0.51 * t ** 4);
  for (let i = 0; i <= n; i++) { const t = (1 - Math.cos((i / n) * Math.PI)) / 2; prof.push([t, cam(t) + th(t)]); }
  for (let i = n - 1; i > 0; i--) { const t = (1 - Math.cos((i / n) * Math.PI)) / 2; prof.push([t, cam(t) - th(t)]); }
  const m = prof.length, pos = [], uv = [], idx = [];
  for (let i = 0; i <= spans; i++) {
    const t = i / spans, s = {}; for (const k of ["z", "x", "y", "c", "a"]) s[k] = spline(st, k, t);
    for (const [px, py] of prof) {
      const ca = Math.cos(s.a), sa = Math.sin(s.a);
      const X = s.x - (px * ca - py * -sa) * s.c, Y = s.y + (px * sa + py * ca) * s.c;
      pos.push(X, Y, s.z); uv.push((s.z + 1) / 2, px);
    }
  }
  for (let i = 0; i < spans; i++) for (let j = 0; j < m; j++) {
    const a = i * m + j, b = i * m + (j + 1) % m; idx.push(a, a + m, b, b, a + m, b + m);
  }
  for (const i of [0, spans]) for (let j = 1; j < m - 1; j++) { const s = i * m; i ? idx.push(s, s + j, s + j + 1) : idx.push(s, s + j + 1, s + j); }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}

/** Flat plate from an outline in (x, y), extruded across z. */
function plate(pts, d, bevel = 0.004) {
  const s = new THREE.Shape(); pts.forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y)));
  const g = new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 2, curveSegments: 12 });
  g.translate(0, 0, -d / 2); return g;
}
function strut(a, b, r, mat, flat = 1) {
  const len = a.distanceTo(b), m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, len, 12), mat);
  m.position.copy(a).lerp(b, 0.5); m.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
  m.scale.z = flat; return m;
}
const tube = (pts, r, seg = 60, closed = false) => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map((p) => V(...p)), closed), seg, r, 12, closed);
const box = (w, h, d, mat, x, y, z) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat); m.position.set(x, y, z); return m; };


/** Suspension arm: a flat aerofoil section whose chord follows the direction of travel. */
function arm(a, b, chord, thick, mat) {
  const len = a.distanceTo(b), y = b.clone().sub(a).normalize(), x = V(1, 0, 0).addScaledVector(y, -y.x).normalize(), z = new THREE.Vector3().crossVectors(x, y);
  const m = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, len, 18), mat); m.scale.set(chord, 1, thick);
  m.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, y, z)); m.position.copy(a).lerp(b, 0.5); return m;
}
/** Parametric surface f(u, v) -> [x, y, z]. */
function sheet(f, nu = 24, nv = 12) {
  const pos = [], uv = [], idx = [];
  for (let i = 0; i <= nu; i++) for (let j = 0; j <= nv; j++) { pos.push(...f(i / nu, j / nv)); uv.push(i / nu, j / nv); }
  for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) { const a = i * (nv + 1) + j, b = a + nv + 1; idx.push(a, b, a + 1, b, b + 1, a + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
/** Upright vane following a path seen from above; y0 and y1 are its lower and upper edges at each point. */
function vane(path, lean = 0) {
  return sheet((u, v) => { const x = spline(path, "x", u), z = spline(path, "z", u), a = spline(path, "y0", u), b = spline(path, "y1", u); return [x, a + (b - a) * v, z + lean * v]; }, 26, 5);
}
/** Merge every static mesh of a group that shares a material: hundreds of parts, a few dozen draw calls. */
function bake(group) {
  group.updateMatrixWorld(true); const inv = group.matrixWorld.clone().invert(), by = new Map(), gone = [];
  const walk = (o) => { for (const c of o.children) { if (c.userData.live) continue; if (c.isMesh) { if (!by.has(c.material)) by.set(c.material, []); by.get(c.material).push(c); gone.push(c); } walk(c); } };
  walk(group);
  for (const [mat, list] of by) {
    const geos = list.map((m) => { let g = m.geometry.index ? m.geometry.toNonIndexed() : m.geometry.clone(); g.applyMatrix4(inv.clone().multiply(m.matrixWorld)); for (const k of Object.keys(g.attributes)) if (!["position", "normal", "uv"].includes(k)) g.deleteAttribute(k); g.morphAttributes = {}; return g; });
    const m = new THREE.Mesh(mergeGeometries(geos), mat); m.renderOrder = list[0].renderOrder; group.add(m);
  }
  gone.forEach((m) => { m.removeFromParent(); m.geometry.dispose(); });
}
const live = (o) => { o.userData.live = true; return o; };

// ---------------------------------------------------------------- textures
function canvas(w, h, draw) { const c = document.createElement("canvas"); c.width = w; c.height = h; draw?.(c.getContext("2d"), w, h); return c; }
function texture(c, repeat) { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repeat); } return t; }
const carbonTexture = () => texture(canvas(64, 64, (g) => {                         // twill weave
  g.fillStyle = "#141418"; g.fillRect(0, 0, 64, 64);
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) { const on = (x + y) % 4 < 2; g.fillStyle = on ? "#1e1e24" : "#121216"; g.fillRect(x * 8, y * 8, 8, 8); g.fillStyle = on ? "#26262d" : "#17171b"; g.fillRect(x * 8 + 1, y * 8 + 3, 6, 1); }
}), [34, 34]);
const finTexture = () => texture(canvas(64, 64, (g) => { g.fillStyle = "#6d747f"; g.fillRect(0, 0, 64, 64); for (let i = 0; i < 16; i++) { g.fillStyle = "#b4bbc6"; g.fillRect(i * 4, 0, 2, 64); } g.fillStyle = "#4b515b"; for (let i = 0; i < 4; i++) g.fillRect(0, i * 16, 64, 2); }), [7, 7]);
const FACE = 'italic 800 SIZEpx "Saira Extra Condensed", "Titillium Web", sans-serif';

/** Side-projected paint: team colour over carbon, a pale pinstripe, speed stripes, panel joints and fasteners. */
function paintLivery(c, color, text = null, mirror = false) {
  const g = c.getContext("2d"), W = c.width, H = c.height, X = (x) => ((x + 2.75) / 5.5) * W, Y = (y) => H - (y / 1.1) * H;
  const base = new THREE.Color(color), tone = (k) => "#" + base.clone().multiplyScalar(k).getHexString(), light = "#" + base.clone().lerp(new THREE.Color("#ffffff"), 0.35).getHexString();
  const grd = g.createLinearGradient(X(2.6), 0, X(-2.2), 0);
  grd.addColorStop(0, color); grd.addColorStop(0.5, color); grd.addColorStop(1, tone(0.5));
  g.fillStyle = grd; g.fillRect(0, 0, W, H);
  for (let i = 0; i < 5; i++) {                                    // leaning stripes that thin out towards the tail
    const x = -0.62 - i * 0.17, w = 0.1 - i * 0.017; g.globalAlpha = 0.85 - i * 0.13; g.fillStyle = i % 2 ? light : tone(0.42);
    g.beginPath(); g.moveTo(X(x), Y(0.2)); g.lineTo(X(x - w), Y(0.2)); g.lineTo(X(x - w + 0.42), Y(1.1)); g.lineTo(X(x + 0.42), Y(1.1)); g.fill();
  }
  g.globalAlpha = 1;
  const sweep = (o) => {
    g.beginPath(); g.moveTo(X(2.75), Y(0.255 + o)); g.lineTo(X(2.1), Y(0.31 + o));
    g.bezierCurveTo(X(1.5), Y(0.36 + o), X(1.0), Y(0.34 + o), X(0.55), Y(0.33 + o));
    g.bezierCurveTo(X(0), Y(0.32 + o), X(-0.4), Y(0.34 + o), X(-0.8), Y(0.43 + o));
    g.bezierCurveTo(X(-1.2), Y(0.53 + o), X(-1.5), Y(0.72 + o), X(-1.75), Y(1.1 + o));
    g.lineTo(X(-2.75), Y(1.1)); g.lineTo(X(-2.75), Y(0)); g.lineTo(X(2.75), Y(0)); g.closePath();
  };
  sweep(0.02); g.fillStyle = "#f3f3f6"; g.fill(); sweep(0); g.fillStyle = "#15151b"; g.fill();
  const seam = (pts) => { for (const [st, lw, dy] of [["rgba(0,0,0,.62)", 3.2, 0], ["rgba(255,255,255,.16)", 1.4, 2.6]]) { g.strokeStyle = st; g.lineWidth = lw; g.beginPath(); pts.forEach(([x, y], i) => (i ? g.lineTo(X(x), Y(y) + dy) : g.moveTo(X(x), Y(y) + dy))); g.stroke(); }
    pts.slice(1).forEach(([x, y], i) => { const [a, b] = pts[i], n = Math.max(1, Math.round(Math.hypot(x - a, y - b) / 0.09)); for (let k = 0; k <= n; k++) { g.fillStyle = "rgba(0,0,0,.5)"; g.beginPath(); g.arc(X(a + ((x - a) * k) / n) - 7, Y(b + ((y - b) * k) / n), 2.6, 0, 7); g.fill(); } }); };
  seam([[1.72, 0.1], [1.72, 0.62]]); seam([[1.18, 0.2], [1.12, 0.72]]); seam([[-0.42, 1.1], [-0.36, 0.6], [-0.48, 0.12]]); seam([[-1.36, 0.95], [-1.42, 0.1]]); seam([[-0.42, 0.62], [-1.36, 0.6]]); seam([[2.2, 0.16], [2.17, 0.42]]);
  if (text) {
    g.save(); g.translate(X(-0.06), Y(0.475)); g.scale(mirror ? -1 : 1, 1); g.fillStyle = "#ffffff"; g.textAlign = "center"; g.textBaseline = "middle"; g.font = FACE.replace("SIZE", H * 0.135); g.fillText(text, 0, 0); g.restore();
  }
}
function decal(text, color, w = 512, h = 256) {
  const c = canvas(w, h), t = texture(c);
  t.userData = { set(txt, col) { const g = c.getContext("2d"); g.clearRect(0, 0, w, h); g.fillStyle = col; g.textAlign = "center"; g.textBaseline = "middle"; g.font = FACE.replace("SIZE", h * 1.02); g.fillText(txt, w / 2, h * 0.54, w * 0.94); t.needsUpdate = true; } };
  t.userData.set(text, color); return t;
}
/** Sidewall print: two colour arcs, the compound name twice, and tick marks. */
function paintSidewall(c, comp) {
  const g = c.getContext("2d"), n = c.width, r = n / 2, col = TYRE[comp] || "#8a8a92"; g.clearRect(0, 0, n, n); g.save(); g.translate(r, r); g.strokeStyle = g.fillStyle = col; g.lineWidth = r * 0.045;
  for (const a of [0.5, 0.5 + Math.PI]) { g.beginPath(); g.arc(0, 0, r * 0.93, a, a + Math.PI - 1); g.stroke(); g.lineWidth = r * 0.012; g.beginPath(); g.arc(0, 0, r * 0.875, a + 0.1, a + Math.PI - 1.1); g.stroke(); g.lineWidth = r * 0.045; }
  g.font = `italic 800 ${r * 0.15}px "Saira Extra Condensed", sans-serif`; g.textAlign = "center"; g.textBaseline = "middle"; const word = (comp || "SLICK").toUpperCase();
  for (const a0 of [Math.PI / 2, -Math.PI / 2]) { const step = word.length > 8 ? 0.082 : 0.125; [...word].forEach((ch, i) => { g.save(); g.rotate(a0 + (i - (word.length - 1) / 2) * step); g.fillText(ch, 0, -r * 0.9); g.restore(); }); }
  g.globalAlpha = 0.35; g.fillStyle = "#c9c9d2"; for (let i = 0; i < 72; i++) { g.save(); g.rotate((i / 72) * Math.PI * 2); g.fillRect(-1, -r * 0.735, 2, r * 0.03); g.restore(); } g.restore();
}

// ---------------------------------------------------------------- the car
export function buildCar({ color = "#3671C6", code = "F1", num = "1", tyre = "SOFT", internals = true, shadows = true } = {}) {
  const car = new THREE.Group(), parts = {}, bodyMats = [];
  const part = (name, ex) => { const g = new THREE.Group(); g.name = name; car.add(g); parts[name] = { g, ex: V(...ex) }; return g; };
  const std = (o) => new THREE.MeshStandardMaterial(o), gloss = (o) => new THREE.MeshPhysicalMaterial({ roughness: 0.32, metalness: 0.25, clearcoat: 1, clearcoatRoughness: 0.07, side: THREE.DoubleSide, ...o });

  // three paint canvases: the centre body, and one per side so the lettering reads correctly on both
  const cvs = [canvas(4096, 820), canvas(4096, 820), canvas(4096, 820)], tex = cvs.map((c) => texture(c)); const BRAND = "F1 ANALYTICS";
  const paintAll = (col) => { paintLivery(cvs[0], col); paintLivery(cvs[1], col, BRAND); paintLivery(cvs[2], col, BRAND, true); tex.forEach((t) => (t.needsUpdate = true)); }; paintAll(color);
  const [paint, paintR, paintL] = tex.map((map) => gloss({ map })), accent = gloss({ color });
  const carbon = new THREE.MeshPhysicalMaterial({ map: carbonTexture(), roughness: 0.72, metalness: 0.05, clearcoat: 0.12, clearcoatRoughness: 0.5, envMapIntensity: 0.55, specularIntensity: 0.5, side: THREE.DoubleSide });
  const black = std({ color: "#0c0c10", roughness: 0.78, side: THREE.DoubleSide }), white = std({ color: "#f3f3f6", roughness: 0.45 });
  const metal = std({ color: "#aeb3bd", roughness: 0.3, metalness: 0.95 }), dark = std({ color: "#3a3c44", roughness: 0.45, metalness: 0.8 }), yellow = std({ color: "#ffd12e", roughness: 0.45 });
  bodyMats.push(paint, paintR, paintL, accent, carbon);
  const add = (g, geo, mat) => { const m = new THREE.Mesh(geo, mat); g.add(m); return m; };

  // ---- nose and survival cell
  const nose = part("nose", [0.75, 0.05, 0]);
  add(nose, loft([
    { x: 2.5, y: 0.235, w: 0.045, h: 0.018, e: 2.2 }, { x: 2.43, y: 0.243, w: 0.1, h: 0.04, e: 2.4 }, { x: 2.2, y: 0.288, w: 0.13, h: 0.064, e: 2.6 },
    { x: 1.95, y: 0.343, w: 0.155, h: 0.092, e: 2.8 }, { x: 1.72, y: 0.39, w: 0.185, h: 0.122, e: 3 }], { rings: 46, seg: 56 }), paint);
  for (const s of [1, -1]) {                                      // twin wing pylons and nose cameras
    add(nose, vane([{ x: 2.44, z: s * 0.075, y0: 0.135, y1: 0.235 }, { x: 2.36, z: s * 0.082, y0: 0.125, y1: 0.25 }, { x: 2.26, z: s * 0.08, y0: 0.125, y1: 0.255 }]), carbon);
    const cm = add(nose, new THREE.CapsuleGeometry(0.017, 0.05, 4, 12), black); cm.rotation.z = Math.PI / 2; cm.position.set(2.06, 0.395, s * 0.165); nose.add(arm(V(2.05, 0.39, s * 0.13), V(2.06, 0.395, s * 0.155), 0.03, 0.008, carbon));
  }
  nose.add(strut(V(1.86, 0.455, 0.0), V(1.88, 0.55, 0.0), 0.004, metal), strut(V(1.88, 0.55, 0), V(1.95, 0.553, 0), 0.0045, metal)); // pitot tube
  const chassis = part("chassis", [0, 0, 0]);
  add(chassis, loft([
    { x: 1.72, y: 0.39, w: 0.185, h: 0.122, e: 3 }, { x: 1.4, y: 0.43, w: 0.215, h: 0.155, e: 3.1 }, { x: 1.0, y: 0.45, w: 0.27, h: 0.185, e: 3.2 },
    { x: 0.6, y: 0.445, w: 0.325, h: 0.2, e: 3.2 }, { x: 0.2, y: 0.44, w: 0.35, h: 0.205, e: 3.1 }, { x: -0.35, y: 0.44, w: 0.34, h: 0.21, e: 3 }], { rings: 64, seg: 60 }), paint);
  const opening = add(chassis, new THREE.SphereGeometry(1, 40, 20), black); opening.scale.set(0.44, 0.028, 0.225); opening.position.set(0.31, 0.64, 0);
  add(chassis, tube([[0.74, 0.655, 0.09], [0.45, 0.665, 0.225], [0.05, 0.7, 0.245], [-0.16, 0.735, 0.17], [-0.2, 0.75, 0], [-0.16, 0.735, -0.17], [0.05, 0.7, -0.245], [0.45, 0.665, -0.225], [0.74, 0.655, -0.09]], 0.042, 90), paint);
  add(chassis, tube([[0.44, 0.69, 0.175], [0.12, 0.735, 0.19], [-0.06, 0.755, 0.12], [-0.1, 0.76, 0], [-0.06, 0.755, -0.12], [0.12, 0.735, -0.19], [0.44, 0.69, -0.175]], 0.036, 70), black);
  add(chassis, sheet((u, v) => { const z = (v - 0.5) * 0.3; return [0.86 - u * 0.1, 0.645 + u * 0.05 * (1 - (z / 0.15) ** 2), z]; }, 6, 16), std({ color: "#20222b", roughness: 0.15, metalness: 0.3, side: THREE.DoubleSide }));      // wind deflector
  for (const z of [0.05, 0, -0.05]) chassis.add(strut(V(1.36, 0.58, z), V(1.35, 0.605, z), 0.006, metal));                             // fasteners by the inspection hatch
  // steering wheel: grips, buttons, rotary switches, shift lights and a working display
  const wheel = live(new THREE.Group()); wheel.position.set(0.5, 0.69, 0); wheel.rotation.z = 0.38; chassis.add(wheel);
  const whl = new THREE.Group(); wheel.add(whl); whl.add(box(0.022, 0.1, 0.15, carbon, 0, 0, 0));
  for (const s of [1, -1]) {
    const grip = add(whl, new THREE.CapsuleGeometry(0.017, 0.085, 6, 14), black); grip.position.set(-0.004, 0, s * 0.105); grip.rotation.x = s * 0.12;
    whl.add(box(0.012, 0.018, 0.05, black, 0.004, 0.045, s * 0.082), box(0.012, 0.018, 0.05, black, 0.004, -0.045, s * 0.082), box(0.006, 0.03, 0.05, metal, 0.03, 0.02, s * 0.075));
    for (let i = 0; i < 4; i++) { const b = add(whl, new THREE.CylinderGeometry(0.0055, 0.0055, 0.008, 14), std({ color: ["#ff3b30", "#34c759", "#0a84ff", "#ffcc00"][(i + (s > 0 ? 0 : 2)) % 4], roughness: 0.4 })); b.rotation.z = Math.PI / 2; b.position.set(-0.014, 0.034 - i * 0.022, s * 0.066); }
    const rot = add(whl, new THREE.CylinderGeometry(0.01, 0.01, 0.01, 18), dark); rot.rotation.z = Math.PI / 2; rot.position.set(-0.014, -0.04, s * 0.025);
  }
  const dashC = canvas(256, 128), dashT = texture(dashC), lcd = new THREE.Mesh(new THREE.PlaneGeometry(0.088, 0.044), new THREE.MeshBasicMaterial({ map: dashT, toneMapped: false })); lcd.rotation.y = -Math.PI / 2; lcd.position.set(-0.0125, 0.008, 0); wheel.add(lcd);
  const leds = []; for (let i = 0; i < 15; i++) { const m = new THREE.Mesh(new THREE.SphereGeometry(0.0024, 8, 6), new THREE.MeshBasicMaterial({ color: "#22242c", toneMapped: false })); m.position.set(-0.012, 0.04, (i - 7) * -0.0066); wheel.add(m); leds.push(m); }
  wheel.add(strut(V(0.01, 0, 0), V(0.2, -0.04, 0), 0.014, dark));

  // ---- driver
  const driver = part("driver", [0, 0.55, 0]);
  const helmet = add(driver, new THREE.SphereGeometry(0.135, 44, 32), accent); helmet.scale.set(1.13, 1.04, 0.95); helmet.position.set(0.1, 0.785, 0);
  const visor = add(driver, new THREE.SphereGeometry(0.1385, 40, 16, -1.02, 2.04, 1.17, 0.5), new THREE.MeshPhysicalMaterial({ color: "#0b0b14", roughness: 0.04, metalness: 0.7, clearcoat: 1 })); visor.scale.copy(helmet.scale); visor.position.copy(helmet.position); visor.rotation.y = Math.PI;
  for (const [y, r, k] of [[0.858, 0.112, 0.01], [0.882, 0.092, 0.006]]) { const b = add(driver, new THREE.TorusGeometry(r, k, 10, 48), white); b.rotation.x = Math.PI / 2; b.scale.set(1.12, 0.94, 1); b.position.set(0.095, y, 0); }
  add(driver, sheet((u, v) => { const z = (v - 0.5) * 0.13; return [-0.03 - u * 0.07, 0.875 + u * 0.018 - z * z * 1.6, z]; }, 5, 10), carbon);                                // helmet spoiler
  const intake = add(driver, new THREE.BoxGeometry(0.03, 0.012, 0.05), black); intake.position.set(0.2, 0.888, 0);
  for (const s of [1, -1]) {                                      // gloves and forearms
    const hand = add(driver, new THREE.SphereGeometry(0.034, 18, 14), white); hand.scale.set(1, 1.25, 0.9); hand.position.set(0.465, 0.7, s * 0.112);
    driver.add(strut(V(0.45, 0.69, s * 0.115), V(0.2, 0.63, s * 0.2), 0.03, white));
    driver.add(arm(V(0.02, 0.675, s * 0.085), V(0.15, 0.655, s * 0.075), 0.06, 0.02, yellow));                                                                          // belts
  }

  // ---- halo
  const halo = part("halo", [0, 0.85, 0]);
  add(halo, tube([[-0.24, 0.7, 0.265], [-0.1, 0.815, 0.27], [0.2, 0.875, 0.262], [0.55, 0.885, 0.2], [0.76, 0.872, 0.09], [0.81, 0.868, 0], [0.76, 0.872, -0.09], [0.55, 0.885, -0.2], [0.2, 0.875, -0.262], [-0.1, 0.815, -0.27], [-0.24, 0.7, -0.265]], 0.027, 120), carbon);
  halo.add(arm(V(0.985, 0.615, 0), V(0.82, 0.865, 0), 0.075, 0.032, carbon));
  add(halo, sheet((u, v) => { const a = (v - 0.5) * 2.1; return [0.62 + Math.cos(a) * 0.215 - u * 0.055, 0.905 + u * 0.014, Math.sin(a) * 0.215]; }, 4, 26), accent);                 // fairing lip
  for (const s of [1, -1]) { add(halo, new THREE.SphereGeometry(0.034, 18, 12), carbon).position.set(-0.24, 0.695, s * 0.265); }

  // ---- engine cover, airbox, fin
  const cover = part("cover", [-0.15, 0.75, 0]);
  add(cover, loft([
    { x: -0.17, y: 0.835, w: 0.105, h: 0.098, e: 2.6 }, { x: -0.3, y: 0.8, w: 0.135, h: 0.14, e: 2.6 }, { x: -0.6, y: 0.68, w: 0.215, h: 0.23, e: 2.5 },
    { x: -1.0, y: 0.585, w: 0.225, h: 0.265, e: 2.4 }, { x: -1.4, y: 0.5, w: 0.165, h: 0.22, e: 2.3 }, { x: -1.8, y: 0.43, w: 0.1, h: 0.14, e: 2.2 },
    { x: -2.12, y: 0.39, w: 0.06, h: 0.075, e: 2.2 }], { rings: 84, seg: 60 }), paint);
  const mouth = add(cover, new THREE.CircleGeometry(1, 40), black); mouth.scale.set(0.082, 0.076, 1); mouth.rotation.y = Math.PI / 2; mouth.position.set(-0.166, 0.838, 0);
  const lip = add(cover, new THREE.TorusGeometry(0.092, 0.012, 12, 44), carbon); lip.rotation.y = Math.PI / 2; lip.scale.set(1, 0.93, 1); lip.position.set(-0.168, 0.837, 0);
  cover.add(box(0.03, 0.15, 0.008, carbon, -0.17, 0.838, 0), box(0.03, 0.008, 0.16, carbon, -0.17, 0.825, 0));                                                           // intake splitters
  add(cover, plate([[-0.55, 0.88], [-1.0, 0.85], [-1.95, 0.8], [-2.02, 0.76], [-1.98, 0.5], [-1.6, 0.52], [-1.0, 0.7]], 0.008), paint);
  for (const s of [1, -1]) for (let i = 0; i < 7; i++) { const l = add(cover, new THREE.BoxGeometry(0.085, 0.004, 0.02), black); const k = i / 6; l.position.set(-0.92 - i * 0.085, 0.645 - k * 0.075, s * (0.212 - k * 0.058)); l.rotation.set(s * -0.5, s * 0.12, -0.14); } // cooling gills
  const finTex = decal(num || code, "#ffffff"), noseTex = decal(code, "#ffffff"), decalMat = (t) => new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 });
  const finMat = decalMat(finTex), noseMat = decalMat(noseTex);
  for (const s of [1, -1]) { const m = live(add(cover, new THREE.PlaneGeometry(0.44, 0.22), finMat)); m.position.set(-1.62, 0.69, s * 0.0118); if (s < 0) m.rotation.y = Math.PI; m.renderOrder = 3; }
  const nm = live(add(nose, sheet((u, v) => { const z = (0.5 - u) * 0.2, x = 1.94 - (v - 0.5) * 0.16, y = 0.343 + 0.092 + (1.95 - x) * 0.21; return [x, y - z * z * 2.1 + 0.004, z]; }, 8, 4), noseMat)); nm.renderOrder = 3;

  // ---- roll-hoop camera, antennas
  const tcam = part("tcam", [0, 1.0, 0]);
  tcam.add(arm(V(-0.28, 0.925, 0), V(-0.28, 0.975, 0), 0.06, 0.02, carbon)); const pod0 = add(tcam, new THREE.CapsuleGeometry(0.022, 0.15, 6, 16), yellow); pod0.rotation.x = Math.PI / 2; pod0.scale.x = 1.9; pod0.position.set(-0.27, 0.986, 0);
  for (const s of [1, -1]) { const l = add(tcam, new THREE.CylinderGeometry(0.012, 0.012, 0.012, 18), black); l.rotation.z = Math.PI / 2; l.position.set(-0.226, 0.986, s * 0.055); }
  tcam.add(arm(V(1.28, 0.585, 0), V(1.25, 0.70, 0), 0.03, 0.006, black), strut(V(1.45, 0.565, 0), V(1.47, 0.64, 0), 0.0045, metal), strut(V(-0.42, 0.93, 0), V(-0.44, 1.02, 0), 0.0035, black));

  // ---- sidepods and mirrors
  for (const s of [1, -1]) {
    const pod = part(s > 0 ? "podR" : "podL", [0, 0.12, s * 0.75]), pm = s > 0 ? paintR : paintL;
    add(pod, loft([
      { x: 0.5, y: 0.505, z: s * 0.5, w: 0.19, h: 0.088, e: 4, u: 0.05 }, { x: 0.36, y: 0.49, z: s * 0.51, w: 0.215, h: 0.115, e: 3.6, u: 0.2 },
      { x: 0.05, y: 0.45, z: s * 0.51, w: 0.235, h: 0.165, e: 3.1, u: 0.42 }, { x: -0.4, y: 0.4, z: s * 0.49, w: 0.24, h: 0.18, e: 2.9, u: 0.42 },
      { x: -0.85, y: 0.33, z: s * 0.42, w: 0.215, h: 0.16, e: 2.7, u: 0.3 }, { x: -1.3, y: 0.25, z: s * 0.31, w: 0.15, h: 0.115, e: 2.5, u: 0.1 },
      { x: -1.62, y: 0.195, z: s * 0.22, w: 0.08, h: 0.06, e: 2.3 }], { rings: 72, seg: 60 }), pm);
    const inlet = add(pod, new THREE.PlaneGeometry(0.33, 0.135), black); inlet.rotation.y = Math.PI / 2; inlet.position.set(0.507, 0.505, s * 0.5);
    for (let i = 0; i < 3; i++) pod.add(box(0.02, 0.13, 0.004, carbon, 0.505, 0.505, s * (0.42 + i * 0.08)));
    add(pod, tube([[0.51, 0.59, s * 0.33], [0.515, 0.594, s * 0.5], [0.51, 0.585, s * 0.665], [0.505, 0.5, s * 0.685], [0.51, 0.422, s * 0.66], [0.515, 0.417, s * 0.5], [0.51, 0.42, s * 0.335]], 0.009, 60), carbon);
    for (let i = 0; i < 8; i++) { const l = add(pod, new THREE.BoxGeometry(0.075, 0.005, 0.014), black); l.position.set(-0.4 - i * 0.075, 0.583 - i * 0.0185, s * (0.55 - i * 0.012)); l.rotation.set(s * 0.25, s * 0.5, -0.2); }
    add(pod, loft([{ x: 0.7, y: 0.71, z: s * 0.52, w: 0.03, h: 0.012 }, { x: 0.66, y: 0.71, z: s * 0.52, w: 0.085, h: 0.03, e: 3 }, { x: 0.585, y: 0.71, z: s * 0.52, w: 0.095, h: 0.036, e: 4 }], { rings: 16, seg: 32 }), accent);
    const gl = add(pod, new THREE.PlaneGeometry(0.165, 0.055), std({ color: "#c7d3e6", roughness: 0.03, metalness: 1 })); gl.rotation.y = -Math.PI / 2; gl.position.set(0.5835, 0.71, s * 0.52);
    pod.add(arm(V(0.63, 0.695, s * 0.45), V(0.66, 0.6, s * 0.3), 0.045, 0.008, carbon), arm(V(0.62, 0.68, s * 0.54), V(0.45, 0.585, s * 0.54), 0.04, 0.008, carbon));
  }

  // ---- floor: plank, fences, boards, edge wing, diffuser
  const floor = part("floor", [0, -0.42, 0]);
  const fs = new THREE.Shape(), half = [[1.12, 0.1], [0.98, 0.28], [0.72, 0.52], [0.5, 0.62], [-0.2, 0.66], [-1.0, 0.66], [-1.2, 0.6], [-1.32, 0.45], [-1.8, 0.43]];
  half.forEach(([x, z], i) => (i ? fs.lineTo(x, z) : fs.moveTo(x, z))); [...half].reverse().forEach(([x, z]) => fs.lineTo(x, -z));
  const fg = new THREE.ExtrudeGeometry(fs, { depth: 0.016, bevelEnabled: true, bevelSize: 0.006, bevelThickness: 0.004, bevelSegments: 2 }); fg.rotateX(Math.PI / 2); fg.translate(0, 0.08, 0); add(floor, fg, carbon);
  add(floor, plate([[1.1, 0.03], [1.1, 0.052], [-1.6, 0.052], [-1.6, 0.03]], 0.3, 0.002), std({ color: "#6b5237", roughness: 0.9 }));
  for (const x of [0.95, -0.1, -1.4]) floor.add(box(0.08, 0.004, 0.08, metal, x, 0.0285, 0));                                                                            // titanium skids
  for (const s of [1, -1]) {
    for (let i = 0; i < 4; i++) { const z = 0.2 + i * 0.1; add(floor, vane([{ x: 1.06 - i * 0.09, z: s * z, y0: 0.07, y1: 0.13 }, { x: 0.86 - i * 0.07, z: s * (z + 0.035), y0: 0.07, y1: 0.225 - i * 0.012 }, { x: 0.6, z: s * (z + 0.1), y0: 0.07, y1: 0.185 }], s * 0.02), carbon); }
    for (let i = 0; i < 4; i++) add(floor, sheet((u, v) => [0.92 - u * 0.36 - i * 0.012, 0.14 + i * 0.05 + Math.sin(u * 2.4) * 0.018, s * (0.575 + u * 0.085 + v * 0.05)], 14, 3), i === 3 ? accent : carbon);                             // slatted board
    add(floor, vane([{ x: 0.93, z: s * 0.6, y0: 0.07, y1: 0.33 }, { x: 0.75, z: s * 0.66, y0: 0.07, y1: 0.33 }, { x: 0.55, z: s * 0.69, y0: 0.07, y1: 0.25 }]), carbon);
    add(floor, sheet((u, v) => { const x = 0.45 - u * 1.52, c = Math.sin(Math.min(1, u * 5) * Math.PI / 2); return [x, 0.082 + (0.055 * v * v + 0.012 * Math.sin(u * 9) * v) * c, s * (0.655 + 0.05 * v - Math.max(0, u - 0.85) * 0.28)]; }, 60, 8), carbon);   // rolled edge
    for (let i = 0; i < 7; i++) floor.add(arm(V(0.25 - i * 0.2, 0.083, s * 0.64), V(0.25 - i * 0.2, 0.12, s * 0.69), 0.05, 0.004, carbon));
    floor.add(arm(V(-0.62, 0.095, s * 0.66), V(-0.6, 0.3, s * 0.52), 0.012, 0.006, dark));                                                                                // floor stay
  }
  add(floor, sheet((u, v) => [-1.74 - u * 0.6, 0.068 + 0.235 * u ** 1.55, (v - 0.5) * 0.92], 26, 20), carbon);
  for (let i = -4; i <= 4; i++) { const z = i * 0.113, end = Math.abs(i) === 4; add(floor, sheet((u, v) => [-1.74 - u * (end ? 0.62 : 0.58), (0.068 + 0.235 * u ** 1.55) - v * (0.012 + 0.17 * u ** 1.3), z], 20, 3), carbon); }
  for (const s of [1, -1]) for (let i = 0; i < 3; i++) add(floor, wing([{ z: s * 0.46, x: -2.08, y: 0.17 + i * 0.055, c: 0.13, a: 0.45 }, { z: s * 0.61, x: -2.1, y: 0.16 + i * 0.055, c: 0.1, a: 0.4 }].sort((a, b) => a.z - b.z), { spans: 6 }), carbon); // floor winglets

  // ---- front wing: fixed main plane plus a two-element active flap
  const fw = part("frontWing", [1.25, -0.05, 0]), H = 0.9;
  const mainSt = [-1, -0.8, -0.55, -0.3, -0.13, 0, 0.13, 0.3, 0.55, 0.8, 1].map((k) => { const q = Math.abs(k), n = q < 0.2; return { z: k * H, x: 2.6 - 0.21 * q * q, y: 0.108 + (n ? 0.02 : 0) + 0.02 * Math.sin(q * 5.2), c: n ? 0.24 : 0.25 - 0.05 * q, a: n ? 0.02 : 0.07 + 0.05 * Math.sin(q * 5.2) }; });
  add(fw, wing(mainSt, { thick: 0.07, camber: 0.055, spans: 70 }), carbon);
  const flapGroups = [], flap = (dx, y0, c, a, tip, side, mat) => {
    const piv = live(new THREE.Group()), px = 2.6 - dx - 0.07; piv.position.set(px, y0, 0);
    const st = [0.15, 0.3, 0.5, 0.7, 0.88, 1].map((q) => ({ z: side * q * (H - 0.012), x: 2.6 - dx - 0.21 * q * q - px, y: 0.016 * Math.sin(q * 5.2) + 0.006 * q, c: c * (0.86 + 0.3 * Math.sin(q * 2.6)) * (q < 0.2 ? 0.7 : 1), a: a + (tip - a) * q }));
    if (side < 0) st.reverse(); add(piv, wing(st, { thick: 0.055, camber: 0.1, spans: 40 }), mat);
    fw.add(piv); flapGroups.push(piv); return piv;
  };
  for (const s of [1, -1]) {
    flap(0.2, 0.14, 0.15, 0.36, 0.3, s, carbon); flap(0.315, 0.2, 0.135, 0.6, 0.48, s, accent);
    for (const q of [0.3, 0.52, 0.76]) { const x = 2.6 - 0.21 * q * q; add(fw, plate([[x - 0.17, 0.115], [x - 0.24, 0.17], [x - 0.36, 0.235], [x - 0.4, 0.225], [x - 0.27, 0.13], [x - 0.2, 0.1]], 0.005, 0.001), metal).position.z = s * q * H; }             // slot-gap brackets
    add(fw, sheet((u, v) => { const x = 2.44 - u * 0.56, top = 0.115 + 0.16 * Math.sin(Math.min(1, u * 1.25) * Math.PI / 2); return [x, 0.055 + (top - 0.055) * v, s * (H + 0.006 + 0.035 * u * u * (1 - v) - 0.02 * Math.sin(u * 3) * v)]; }, 26, 10), accent);  // endplate
    add(fw, sheet((u, v) => { const x = 2.4 - u * 0.52; return [x, 0.056 + 0.022 * Math.sin(v * Math.PI) * u, s * (H + 0.004 + 0.035 * u * u + v * 0.045 * Math.sin(Math.min(1, u * 3) * Math.PI / 2))]; }, 24, 8), carbon);                                        // foot plate
    add(fw, wing([{ z: s * (H + 0.008), x: 2.2, y: 0.17, c: 0.2, a: 0.32 }, { z: s * (H + 0.048), x: 2.15, y: 0.175, c: 0.13, a: 0.3 }].sort((a, b) => a.z - b.z), { thick: 0.04, spans: 6 }), carbon);                                                                                           // dive plane
    const act = add(fw, new THREE.CapsuleGeometry(0.012, 0.07, 6, 12), dark); act.rotation.z = Math.PI / 2 - 0.4; act.position.set(2.3, 0.205, s * 0.125);                      // flap actuator
  }

  // ---- rear wing: fixed main plane, two moving elements, twin pylons
  const rw = part("rearWing", [-0.95, 0.2, 0]), Rr = 0.52;
  const span = (x, y, c, a) => [-1, -0.6, 0, 0.6, 1].map((k) => ({ z: k * Rr, x, y: y - 0.014 * (1 - k * k), c, a }));
  add(rw, wing(span(-2.0, 0.785, 0.235, 0.14), { thick: 0.07, camber: 0.1, spans: 30 }), carbon);
  const rflap = live(new THREE.Group()); rflap.position.set(-2.43, 0.95, 0); rw.add(rflap);
  add(rflap, wing(span(0.215, -0.128, 0.15, 0.42), { thick: 0.065, camber: 0.09, spans: 30 }), carbon); add(rflap, wing(span(0.09, -0.052, 0.13, 0.72), { thick: 0.065, camber: 0.09, spans: 30 }), accent);
  const wTex = decal(BRAND, "#ffffff", 1024, 128), wm = live(add(rflap, new THREE.PlaneGeometry(0.8, 0.1), decalMat(wTex))); wm.position.set(-0.026, 0.0, 0); wm.rotation.set(0, -Math.PI / 2, 0); wm.rotateX(-0.85); wm.position.set(0.018, 0.012, 0); wm.renderOrder = 3; wm.visible = false;
  const act = add(rw, new THREE.CapsuleGeometry(0.018, 0.1, 6, 14), dark); act.rotation.z = 1.0; act.position.set(-2.2, 0.9, 0);
  for (const s of [1, -1]) {
    const e = add(rw, plate([[-1.99, 0.6], [-1.965, 0.86], [-1.99, 0.925], [-2.06, 0.965], [-2.44, 0.975], [-2.475, 0.94], [-2.47, 0.72], [-2.42, 0.52], [-2.34, 0.4], [-2.24, 0.42], [-2.1, 0.52]], 0.01, 0.003), accent); e.position.z = s * (Rr + 0.004);
    for (let i = 0; i < 4; i++) add(rw, plate([[-2.03, 0.9 - i * 0.026], [-2.16, 0.915 - i * 0.026], [-2.16, 0.907 - i * 0.026], [-2.03, 0.892 - i * 0.026]], 0.018, 0.0005), black).position.z = s * (Rr + 0.004);                                                                                    // pressure-relief slots
    add(rw, vane([{ x: -1.98, z: s * 0.085, y0: 0.4, y1: 0.775 }, { x: -2.07, z: s * 0.09, y0: 0.4, y1: 0.78 }, { x: -2.17, z: s * 0.085, y0: 0.4, y1: 0.785 }], s * 0.02), carbon);
    rw.add(arm(V(-2.16, 0.4, s * 0.05), V(-2.32, 0.47, s * Rr), 0.07, 0.012, carbon));                                                                                      // brace between the endplates
  }
  add(rw, loft([{ x: -1.98, y: 0.36, w: 0.06, h: 0.06 }, { x: -2.3, y: 0.34, w: 0.048, h: 0.046 }, { x: -2.52, y: 0.33, w: 0.036, h: 0.036 }], { rings: 12, seg: 28 }), carbon);
  const lightMat = std({ color: "#300", emissive: "#ff1a1a", emissiveIntensity: 0.6 });
  for (let i = 0; i < 3; i++) for (let j = 0; j < 5; j++) rw.add(box(0.008, 0.013, 0.009, lightMat, -2.524, 0.315 + i * 0.017, (j - 2) * 0.0125));
  for (const s of [1, -1]) rw.add(box(0.006, 0.2, 0.006, lightMat, -2.482, 0.82, s * (Rr + 0.004)));

  // ---- wheels, brakes, suspension
  const rubber = std({ color: "#17171b", roughness: 0.82 }), sideC = canvas(1024, 1024), sideT = texture(sideC); paintSidewall(sideC, tyre);
  const sideMat = new THREE.MeshStandardMaterial({ map: sideT, transparent: true, roughness: 0.7, polygonOffset: true, polygonOffsetFactor: -2 });
  const rim = std({ color: "#25262d", roughness: 0.33, metalness: 0.88 }), barrelMat = std({ color: "#1c1d23", roughness: 0.4, metalness: 0.8, side: THREE.DoubleSide });
  const discC = canvas(1024, 64, (g) => { g.fillStyle = "#fff"; g.fillRect(0, 0, 1024, 64); g.fillStyle = "#555"; for (let r = 0; r < 5; r++) for (let i = 0; i < 128; i++) { g.beginPath(); g.arc(i * 8 + (r % 2) * 4, 8 + r * 12, 2.4, 0, 7); g.fill(); } });
  const discMat = std({ color: "#3a3431", roughness: 0.55, metalness: 0.35, emissive: "#ff3a06", emissiveIntensity: 0 }), discEdge = std({ map: texture(discC, [2, 1]), color: "#6b6460", roughness: 0.6, emissive: "#ff3a06", emissiveIntensity: 0 });
  const wheels = [], susp = part("suspension", [0, 0, 0]);
  const mkWheel = (x, s, rad, wid, name, ex) => {
    const g = part(name, ex), hub = live(new THREE.Group()); hub.position.set(x, rad, s * (0.95 - wid / 2)); g.add(hub);
    const spin = live(new THREE.Group()); hub.add(spin); const w = wid / 2, ri = 0.232, R0 = x > 0 ? 0.165 : 0.138;
    const prof = [[ri, -w * 0.88], [ri + 0.02, -w * 0.97], [rad * 0.8, -w], [rad * 0.93, -w * 0.955], [rad * 0.975, -w * 0.88], [rad * 0.993, -w * 0.74], [rad, -w * 0.4], [rad, w * 0.4], [rad * 0.993, w * 0.74], [rad * 0.975, w * 0.88], [rad * 0.93, w * 0.955], [rad * 0.8, w], [ri + 0.02, w * 0.97], [ri, w * 0.88]].map(([a, b]) => new THREE.Vector2(a, b));
    const ty = add(spin, new THREE.LatheGeometry(prof, 96), rubber); ty.rotation.x = Math.PI / 2;
    for (const k of [-0.34, -0.12, 0.12, 0.34]) { const t = add(spin, new THREE.TorusGeometry(rad + 0.0002, 0.0012, 4, 96), black); t.position.z = k * wid; }                                                   // wear marks
    const wall = live(add(spin, new THREE.RingGeometry(ri + 0.03, rad * 0.9, 90), sideMat)); wall.position.z = s * w * 1.006; if (s < 0) wall.rotation.y = Math.PI;
    { const uv = wall.geometry.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, 0.5 + (uv.getX(i) - 0.5) * 1.0, 0.5 + (uv.getY(i) - 0.5) * 1.0); }
    const barrel = add(spin, new THREE.CylinderGeometry(ri, ri, wid * 0.88, 72, 1, true), barrelMat); barrel.rotation.x = Math.PI / 2;
    const face = s * (w * 0.6);
    for (let i = 0; i < 9; i++) {                                 // forked spokes
      const a = (i / 9) * Math.PI * 2, at = (r, d, z) => V(Math.cos(a + d) * r, Math.sin(a + d) * r, z), k = at(0.135, 0, face + s * 0.012);
      spin.add(strut(at(0.04, 0, face), k, 0.011, rim)); for (const d of [-0.16, 0.16]) spin.add(strut(k, at(ri - 0.005, d, face + s * 0.03), 0.0085, rim));
    }
    const rr = add(spin, new THREE.TorusGeometry(ri - 0.003, 0.009, 12, 84), metal); rr.position.z = s * w * 0.86; const r2 = add(spin, new THREE.TorusGeometry(ri - 0.012, 0.005, 8, 84), rim); r2.position.z = s * w * 0.72;
    const nut = add(spin, new THREE.CylinderGeometry(0.03, 0.04, 0.05, 6), accent); nut.rotation.x = Math.PI / 2; nut.position.z = face + s * 0.028; const cap = add(spin, new THREE.CylinderGeometry(0.018, 0.018, 0.02, 20), metal); cap.rotation.x = Math.PI / 2; cap.position.z = face + s * 0.056;
    const dz = face - s * 0.07;                                   // carbon disc: two faces, drilled edge, titanium bell
    for (const o of [-1, 1]) { const f = add(spin, new THREE.RingGeometry(0.1, R0, 72, 3), discMat); f.position.z = dz + o * 0.017; if (o < 0) f.rotation.y = Math.PI; }
    const edge = add(spin, new THREE.CylinderGeometry(R0, R0, 0.034, 96, 1, true), discEdge); edge.rotation.x = Math.PI / 2; edge.position.z = dz;
    const bell = add(spin, new THREE.CylinderGeometry(0.1, 0.075, 0.05, 40, 1, true), dark); bell.rotation.x = Math.PI / 2; bell.position.z = dz + s * 0.02; for (let i = 0; i < 12; i++) { const a = (i / 12) * Math.PI * 2, b = add(spin, new THREE.CylinderGeometry(0.0055, 0.0055, 0.045, 10), metal); b.rotation.x = Math.PI / 2; b.position.set(Math.cos(a) * 0.1, Math.sin(a) * 0.1, dz); }
    const cg = new THREE.Group(); cg.position.set(0, 0, dz); cg.rotation.z = x > 0 ? 2.75 : 0.35; hub.add(cg);  // six-piston caliper
    add(cg, new THREE.TorusGeometry(R0 - 0.018, 0.034, 12, 26, 1.05), metal).scale.z = 1.35; for (let i = 0; i < 3; i++) for (const o of [-1, 1]) { const a = 0.2 + i * 0.32, p = add(cg, new THREE.CylinderGeometry(0.013, 0.013, 0.014, 18), dark); p.rotation.x = Math.PI / 2; p.position.set(Math.cos(a) * (R0 - 0.018), Math.sin(a) * (R0 - 0.018), o * 0.05); }
    const duct = add(hub, new THREE.CylinderGeometry(0.2, 0.205, 0.05, 48), carbon); duct.rotation.x = Math.PI / 2; duct.position.z = -s * w * 0.8;
    const scoop = add(hub, loft([{ x: 0.2, y: 0.02, w: 0.045, h: 0.09, e: 4 }, { x: 0.05, y: 0.01, w: 0.04, h: 0.1, e: 4 }], { rings: 6, seg: 24 }), carbon); scoop.position.z = -s * (w * 0.8 + 0.05); const hole = add(hub, new THREE.PlaneGeometry(0.075, 0.16), black); hole.rotation.y = Math.PI / 2; hole.position.set(0.203, 0.02, -s * (w * 0.8 + 0.05));
    for (let i = 0; i < 4; i++) add(hub, wing([{ z: -s * (w * 0.8 + 0.02), x: 0.06, y: -0.1 + i * 0.06, c: 0.15, a: 0.25 }, { z: -s * (w * 0.8 + 0.085), x: 0.05, y: -0.095 + i * 0.06, c: 0.11, a: 0.22 }].sort((a, b) => a.z - b.z), { spans: 5 }), carbon);                                                     // drum winglets
    wheels.push({ hub, spin, rad, front: x > 0, side: s });
    const z1 = s * (0.95 - wid * 0.95), F = x > 0, yb = F ? 0.215 : 0.185, yt = F ? 0.475 : 0.455, zi = F ? 0.195 : 0.13;
    for (const [a, b, c] of [[[x + 0.27, yt + 0.045], [x + 0.02, yt], 0.05], [[x - 0.32, yt + 0.015], [x - 0.02, yt], 0.05], [[x + 0.3, yb + 0.075], [x + 0.02, yb], 0.05], [[x - 0.32, yb + 0.06], [x - 0.02, yb], 0.05], [[x + (F ? 0.02 : -0.02), F ? 0.5 : 0.52], [x + 0.01, yb + 0.05], 0.034], [[x + (F ? 0.17 : -0.2), 0.33], [x + (F ? 0.13 : -0.15), 0.33], 0.038]])
      susp.add(arm(V(a[0], a[1], s * zi), V(b[0], b[1], z1), c, 0.014, carbon));
    susp.add(strut(V(x - 0.03, yb + 0.012, s * zi), V(x - 0.02, yb + 0.012, z1), 0.004, black));                                                                        // brake line and sensor loom
  };
  mkWheel(1.7, 1, 0.353, 0.28, "wheelFR", [0.25, 0, 0.75]); mkWheel(1.7, -1, 0.353, 0.28, "wheelFL", [0.25, 0, -0.75]);
  mkWheel(-1.7, 1, 0.355, 0.375, "wheelRR", [-0.25, 0, 0.75]); mkWheel(-1.7, -1, 0.355, 0.375, "wheelRL", [-0.25, 0, -0.75]);

  // ---- under the skin, coloured by system: orange electric, green battery, blue cooling, copper exhaust
  let glow = null, fire = null;
  if (internals) {
    const inn = part("internals", [0, 0.02, 0]); parts.internals.inner = true;
    const orange = std({ color: "#ff8a1f", roughness: 0.4, metalness: 0.3, emissive: "#ff6a00", emissiveIntensity: 0.12 }); glow = orange;
    const cable = std({ color: "#ff8a1f", roughness: 0.55 }), green = std({ color: "#2fbf71", roughness: 0.5, emissive: "#1f9f5a", emissiveIntensity: 0.22 }), blue = std({ color: "#3d8bfd", roughness: 0.45, metalness: 0.2 }), copper = std({ color: "#b98a5a", roughness: 0.33, metalness: 0.92 });
    const hot = std({ color: "#a8683c", roughness: 0.35, metalness: 0.9, emissive: "#ff4a10", emissiveIntensity: 0 }); fire = hot; const rubberTank = std({ color: "#2b2f3b", roughness: 0.75 }), finM = std({ map: finTexture(), roughness: 0.5, metalness: 0.6 }), suit = std({ color: "#dcdce2", roughness: 0.85 });
    const I = (geo, mat, p, r) => { const m = add(inn, geo, mat); if (p) m.position.set(...p); if (r) m.rotation.set(...r); return m; }, B = (w, h, d, mat, x, y, z, r) => { const m = box(w, h, d, mat, x, y, z); if (r) m.rotation.set(...r); inn.add(m); return m; }, cyl = (r, l, n = 28) => new THREE.CylinderGeometry(r, r, l, n), pipe = (pts, r, mat) => I(tube(pts, r, 40), mat);
    // driver, seat, pedals, steering
    I(sheet((u, v) => { const a = (v - 0.5) * 2.5, r = 0.2; return [-0.16 + u * 0.75, 0.62 - Math.sin(Math.min(1, u * 1.35) * Math.PI / 2) * 0.33 + (1 - Math.cos(a)) * 0.12, Math.sin(a) * r]; }, 26, 18), carbon);
    I(new THREE.CapsuleGeometry(0.125, 0.3, 8, 22), suit, [0.05, 0.5, 0], [0, 0, 0.95]); for (const s of [1, -1]) { inn.add(strut(V(0.28, 0.36, s * 0.08), V(0.85, 0.47, s * 0.1), 0.058, suit), strut(V(0.85, 0.47, s * 0.1), V(1.32, 0.38, s * 0.07), 0.046, suit)); I(new THREE.CapsuleGeometry(0.035, 0.09, 4, 12), black, [1.38, 0.4, s * 0.07], [0, 0, 0.25]); B(0.012, 0.13, 0.065, metal, 1.44, 0.4, s * 0.07, [0, 0, -0.2]); }
    inn.add(strut(V(0.68, 0.65, 0), V(1.55, 0.36, 0), 0.012, metal)); inn.add(strut(V(1.84, 0.33, -0.17), V(1.84, 0.33, 0.17), 0.022, dark)); for (const s of [1, -1]) { I(cyl(0.028, 0.16), dark, [1.6, 0.5, s * 0.07], [0, 0, Math.PI / 2]); I(cyl(0.02, 0.1), yellow, [1.52, 0.44, s * 0.1], [0, 0, Math.PI / 2]); I(cyl(0.022, 0.07), metal, [1.5, 0.33, s * 0.05], [0, 0, Math.PI / 2]); }
    // fuel cell and battery underneath it
    I(loft([{ x: -0.2, y: 0.43, w: 0.22, h: 0.17, e: 5 }, { x: -0.58, y: 0.45, w: 0.235, h: 0.2, e: 5 }], { rings: 8 }), rubberTank); for (let i = 0; i < 3; i++) B(0.02, 0.375, 0.47, black, -0.27 - i * 0.12, 0.442, 0); I(cyl(0.035, 0.03), metal, [-0.4, 0.655, 0.08]);
    B(0.4, 0.075, 0.42, dark, -0.38, 0.155, 0); for (let i = 0; i < 5; i++) for (let j = 0; j < 4; j++) B(0.062, 0.05, 0.085, green, -0.53 + i * 0.075, 0.2, -0.143 + j * 0.095); B(0.09, 0.05, 0.12, orange, -0.12, 0.2, 0);
    // V6: crankcase, heads, cam covers, coils, plenum with trumpets
    B(0.5, 0.17, 0.2, dark, -0.9, 0.29, 0); B(0.5, 0.05, 0.26, metal, -0.9, 0.2, 0); for (let i = 0; i < 6; i++) B(0.012, 0.18, 0.215, metal, -0.68 - i * 0.088, 0.29, 0);
    for (const s of [1, -1]) {
      B(0.47, 0.13, 0.115, metal, -0.9, 0.42, s * 0.12, [s * 0.78, 0, 0]); B(0.47, 0.035, 0.125, black, -0.9, 0.485, s * 0.187, [s * 0.78, 0, 0]);
      for (let i = 0; i < 3; i++) { const x = -0.74 - i * 0.16; I(cyl(0.014, 0.06, 12), cable, [x, 0.52, s * 0.212], [s * -0.78, 0, 0]); I(cyl(0.024, 0.1, 18), carbon, [x, 0.5, s * 0.055], [s * 0.35, 0, 0]); pipe([[x, 0.43, s * 0.19], [x - 0.03, 0.36, s * 0.27], [x - 0.12, 0.31, s * 0.275], [-1.16, 0.36, s * 0.21], [-1.24, 0.46, s * 0.09]], 0.0185, hot); }
      // cooling: radiator core with tanks, pipes to the engine, electronics box beside it
      const rx = 0.0, rz = s * 0.49, rg = new THREE.Group(); rg.position.set(rx, 0.415, rz); rg.rotation.z = 0.5; inn.add(rg); rg.add(box(0.44, 0.045, 0.34, finM, 0, 0, 0), box(0.44, 0.06, 0.026, blue, 0, 0, 0.18), box(0.44, 0.06, 0.026, blue, 0, 0, -0.18), box(0.44, 0.02, 0.34, dark, 0, -0.045, 0));
      pipe([[-0.18, 0.33, s * 0.34], [-0.4, 0.3, s * 0.3], [-0.62, 0.32, s * 0.24], [-0.68, 0.36, s * 0.15]], 0.021, blue); pipe([[0.18, 0.5, s * 0.33], [-0.1, 0.42, s * 0.3], [-0.45, 0.24, s * 0.27], [-0.68, 0.24, s * 0.14]], 0.018, blue);
      B(0.2, 0.06, 0.14, s > 0 ? metal : orange, -0.42, 0.33, s * 0.44); for (let i = 0; i < 5; i++) B(0.014, 0.022, 0.018, black, -0.5 + i * 0.04, 0.372, s * 0.4); pipe([[-0.42, 0.37, s * 0.4], [-0.5, 0.42, s * 0.3], [-0.66, 0.4, s * 0.22]], 0.009, s > 0 ? black : cable);
      // rear suspension internals and driveshafts
      I(cyl(0.026, 0.2), dark, [-1.62, 0.47, s * 0.06], [0, 0, Math.PI / 2]); I(cyl(0.017, 0.12), yellow, [-1.47, 0.455, s * 0.085], [0, 0, Math.PI / 2]);
      inn.add(strut(V(-1.7, 0.345, s * 0.12), V(-1.7, 0.352, s * 0.62), 0.017, metal)); I(cyl(0.042, 0.06), black, [-1.7, 0.345, s * 0.15], [Math.PI / 2, 0, 0]); I(cyl(0.038, 0.05), black, [-1.7, 0.352, s * 0.6], [Math.PI / 2, 0, 0]);
    }
    I(loft([{ x: -0.66, y: 0.575, w: 0.06, h: 0.05, e: 3 }, { x: -0.75, y: 0.58, w: 0.095, h: 0.062, e: 3 }, { x: -1.08, y: 0.575, w: 0.09, h: 0.055, e: 3 }, { x: -1.14, y: 0.57, w: 0.05, h: 0.04, e: 3 }], { rings: 18 }), carbon);
    pipe([[-0.2, 0.83, 0], [-0.4, 0.8, 0], [-0.62, 0.74, 0], [-1.05, 0.68, 0], [-1.24, 0.6, 0]], 0.05, carbon);                                                              // airbox duct to the compressor
    // turbocharger: compressor, shaft, turbine; charge air back to the plenum; single exhaust
    const snail = (x, mat, r) => { I(new THREE.TorusGeometry(r, r * 0.52, 18, 40), mat, [x, 0.52, 0], [0, Math.PI / 2, 0]); I(cyl(r * 0.8, 0.05), mat, [x, 0.52, 0], [0, 0, Math.PI / 2]); }; snail(-1.22, metal, 0.062); snail(-1.33, hot, 0.055); I(cyl(0.024, 0.12), dark, [-1.275, 0.52, 0], [0, 0, Math.PI / 2]);
    pipe([[-1.22, 0.46, 0.06], [-1.16, 0.5, 0.12], [-1.12, 0.57, 0.05]], 0.026, metal); pipe([[-1.36, 0.52, 0], [-1.6, 0.5, 0], [-2.0, 0.455, 0], [-2.2, 0.45, 0]], 0.044, hot); pipe([[-1.34, 0.47, 0.05], [-1.6, 0.45, 0.07], [-2.1, 0.43, 0.06]], 0.014, copper);
    // MGU-K on the side of the crankcase, with its high-voltage cable
    I(cyl(0.072, 0.21, 36), orange, [-0.84, 0.215, 0.2], [0, 0, Math.PI / 2]); for (let i = 0; i < 6; i++) I(new THREE.TorusGeometry(0.073, 0.004, 8, 36), dark, [-0.76 - i * 0.032, 0.215, 0.2], [0, Math.PI / 2, 0]); I(cyl(0.05, 0.05), dark, [-0.7, 0.215, 0.2], [0, 0, Math.PI / 2]); pipe([[-0.55, 0.19, 0.2], [-0.62, 0.15, 0.24], [-0.72, 0.17, 0.26]], 0.014, cable);
    // gearbox: ribbed case, gear cluster and clutch
    I(loft([{ x: -1.18, y: 0.3, w: 0.125, h: 0.12, e: 3.5 }, { x: -1.6, y: 0.31, w: 0.115, h: 0.125, e: 3.2 }, { x: -1.98, y: 0.34, w: 0.055, h: 0.06, e: 2.6 }], { rings: 20 }), dark); for (let i = 0; i < 6; i++) { const k = i / 5; I(new THREE.TorusGeometry(0.125 - k * 0.035, 0.006, 8, 40), metal, [-1.24 - i * 0.12, 0.305 + k * 0.02, 0], [0, Math.PI / 2, 0]); }
    for (let i = 0; i < 8; i++) { I(cyl(0.05 + i * 0.0035, 0.016, 26), metal, [-1.28 - i * 0.034, 0.22 - 0.0, -0.17], [0, 0, Math.PI / 2]); } inn.add(strut(V(-1.24, 0.22, -0.17), V(-1.56, 0.22, -0.17), 0.012, metal));
    // hydraulics, oil tank, main loom
    I(new THREE.CapsuleGeometry(0.045, 0.14, 6, 18), metal, [-0.62, 0.42, -0.27]); I(cyl(0.03, 0.12), blue, [-1.12, 0.24, -0.17], [0, 0, Math.PI / 2]); pipe([[1.5, 0.52, 0.12], [1.0, 0.56, 0.2], [0.4, 0.5, 0.29], [-0.3, 0.32, 0.29], [-0.9, 0.24, 0.13], [-1.7, 0.42, 0.08]], 0.008, black); pipe([[1.5, 0.52, -0.12], [1.0, 0.56, -0.2], [0.4, 0.5, -0.29], [-0.3, 0.32, -0.29], [-0.9, 0.24, -0.13]], 0.006, yellow);
  }
  // bake static parts, then lift the moving groups' own meshes
  for (const p of Object.values(parts)) { p.g.traverse((o) => { if (o !== p.g && o.userData.live && o.isGroup) bakeLater.push(o); }); bake(p.g); }
  bakeLater.splice(0).forEach((g) => { if (g !== wheel) bake(g); });
  if (shadows) car.traverse((o) => { if (o.isMesh && ![finMat, noseMat, sideMat].includes(o.material)) { o.castShadow = true; o.receiveShadow = true; } });

  let ledN = -1, dashKey = "";
  return {
    group: car, parts, wheels, discMat, discEdge, lightMat, flaps: flapGroups, rflap, glow, fire, bodyMats,
    setLivery(col, codeTxt, numTxt) { paintAll(col); accent.color.set(col); finTex.userData.set(numTxt || codeTxt, "#ffffff"); noseTex.userData.set(codeTxt, "#ffffff"); },
    setTyre(c) { paintSidewall(sideC, c); sideT.needsUpdate = true; },
    setExplode(k) { for (const p of Object.values(parts)) p.g.position.copy(p.ex).multiplyScalar(k); },
    setXray(k) { for (const m of bodyMats) { const on = k > 0.01; if (m.transparent !== on) { m.transparent = on; m.needsUpdate = true; } m.opacity = 1 - 0.9 * k; m.depthWrite = k < 0.5; } },
    setAero(k) { flapGroups.forEach((p, i) => { p.rotation.z = (i % 2 ? 0.46 : 0.24) * k; }); rflap.rotation.z = 0.5 * k; },      // 0 = corner mode, 1 = straight mode
    /** Steering-wheel display and shift lights. */
    setDash(speed, gear, rpm) {
      const n = Math.round(Math.min(Math.max((rpm - 9000) / 3000, 0), 1) * 15); if (n !== ledN) { ledN = n; leds.forEach((m, i) => m.material.color.set(i < n ? (i < 5 ? "#30d158" : i < 10 ? "#ff3b30" : "#4d7dff") : "#22242c")); }
      const key = `${gear}|${Math.round(speed / 2)}`; if (key === dashKey) return; dashKey = key; const g = dashC.getContext("2d"); g.fillStyle = "#05070c"; g.fillRect(0, 0, 256, 128); g.textBaseline = "middle"; g.textAlign = "center"; g.fillStyle = "#ffffff"; g.font = '700 112px "Saira Extra Condensed", sans-serif'; g.fillText(gear || "N", 128, 70); g.fillStyle = "#7fe3ff"; g.font = '700 46px "Saira Extra Condensed", sans-serif'; g.fillText(Math.round(speed), 48, 68); g.fillStyle = "#ffd12e"; g.fillText((rpm / 1000).toFixed(1), 208, 68); dashT.needsUpdate = true;
    },
  };
}
const bakeLater = [];

/** A tiny low-cost car for the whole-grid view. */
export function buildMini(color, shared) {
  const g = new THREE.Group(), mat = new THREE.MeshStandardMaterial({ color, roughness: 0.4, metalness: 0.2, emissive: color, emissiveIntensity: 0.35 });
  g.add(new THREE.Mesh(shared.body, mat), new THREE.Mesh(shared.wheels, shared.rubber)); g.userData.mat = mat; return g;
}
export function miniShared() {
  const merge = (list) => {
    const pos = [], nor = [], idx = []; let o = 0;
    for (const g of list) { const p = g.attributes.position, n = g.attributes.normal; pos.push(...p.array); nor.push(...n.array); for (const i of g.index.array) idx.push(i + o); o += p.count; }
    const m = new THREE.BufferGeometry(); m.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); m.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); m.setIndex(idx); return m;
  };
  const b = (w, h, d, x, y, z) => new THREE.BoxGeometry(w, h, d).translate(x, y, z);
  const body = merge([
    loft([{ x: 2.5, y: 0.25, w: 0.06, h: 0.03 }, { x: 1.5, y: 0.42, w: 0.21, h: 0.15 }, { x: 0.4, y: 0.45, w: 0.34, h: 0.2 }, { x: -0.6, y: 0.62, w: 0.26, h: 0.32 }, { x: -2.1, y: 0.4, w: 0.07, h: 0.1 }], { rings: 18, seg: 14 }),
    loft([{ x: 0.5, y: 0.42, w: 0.66, h: 0.12, e: 4 }, { x: -0.4, y: 0.36, w: 0.7, h: 0.17, e: 4 }, { x: -1.4, y: 0.24, w: 0.35, h: 0.1 }], { rings: 8, seg: 14 }),
    b(0.4, 0.05, 1.8, 2.3, 0.15, 0), b(0.35, 0.05, 1.04, -2.25, 0.88, 0), b(0.4, 0.5, 0.03, -2.25, 0.7, 0.52), b(0.4, 0.5, 0.03, -2.25, 0.7, -0.52)]);
  const wh = [];
  for (const [x, w] of [[1.7, 0.28], [-1.7, 0.375]]) for (const s of [1, -1]) wh.push(new THREE.CylinderGeometry(0.355, 0.355, w, 18).rotateX(Math.PI / 2).translate(x, 0.355, s * (0.95 - w / 2)));
  return { body, wheels: merge(wh), rubber: new THREE.MeshStandardMaterial({ color: "#101014", roughness: 0.9 }) };
}
