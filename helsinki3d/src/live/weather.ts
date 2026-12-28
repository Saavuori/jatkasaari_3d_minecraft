/** Finnish Meteorological Institute open data (CC BY 4.0): the latest observation at Kaisaniemi. No key. */
const URL_ =
  'https://opendata.fmi.fi/wfs?service=WFS&version=2.0.0&request=getFeature' +
  '&storedquery_id=fmi::observations::weather::simple&fmisid=100971&timestep=10' +
  '&parameters=t2m,ws_10min,wd_10min,n_man,vis,snow_aws,ri_10min'

export interface Weather {
  /** ms since 1970 */
  time: number
  temperature?: number
  /** m/s, and degrees it blows from */
  wind?: number
  windFrom?: number
  /** 0 clear .. 1 overcast */
  cloud?: number
  /** metres */
  visibility?: number
  /** cm */
  snow?: number
  /** mm/h */
  rain?: number
}

export function parseWeather(xml: string): Weather | undefined {
  const get = (s: string, tag: string) => new RegExp(`<BsWfs:${tag}>([^<]*)<`).exec(s)?.[1]
  const last: Record<string, number> = {}
  let time = 0
  for (const [el] of xml.matchAll(/<BsWfs:BsWfsElement[\s\S]*?<\/BsWfs:BsWfsElement>/g)) {
    const v = Number(get(el, 'ParameterValue'))
    const name = get(el, 'ParameterName')
    if (!name || !Number.isFinite(v)) continue // missing values come as NaN
    last[name] = v // elements are in time order: the newest valid value of each parameter stays
    time = Math.max(time, Date.parse(get(el, 'Time') ?? '') || 0)
  }
  if (!time) return
  return {
    time,
    temperature: last.t2m,
    wind: last.ws_10min,
    windFrom: last.wd_10min,
    cloud: last.n_man === undefined || last.n_man > 8 ? undefined : last.n_man / 8, // 9: sky not visible
    visibility: last.vis,
    snow: last.snow_aws === undefined ? undefined : Math.max(0, last.snow_aws), // -1: no snow at all
    rain: last.ri_10min,
  }
}

export async function fetchWeather(): Promise<Weather | undefined> {
  const from = new Date(Date.now() - 2 * 3600_000).toISOString().slice(0, 19) + 'Z'
  const r = await fetch(`${URL_}&starttime=${from}`)
  return r.ok ? parseWeather(await r.text()) : undefined
}
