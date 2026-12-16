// 3D viewer for the project page: loads world.bin.gz (scripts/export_web.py) and meshes the block shell in the browser.
import * as THREE from 'three';
import { MapControls } from 'three/addons/controls/MapControls.js';

// block colours are plain sRGB bytes: pass them straight through, like the 2D renders
THREE.ColorManagement.enabled = false;
const CHUNK = 128;
// face shading, baked into vertex colours (no lights needed): top, -x, +x, -z, +z
const SHADE = { top: 1.0, nx: 0.80, px: 0.66, nz: 0.60, pz: 0.86 };

async function loadWorld(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`world file: HTTP ${res.status}`);
  let buf;
  if ('DecompressionStream' in window) {
    buf = await new Response(res.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  } else {
    throw new Error('this browser cannot unpack the world file');
  }
  const dv = new DataView(buf);
  const magic = String.fromCharCode(...new Uint8Array(buf, 0, 4));
  if (magic !== 'HMC1') throw new Error('not a world file');
  const W = dv.getUint16(4, true), D = dv.getUint16(6, true);
  const X0 = dv.getInt16(8, true), Z0 = dv.getInt16(10, true), Y0 = dv.getUint16(12, true);
  const P = dv.getUint16(14, true);
  let o = 16;
  const pal = new Uint8Array(buf, o, P * 4); o += P * 4;
  const top = new Uint8Array(buf, o, W * D); o += W * D;
  const start = new Uint8Array(buf, o, W * D); o += W * D;
  const shell = new Uint8Array(buf, o);
  const off = new Uint32Array(W * D + 1);
  for (let i = 0; i < W * D; i++) off[i + 1] = off[i] + (top[i] ? top[i] - start[i] : 0);
  return { W, D, X0, Z0, Y0, pal, top, start, shell, off };
}

function meshChunk(w, cx, cz) {
  const { W, D, Y0, pal, top, start, shell, off } = w;
  const pos = [], col = [];
  const x1 = Math.min(cx + CHUNK, W), z1 = Math.min(cz + CHUNK, D);
  const quad = (a, b, c, d, p, shade) => {
    // two triangles a-b-c, a-c-d
    for (const v of [a, b, c, a, c, d]) { pos.push(v[0], v[1], v[2]); }
    const r = pal[p * 4] * shade, g = pal[p * 4 + 1] * shade, bl = pal[p * 4 + 2] * shade;
    for (let k = 0; k < 6; k++) col.push(r, g, bl);
  };
  const blockAt = (i, y) => shell[off[i] + (y - start[i])];
  const topIdx = (x, z) => (x < 0 || z < 0 || x >= W || z >= D) ? -1 : top[z * W + x] - 1;
  for (let z = cz; z < z1; z++) {
    // top faces, merged along x while height and colour stay the same
    let x = cx;
    while (x < x1) {
      const i = z * W + x, t = top[i] - 1;
      if (t < 0) { x++; continue; }
      const p = blockAt(i, t);
      let x2 = x + 1;
      while (x2 < x1 && top[z * W + x2] - 1 === t && blockAt(z * W + x2, t) === p) x2++;
      const y = Y0 + t + 1;
      quad([x, y, z], [x, y, z + 1], [x2, y, z + 1], [x2, y, z], p, SHADE.top);
      x = x2;
    }
    // side faces, merged upwards while the colour stays the same
    for (let x = cx; x < x1; x++) {
      const i = z * W + x, t = top[i] - 1;
      if (t < 0) continue;
      const s = start[i];
      for (const [dx, dz, shade] of [[-1, 0, SHADE.nx], [1, 0, SHADE.px], [0, -1, SHADE.nz], [0, 1, SHADE.pz]]) {
        const nt = topIdx(x + dx, z + dz);
        const edge = nt === -1 && (x + dx < 0 || z + dz < 0 || x + dx >= W || z + dz >= D);
        let y = Math.max(s, nt + 1);
        while (y <= t) {
          const p = blockAt(i, y);
          if (p === 0 || ((pal[p * 4 + 3] & 1) && !edge)) { y++; continue; }
          let y2 = y + 1;
          while (y2 <= t && blockAt(i, y2) === p) y2++;
          const ya = Y0 + y, yb = Y0 + y2;
          if (dx === -1) quad([x, ya, z + 1], [x, yb, z + 1], [x, yb, z], [x, ya, z], p, shade);
          else if (dx === 1) quad([x + 1, ya, z], [x + 1, yb, z], [x + 1, yb, z + 1], [x + 1, ya, z + 1], p, shade);
          else if (dz === -1) quad([x, ya, z], [x, yb, z], [x + 1, yb, z], [x + 1, ya, z], p, shade);
          else quad([x + 1, ya, z + 1], [x + 1, yb, z + 1], [x, yb, z + 1], [x, ya, z + 1], p, shade);
          y = y2;
        }
      }
    }
  }
  if (!pos.length) return null;
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.BufferAttribute(new Uint8Array(col), 3, true));
  g.computeBoundingSphere();
  return g;
}

export async function startViewer(el, { url, status, places }) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
  el.appendChild(renderer.domElement);
  const sky = new THREE.Color('#cee0f0');
  const scene = new THREE.Scene();
  scene.background = sky;
  scene.fog = new THREE.Fog(sky, 1400, 3200);
  const camera = new THREE.PerspectiveCamera(40, 1, 1, 6000);
  const controls = new MapControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.47;
  controls.minDistance = 25;
  controls.maxDistance = 2400;
  controls.zoomToCursor = true;

  const resize = () => {
    const w = el.clientWidth, h = el.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  new ResizeObserver(resize).observe(el);
  resize();

  status('Loading the world…');
  const w = await loadWorld(url);
  const mat = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.FrontSide });
  const group = new THREE.Group();
  // the world's own coordinates: put the scene so that world x/z map directly (x0, z0 shift)
  group.position.set(w.X0, 0, w.Z0);
  scene.add(group);

  // camera: from the south-west, looking at Jätkäsaari
  const target = new THREE.Vector3(560, 64, 1350);
  camera.position.set(target.x - 620, 560, target.z + 640);
  controls.target.copy(target);
  controls.update();

  const chunks = [];
  for (let cz = 0; cz < w.D; cz += CHUNK) for (let cx = 0; cx < w.W; cx += CHUNK) chunks.push([cx, cz]);
  // nearest chunks first, so the view fills in from the middle out
  const tl = new THREE.Vector3(target.x - w.X0, 0, target.z - w.Z0);
  chunks.sort((a, b) => Math.hypot(a[0] - tl.x, a[1] - tl.z) - Math.hypot(b[0] - tl.x, b[1] - tl.z));
  let done = 0, tris = 0;
  const step = () => {
    const t0 = performance.now();
    while (done < chunks.length && performance.now() - t0 < 24) {
      const [cx, cz] = chunks[done++];
      const g = meshChunk(w, cx, cz);
      if (g) { group.add(new THREE.Mesh(g, mat)); tris += g.attributes.position.count / 3; }
    }
    status(done < chunks.length ? `Building the world… ${Math.round(done / chunks.length * 100)} %` : '');
    if (done < chunks.length) requestAnimationFrame(step);
    else el.dataset.triangles = tris;
  };
  requestAnimationFrame(step);

  // fly to a place: smooth move of target and camera
  let fly = null;
  const flyTo = (x, y, z, dist = 230) => {
    const to = new THREE.Vector3(x, y, z);
    const dir = camera.position.clone().sub(controls.target).normalize();
    dir.y = Math.max(dir.y, 0.45); dir.normalize();
    fly = { t: 0, ft: controls.target.clone(), fc: camera.position.clone(), tt: to, tc: to.clone().add(dir.multiplyScalar(dist)) };
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) fly.t = 1;
  };
  const tick = () => {
    if (fly) {
      fly.t = Math.min(1, fly.t + 0.02);
      const e = fly.t < 0.5 ? 2 * fly.t * fly.t : 1 - Math.pow(-2 * fly.t + 2, 2) / 2;
      controls.target.lerpVectors(fly.ft, fly.tt, e);
      camera.position.lerpVectors(fly.fc, fly.tc, e);
      if (fly.t >= 1) fly = null;
    }
    controls.update();
    renderer.render(scene, camera);
  };
  renderer.setAnimationLoop(tick);
  return { flyTo, inside: (x, z) => x >= w.X0 && z >= w.Z0 && x < w.X0 + w.W && z < w.Z0 + w.D };
}
