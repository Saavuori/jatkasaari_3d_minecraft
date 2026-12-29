import { type XY, Track, toLonLat, toXY, turn } from './geo.ts'
import type { Fix, Kind, Pose } from './types.ts'

/**
 * Turns scattered observations into continuous motion.
 *
 * A vehicle is drawn where its last observation plus its speed says it is now (dead reckoning). When a new
 * observation disagrees with what is on screen, the difference is not jumped but faded out over a second or two.
 * Rail vehicles do the same along their track, so they stay on the rails through curves.
 *
 * Nothing is invented: a vehicle whose source goes quiet stops after `coast` seconds and disappears after `keep`.
 */
interface Rule {
  /** how long to go on at the last speed, s */
  coast: number
  /** when to remove a silent vehicle, s */
  keep: number
  /** time constant for fading a correction, s */
  settle: number
  /** corrections longer than this are jumped, m */
  jump: number
}
export const RULES: Record<Kind, Rule> = {
  tram: { coast: 4, keep: 60, settle: 1.2, jump: 120 },
  bus: { coast: 4, keep: 60, settle: 1.2, jump: 120 },
  metro: { coast: 6, keep: 60, settle: 1.5, jump: 250 },
  train: { coast: 25, keep: 180, settle: 3, jump: 800 },
  ferry: { coast: 8, keep: 90, settle: 2, jump: 150 },
  ship: { coast: 240, keep: 1200, settle: 6, jump: 600 },
}
const SNAP_IN = 18 // metres from the rails at which a vehicle is put on them ...
const SNAP_OUT = 30 // ... and taken off again

interface Vehicle {
  fix: Fix
  p: XY
  heading: number
  v: number
  /** ms, local clock: when the fix came in */
  got: number
  /** measured time on the local clock */
  t: number
  err: XY
  errS: number
  errH: number
  track?: Track
  s: number
}

export class Fleet {
  private vehicles = new Map<string, Vehicle>()
  /** local clock minus source clock, per source: the smallest seen is the one with the least delay in it */
  private skew = new Map<string, number>()
  tracks = new Map<string, Track>()

  get size() {
    return this.vehicles.size
  }

  loadTracks(json: Record<string, number[]>) {
    for (const [k, a] of Object.entries(json)) this.tracks.set(k, Track.decode(a))
  }

  ingest(fix: Fix, now = Date.now()) {
    const src = fix.info.source
    const skew = Math.min(this.skew.get(src) ?? Infinity, now - fix.t)
    this.skew.set(src, skew)
    // Trust the source's clock unless this computer's is clearly wrong (a fix from the future)
    const t = skew < 0 ? fix.t + skew : fix.t
    const old = this.vehicles.get(fix.id)
    if (old && fix.t < old.fix.t) return
    if (now - t > RULES[fix.kind].keep * 1000) return

    const p = toXY(fix.lon, fix.lat)
    const v = Math.max(0, fix.speed ?? 0)
    let heading = fix.heading
    if (heading === undefined || (v < 0.3 && old)) heading = old?.heading ?? heading ?? 0
    const n: Vehicle = { fix, p, heading, v, got: now, t, err: [0, 0], errS: 0, errH: 0, s: 0 }

    const track = fix.track ? this.tracks.get(fix.track) : undefined
    if (track) {
      const hit = track.project(p, old?.track === track ? old.s : undefined, v > 1 ? heading : undefined)
      if (hit && hit.off < (old?.track === track ? SNAP_OUT : SNAP_IN)) {
        n.track = track
        n.s = hit.s
      }
    }
    if (old) {
      const rule = RULES[fix.kind]
      const was = this.where(old, now)
      const is = this.where(n, now)
      const gap = Math.hypot(was.p[0] - is.p[0], was.p[1] - is.p[1])
      if (gap < rule.jump) {
        if (n.track && n.track === old.track && Math.abs(was.s - is.s) < rule.jump) n.errS = was.s - is.s
        else n.err = [was.p[0] - is.p[0], was.p[1] - is.p[1]]
        n.errH = turn(was.heading, is.heading)
      }
    }
    this.vehicles.set(fix.id, n)
  }

  private where(v: Vehicle, now: number): { p: XY; heading: number; s: number } {
    const rule = RULES[v.fix.kind]
    const run = v.v * Math.min(rule.coast, Math.max(0, (now - v.t) / 1000))
    const fade = Math.exp(-Math.max(0, now - v.got) / 1000 / rule.settle)
    if (v.track) {
      const s = v.s + run + v.errS * fade
      const q = v.track.at(s)
      return { p: [q.p[0] + v.err[0] * fade, q.p[1] + v.err[1] * fade], heading: q.heading, s }
    }
    const heading = (v.heading + v.errH * fade + 360) % 360
    const h = (v.heading * Math.PI) / 180
    return {
      p: [v.p[0] + Math.sin(h) * run + v.err[0] * fade, v.p[1] + Math.cos(h) * run + v.err[1] * fade],
      heading,
      s: 0,
    }
  }

  /** Where everything is now. Also forgets vehicles that have gone quiet. */
  poses(now = Date.now()): Pose[] {
    const out: Pose[] = []
    for (const [id, v] of this.vehicles) {
      const age = (now - v.t) / 1000
      if (age > RULES[v.fix.kind].keep) {
        this.vehicles.delete(id)
        continue
      }
      const w = this.where(v, now)
      const [lon, lat] = toLonLat(w.p)
      const speed = age > RULES[v.fix.kind].coast ? 0 : v.v
      out.push({ id, kind: v.fix.kind, lon, lat, heading: w.heading, speed, age, track: v.track && v.fix.track, s: v.track && w.s, info: v.fix.info })
    }
    return out
  }

  /**
   * The centre of one car of a vehicle, `ahead` metres from the vehicle's own centre (negative: behind).
   * On a known track the car is on the rails there, so a tram bends in a curve.
   */
  car(id: string, ahead: number, now = Date.now()): { lon: number; lat: number; heading: number; track?: string; s?: number } | undefined {
    const v = this.vehicles.get(id)
    if (!v) return
    const w = this.where(v, now)
    let p: XY
    let heading = w.heading
    let s: number | undefined
    if (v.track) {
      s = w.s + ahead
      const fade = Math.exp(-Math.max(0, now - v.got) / 1000 / RULES[v.fix.kind].settle)
      const q = v.track.at(w.s + ahead)
      p = [q.p[0] + v.err[0] * fade, q.p[1] + v.err[1] * fade]
      heading = q.heading
    } else {
      const h = (heading * Math.PI) / 180
      p = [w.p[0] + Math.sin(h) * ahead, w.p[1] + Math.cos(h) * ahead]
    }
    const [lon, lat] = toLonLat(p)
    return { lon, lat, heading, track: v.track && v.fix.track, s }
  }

  drop(kinds: Set<Kind>) {
    for (const [id, v] of this.vehicles) if (kinds.has(v.fix.kind)) this.vehicles.delete(id)
  }
}
