import mqtt, { type MqttClient } from 'mqtt'
import type { Feed, FeedState, Fix } from './types.ts'

/**
 * Fintraffic / digitraffic.fi, CC BY 4.0. No key; it asks clients to name themselves in the Digitraffic-User header.
 * Ships:  https://www.digitraffic.fi/en/marine-traffic/
 * Trains: https://www.digitraffic.fi/en/railway-traffic/
 */
const HEADERS = { 'Digitraffic-User': 'helsinki3d/web' }
const MARINE = 'https://meri.digitraffic.fi/api/ais/v1'
const RAIL = 'https://rata.digitraffic.fi/api/v1'

const inBox = (lon: number, lat: number, b: number[]) => lon >= b[0] && lat >= b[1] && lon <= b[2] && lat <= b[3]
const getJson = async (url: string) => {
  const r = await fetch(url, { headers: HEADERS })
  if (!r.ok) throw new Error(`${r.status} ${url}`)
  return r.json()
}

// ---------------------------------------------------------------- ships
export interface VesselMeta {
  name?: string
  destination?: string
  length?: number
  width?: number
  type?: number
}

/** The two APIs name the same AIS fields differently: REST has shipType and referencePointA, MQTT type and refA. */
export function parseVessel(m: Record<string, any>): VesselMeta {
  const r = (k: string) => Number(m[`ref${k}`] ?? m[`referencePoint${k}`] ?? 0)
  return {
    name: m.name?.trim() || undefined,
    destination: m.destination?.trim() || undefined,
    length: r('A') + r('B') || undefined,
    width: r('C') + r('D') || undefined,
    type: m.type ?? m.shipType,
  }
}

export function shipModel(m: VesselMeta): string {
  const kind = Math.floor((m.type ?? 0) / 10)
  if ((m.length ?? 0) < 45) return kind === 6 ? 'ferry' : 'ship_small'
  return kind === 6 ? 'ship_passenger' : 'ship_cargo'
}
const SHIP_TYPES: Record<number, string> = {
  3: 'Special vessel', 4: 'High-speed craft', 5: 'Pilot, tug or service vessel', 6: 'Passenger ship', 7: 'Cargo ship', 8: 'Tanker', 9: 'Other vessel',
}

/** One AIS position. `t` in ms. Heading 511 and course 360 mean "not available". */
export function shipFix(mmsi: number | string, loc: Record<string, any>, t: number, meta: VesselMeta): Fix {
  const cog = typeof loc.cog === 'number' && loc.cog < 360 ? loc.cog : undefined
  const heading = typeof loc.heading === 'number' && loc.heading < 360 ? loc.heading : cog
  const sog = typeof loc.sog === 'number' && loc.sog < 102.3 ? loc.sog : 0
  return {
    id: `ais:${mmsi}`,
    kind: 'ship',
    t,
    lon: loc.lon,
    lat: loc.lat,
    heading,
    speed: sog < 0.4 ? 0 : sog * 0.514444,
    info: {
      label: meta.name ?? `MMSI ${mmsi}`,
      title: SHIP_TYPES[Math.floor((meta.type ?? 0) / 10)] ?? 'Vessel',
      destination: meta.destination,
      length: meta.length,
      width: meta.width,
      model: shipModel(meta),
      source: 'Digitraffic marine',
    },
  }
}

export class ShipFeed implements Feed {
  name = 'Ships'
  private client?: MqttClient
  private meta = new Map<string, VesselMeta>()
  private box: number[]
  constructor(box: number[]) {
    this.box = box
  }

  start(onFix: (f: Fix) => void, onState: (s: FeedState) => void) {
    onState('connecting')
    const c = mqtt.connect('wss://meri.digitraffic.fi:443/mqtt', { reconnectPeriod: 10000, connectTimeout: 15000 })
    this.client = c
    const first = this.snapshot(onFix).catch(() => onState('error'))
    c.on('connect', () =>
      first.then(() => {
        if (this.client === c) c.subscribe(['vessels-v2/+/location', 'vessels-v2/+/metadata'], (e) => onState(e ? 'error' : 'live'))
      }),
    )
    c.on('message', (topic, msg) => {
      const [, mmsi, what] = topic.split('/')
      let m
      try {
        m = JSON.parse(msg.toString())
      } catch {
        return
      }
      if (what === 'metadata') this.meta.set(mmsi, parseVessel(m))
      else if (inBox(m.lon, m.lat, this.box)) onFix(shipFix(mmsi, m, m.time * 1000, this.meta.get(mmsi) ?? {}))
    })
    c.on('close', () => onState('connecting'))
    c.on('error', () => onState('error'))
  }

  /** Moored ships report every few minutes, so begin with everybody's last known position. */
  private async snapshot(onFix: (f: Fix) => void) {
    const [vessels, locations] = await Promise.all([getJson(`${MARINE}/vessels`), getJson(`${MARINE}/locations`)])
    for (const v of vessels) this.meta.set(String(v.mmsi), parseVessel(v))
    for (const f of locations.features) {
      const [lon, lat] = f.geometry.coordinates
      if (inBox(lon, lat, this.box))
        onFix(shipFix(f.mmsi, { ...f.properties, lon, lat }, f.properties.timestampExternal, this.meta.get(String(f.mmsi)) ?? {}))
    }
  }

  stop() {
    this.client?.removeAllListeners('close')
    this.client?.end(true)
    this.client = undefined
  }
}

// ---------------------------------------------------------------- long-distance trains
interface TrainMeta {
  type: string
  category: string
  to?: string
  delay?: number
}

/** Commuter trains come from HSL once a second, so only the others are taken from here. */
export function trainFix(m: Record<string, any>, meta: TrainMeta | undefined, before?: Fix): Fix | undefined {
  if (!meta || meta.category === 'Commuter') return
  const [lon, lat] = m.location.coordinates
  let heading = before?.heading
  if (before) {
    const dx = (lon - before.lon) * Math.cos((lat * Math.PI) / 180)
    const dy = lat - before.lat
    if (Math.hypot(dx, dy) > 0.00015) heading = ((Math.atan2(dx, dy) * 180) / Math.PI + 360) % 360
  }
  return {
    id: `train:${m.departureDate}/${m.trainNumber}`,
    kind: 'train',
    t: Date.parse(m.timestamp),
    lon,
    lat,
    heading,
    speed: heading === undefined ? 0 : (m.speed ?? 0) / 3.6,
    info: {
      label: `${meta.type} ${m.trainNumber}`,
      title: `${meta.type} ${m.trainNumber}`,
      destination: meta.to,
      delay: meta.delay,
      operator: 'VR',
      model: meta.category === 'Long-distance' ? (meta.type === 'S' ? 'train' : 'intercity') : 'intercity',
      source: 'Digitraffic rail',
    },
  }
}

export function parseTrains(list: Record<string, any>[]): Map<string, TrainMeta> {
  const out = new Map<string, TrainMeta>()
  for (const t of list) {
    const rows = t.timeTableRows ?? []
    const passed = rows.filter((r: any) => r.actualTime).pop()
    out.set(`${t.departureDate}/${t.trainNumber}`, {
      type: t.trainType,
      category: t.trainCategory,
      to: rows.at(-1)?.stationShortCode,
      delay: passed?.differenceInMinutes === undefined ? undefined : passed.differenceInMinutes * 60,
    })
  }
  return out
}

export class TrainFeed implements Feed {
  name = 'Trains'
  private client?: MqttClient
  private meta = new Map<string, TrainMeta>()
  private last = new Map<string, Fix>()
  private timer?: ReturnType<typeof setInterval>
  private box: number[]
  constructor(box: number[]) {
    this.box = box
  }

  start(onFix: (f: Fix) => void, onState: (s: FeedState) => void) {
    onState('connecting')
    const names = async () => {
      const q = 'arrived_trains=30&arriving_trains=100&departed_trains=30&departing_trains=60&include_nonstopping=true'
      const lists = await Promise.all(['PSL', 'TKL'].map((s) => getJson(`${RAIL}/live-trains/station/${s}?${q}`)))
      this.meta = parseTrains(lists.flat())
    }
    this.timer = setInterval(() => names().catch(() => {}), 120_000)
    const c = mqtt.connect('wss://rata.digitraffic.fi:443/mqtt', { reconnectPeriod: 10000, connectTimeout: 15000 })
    this.client = c
    const first = names().catch(() => onState('error'))
    c.on('connect', () =>
      first.then(() => {
        if (this.client === c) c.subscribe('train-locations/#', (e) => onState(e ? 'error' : 'live'))
      }),
    )
    c.on('message', (_topic, msg) => {
      try {
        const m = JSON.parse(msg.toString())
        const [lon, lat] = m.location.coordinates
        if (!inBox(lon, lat, this.box)) return
        const key = `${m.departureDate}/${m.trainNumber}`
        const f = trainFix(m, this.meta.get(key), this.last.get(key))
        if (!f) return
        this.last.set(key, f)
        onFix(f)
      } catch {
        /* a malformed message is not worth stopping for */
      }
    })
    c.on('close', () => onState('connecting'))
    c.on('error', () => onState('error'))
  }

  stop() {
    clearInterval(this.timer)
    this.client?.removeAllListeners('close')
    this.client?.end(true)
    this.client = undefined
  }
}
