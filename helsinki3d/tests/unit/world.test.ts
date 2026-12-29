import { BoundingSphere, Cartesian3, QuantizedMeshTerrainData, Rectangle } from 'cesium'
import { describe, expect, it } from 'vitest'
import { fromHelsinki, helsinki } from '../../src/ui/time.ts'
import { inRing } from '../../src/world/areas.ts'
import { sink } from '../../src/world/base.ts'
import { windowsLit } from '../../src/world/look.ts'
import { daylight, sunAt } from '../../src/world/sun.ts'

const at = (iso: string) => sunAt(Date.parse(iso), 24.945, 60.17)

describe('sun over Helsinki', () => {
  it('stands as high as the almanac says', () => {
    expect(at('2026-06-21T10:22:00Z').elevation).toBeCloseTo(90 - 60.17 + 23.44, 0) // local noon at midsummer
    expect(at('2026-12-21T10:19:00Z').elevation).toBeCloseTo(90 - 60.17 - 23.44, 0)
    expect(at('2026-06-21T10:22:00Z').azimuth).toBeCloseTo(180, -1)
  })
  it('sets in the evening: 22:50 at midsummer, 15:12 in December', () => {
    expect(Math.abs(at('2026-06-21T19:50:00Z').elevation + 0.8)).toBeLessThan(0.5)
    expect(Math.abs(at('2026-12-21T13:12:00Z').elevation + 0.8)).toBeLessThan(0.5)
    expect(daylight(at('2026-12-21T18:00:00Z').elevation)).toBe(0)
  })
})

describe('Helsinki time', () => {
  it('knows summer and winter time', () => {
    expect(helsinki(Date.parse('2026-06-15T12:30:00Z'))).toEqual({ date: '2026-06-15', hour: 15.5 })
    expect(helsinki(Date.parse('2026-12-31T23:00:00Z'))).toEqual({ date: '2027-01-01', hour: 1 })
  })
  it('goes back again, also on the days the clocks change', () => {
    for (const [d, h, utc] of [
      ['2026-06-15', 15.5, '2026-06-15T12:30:00Z'], ['2026-03-29', 1, '2026-03-28T23:00:00Z'], ['2026-03-29', 12, '2026-03-29T09:00:00Z'], ['2026-10-25', 12, '2026-10-25T10:00:00Z'],
    ] as const) expect(fromHelsinki(d, h)).toBe(Date.parse(utc))
  })
  it('has more windows lit in the evening than at four in the morning', () => {
    expect(windowsLit(20.5)).toBeGreaterThan(0.4)
    expect(windowsLit(4)).toBeLessThan(0.1)
  })
})

it('knows what is inside a cut', () => {
  const ring = [0, 0, 2, 0, 2, 2, 1, 1, 0, 2]
  expect(inRing(ring, 0.5, 0.5)).toBe(true)
  expect(inRing(ring, 1, 1.8)).toBe(false)
  expect(inRing(ring, 3, 1)).toBe(false)
})

it('still finds the heights inside a Cesium terrain tile, and lowers them', () => {
  const tile = new QuantizedMeshTerrainData({
    minimumHeight: 0, maximumHeight: 10, quantizedVertices: new Uint16Array([0, 32767, 0, 0, 0, 32767, 0, 0, 0]), indices: new Uint16Array([0, 1, 2]),
    boundingSphere: new BoundingSphere(), horizonOcclusionPoint: new Cartesian3(), westIndices: [], southIndices: [], eastIndices: [], northIndices: [],
    westSkirtHeight: 1, southSkirtHeight: 1, eastSkirtHeight: 1, northSkirtHeight: 1,
  })
  const at = () => tile.interpolateHeight(new Rectangle(0, 0, 1, 1), 0.2, 0.2)
  expect(at()).toBeCloseTo(0)
  sink(tile as never)
  expect(at()).toBeCloseTo(-3)
})
