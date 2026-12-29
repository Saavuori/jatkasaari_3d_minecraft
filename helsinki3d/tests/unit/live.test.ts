import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { parseTrains, parseVessel, shipFix, shipModel, trainFix } from '../../src/live/digitraffic.ts'
import { Fleet, RULES } from '../../src/live/fleet.ts'
import { Track, headingOf, toLonLat, toXY, turn } from '../../src/live/geo.ts'
import { parseHfp } from '../../src/live/hsl.ts'
import type { Fix } from '../../src/live/types.ts'
import { parseWeather } from '../../src/live/weather.ts'

const fixture = (f: string) => readFileSync(new URL(`../fixtures/${f}`, import.meta.url), 'utf8')
const BOX = [24, 59, 26, 61]
const T0 = Date.parse('2026-06-15T12:00:00Z')
const fix = (o: Partial<Fix> = {}): Fix => ({
  id: 'a', kind: 'bus', t: T0, lon: 24.94, lat: 60.19, heading: 90, speed: 10, info: { label: '1', title: '', model: 'bus', source: 'test' }, ...o,
})
const metres = (a: { lon: number; lat: number }, b: { lon: number; lat: number }) => {
  const [p, q] = [toXY(a.lon, a.lat), toXY(b.lon, b.lat)]
  return Math.hypot(p[0] - q[0], p[1] - q[1])
}

describe('geometry', () => {
  it('goes to metres and back', () => {
    const [lon, lat] = toLonLat(toXY(24.9525, 60.1695))
    expect(lon).toBeCloseTo(24.9525, 9)
    expect(lat).toBeCloseTo(60.1695, 9)
  })
  it('turns the short way round', () => {
    expect(turn(10, 350)).toBe(20)
    expect(turn(350, 10)).toBe(-20)
    expect(headingOf(1, 0)).toBe(90)
  })
  it('finds the right leg of a track that comes back along the same street', () => {
    const t = new Track([[0, 0], [500, 0], [500, 5], [0, 5]])
    expect(t.project([100, 2.5], undefined, 90)!.s).toBeCloseTo(100)
    expect(t.project([100, 2.5], undefined, 270)!.s).toBeCloseTo(905)
    expect(t.project([5000, 5000])).toBeUndefined()
  })
  it('follows a bend', () => {
    const t = new Track([[0, 0], [100, 0], [100, 100]])
    expect(t.at(50)).toEqual({ p: [50, 0], heading: 90 })
    expect(t.at(150).p).toEqual([100, 50])
    expect(t.at(150).heading).toBe(0)
  })
})

describe('fleet', () => {
  it('moves on at the observed speed, then waits, then goes', () => {
    const f = new Fleet()
    f.ingest(fix(), T0)
    const at = (s: number) => f.poses(T0 + s * 1000)[0]
    expect(metres(at(0), at(2))).toBeCloseTo(20, 1)
    expect(at(30)).toMatchObject({ speed: 0 })
    expect(metres(at(0), at(30))).toBeCloseTo(10 * RULES.bus.coast, 1)
    expect(at(RULES.bus.keep + 1)).toBeUndefined()
    expect(f.size).toBe(0)
  })
  it('fades a correction instead of jumping', () => {
    const f = new Fleet()
    f.ingest(fix({ speed: 0 }), T0)
    const [lon, lat] = toLonLat([0, 20])
    f.ingest(fix({ speed: 0, t: T0 + 1000, lon, lat }), T0 + 1000)
    const to = { lon, lat }
    expect(metres(f.poses(T0 + 1000)[0], to)).toBeCloseTo(20, 1)
    expect(metres(f.poses(T0 + 6000)[0], to)).toBeLessThan(0.5)
  })
  it('ignores a message that arrives after a newer one', () => {
    const f = new Fleet()
    f.ingest(fix({ speed: 0 }), T0)
    f.ingest(fix({ speed: 0, t: T0 - 5000, lon: 24.95 }), T0 + 100)
    expect(f.poses(T0 + 200)[0].lon).toBeCloseTo(24.94, 6)
  })
  it('puts a tram on its rails and bends it round a corner', () => {
    const f = new Fleet()
    f.tracks.set('1:1', new Track([[0, 0], [100, 0], [100, 100]]))
    const [lon, lat] = toLonLat([97, 4])
    f.ingest(fix({ kind: 'tram', track: '1:1', lon, lat, speed: 0 }), T0)
    const [p] = f.poses(T0)
    expect(p.track).toBe('1:1')
    expect(f.car('a', 9, T0)!.heading).toBe(0)
    expect(f.car('a', -9, T0)!.heading).toBe(90)
  })
  it('leaves a tram on a diversion where it really is', () => {
    const f = new Fleet()
    f.tracks.set('1:1', new Track([[0, 0], [100, 0]]))
    const [lon, lat] = toLonLat([50, 90])
    f.ingest(fix({ kind: 'tram', track: '1:1', lon, lat, speed: 0 }), T0)
    expect(f.poses(T0)[0].track).toBeUndefined()
    expect(metres(f.poses(T0)[0], { lon, lat })).toBeLessThan(0.1)
  })
})

describe('HSL', () => {
  const messages = JSON.parse(fixture('hfp.json')) as [string, string][]
  it('reads recorded messages of every mode', () => {
    const got = messages.map(([topic, payload]) => parseHfp(topic, payload, BOX))
    expect(got.filter(Boolean).length).toBeGreaterThan(5)
    for (const f of got) {
      if (!f) continue
      expect(f.info.label).toBeTruthy()
      expect(f.t).toBeGreaterThan(Date.parse('2026-01-01'))
      expect(f.lon).toBeGreaterThan(24)
    }
  })
  it('drops junk, unknown modes and vehicles outside the city', () => {
    const [topic, payload] = messages.find((m) => parseHfp(m[0], m[1], BOX))!
    expect(parseHfp(topic, 'not json', BOX)).toBeUndefined()
    expect(parseHfp('/hfp/v2/journey/ongoing/vp/rocket/1/2', payload, BOX)).toBeUndefined()
    expect(parseHfp(topic, payload, [0, 0, 1, 1])).toBeUndefined()
  })
  it('turns ahead-of-schedule into not-late', () => {
    const vp = { VP: { desi: '9', lat: 60.19, long: 24.94, tst: '2026-06-15T12:00:00Z', dl: 60 } }
    expect(parseHfp('/hfp/v2/journey/ongoing/vp/tram/0040/00431/1009/2/Pasila/14:30/1/5/60;24/19/73/44', JSON.stringify(vp), BOX))
      .toMatchObject({ id: 'hsl:0040/00431', kind: 'tram', track: '1009:2', info: { delay: -60, destination: 'Pasila' } })
  })
  it('does not give a train parked for the night the line and delay of its last journey', () => {
    const topic = '/hfp/v2/journey/ongoing/vp/train/0090/01080/3002X3/2/Helsinki/22:00/1174552/5/60;24/19/73/44'
    const at = (v: object) => parseHfp(topic, JSON.stringify({ VP: { desi: 'X', lat: 60.174, long: 24.94, tst: '2026-06-15T01:00:00Z', ...v } }), BOX)!
    expect(at({ dl: -11890, spd: 0 }).info).toEqual({ label: '', title: 'Commuter train, parked', model: 'train', source: 'HSL' })
    expect(at({ dl: -11890, spd: 12 }).info).toMatchObject({ label: 'X', delay: 11890 })
    expect(at({ dl: -600, spd: 0 }).info).toMatchObject({ label: 'X', delay: 600 })
  })
})

describe('Digitraffic', () => {
  it('understands both spellings of ship data', () => {
    const mqtt = parseVessel({ name: 'FINLANDIA ', type: 60, refA: 25, refB: 150, refC: 14, refD: 15 })
    const rest = parseVessel({ name: 'FINLANDIA', shipType: 60, referencePointA: 25, referencePointB: 150, referencePointC: 14, referencePointD: 15 })
    expect(mqtt).toEqual(rest)
    expect(mqtt).toMatchObject({ length: 175, width: 29 })
    expect(shipModel(mqtt)).toBe('ship_passenger')
    expect(shipModel({ type: 70, length: 120 })).toBe('ship_cargo')
    expect(shipModel({})).toBe('ship_small')
  })
  it('does not take "not available" for a direction, or drift at the quay for sailing', () => {
    expect(shipFix(1, { lon: 25, lat: 60, sog: 0.2, cog: 360, heading: 511 }, T0, {})).toMatchObject({ heading: undefined, speed: 0 })
    expect(shipFix(1, { lon: 25, lat: 60, sog: 10, cog: 45, heading: 511 }, T0, {})).toMatchObject({ heading: 45 })
  })
  it('leaves commuter trains to HSL and works out a heading from two positions', () => {
    const list = parseTrains([
      { departureDate: 'd', trainNumber: 27, trainType: 'IC', trainCategory: 'Long-distance', timeTableRows: [{ actualTime: 'x', differenceInMinutes: 3 }, { stationShortCode: 'OL' }] },
      { departureDate: 'd', trainNumber: 9000, trainType: 'HL', trainCategory: 'Commuter', timeTableRows: [] },
    ])
    const m = (n: number, lat: number) => ({ departureDate: 'd', trainNumber: n, timestamp: '2026-06-15T12:00:00Z', speed: 72, location: { coordinates: [24.93, lat] } })
    expect(trainFix(m(9000, 60.2), list.get('d/9000'))).toBeUndefined()
    const a = trainFix(m(27, 60.2), list.get('d/27'))!
    expect(a).toMatchObject({ speed: 0, info: { delay: 180, destination: 'OL', model: 'intercity' } })
    const b = trainFix(m(27, 60.21), list.get('d/27'), a)!
    expect(b.heading).toBeCloseTo(0)
    expect(b.speed).toBe(20)
  })
})

describe('FMI', () => {
  it('reads a recorded answer, skipping missing values', () => {
    const w = parseWeather(fixture('fmi.xml'))!
    expect(w.temperature).toBeGreaterThan(-40)
    expect(w.temperature).toBeLessThan(40)
    expect(w.wind).toBeGreaterThanOrEqual(0)
    for (const v of Object.values(w)) expect(Number.isNaN(v)).toBe(false)
    expect(parseWeather('<html>502</html>')).toBeUndefined()
  })
})
