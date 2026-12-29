import {
  Cartesian3, type Cesium3DTileset, ClippingPolygon, ClippingPolygonCollection, type CustomShader, HeadingPitchRoll, type ImageryLayer,
  Matrix4, Model, Rectangle, ShadowMode, SingleTileImageryProvider, Transforms, type Viewer,
} from 'cesium'
import { loadMesh } from './base.ts'
import type { Look } from './look.ts'

/** public/world/index.json, written by pipeline/build_areas.py. */
export interface AreaEntry {
  id: string
  title: string
  status: 'live' | 'planned' | 'draft'
  source: string
  source_url?: string
  updated: string
  note?: string
  order: number
  buildings: number
  view?: { lon: number; lat: number; height: number; heading: number; pitch: number }
  bounds?: number[]
  models: { url: string; lon: number; lat: number; height: number; heading?: number; scale?: number }[]
  overlay?: { url: string; rectangle: number[] }
  mesh?: { url: string; height_offset: number }
  /** the terrain is needed in its cuts */
  ground: boolean
  cuts: { outer: number[]; holes: number[][] }[]
}

/** Buildings further away than this are not loaded. */
const NEAR = 6500

interface AreaState {
  entry: AreaEntry
  on: boolean
  chunks: { def: AreaEntry['models'][number]; matrix: Matrix4; centre: Cartesian3; model?: Model; loading?: boolean }[]
  overlay?: ImageryLayer
  mesh?: Cesium3DTileset
}

/**
 * Newer data laid over the base mesh. Each area cuts its outline out of the mesh, which uncovers the terrain with the
 * newest aerial photo, and puts its own buildings, ground picture or re-scanned mesh there.
 */
export class Areas {
  list: AreaState[] = []
  private boxes: Rectangle[] = []
  private viewer: Viewer
  private base: Cesium3DTileset | undefined
  private shader: CustomShader
  private photo: CustomShader
  onMesh: (m: Cesium3DTileset) => void = () => {}

  constructor(viewer: Viewer, base: Cesium3DTileset | undefined, look: Look, photo: CustomShader) {
    this.viewer = viewer
    this.base = base
    this.photo = photo
    this.shader = look.shader('model')
  }

  async load(showDrafts: boolean) {
    const { areas, shore } = (await (await fetch('./world/index.json')).json()) as { areas: AreaEntry[]; shore: AreaEntry['cuts'] }
    // the terrain model fills the sea in at the height of the quays
    this.viewer.scene.globe.clippingPolygons = new ClippingPolygonCollection({ polygons: shore.map(polygon) })
    for (const entry of areas) {
      if (entry.status === 'draft' && !showDrafts) continue
      const chunks = entry.models.map((def) => {
        const centre = Cartesian3.fromDegrees(def.lon, def.lat, def.height)
        const hpr = HeadingPitchRoll.fromDegrees(def.heading ?? 0, 0, 0)
        const matrix = Transforms.headingPitchRollToFixedFrame(centre, hpr)
        if (def.scale) Matrix4.multiplyByUniformScale(matrix, def.scale, matrix)
        return { def, matrix, centre }
      })
      this.list.push({ entry, on: true, chunks })
      if (entry.ground) this.boxes.push(...entry.cuts.map((c) => Rectangle.fromCartesianArray(Cartesian3.fromDegreesArray(c.outer))))
    }
  }

  /** Everything that needs the network or the mesh. */
  async show() {
    await Promise.all(this.list.map((a) => this.set(a.entry.id, true, false)))
    this.clip()
  }

  async set(id: string, on: boolean, clip = true) {
    const a = this.list.find((v) => v.entry.id === id)
    if (!a) return
    a.on = on
    const { overlay, mesh } = a.entry
    if (overlay && !a.overlay) {
      const [w, s, e, n] = overlay.rectangle
      const provider = await SingleTileImageryProvider.fromUrl(`./world/${overlay.url}`, { rectangle: Rectangle.fromDegrees(w, s, e, n) })
      a.overlay = this.viewer.imageryLayers.addImageryProvider(provider)
    }
    if (a.overlay) a.overlay.show = on
    if (mesh && !a.mesh) {
      try {
        a.mesh = await loadMesh(this.viewer, mesh.url, this.photo, mesh.height_offset)
        this.onMesh(a.mesh)
      } catch {
        a.on = false // its server is down: keep the base mesh there instead of a hole
      }
    }
    if (a.mesh) a.mesh.show = a.on
    for (const c of a.chunks) if (c.model) c.model.show = a.on
    if (clip) this.clip()
  }

  /** Does a rectangle (radians) touch any cut? */
  touches(r: Rectangle): boolean {
    return this.boxes.some((b) => b.west < r.east && b.east > r.west && b.south < r.north && b.north > r.south)
  }

  private clip() {
    if (!this.base) return
    const polygons = this.list
      .filter((a) => a.on)
      .flatMap((a) => a.entry.cuts)
      .map(polygon)
    this.base.clippingPolygons = new ClippingPolygonCollection({ polygons })
  }

  /** Every second or so: load what the camera has come close to, and let go of what it has left. */
  update() {
    const eye = this.viewer.camera.positionWC
    for (const a of this.list)
      for (const c of a.chunks) {
        const d = Cartesian3.distance(eye, c.centre)
        if (a.on && d < NEAR && !c.model && !c.loading) {
          c.loading = true
          Model.fromGltfAsync({ url: `./world/${c.def.url}`, modelMatrix: c.matrix, customShader: this.shader, shadows: ShadowMode.ENABLED, id: { area: a.entry } })
            .then((m) => {
              m.show = a.on
              c.model = this.viewer.scene.primitives.add(m)
            })
            .catch((e) => console.warn(c.def.url, e))
            .finally(() => (c.loading = false))
        } else if (c.model && d > NEAR * 1.4) {
          this.viewer.scene.primitives.remove(c.model)
          c.model = undefined
        }
      }
  }

  /** True while buildings near the camera are still on their way. */
  get busy() {
    return this.list.some((a) => a.chunks.some((c) => c.loading || (c.model && !c.model.ready)))
  }

  /** Is this point in a hole of the base mesh? Then the ground there is the terrain. */
  cutAt(lon: number, lat: number): boolean {
    return this.list.some((a) => a.on && a.entry.ground && a.entry.bounds && inside(a.entry.bounds, lon, lat) &&
      a.entry.cuts.some((c) => inRing(c.outer, lon, lat) && !c.holes.some((h) => inRing(h, lon, lat))))
  }
}

const polygon = (c: AreaEntry['cuts'][number]) => new ClippingPolygon({
  positions: Cartesian3.fromDegreesArray(c.outer),
  holes: c.holes.length ? c.holes.map((h) => Cartesian3.fromDegreesArray(h)) : undefined,
})
const inside = (b: number[], lon: number, lat: number) => lon >= b[0] && lat >= b[1] && lon <= b[2] && lat <= b[3]

export function inRing(ring: number[], x: number, y: number): boolean {
  let hit = false
  for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
    const [xi, yi, xj, yj] = [ring[i], ring[i + 1], ring[j], ring[j + 1]]
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit
  }
  return hit
}
