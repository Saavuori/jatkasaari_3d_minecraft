export type Kind = 'tram' | 'bus' | 'metro' | 'train' | 'ferry' | 'ship'

/** One observed position. Every adapter turns its source's messages into these. */
export interface Fix {
  id: string
  kind: Kind
  /** when it was measured, ms since 1970 */
  t: number
  lon: number
  lat: number
  /** degrees clockwise from north */
  heading?: number
  /** metres per second */
  speed?: number
  /** key into tracks.json: the rails this vehicle runs on */
  track?: string
  info: VehicleInfo
}

export interface VehicleInfo {
  /** line number, train number or ship name */
  label: string
  title: string
  destination?: string
  operator?: string
  /** seconds; positive is late */
  delay?: number
  /** metres, ships only */
  length?: number
  width?: number
  /** which 3D model, see render.ts */
  model: string
  source: string
}

/** What the renderer draws: where the vehicle is right now. */
export interface Pose {
  id: string
  kind: Kind
  lon: number
  lat: number
  heading: number
  speed: number
  /** seconds since the last observation */
  age: number
  /** on the rails of a known route: its key in tracks.json and metres along it */
  track?: string
  s?: number
  info: VehicleInfo
}

export type FeedState = 'off' | 'connecting' | 'live' | 'error'

export interface Feed {
  name: string
  start(onFix: (f: Fix) => void, onState: (s: FeedState) => void): void
  stop(): void
}
