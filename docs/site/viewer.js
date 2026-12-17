// 3D viewer for the project page. The whole map is shown at 4 m from world/lod.bin.gz; full-detail tiles
// (world/t_X_Z.bin.gz, scripts/export_web.py) load around wherever you look and replace the 4 m version there.
import * as THREE from 'three';
import { MapControls } from 'three/addons/controls/MapControls.js';

// block colours are plain sRGB bytes: pass them straight through, like the 2D renders
THREE.ColorManagement.enabled = false;
// face shading baked into vertex colours (no lights needed)
const SHADE = { top: 1.0, nx: 0.80, px: 0.66, nz: 0.60, pz: 0.86 };
const SIDES = [[-1, 0, SHADE.nx], [1, 0, SHADE.px], [0, -1, SHADE.nz], [0, 1, SHADE.pz]];
const MAX_TILES = 42;          // full-detail tiles kept at once

async function fetchGz(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  if (!('DecompressionStream' in window)) throw new Error('this browser cannot unpack the world files');
  return new Response(res.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}

// collects quads into typed arrays
class Quads {
  constructor() { this.pos = []; this.col = []; }
  add(a, b, c, d, r, g, bl) {
    for (const v of [a, b, c, a, c, d]) this.pos.push(v[0], v[1], v[2]);
    for (let k = 0; k < 6; k++) this.col.push(r, g, bl);
  }
  side(dx, dz, x, z, ya, yb, s, r, g, b) {      // a vertical face of the cell [x, x+s] × [z, z+s]
    r *= SIDES_SHADE(dx, dz); g *= SIDES_SHADE(dx, dz); b *= SIDES_SHADE(dx, dz);
    if (dx === -1) this.add([x, ya, z + s], [x, yb, z + s], [x, yb, z], [x, ya, z], r, g, b);
    else if (dx === 1) this.add([x + s, ya, z], [x + s, yb, z], [x + s, yb, z + s], [x + s, ya, z + s], r, g, b);
    else if (dz === -1) this.add([x, ya, z], [x, yb, z], [x + s, yb, z], [x + s, ya, z], r, g, b);
    else this.add([x + s, ya, z + s], [x + s, yb, z + s], [x, yb, z + s], [x, ya, z + s], r, g, b);
  }
  geometry() {
    if (!this.pos.length) return null;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.pos, 3));
    g.setAttribute('color', new THREE.BufferAttribute(new Uint8Array(this.col), 3, true));
    g.computeBoundingSphere();
    return g;
  }
}
const SIDES_SHADE = (dx, dz) => dx === -1 ? SHADE.nx : dx === 1 ? SHADE.px : dz === -1 ? SHADE.nz : SHADE.pz;

function parseTile(buf) {
  const dv = new DataView(buf);
  if (String.fromCharCode(...new Uint8Array(buf, 0, 4)) !== 'HMC2') throw new Error('not a tile');
  const W = dv.getUint16(4, true), D = dv.getUint16(6, true);
  const X0 = dv.getInt16(8, true), Z0 = dv.getInt16(10, true), Y0 = dv.getUint16(12, true), P = dv.getUint16(14, true);
  let o = 16;
  const pal = new Uint8Array(buf, o, P * 4); o += P * 4;
  const topA = new Uint8Array(buf, o, (W + 2) * (D + 2)); o += (W + 2) * (D + 2);
  const start = new Uint8Array(buf, o, W * D); o += W * D;
  const shell = new Uint8Array(buf, o);
  const off = new Uint32Array(W * D + 1);
  for (let z = 0; z < D; z++) for (let x = 0; x < W; x++) {
    const i = z * W + x, t = topA[(z + 1) * (W + 2) + x + 1];
    off[i + 1] = off[i] + (t ? t - start[i] : 0);
  }
  return { W, D, X0, Z0, Y0, pal, topA, start, shell, off };
}

// full-detail mesh of one tile, in the tile's own coordinates
function meshTile(t, box) {
  const { W, D, X0, Z0, Y0, pal, topA, start, shell, off } = t;
  const q = new Quads();
  const tp = (x, z) => topA[(z + 1) * (W + 2) + x + 1] - 1;           // x, z may be -1 .. W / D
  const blk = (i, y) => shell[off[i] + (y - start[i])];
  const outside = (x, z) => X0 + x < box[0] || Z0 + z < box[1] || X0 + x >= box[2] || Z0 + z >= box[3];
  for (let z = 0; z < D; z++) {
    let x = 0;
    while (x < W) {                                                      // tops, merged along x
      const t0 = tp(x, z);
      if (t0 < 0) { x++; continue; }
      const p = blk(z * W + x, t0);
      let x2 = x + 1;
      while (x2 < W && tp(x2, z) === t0 && blk(z * W + x2, t0) === p) x2++;
      const y = Y0 + t0 + 1;
      q.add([x, y, z], [x, y, z + 1], [x2, y, z + 1], [x2, y, z], pal[p * 4], pal[p * 4 + 1], pal[p * 4 + 2]);
      x = x2;
    }
    for (let x = 0; x < W; x++) {                                        // sides, merged upwards
      const i = z * W + x, t0 = tp(x, z);
      if (t0 < 0) continue;
      for (const [dx, dz] of SIDES) {
        const nt = tp(x + dx, z + dz), edge = outside(x + dx, z + dz);
        let y = Math.max(start[i], nt + 1);
        while (y <= t0) {
          const p = blk(i, y);
          if (p === 0 || ((pal[p * 4 + 3] & 1) && !edge)) { y++; continue; }
          let y2 = y + 1;
          while (y2 <= t0 && blk(i, y2) === p) y2++;
          q.side(dx, dz, x, z, Y0 + y, Y0 + y2, 1, pal[p * 4], pal[p * 4 + 1], pal[p * 4 + 2]);
          y = y2;
        }
      }
    }
  }
  return q.geometry();
}

function parseLod(buf) {
  const dv = new DataView(buf);
  if (String.fromCharCode(...new Uint8Array(buf, 0, 4)) !== 'HML1') throw new Error('not an overview file');
  const CW = dv.getUint16(4, true), CD = dv.getUint16(6, true);
  const X0 = dv.getInt16(8, true), Z0 = dv.getInt16(10, true), Y0 = dv.getUint16(12, true), cell = dv.getUint16(14, true);
  const h = new Uint8Array(buf, 16, CW * CD), rgb = new Uint8Array(buf, 16 + CW * CD, CW * CD * 3);
  return { CW, CD, X0, Z0, Y0, cell, h, rgb };
}

// 4 m mesh of the cells cx0..cx1 × cz0..cz1, in world coordinates relative to the tile corner
function meshLod(L, cx0, cz0, cx1, cz1) {
  const { CW, CD, Y0, cell: s, h, rgb } = L;
  const q = new Quads();
  const ht = (x, z) => (x < 0 || z < 0 || x >= CW || z >= CD) ? 0 : h[z * CW + x];
  for (let z = cz0; z < cz1; z++) for (let x = cx0; x < cx1; x++) {
    const v = ht(x, z);
    if (!v) continue;
    const k = (z * CW + x) * 3, r = rgb[k], g = rgb[k + 1], b = rgb[k + 2];
    const X = (x - cx0) * s, Z = (z - cz0) * s, y = Y0 + v;
    q.add([X, y, Z], [X, y, Z + s], [X + s, y, Z + s], [X + s, y, Z], r, g, b);
    for (const [dx, dz] of SIDES) {
      const n = ht(x + dx, z + dz);
      if (n < v) q.side(dx, dz, X, Z, Y0 + (n || 10), y, s, r, g, b);
    }
  }
  return q.geometry();
}

export async function startViewer(el, { base, status }) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
  el.appendChild(renderer.domElement);
  const sky = new THREE.Color('#cee0f0');
  const scene = new THREE.Scene();
  scene.background = sky;
  scene.fog = new THREE.Fog(sky, 1500, 5000);
  const camera = new THREE.PerspectiveCamera(40, 1, 1, 14000);
  const controls = new MapControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.47;
  controls.minDistance = 25;
  controls.maxDistance = 5200;
  controls.zoomToCursor = true;
  const resize = () => {
    renderer.setSize(el.clientWidth, el.clientHeight, false);
    camera.aspect = el.clientWidth / el.clientHeight;
    camera.updateProjectionMatrix();
  };
  new ResizeObserver(resize).observe(el);
  resize();

  // start over Jätkäsaari, from the south-west
  const target = new THREE.Vector3(560, 64, 1350);
  camera.position.set(target.x - 620, 560, target.z + 640);
  controls.target.copy(target);
  controls.update();
  renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });

  status('Loading the map…');
  const index = await (await fetch(base + 'tiles.json')).json();
  const L = parseLod(await fetchGz(base + 'lod.bin.gz'));
  const box = index.box, T = index.tile, per = T / L.cell;
  const mat = new THREE.MeshBasicMaterial({ vertexColors: true });
  const tiles = new Map();
  for (const [tx, tz, bytes] of index.tiles) {
    const x0 = box[0] + tx * T, z0 = box[1] + tz * T;
    const g = meshLod(L, tx * per, tz * per, Math.min((tx + 1) * per, L.CW), Math.min((tz + 1) * per, L.CD));
    const lod = g ? new THREE.Mesh(g, mat) : null;
    if (lod) { lod.position.set(x0, 0, z0); scene.add(lod); }
    tiles.set(`${tx}_${tz}`, { tx, tz, x0, z0, x1: Math.min(x0 + T, box[2]), z1: Math.min(z0 + T, box[3]), bytes, lod, full: null, state: 'lod' });
  }
  status('');

  // streaming: keep full-detail tiles around the point you look at, nearest first
  let loading = 0;
  const distTo = (t, p) => Math.hypot(Math.max(t.x0 - p.x, 0, p.x - t.x1), Math.max(t.z0 - p.z, 0, p.z - t.z1));
  const load = async t => {
    t.state = 'loading'; loading++;
    try {
      const data = parseTile(await fetchGz(`${base}t_${t.tx}_${t.tz}.bin.gz`));
      if (t.state !== 'loading') return;                  // dropped while loading
      const g = meshTile(data, box);
      t.full = new THREE.Mesh(g, mat);
      t.full.position.set(t.x0, 0, t.z0);
      scene.add(t.full);
      if (t.lod) t.lod.visible = false;
      t.state = 'full';
    } catch (e) { console.warn(e); t.state = 'lod'; }
    finally { loading--; }
  };
  const drop = t => {
    if (t.full) { scene.remove(t.full); t.full.geometry.dispose(); t.full = null; }
    if (t.lod) t.lod.visible = true;
    t.state = 'lod';
  };
  const update = () => {
    const p = controls.target, d = camera.position.distanceTo(p);
    const radius = Math.min(Math.max(d * 0.9, 320), 820);
    scene.fog.near = Math.max(d * 1.4, 600);
    scene.fog.far = Math.max(d * 4.5, 2400);
    const list = [...tiles.values()].map(t => [distTo(t, p), t]).sort((a, b) => a[0] - b[0]);
    let kept = 0;
    for (const [dist, t] of list) {
      const want = dist <= radius && kept < MAX_TILES;
      if (want) kept++;
      if (want && t.state === 'lod' && loading < 4) load(t);
      else if (!want && dist > radius + 300 && t.state !== 'lod') drop(t);
    }
    el.dataset.full = [...tiles.values()].filter(t => t.state === 'full').length;
  };
  setInterval(update, 300);
  update();

  // fly to a place
  let fly = null;
  const flyTo = (x, y, z, dist = 230) => {
    const to = new THREE.Vector3(x, y, z);
    const dir = camera.position.clone().sub(controls.target).normalize();
    dir.y = Math.max(dir.y, 0.45); dir.normalize();
    fly = { t: 0, ft: controls.target.clone(), fc: camera.position.clone(), tt: to, tc: to.clone().add(dir.multiplyScalar(dist)) };
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) fly.t = 1;
  };
  // keyboard: W A S D move over the ground, Q E turn, R F zoom, Shift is faster.
  // Active while the view is mostly on screen, unless a text field has the focus.
  const keys = new Set();
  let shift = false;
  addEventListener('keydown', e => { shift = e.shiftKey; });
  addEventListener('keyup', e => { shift = e.shiftKey; });
  let onScreen = false;
  new IntersectionObserver(es => { onScreen = es[0].intersectionRatio >= 0.5; }, { threshold: [0, 0.5, 1] }).observe(el);
  const KEYS = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE', 'KeyR', 'KeyF']);
  const typing = () => /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || '') &&
    document.activeElement.type !== 'range';
  addEventListener('keydown', e => {
    if (!KEYS.has(e.code) || e.ctrlKey || e.metaKey || e.altKey || !onScreen || typing()) return;
    keys.add(e.code);
    fly = null;
    e.preventDefault();
  });
  addEventListener('keyup', e => keys.delete(e.code));
  addEventListener('blur', () => { keys.clear(); shift = false; });
  const fwd = new THREE.Vector3(), side = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  let last = performance.now();
  const steer = () => {
    const now = performance.now(), dt = Math.min((now - last) / 1000, 0.1);
    last = now;
    if (!keys.size) return;
    const k = c => keys.has(c) ? 1 : 0;
    const off = camera.position.clone().sub(controls.target), d = off.length();
    const fast = shift ? 3 : 1;
    // move: speed grows with the distance, so it feels the same close up and far away
    const mf = k('KeyW') - k('KeyS'), ms = k('KeyD') - k('KeyA');
    if (mf || ms) {
      camera.getWorldDirection(fwd); fwd.y = 0; fwd.normalize();
      side.crossVectors(fwd, up);
      const step = fwd.multiplyScalar(mf).add(side.multiplyScalar(ms)).normalize()
        .multiplyScalar(Math.max(d, 60) * 0.9 * fast * dt);
      controls.target.add(step); camera.position.add(step);
    }
    // turn round the point looked at
    const turn = k('KeyQ') - k('KeyE');
    if (turn) {
      off.applyAxisAngle(up, turn * 1.2 * dt * fast);
      camera.position.copy(controls.target).add(off);
    }
    // zoom
    const zoom = k('KeyF') - k('KeyR');
    if (zoom) {
      const nd = Math.min(Math.max(d * Math.exp(zoom * 1.3 * dt * fast), controls.minDistance), controls.maxDistance);
      camera.position.copy(controls.target).add(off.setLength(nd));
    }
  };
  renderer.setAnimationLoop(() => {
    steer();
    if (fly) {
      fly.t = Math.min(1, fly.t + 0.015);
      const e = fly.t < 0.5 ? 2 * fly.t * fly.t : 1 - Math.pow(-2 * fly.t + 2, 2) / 2;
      controls.target.lerpVectors(fly.ft, fly.tt, e);
      camera.position.lerpVectors(fly.fc, fly.tc, e);
      if (fly.t >= 1) fly = null;
    }
    controls.update();
    renderer.render(scene, camera);
  });
  return { flyTo };
}
