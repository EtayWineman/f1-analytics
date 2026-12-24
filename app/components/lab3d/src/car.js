// A generic 2026-proportioned Grand Prix car, built entirely from code (no model files, no real team's design).
// Units are metres. +x is forward, +y is up, +z is the car's right-hand side.
import * as THREE from "three";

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

// ---------------------------------------------------------------- textures
function canvas(w, h, draw) { const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h); return c; }
function carbonTexture() {
  const c = canvas(64, 64, (g) => {
    g.fillStyle = "#17171c"; g.fillRect(0, 0, 64, 64);
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { g.fillStyle = (i + j) % 2 ? "#1d1d23" : "#131317"; g.fillRect(i * 16, j * 16, 16, 16); }
  });
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(14, 14); t.colorSpace = THREE.SRGBColorSpace; return t;
}
const lum = (hex) => { const c = new THREE.Color(hex); return 0.3 * c.r + 0.59 * c.g + 0.11 * c.b; };

/** Side-projected paint: team colour over carbon, with a pale pinstripe between them. */
function paintLivery(c, color) {
  const g = c.getContext("2d"), W = c.width, H = c.height, X = (x) => ((x + 2.75) / 5.5) * W, Y = (y) => H - (y / 1.1) * H;
  const base = new THREE.Color(color), deep = "#" + base.clone().multiplyScalar(0.55).getHexString();
  const grd = g.createLinearGradient(X(2.6), 0, X(-2.2), 0);
  grd.addColorStop(0, color); grd.addColorStop(0.55, color); grd.addColorStop(1, deep);
  g.fillStyle = grd; g.fillRect(0, 0, W, H);
  const sweep = (o) => {
    g.beginPath(); g.moveTo(X(2.75), Y(0.255 + o)); g.lineTo(X(2.1), Y(0.31 + o));
    g.bezierCurveTo(X(1.5), Y(0.36 + o), X(1.0), Y(0.34 + o), X(0.55), Y(0.33 + o));
    g.bezierCurveTo(X(0), Y(0.32 + o), X(-0.4), Y(0.34 + o), X(-0.8), Y(0.43 + o));
    g.bezierCurveTo(X(-1.2), Y(0.53 + o), X(-1.5), Y(0.72 + o), X(-1.75), Y(1.1 + o));
    g.lineTo(X(-2.75), Y(1.1)); g.lineTo(X(-2.75), Y(0)); g.lineTo(X(2.75), Y(0)); g.closePath();
  };
  sweep(0.028); g.fillStyle = "#f3f3f6"; g.fill();
  sweep(0); g.fillStyle = "#15151b"; g.fill();
}
function decal(text, color, w = 512, h = 256) {
  const c = canvas(w, h, () => {}), t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  t.userData = { set(txt, col) {
    const g = c.getContext("2d"); g.clearRect(0, 0, w, h); g.fillStyle = col; g.textAlign = "center"; g.textBaseline = "middle";
    g.font = `italic 700 ${h * 0.86}px "Titillium Web", sans-serif`; g.fillText(txt, w / 2, h * 0.53, w * 0.94); t.needsUpdate = true;
  } };
  t.userData.set(text, color); return t;
}

// ---------------------------------------------------------------- the car
export function buildCar({ color = "#3671C6", code = "F1", num = "1", tyre = "SOFT", internals = true, shadows = true } = {}) {
  const car = new THREE.Group(), parts = {}, bodyMats = [];
  const part = (name, ex) => { const g = new THREE.Group(); g.name = name; car.add(g); parts[name] = { g, ex: V(...ex) }; return g; };

  const liveryCanvas = canvas(2048, 512, () => {}); paintLivery(liveryCanvas, color);
  const liveryTex = new THREE.CanvasTexture(liveryCanvas); liveryTex.colorSpace = THREE.SRGBColorSpace; liveryTex.anisotropy = 8;
  const paint = new THREE.MeshPhysicalMaterial({ map: liveryTex, roughness: 0.34, metalness: 0.25, clearcoat: 1, clearcoatRoughness: 0.08, side: THREE.DoubleSide });
  const accent = new THREE.MeshPhysicalMaterial({ color, roughness: 0.34, metalness: 0.25, clearcoat: 1, clearcoatRoughness: 0.08, side: THREE.DoubleSide });
  const carbon = new THREE.MeshPhysicalMaterial({ map: carbonTexture(), roughness: 0.62, metalness: 0.1, clearcoat: 0.22, clearcoatRoughness: 0.4, side: THREE.DoubleSide });
  const black = new THREE.MeshStandardMaterial({ color: "#0c0c10", roughness: 0.75, side: THREE.DoubleSide });
  const metal = new THREE.MeshStandardMaterial({ color: "#a9adb6", roughness: 0.32, metalness: 0.95 });
  const dark = new THREE.MeshStandardMaterial({ color: "#3a3c44", roughness: 0.45, metalness: 0.8 });
  bodyMats.push(paint, accent, carbon);
  const add = (g, geo, mat, name) => { const m = new THREE.Mesh(geo, mat); if (name) m.name = name; g.add(m); return m; };

  // chassis and nose
  const nose = part("nose", [0.75, 0.05, 0]);
  add(nose, loft([
    { x: 2.52, y: 0.235, w: 0.05, h: 0.022, e: 2.2 }, { x: 2.44, y: 0.245, w: 0.105, h: 0.045, e: 2.4 }, { x: 2.2, y: 0.29, w: 0.135, h: 0.068, e: 2.6 },
    { x: 1.95, y: 0.345, w: 0.16, h: 0.095, e: 2.8 }, { x: 1.72, y: 0.39, w: 0.185, h: 0.122, e: 3 }], { rings: 40 }), paint);
  const chassis = part("chassis", [0, 0, 0]);
  add(chassis, loft([
    { x: 1.72, y: 0.39, w: 0.185, h: 0.122, e: 3 }, { x: 1.4, y: 0.43, w: 0.215, h: 0.155, e: 3.1 }, { x: 1.0, y: 0.45, w: 0.27, h: 0.185, e: 3.2 },
    { x: 0.6, y: 0.445, w: 0.325, h: 0.2, e: 3.2 }, { x: 0.2, y: 0.44, w: 0.35, h: 0.205, e: 3.1 }, { x: -0.35, y: 0.44, w: 0.34, h: 0.21, e: 3 }], { rings: 56 }), paint);
  // cockpit: dark opening, padded collar, headrest, steering wheel
  const opening = add(chassis, new THREE.SphereGeometry(1, 40, 20), black); opening.scale.set(0.44, 0.028, 0.225); opening.position.set(0.31, 0.64, 0);
  add(chassis, tube([[0.72, 0.655, 0.1], [0.45, 0.665, 0.225], [0.05, 0.7, 0.245], [-0.16, 0.735, 0.17], [-0.2, 0.75, 0], [-0.16, 0.735, -0.17], [0.05, 0.7, -0.245], [0.45, 0.665, -0.225], [0.72, 0.655, -0.1]], 0.042, 90), paint);
  add(chassis, tube([[0.42, 0.69, 0.17], [0.12, 0.735, 0.19], [-0.06, 0.755, 0.12], [-0.1, 0.76, 0], [-0.06, 0.755, -0.12], [0.12, 0.735, -0.19], [0.42, 0.69, -0.17]], 0.036, 70), black);
  const wheel = new THREE.Group(); wheel.position.set(0.52, 0.675, 0); wheel.rotation.z = 0.35; chassis.add(wheel);
  wheel.add(box(0.025, 0.11, 0.17, carbon, 0, 0, 0)); wheel.add(box(0.03, 0.13, 0.03, black, 0, 0, 0.1), box(0.03, 0.13, 0.03, black, 0, 0, -0.1));
  const lcd = box(0.004, 0.04, 0.075, new THREE.MeshBasicMaterial({ color: "#7fe3ff" }), -0.016, 0.018, 0); wheel.add(lcd);
  // driver
  const driver = part("driver", [0, 0.55, 0]);
  const helmet = add(driver, new THREE.SphereGeometry(0.135, 36, 28), accent); helmet.scale.set(1.12, 1.05, 0.95); helmet.position.set(0.1, 0.785, 0);
  const visor = add(driver, new THREE.SphereGeometry(0.139, 36, 16, -0.95, 1.9, 1.15, 0.55), new THREE.MeshPhysicalMaterial({ color: "#0a0a12", roughness: 0.05, metalness: 0.6, clearcoat: 1 }));
  visor.scale.copy(helmet.scale); visor.position.copy(helmet.position); visor.rotation.y = Math.PI / 2 + Math.PI / 2 - 0.0; visor.rotation.y = Math.PI;
  const band = add(driver, new THREE.TorusGeometry(0.128, 0.012, 10, 40), new THREE.MeshStandardMaterial({ color: "#f3f3f6", roughness: 0.4 })); band.rotation.x = Math.PI / 2; band.scale.set(1.1, 0.93, 1); band.position.set(0.095, 0.845, 0);
  if (internals) {
    const suit = new THREE.MeshStandardMaterial({ color: "#d9d9df", roughness: 0.8 });
    const torso = add(driver, new THREE.CapsuleGeometry(0.13, 0.32, 6, 18), suit); torso.position.set(0.0, 0.5, 0); torso.rotation.z = 0.75; torso.visible = false; torso.name = "torso";
  }
  // halo
  const halo = part("halo", [0, 0.85, 0]);
  add(halo, tube([[-0.24, 0.7, 0.265], [-0.1, 0.815, 0.27], [0.2, 0.875, 0.262], [0.55, 0.885, 0.2], [0.76, 0.872, 0.09], [0.81, 0.868, 0], [0.76, 0.872, -0.09], [0.55, 0.885, -0.2], [0.2, 0.875, -0.262], [-0.1, 0.815, -0.27], [-0.24, 0.7, -0.265]], 0.027, 110), carbon);
  const pil = add(halo, tube([[0.81, 0.868, 0], [0.9, 0.78, 0], [0.97, 0.62, 0]], 0.022, 20), carbon); pil.scale.z = 0.7;
  // engine cover with airbox and fin
  const cover = part("cover", [-0.15, 0.75, 0]);
  add(cover, loft([
    { x: -0.17, y: 0.835, w: 0.105, h: 0.098, e: 2.6 }, { x: -0.3, y: 0.8, w: 0.135, h: 0.14, e: 2.6 }, { x: -0.6, y: 0.68, w: 0.215, h: 0.23, e: 2.5 },
    { x: -1.0, y: 0.585, w: 0.225, h: 0.265, e: 2.4 }, { x: -1.4, y: 0.5, w: 0.165, h: 0.22, e: 2.3 }, { x: -1.8, y: 0.43, w: 0.1, h: 0.14, e: 2.2 },
    { x: -2.12, y: 0.39, w: 0.06, h: 0.075, e: 2.2 }], { rings: 70 }), paint);
  const mouth = add(cover, new THREE.CircleGeometry(1, 36), black); mouth.scale.set(0.082, 0.076, 1); mouth.rotation.y = Math.PI / 2; mouth.position.set(-0.166, 0.838, 0);
  const lip = add(cover, new THREE.TorusGeometry(0.092, 0.012, 10, 40), carbon); lip.rotation.y = Math.PI / 2; lip.scale.set(1, 0.93, 1); lip.position.set(-0.168, 0.837, 0);
  add(cover, plate([[-0.55, 0.88], [-1.0, 0.85], [-1.95, 0.8], [-2.02, 0.76], [-1.98, 0.5], [-1.6, 0.52], [-1.0, 0.7]], 0.008), paint);
  const finTex = decal(num || code, "#ffffff"), noseTex = decal(code, "#ffffff");
  const finMat = new THREE.MeshBasicMaterial({ map: finTex, transparent: true, depthWrite: false });
  for (const s of [1, -1]) {                                  // race number on the fin, readable from both sides
    const m = add(cover, new THREE.PlaneGeometry(0.44, 0.2), finMat); m.position.set(-1.62, 0.69, s * 0.0115); if (s < 0) m.rotation.y = Math.PI;
    if (s > 0) m.rotation.y = 0; m.renderOrder = 3;
  }
  // roll-hoop camera and telemetry antenna
  const tcam = part("tcam", [0, 1.0, 0]);
  tcam.add(box(0.05, 0.07, 0.03, carbon, -0.28, 0.955, 0)); tcam.add(box(0.11, 0.04, 0.2, new THREE.MeshStandardMaterial({ color: "#ffd12e", roughness: 0.45 }), -0.27, 0.985, 0));
  tcam.add(strut(V(1.28, 0.585, 0), V(1.25, 0.72, 0), 0.006, black)); tcam.add(strut(V(1.45, 0.565, 0), V(1.47, 0.63, 0), 0.007, metal));
  // sidepods
  for (const s of [1, -1]) {
    const pod = part(s > 0 ? "podR" : "podL", [0, 0.12, s * 0.75]);
    add(pod, loft([
      { x: 0.5, y: 0.505, z: s * 0.5, w: 0.19, h: 0.088, e: 4, u: 0.05 }, { x: 0.36, y: 0.49, z: s * 0.51, w: 0.215, h: 0.115, e: 3.6, u: 0.2 },
      { x: 0.05, y: 0.45, z: s * 0.51, w: 0.235, h: 0.165, e: 3.1, u: 0.42 }, { x: -0.4, y: 0.4, z: s * 0.49, w: 0.24, h: 0.18, e: 2.9, u: 0.42 },
      { x: -0.85, y: 0.33, z: s * 0.42, w: 0.215, h: 0.16, e: 2.7, u: 0.3 }, { x: -1.3, y: 0.25, z: s * 0.31, w: 0.15, h: 0.115, e: 2.5, u: 0.1 },
      { x: -1.62, y: 0.195, z: s * 0.22, w: 0.08, h: 0.06, e: 2.3 }], { rings: 60 }), paint);
    const inlet = add(pod, new THREE.PlaneGeometry(0.33, 0.135), black); inlet.rotation.y = Math.PI / 2; inlet.position.set(0.507, 0.505, s * 0.5);
    for (let i = 0; i < 6; i++) { const l = box(0.09, 0.006, 0.012, black, -0.45 - i * 0.085, 0.575 - i * 0.021, s * (0.55 - i * 0.012)); l.rotation.set(s * 0.25, s * 0.5, -0.2); pod.add(l); }
    // mirror
    const mir = add(pod, loft([{ x: 0.7, y: 0.71, z: s * 0.52, w: 0.03, h: 0.012 }, { x: 0.66, y: 0.71, z: s * 0.52, w: 0.085, h: 0.03, e: 3 }, { x: 0.585, y: 0.71, z: s * 0.52, w: 0.095, h: 0.036, e: 4 }], { rings: 12, seg: 24 }), accent);
    mir.name = "mirror"; pod.add(strut(V(0.63, 0.69, s * 0.46), V(0.66, 0.6, s * 0.3), 0.008, carbon), strut(V(0.62, 0.68, s * 0.53), V(0.44, 0.59, s * 0.53), 0.007, carbon));
  }
  // floor, floor boards and diffuser
  const floor = part("floor", [0, -0.42, 0]);
  const fs = new THREE.Shape(); const half = [[1.12, 0.1], [0.98, 0.3], [0.72, 0.56], [0.5, 0.66], [-0.2, 0.7], [-1.0, 0.7], [-1.22, 0.62], [-1.32, 0.45], [-1.9, 0.43]];
  half.forEach(([x, z], i) => (i ? fs.lineTo(x, z) : fs.moveTo(x, z))); [...half].reverse().forEach(([x, z]) => fs.lineTo(x, -z));
  const fg = new THREE.ExtrudeGeometry(fs, { depth: 0.022, bevelEnabled: true, bevelSize: 0.006, bevelThickness: 0.005, bevelSegments: 2 }); fg.rotateX(Math.PI / 2); fg.translate(0, 0.085, 0); add(floor, fg, carbon);
  add(floor, plate([[1.1, 0.03], [1.1, 0.05], [-1.6, 0.05], [-1.6, 0.03]], 0.3, 0.002), new THREE.MeshStandardMaterial({ color: "#5a4632", roughness: 0.9 }), "plank");
  for (const s of [1, -1]) {
    for (let i = 0; i < 3; i++) { const b = add(floor, plate([[0, 0], [-0.3, 0], [-0.34, 0.2 - i * 0.03], [-0.06, 0.24 - i * 0.03]], 0.006, 0.002), carbon); b.position.set(0.95 - i * 0.13, 0.085, s * (0.4 + i * 0.105)); b.rotation.y = s * 0.3; }
    const edge = add(floor, plate([[0.3, 0.09], [-0.9, 0.09], [-1.0, 0.125], [0.2, 0.115]], 0.006, 0.002), accent); edge.position.z = s * 0.7;
  }
  const dif = add(floor, new THREE.BoxGeometry(0.52, 0.012, 0.88), carbon); dif.position.set(-2.1, 0.155, 0); dif.rotation.z = -0.36;
  for (let i = -3; i <= 3; i++) add(floor, plate([[-1.85, 0.065], [-2.34, 0.09], [-2.34, 0.235], [-1.85, 0.075]], 0.007, 0.001), carbon).position.z = i * 0.143;
  // front wing: fixed main plane plus two active flaps
  const fw = part("frontWing", [1.25, -0.05, 0]), H = 0.92;
  const fwSt = (dx, y0, c, a, tipA) => [-1, -0.75, -0.4, -0.13, 0, 0.13, 0.4, 0.75, 1].map((k) => { const q = Math.abs(k); return { z: k * H, x: 2.62 - dx - 0.2 * q * q, y: y0 + 0.012 * q + (q < 0.2 ? 0.022 : 0), c: c * (1 - 0.12 * q), a: q < 0.2 ? a * 0.55 : a + (tipA - a) * q }; });
  add(fw, wing(fwSt(0, 0.11, 0.27, 0.05, 0.09), { thick: 0.075, camber: 0.05 }), carbon);
  const flapGroups = [], flap = (dx, y0, c, a, tip, side, mat) => {
    const piv = new THREE.Group(), px = 2.62 - dx - 0.08, py = y0; piv.position.set(px, py, 0);
    const st = [0.16, 0.35, 0.6, 0.85, 1].map((q) => ({ z: side * q * (H - 0.012), x: 2.62 - dx - 0.2 * q * q - px, y: 0.012 * q, c: c * (1 - 0.1 * q), a: a + (tip - a) * q }));
    if (side < 0) st.reverse(); const m = new THREE.Mesh(wing(st, { thick: 0.06, camber: 0.09, spans: 26 }), mat); piv.add(m); fw.add(piv); flapGroups.push(piv); return piv;
  };
  for (const s of [1, -1]) { flap(0.215, 0.145, 0.19, 0.42, 0.34, s, accent); flap(0.35, 0.225, 0.15, 0.62, 0.5, s, accent); }
  for (const s of [1, -1]) {
    const ep = add(fw, plate([[2.44, 0.07], [2.38, 0.16], [2.08, 0.28], [1.94, 0.275], [1.9, 0.07]], 0.012), accent); ep.position.z = s * (H + 0.004);
    const foot = add(fw, wing([{ z: s * (H - 0.02), x: 2.46, y: 0.075, c: 0.56, a: 0.02 }, { z: s * (H + 0.04), x: 2.36, y: 0.075, c: 0.44, a: 0.02 }].sort((a, b) => a.z - b.z), { thick: 0.03, camber: 0.02, spans: 4 }), carbon); foot.name = "foot";
    fw.add(strut(V(2.42, 0.215, s * 0.08), V(2.46, 0.125, s * 0.085), 0.012, carbon, 0.5));
  }
  // rear wing: main plane plus active flap
  const rw = part("rearWing", [-0.95, 0.2, 0]), R = 0.52;
  const span = (x, y, c, a) => [-1, -0.5, 0, 0.5, 1].map((k) => ({ z: k * R, x, y: y - 0.012 * (1 - k * k), c, a }));
  add(rw, wing(span(-2.02, 0.79, 0.27, 0.16), { thick: 0.07, camber: 0.1 }), carbon);
  const rflap = new THREE.Group(); rflap.position.set(-2.45, 0.955, 0); rw.add(rflap);
  add(rflap, wing(span(0.2, -0.105, 0.225, 0.56), { thick: 0.07, camber: 0.09 }), accent);
  for (const s of [1, -1]) {
    const e = add(rw, plate([[-1.98, 0.6], [-1.96, 0.88], [-2.04, 0.965], [-2.48, 0.975], [-2.5, 0.72], [-2.4, 0.38], [-2.28, 0.3], [-2.16, 0.42]], 0.012), accent); e.position.z = s * (R + 0.004);
    add(rw, plate([[-2.16, 0.42], [-2.28, 0.3], [-2.4, 0.38], [-2.45, 0.56], [-2.06, 0.56]], 0.034, 0.002), carbon).position.z = s * (R + 0.004);
  }
  add(rw, plate([[-2.0, 0.42], [-2.1, 0.79], [-2.2, 0.8], [-2.17, 0.42]], 0.016), carbon);
  const tail = add(rw, loft([{ x: -2.0, y: 0.36, w: 0.055, h: 0.06 }, { x: -2.3, y: 0.34, w: 0.045, h: 0.045 }, { x: -2.52, y: 0.33, w: 0.035, h: 0.035 }], { rings: 10, seg: 24 }), carbon); tail.name = "tail";
  const lightMat = new THREE.MeshStandardMaterial({ color: "#300", emissive: "#ff1a1a", emissiveIntensity: 0.6 });
  rw.add(box(0.012, 0.055, 0.05, lightMat, -2.526, 0.33, 0));

  // wheels
  const rubber = new THREE.MeshStandardMaterial({ color: "#16161a", roughness: 0.86 }), stripe = new THREE.MeshStandardMaterial({ color: TYRE[tyre] || "#888", roughness: 0.6 });
  const rim = new THREE.MeshStandardMaterial({ color: "#23242b", roughness: 0.35, metalness: 0.85 });
  const discMat = new THREE.MeshStandardMaterial({ color: "#2a2422", roughness: 0.6, metalness: 0.4, emissive: "#ff3a06", emissiveIntensity: 0 });
  const wheels = [], susp = part("suspension", [0, 0, 0]);
  const mkWheel = (x, s, rad, wid, name, ex) => {
    const g = part(name, ex), hub = new THREE.Group(); hub.position.set(x, rad, s * (0.95 - wid / 2)); g.add(hub);
    const spin = new THREE.Group(); hub.add(spin); const w = wid / 2, ri = 0.232;
    const prof = [[ri, -w * 0.88], [ri + 0.02, -w * 0.97], [rad * 0.82, -w], [rad * 0.955, -w * 0.93], [rad * 0.992, -w * 0.78], [rad, -w * 0.4], [rad, w * 0.4], [rad * 0.992, w * 0.78], [rad * 0.955, w * 0.93], [rad * 0.82, w], [ri + 0.02, w * 0.97], [ri, w * 0.88]].map(([a, b]) => new THREE.Vector2(a, b));
    const tyreM = new THREE.Mesh(new THREE.LatheGeometry(prof, 72), rubber); tyreM.rotation.x = Math.PI / 2; spin.add(tyreM);
    for (const q of [1]) {                                    // compound band, broken in two arcs so rotation is visible
      for (const a0 of [0.35, 0.35 + Math.PI]) {
        const b = new THREE.Mesh(new THREE.RingGeometry(rad * 0.835, rad * 0.875, 48, 1, a0, Math.PI - 0.7), stripe); b.position.z = s * q * (w * 1.004); if (s < 0) b.rotation.y = Math.PI; spin.add(b);
      }
      const lab = new THREE.Mesh(new THREE.RingGeometry(ri + 0.008, ri + 0.016, 60), stripe); lab.position.z = s * (w * 0.985); if (s < 0) lab.rotation.y = Math.PI; spin.add(lab);
    }
    const barrel = new THREE.Mesh(new THREE.CylinderGeometry(ri, ri, wid * 0.88, 60, 1, true), new THREE.MeshStandardMaterial({ color: "#1c1d23", roughness: 0.4, metalness: 0.8, side: THREE.DoubleSide })); barrel.rotation.x = Math.PI / 2; spin.add(barrel);
    const face = s * (w * 0.62);
    for (let i = 0; i < 10; i++) for (const d of [-0.075, 0.075]) {
      const a = (i / 10) * Math.PI * 2, p0 = V(Math.cos(a) * 0.045, Math.sin(a) * 0.045, face), p1 = V(Math.cos(a + d * 1.6) * (ri - 0.006), Math.sin(a + d * 1.6) * (ri - 0.006), face + s * 0.02);
      spin.add(strut(p0, p1, 0.0085, rim));
    }
    const rr = new THREE.Mesh(new THREE.TorusGeometry(ri - 0.004, 0.009, 10, 72), metal); rr.position.z = s * w * 0.86; spin.add(rr);
    const nut = new THREE.Mesh(new THREE.CylinderGeometry(0.034, 0.042, 0.05, 6), accent); nut.rotation.x = Math.PI / 2; nut.position.z = face + s * 0.02; spin.add(nut);
    const disc = new THREE.Mesh(new THREE.CylinderGeometry(0.164, 0.164, 0.03, 56), discMat); disc.rotation.x = Math.PI / 2; disc.position.z = face - s * 0.075; spin.add(disc);
    const cal = box(0.09, 0.15, 0.07, metal, x > 0 ? -0.14 : 0.14, 0.02, face - s * 0.075); hub.add(cal);
    const duct = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.05, 40), carbon); duct.rotation.x = Math.PI / 2; duct.position.z = -s * w * 0.8; hub.add(duct);
    wheels.push({ hub, spin, rad, front: x > 0, side: s });
    // wishbones, pushrod, track rod
    const z1 = s * (0.95 - wid * 0.92), yb = x > 0 ? 0.24 : 0.19, yt = x > 0 ? 0.47 : 0.45, zi = x > 0 ? 0.2 : 0.14;
    const arms = [[[x + 0.24, yt + 0.06], [x, yt]], [[x - 0.3, yt + 0.04], [x, yt]], [[x + 0.26, yb + 0.06], [x, yb]], [[x - 0.3, yb + 0.05], [x, yb]], [[x - 0.05, x > 0 ? 0.5 : 0.2], [x + 0.02, x > 0 ? yb + 0.04 : yt - 0.03]], [[x + (x > 0 ? 0.14 : -0.16), 0.36], [x + (x > 0 ? 0.12 : -0.14), 0.35]]];
    for (const [a, b] of arms) susp.add(strut(V(a[0], a[1], s * zi), V(b[0], b[1], z1), 0.013, carbon, 0.5));
  };
  mkWheel(1.7, 1, 0.353, 0.28, "wheelFR", [0.25, 0, 0.75]); mkWheel(1.7, -1, 0.353, 0.28, "wheelFL", [0.25, 0, -0.75]);
  mkWheel(-1.7, 1, 0.355, 0.375, "wheelRR", [-0.25, 0, 0.75]); mkWheel(-1.7, -1, 0.355, 0.375, "wheelRL", [-0.25, 0, -0.75]);

  // what is under the skin
  let glow = null;
  if (internals) {
    const inn = part("internals", [0, 0.02, 0]); parts.internals.inner = true;
    const orange = new THREE.MeshStandardMaterial({ color: "#ff8a1f", roughness: 0.4, metalness: 0.3, emissive: "#ff6a00", emissiveIntensity: 0.12 }); glow = orange;
    const green = new THREE.MeshStandardMaterial({ color: "#2fbf71", roughness: 0.5, emissive: "#1f9f5a", emissiveIntensity: 0.25 });
    const fuel = new THREE.MeshPhysicalMaterial({ color: "#2b2f3b", roughness: 0.55 });
    inn.add(new THREE.Mesh(loft([{ x: -0.22, y: 0.42, w: 0.22, h: 0.18, e: 5 }, { x: -0.62, y: 0.44, w: 0.22, h: 0.2, e: 5 }], { rings: 6 }), fuel));
    const bat = box(0.34, 0.09, 0.4, green, -0.42, 0.18, 0); inn.add(bat);
    inn.add(box(0.5, 0.2, 0.24, dark, -0.92, 0.3, 0));                                 // V6 crankcase
    for (const s of [1, -1]) {                                                          // cylinder banks and exhausts
      const bank = box(0.46, 0.17, 0.12, metal, -0.92, 0.45, s * 0.13); bank.rotation.x = s * 0.78; inn.add(bank);
      for (let i = 0; i < 3; i++) inn.add(new THREE.Mesh(tube([[-0.76 - i * 0.16, 0.44, s * 0.2], [-0.8 - i * 0.15, 0.36, s * 0.27], [-1.05 - i * 0.07, 0.38, s * 0.22], [-1.24, 0.47, s * 0.06]], 0.018, 24), new THREE.MeshStandardMaterial({ color: "#b98a5a", roughness: 0.35, metalness: 0.9 })));
      const rad = box(0.42, 0.028, 0.34, new THREE.MeshStandardMaterial({ color: "#8d95a3", roughness: 0.5, metalness: 0.7 }), 0.02, 0.4, s * 0.49); rad.rotation.z = 0.55; inn.add(rad);
    }
    const turbo = new THREE.Mesh(new THREE.TorusGeometry(0.062, 0.036, 14, 32), metal); turbo.position.set(-1.27, 0.5, 0); turbo.rotation.y = Math.PI / 2; inn.add(turbo);
    const pipe = new THREE.Mesh(tube([[-1.3, 0.5, 0], [-1.6, 0.46, 0], [-2.05, 0.42, 0]], 0.042, 24), new THREE.MeshStandardMaterial({ color: "#a37a52", roughness: 0.35, metalness: 0.9 })); inn.add(pipe);
    const mgu = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.24, 32), orange); mgu.rotation.z = Math.PI / 2; mgu.position.set(-0.86, 0.2, 0.2); inn.add(mgu);
    inn.add(new THREE.Mesh(tube([[-0.58, 0.2, 0.17], [-0.66, 0.17, 0.2], [-0.76, 0.2, 0.2]], 0.013, 16), orange));
    inn.add(new THREE.Mesh(loft([{ x: -1.3, y: 0.31, w: 0.13, h: 0.13, e: 3.5 }, { x: -1.7, y: 0.3, w: 0.11, h: 0.12, e: 3 }, { x: -2.0, y: 0.32, w: 0.05, h: 0.06, e: 2.5 }], { rings: 14 }), dark));
    const shaft = strut(V(-1.7, 0.33, -0.62), V(-1.7, 0.33, 0.62), 0.018, metal); inn.add(shaft);
  }
  if (shadows) car.traverse((o) => { if (o.isMesh && o.material !== finMat) { o.castShadow = true; o.receiveShadow = true; } });

  return {
    group: car, parts, wheels, discMat, lightMat, flaps: flapGroups, rflap, glow, bodyMats,
    setLivery(col, codeTxt, numTxt) {
      paintLivery(liveryCanvas, col); liveryTex.needsUpdate = true; accent.color.set(col);
      finTex.userData.set(numTxt || codeTxt, "#ffffff");
    },
    setTyre(c) { stripe.color.set(TYRE[c] || "#8a8a92"); },
    setExplode(k) { for (const p of Object.values(parts)) p.g.position.copy(p.ex).multiplyScalar(k); },
    setXray(k) {                                              // 0 = painted, 1 = see-through skin
      for (const m of bodyMats) { const on = k > 0.01; if (m.transparent !== on) { m.transparent = on; m.needsUpdate = true; } m.opacity = 1 - 0.86 * k; m.depthWrite = k < 0.5; }
      const t = car.getObjectByName("torso"); if (t) t.visible = k > 0.3;
    },
    setAero(k) {                                              // 0 = corner mode (flaps closed), 1 = straight mode (flaps open)
      flapGroups.forEach((p, i) => { p.rotation.z = (i % 2 ? 0.5 : 0.34) * k; }); rflap.rotation.z = 0.5 * k;
    },
  };
}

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
