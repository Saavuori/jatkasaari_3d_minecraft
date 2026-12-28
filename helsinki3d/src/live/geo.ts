/** Small flat-earth geometry in metres round Helsinki. Good to centimetres over the length of a tram. */
export const LAT0 = 60.19
export const M_LAT = 111_412
export const M_LON = 111_412 * Math.cos((LAT0 * Math.PI) / 180) * 1.00251

export type XY = [number, number]
export const toXY = (lon: number, lat: number): XY => [(lon - 24.94) * M_LON, (lat - LAT0) * M_LAT]
export const toLonLat = ([x, y]: XY): [number, number] => [x / M_LON + 24.94, y / M_LAT + LAT0]
export const headingOf = (dx: number, dy: number) => ((Math.atan2(dx, dy) * 180) / Math.PI + 360) % 360
/** signed difference a - b in degrees, -180..180 */
export const turn = (a: number, b: number) => ((((a - b) % 360) + 540) % 360) - 180

/** A route's rails: a polyline with distances along it. */
export class Track {
  readonly xy: XY[]
  readonly s: number[]
  readonly length: number
  /** segments by 200 m cell, so a lookup does not walk the whole route */
  private cells = new Map<string, number[]>()

  constructor(points: XY[]) {
    this.xy = points
    this.s = [0]
    for (let i = 1; i < points.length; i++) {
      this.s.push(this.s[i - 1] + Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]))
      const steps = Math.max(1, Math.ceil((this.s[i] - this.s[i - 1]) / 100))
      const seen = new Set<string>()
      for (let k = 0; k <= steps; k++) {
        const f = k / steps
        const cx = Math.floor((points[i - 1][0] * (1 - f) + points[i][0] * f) / 200)
        const cy = Math.floor((points[i - 1][1] * (1 - f) + points[i][1] * f) / 200)
        seen.add(`${cx},${cy}`)
      }
      for (const c of seen) this.cells.set(c, [...(this.cells.get(c) ?? []), i])
    }
    this.length = this.s[this.s.length - 1]
  }

  /** Decodes tracks.json: delta-coded lon, lat in 1e-6 degrees. */
  static decode(a: number[]): Track {
    const out: XY[] = []
    let x = 0
    let y = 0
    for (let i = 0; i < a.length; i += 2) {
      x += a[i]
      y += a[i + 1]
      out.push(toXY(x / 1e6, y / 1e6))
    }
    return new Track(out)
  }

  /**
   * Nearest point on the route. A route can pass the same street twice, so candidates far from where the vehicle was
   * (`near`, metres along) or pointing the wrong way (`heading`) are penalised.
   */
  project(p: XY, near?: number, heading?: number): { s: number; off: number } | undefined {
    let best: { s: number; off: number } | undefined
    let bestCost = Infinity
    const cx = Math.floor(p[0] / 200)
    const cy = Math.floor(p[1] / 200)
    const seen = new Set<number>()
    for (let i = cx - 1; i <= cx + 1; i++)
      for (let j = cy - 1; j <= cy + 1; j++)
        for (const k of this.cells.get(`${i},${j}`) ?? []) seen.add(k)
    for (const i of seen) {
      const [ax, ay] = this.xy[i - 1]
      const dx = this.xy[i][0] - ax
      const dy = this.xy[i][1] - ay
      const l2 = dx * dx + dy * dy
      const f = l2 ? Math.min(1, Math.max(0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2)) : 0
      const off = Math.hypot(p[0] - ax - dx * f, p[1] - ay - dy * f)
      const s = this.s[i - 1] + Math.sqrt(l2) * f
      let cost = off
      if (near !== undefined) cost += Math.min(60, Math.abs(s - near) * 0.1)
      if (heading !== undefined && l2 > 0.25) cost += (Math.abs(turn(heading, headingOf(dx, dy))) / 180) * 30
      if (cost < bestCost) {
        bestCost = cost
        best = { s, off }
      }
    }
    return best
  }

  /** Position and direction at a distance along the route; runs straight on past its ends. */
  at(s: number): { p: XY; heading: number } {
    let lo = 1
    let hi = this.s.length - 1
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (this.s[mid] < s) lo = mid + 1
      else hi = mid
    }
    // skip zero-length segments
    while (lo > 1 && this.s[lo] - this.s[lo - 1] < 1e-6) lo--
    const a = this.xy[lo - 1]
    const b = this.xy[lo]
    const l = this.s[lo] - this.s[lo - 1] || 1
    const f = (s - this.s[lo - 1]) / l
    return { p: [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f], heading: headingOf(b[0] - a[0], b[1] - a[1]) }
  }
}
