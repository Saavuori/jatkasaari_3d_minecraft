import mqtt, { type MqttClient } from 'mqtt'
import type { Feed, FeedState, Fix, Kind } from './types.ts'

/**
 * HSL high-frequency positioning: every tram, bus, metro train, commuter train and ferry, once a second.
 * No key needed. https://digitransit.fi/en/developers/apis/5-realtime-api/vehicle-positions/high-frequency-positioning/
 */
export const HSL_URL = 'wss://mqtt.hsl.fi:443/'
const MODES: Record<string, Kind> = {
  tram: 'tram', bus: 'bus', metro: 'metro', train: 'train', ferry: 'ferry', ubus: 'bus', robot: 'bus', lightrail: 'tram',
}
/** trunk bus lines run in orange */
const TRUNK = new Set(['20', '30', '40', '200', '300', '400', '500', '510', '520', '530', '560', '570', '600'])

/**
 * topic: /hfp/v2/journey/ongoing/vp/<mode>/<operator>/<vehicle>/<route>/<direction>/<headsign>/<start>/<stop>/<geohash>...
 * @param box west, south, east, north: anything outside is dropped
 */
export function parseHfp(topic: string, payload: string, box: number[]): Fix | undefined {
  const p = topic.split('/')
  const kind = MODES[p[6]]
  if (!kind) return
  let vp
  try {
    vp = JSON.parse(payload).VP
  } catch {
    return
  }
  if (!vp || typeof vp.lat !== 'number' || typeof vp.long !== 'number') return
  if (vp.long < box[0] || vp.lat < box[1] || vp.long > box[2] || vp.lat > box[3]) return
  const line: string = vp.desi ?? p[9]
  const name = { tram: 'Tram', bus: 'Bus', metro: 'Metro', train: 'Commuter train', ferry: 'Ferry', ship: '' }[kind]
  // Trains parked for the night keep reporting their last journey, hours behind its timetable. They are there, so they
  // are shown, but not with a line and a delay that are no longer true.
  const parked = !vp.spd && Math.abs(vp.dl ?? 0) > 3600
  return {
    id: `hsl:${p[7]}/${p[8]}`,
    kind,
    t: Date.parse(vp.tst),
    lon: vp.long,
    lat: vp.lat,
    heading: typeof vp.hdg === 'number' ? vp.hdg : undefined,
    speed: typeof vp.spd === 'number' ? vp.spd : undefined,
    track: `${p[9]}:${p[10]}`,
    info: {
      label: parked ? '' : line,
      title: parked ? `${name}, parked` : `${name} ${line}`,
      destination: parked ? undefined : p[11] || undefined,
      delay: !parked && typeof vp.dl === 'number' ? -vp.dl : undefined, // HFP: positive is ahead of schedule
      model: kind === 'bus' && TRUNK.has(line.replace(/\D+$/, '')) ? 'bus_trunk' : kind,
      source: 'HSL',
    },
  }
}

export class HslFeed implements Feed {
  name = 'HSL'
  private client?: MqttClient
  private box: number[]
  constructor(box: number[]) {
    this.box = box
  }

  start(onFix: (f: Fix) => void, onState: (s: FeedState) => void) {
    onState('connecting')
    const c = mqtt.connect(HSL_URL, { reconnectPeriod: 5000, connectTimeout: 15000, clean: true })
    this.client = c
    c.on('connect', () => c.subscribe('/hfp/v2/journey/ongoing/vp/#', (e) => onState(e ? 'error' : 'live')))
    c.on('message', (topic, msg) => {
      const f = parseHfp(topic, msg.toString(), this.box)
      if (f) onFix(f)
    })
    c.on('close', () => onState('connecting'))
    c.on('error', () => onState('error'))
  }

  stop() {
    this.client?.removeAllListeners('close')
    this.client?.end(true)
    this.client = undefined
  }
}
