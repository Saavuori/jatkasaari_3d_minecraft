/** Where the sun is, from the NOAA formulas: good to about 0.1 degrees. */
export interface Sun {
  /** degrees above the horizon */
  elevation: number
  /** degrees clockwise from north */
  azimuth: number
  /** unit vector east, north, up */
  dir: [number, number, number]
}

export function sunAt(ms: number, lon: number, lat: number): Sun {
  const rad = Math.PI / 180
  const d = ms / 86400000 + 2440587.5 - 2451545.0
  const g = (357.529 + 0.98560028 * d) * rad
  const q = 280.459 + 0.98564736 * d
  const L = (q + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * rad
  const e = (23.439 - 0.00000036 * d) * rad
  const ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L))
  const dec = Math.asin(Math.sin(e) * Math.sin(L))
  const gmst = (280.46061837 + 360.98564736629 * d) * rad
  const ha = gmst + lon * rad - ra
  const la = lat * rad
  const up = Math.sin(la) * Math.sin(dec) + Math.cos(la) * Math.cos(dec) * Math.cos(ha)
  const east = -Math.cos(dec) * Math.sin(ha)
  const north = Math.cos(la) * Math.sin(dec) - Math.sin(la) * Math.cos(dec) * Math.cos(ha)
  return {
    elevation: Math.asin(up) / rad,
    azimuth: (Math.atan2(east, north) / rad + 360) % 360,
    dir: [east, north, up],
  }
}

export const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)))
  return t * t * (3 - 2 * t)
}

/** 0 at night, 1 in full daylight; twilight in between. */
export const daylight = (elevation: number) => smooth(-7, 6, elevation)

/** Linear RGB of direct sunlight: orange at the horizon, white higher up, gone below it. */
export function sunColour(elevation: number): [number, number, number] {
  const up = smooth(-1.5, 3, elevation)
  const high = smooth(0, 22, elevation)
  return [up, up * (0.52 + 0.42 * high), up * (0.26 + 0.6 * high)]
}
