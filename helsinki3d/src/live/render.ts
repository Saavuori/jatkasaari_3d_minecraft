import {
  Cartesian2, Cartesian3, Color, type CustomShader, DistanceDisplayCondition, HeadingPitchRoll, HorizontalOrigin, type Label, LabelCollection, LabelStyle,
  Matrix4, Model, NearFarScalar, type PointPrimitive, PointPrimitiveCollection, ShadowMode, Transforms, VerticalOrigin, type Viewer,
} from 'cesium'
import type { Areas } from '../world/areas.ts'
import type { Heights } from '../world/heights.ts'
import type { Look } from '../world/look.ts'
import { SEA_LEVEL } from '../world/water.ts'
import type { Fleet } from './fleet.ts'
import type { Kind, Pose } from './types.ts'

/** HSL's own colours, so a line looks like it does at the stop. */
export const COLOURS: Record<Kind, string> = {
  tram: '#00985f', bus: '#007ac9', metro: '#ff6319', train: '#8c4799', ferry: '#00b9e4', ship: '#e9eef2',
}

interface Car { file: string; at: number; back?: boolean }
const row = (end: string, mid: string, n: number, length: number): Car[] =>
  Array.from({ length: n }, (_, i) => ({
    file: i === 0 || i === n - 1 ? end : mid,
    at: ((n - 1) / 2 - i) * length,
    back: i === n - 1,
  }))
/** Cars of each model, front first; `at` is metres ahead of the middle. */
const CONSISTS: Record<string, Car[]> = {
  tram: row('tram_end', 'tram_mid', 3, 9.2),
  metro: row('metro_end', 'metro_mid', 4, 22.4),
  train: row('train_end', 'train_mid', 4, 18.9),
  intercity: [{ file: 'ic_loco', at: 62.5 }, ...[0, 1, 2, 3, 4].map((i) => ({ file: 'ic_coach', at: 39.4 - i * 26.7 }))],
  bus: [{ file: 'bus', at: 0 }],
  bus_trunk: [{ file: 'bus_trunk', at: 0 }],
  ferry: [{ file: 'ferry', at: 0 }],
  ship_passenger: [{ file: 'ship_passenger', at: 0 }],
  ship_cargo: [{ file: 'ship_cargo', at: 0 }],
  ship_small: [{ file: 'ship_small', at: 0 }],
}
/** Nominal length, width of the ship models (pipeline/vehicles.py). */
const SHIP_SIZE: Record<string, [number, number]> = { ship_passenger: [200, 30], ship_cargo: [130, 22], ship_small: [22, 6.4], ferry: [34, 9] }
/** The western metro runs underground up to the portal between Sörnäinen and Kalasatama. */
const METRO_PORTAL_LON = 24.9705
const RANGE: Record<Kind, number> = { tram: 2600, bus: 2200, metro: 4000, train: 4500, ferry: 6000, ship: 30_000 }

interface Drawn {
  cars: (Model | undefined)[]
  key: string
  loading: boolean
  point: PointPrimitive
  label: Label
  height: number
  seen: number
}

export class VehicleLayer {
  hidden = new Set<Kind>()
  labels = true
  selected?: string
  counts: Partial<Record<Kind, number>> = {}
  private drawn = new Map<string, Drawn>()
  private points: PointPrimitiveCollection
  private text: LabelCollection
  private shader: CustomShader
  private frame = 0
  private viewer: Viewer
  private fleet: Fleet
  private heights: Heights
  private areas: Areas
  last = new Map<string, { pose: Pose; position: Cartesian3 }>()

  constructor(viewer: Viewer, fleet: Fleet, heights: Heights, areas: Areas, look: Look) {
    this.viewer = viewer
    this.fleet = fleet
    this.heights = heights
    this.areas = areas
    this.points = viewer.scene.primitives.add(new PointPrimitiveCollection())
    this.text = viewer.scene.primitives.add(new LabelCollection({ scene: viewer.scene }))
    this.shader = look.shader('vehicle')
  }

  private make(p: Pose): Drawn {
    const id = { vehicle: p.id }
    const c = Color.fromCssColorString(COLOURS[p.kind])
    return {
      cars: [], key: '', loading: false, height: NaN, seen: 0,
      point: this.points.add({
        id, color: c, pixelSize: p.kind === 'ship' ? 6 : 7, outlineColor: Color.fromCssColorString('#0b1216').withAlpha(0.85), outlineWidth: 1.5,
        scaleByDistance: new NearFarScalar(1500, 1.1, 14_000, 0.55),
        disableDepthTestDistance: 900,
      }),
      label: this.text.add({
        id, position: Cartesian3.ZERO, text: p.info.label, font: '600 26px "HK Grotesk", "Helvetica Neue", Arial, sans-serif', scale: 0.5,
        fillColor: p.kind === 'ship' ? Color.fromCssColorString('#10191d') : Color.WHITE,
        showBackground: true, backgroundColor: c.withAlpha(0.94), backgroundPadding: new Cartesian2(12, 7),
        style: LabelStyle.FILL, verticalOrigin: VerticalOrigin.BOTTOM, horizontalOrigin: HorizontalOrigin.CENTER,
        distanceDisplayCondition: new DistanceDisplayCondition(0, p.kind === 'ship' ? 9000 : 1400),
        scaleByDistance: new NearFarScalar(150, 1, 1600, 0.75),
        disableDepthTestDistance: 260,
      }),
    }
  }

  private remove(id: string, d: Drawn) {
    this.points.remove(d.point)
    this.text.remove(d.label)
    for (const m of d.cars) if (m) this.viewer.scene.primitives.remove(m)
    this.drawn.delete(id)
    this.last.delete(id)
  }

  private load(d: Drawn, p: Pose) {
    d.loading = true
    d.key = p.info.model
    const cars = CONSISTS[p.info.model] ?? CONSISTS.bus
    Promise.all(cars.map((c) => Model.fromGltfAsync({
      url: `./world/vehicles/${c.file}.glb`, customShader: this.shader, shadows: ShadowMode.ENABLED, id: { vehicle: p.id }, show: false,
    }))).then((models) => {
      d.loading = false
      if (this.drawn.get(p.id) !== d) return models.forEach((m) => m.destroy())
      d.cars = models.map((m) => this.viewer.scene.primitives.add(m))
    }).catch(() => (d.loading = false))
  }

  /** Every frame. */
  update(now: number) {
    this.frame++
    const eye = this.viewer.camera.positionWC
    const counts: Partial<Record<Kind, number>> = {}
    for (const p of this.fleet.poses(now)) {
      counts[p.kind] = (counts[p.kind] ?? 0) + 1
      let d = this.drawn.get(p.id)
      if (this.hidden.has(p.kind)) {
        if (d) this.remove(p.id, d)
        continue
      }
      if (!d) this.drawn.set(p.id, (d = this.make(p)))
      d.seen = this.frame
      const floats = p.kind === 'ship' || p.kind === 'ferry'
      const underground = p.kind === 'metro' && p.lon < METRO_PORTAL_LON

      const h = floats ? SEA_LEVEL : this.heights.rail(p.track, p.s) ?? this.heights.road(p.lon, p.lat, this.areas.cutAt(p.lon, p.lat))
      if (h !== undefined) d.height = Number.isNaN(d.height) || Math.abs(h - d.height) > 6 ? h : d.height + (h - d.height) * 0.12
      const z = Number.isNaN(d.height) ? 5 : d.height
      const pos = Cartesian3.fromDegrees(p.lon, p.lat, z)
      const dist = Cartesian3.distance(eye, pos)
      this.last.set(p.id, { pose: p, position: pos })

      const close = dist < RANGE[p.kind] && !underground
      if (close && d.key !== p.info.model && !d.loading) {
        for (const m of d.cars) if (m) this.viewer.scene.primitives.remove(m)
        d.cars = []
        this.load(d, p)
      } else if (d.cars.length && dist > RANGE[p.kind] * 1.3) {
        for (const m of d.cars) if (m) this.viewer.scene.primitives.remove(m)
        d.cars = []
        d.key = ''
      }
      if (d.cars.length) this.place(d, p, z, close, now)

      const top = floats ? Math.min(45, Math.max(8, (p.info.length ?? 30) * 0.24)) : 5.2
      const tag = Cartesian3.fromDegrees(p.lon, p.lat, z + top)
      d.point.position = close && d.cars.length ? tag : Cartesian3.fromDegrees(p.lon, p.lat, z + 2.5)
      d.point.show = !(close && d.cars.length)
      d.point.disableDepthTestDistance = underground ? Number.POSITIVE_INFINITY : 900
      d.point.outlineWidth = this.selected === p.id ? 4 : 1.5
      d.point.outlineColor = this.selected === p.id ? Color.WHITE : OUTLINE
      d.label.position = tag
      d.label.show = !!p.info.label && (this.labels || this.selected === p.id)
      if (d.label.text !== p.info.label) d.label.text = p.info.label
    }
    for (const [id, d] of this.drawn) if (d.seen !== this.frame) this.remove(id, d)
    this.counts = counts
  }

  private place(d: Drawn, p: Pose, z: number, show: boolean, now: number) {
    const cars = CONSISTS[d.key]
    for (let i = 0; i < cars.length; i++) {
      const m = d.cars[i]
      if (!m) continue
      m.show = show
      if (!show) continue
      const c = cars.length > 1 ? this.fleet.car(p.id, cars[i].at, now) : p
      if (!c) continue
      const size = p.kind === 'ship' ? SHIP_SIZE[d.key] : undefined
      let pitch = 0
      let h = z
      if (!size && p.kind !== 'ferry') {
        // lie along the slope: heights 4 m ahead of and behind the middle of this car
        const a = (c.heading * Math.PI) / 180
        const dLon = (Math.sin(a) * 4) / 55_500
        const dLat = (Math.cos(a) * 4) / 111_400
        const cut = this.areas.cutAt(c.lon, c.lat)
        const on = 's' in c ? c.s ?? 0 : 0
        const f = this.heights.rail(c.track, on + 4) ?? this.heights.road(c.lon + dLon, c.lat + dLat, cut)
        const b = this.heights.rail(c.track, on - 4) ?? this.heights.road(c.lon - dLon, c.lat - dLat, cut)
        if (f !== undefined && b !== undefined && Math.abs(f - b) < 1.2) {
          pitch = Math.atan2(f - b, 8)
          if (cars.length > 1 && Math.abs((f + b) / 2 - z) < 4) h = (f + b) / 2
        }
      }
      const heading = c.heading + (cars[i].back ? 180 : 0)
      // the models face east, which is heading 0 in Cesium's local frame; its pitch is nose-up positive
      const hpr = new HeadingPitchRoll(((heading - 90) * Math.PI) / 180, cars[i].back ? -pitch : pitch, 0)
      const matrix = Transforms.headingPitchRollToFixedFrame(Cartesian3.fromDegrees(c.lon, c.lat, h), hpr)
      if (size) {
        const l = Math.max(5, p.info.length ?? size[0] * 0.8) / size[0]
        const w = Math.max(2, p.info.width ?? size[1] * l) / size[1]
        Matrix4.multiplyByScale(matrix, new Cartesian3(l, w, (l + w) / 2), matrix)
      }
      m.modelMatrix = matrix
    }
  }
}
const OUTLINE = Color.fromCssColorString('#0b1216').withAlpha(0.85)
