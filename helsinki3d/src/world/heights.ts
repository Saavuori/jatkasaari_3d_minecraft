import { Cartographic, type Cesium3DTileset, type CesiumTerrainProvider, type Rectangle, type Scene, type TerrainData } from 'cesium'
import { toXY } from '../live/geo.ts'

const LEVEL = 15
/** The mesh stands this much above the terrain model where the ground is flat (measured by the Minecraft project). */
export const MESH_ABOVE_TERRAIN = 0.4

/** Ground height for vehicles: terrain, or the deck of a bridge measured from the mesh. */
export class Heights {
  private tiles = new Map<string, { data?: TerrainData; rect: Rectangle }>()
  private bridges = new Map<string, number[][]>()
  private decks = new Map<string, number>()
  private provider: CesiumTerrainProvider | undefined
  private mesh: Cesium3DTileset | undefined
  private scene: Scene
  private rails = new Map<string, { start: number; step: number; z: number[] }>()
  constructor(provider: CesiumTerrainProvider | undefined, mesh: Cesium3DTileset | undefined, scene: Scene) {
    this.provider = provider
    this.mesh = mesh
    this.scene = scene
  }

  /** track_heights.json: rail heights measured beforehand, where the line runs on viaducts and under roofs. */
  loadTracks(json: Record<string, { start: number; step: number; z: number[] }>) {
    this.rails = new Map(Object.entries(json))
  }

  rail(track: string | undefined, s = 0): number | undefined {
    const r = track && this.rails.get(track)
    if (!r) return
    const i = (s - r.start) / r.step
    if (i < 0 || i > r.z.length - 1) return
    const a = Math.floor(i)
    return r.z[a] + ((r.z[a + 1] ?? r.z[a]) - r.z[a]) * (i - a)
  }

  loadBridges(lines: number[][][]) {
    for (const line of lines)
      for (let i = 1; i < line.length; i++) {
        const [ax, ay] = toXY(line[i - 1][0], line[i - 1][1])
        const [bx, by] = toXY(line[i][0], line[i][1])
        const n = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / 40))
        const keys = new Set<string>()
        for (let k = 0; k <= n; k++) {
          const x = ax + ((bx - ax) * k) / n
          const y = ay + ((by - ay) * k) / n
          for (const dx of [-12, 12]) for (const dy of [-12, 12]) keys.add(`${Math.floor((x + dx) / 60)},${Math.floor((y + dy) / 60)}`)
        }
        for (const k of keys) this.bridges.set(k, [...(this.bridges.get(k) ?? []), [ax, ay, bx, by]])
      }
  }

  onBridge(lon: number, lat: number, within = 9): boolean {
    const [x, y] = toXY(lon, lat)
    for (const [ax, ay, bx, by] of this.bridges.get(`${Math.floor(x / 60)},${Math.floor(y / 60)}`) ?? []) {
      const dx = bx - ax
      const dy = by - ay
      const f = Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)))
      if (Math.hypot(x - ax - dx * f, y - ay - dy * f) < within) return true
    }
    return false
  }

  /** Terrain height, or undefined while its tile is loading (the call starts the loading). */
  ground(lon: number, lat: number): number | undefined {
    const p = this.provider
    if (!p) return 0
    const c = Cartographic.fromDegrees(lon, lat)
    const xy = p.tilingScheme.positionToTileXY(c, LEVEL)
    if (!xy) return 0
    const key = `${xy.x}/${xy.y}`
    let t = this.tiles.get(key)
    if (!t) {
      t = { rect: p.tilingScheme.tileXYToRectangle(xy.x, xy.y, LEVEL) }
      this.tiles.set(key, t)
      const tile = t
      if (p.getTileDataAvailable(xy.x, xy.y, LEVEL) === false) return undefined
      p.requestTileGeometry(xy.x, xy.y, LEVEL)
        ?.then((d) => (tile.data = d))
        .catch(() => setTimeout(() => this.tiles.delete(key), 20_000))
      if (this.tiles.size > 500) this.tiles.delete(this.tiles.keys().next().value!)
    }
    return t.data?.interpolateHeight(t.rect, c.longitude, c.latitude)
  }

  /** Height for wheels and rails. Over water or on a mapped bridge the deck is read off the mesh. */
  road(lon: number, lat: number, cut: boolean): number | undefined {
    const g = this.ground(lon, lat)
    if (g === undefined) return
    if (cut) return g
    if (this.mesh && (g < 0.7 || this.onBridge(lon, lat))) {
      const [x, y] = toXY(lon, lat)
      const key = `${Math.round(x / 3)},${Math.round(y / 3)}`
      let deck = this.decks.get(key)
      if (deck === undefined) {
        const h = this.mesh.getHeight(Cartographic.fromDegrees(lon, lat), this.scene)
        // no detailed tile here yet, or a lamp post or a sign: do not remember it
        if (h === undefined || h < g - 1 || h > g + 26) return g + MESH_ABOVE_TERRAIN
        deck = h
        this.decks.set(key, h)
        if (this.decks.size > 4000) this.decks.delete(this.decks.keys().next().value!)
      }
      return Math.max(deck, g)
    }
    return g + MESH_ABOVE_TERRAIN
  }

  /** The mesh gets finer as the camera closes in: measure the decks again. */
  forgetDecks() {
    this.decks.clear()
  }
}
