import type { FeedState, Kind, Pose } from '../live/types.ts'
import type { Weather } from '../live/weather.ts'
import type { AreaEntry } from '../world/areas.ts'
import type { Quality } from '../world/base.ts'
import { COLOURS } from '../live/render.ts'
import { clockText } from './time.ts'

type Child = Node | string | undefined
function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Record<string, unknown> = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag)
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined) continue
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v as EventListener)
    else if (k in e && k !== 'style' && k !== 'list') (e as unknown as Record<string, unknown>)[k] = v
    else e.setAttribute(k, String(v))
  }
  e.append(...children.filter((c) => c !== undefined))
  return e
}

const KINDS: [Kind, string][] = [
  ['tram', 'Trams'], ['bus', 'Buses'], ['metro', 'Metro'], ['train', 'Trains'], ['ferry', 'Ferries'], ['ship', 'Ships'],
]
const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']

export interface Actions {
  kind(kind: Kind, on: boolean): void
  labels(on: boolean): void
  area(id: string, on: boolean): void
  visit(area: AreaEntry): void
  place(name: string): void
  /** undefined: follow the real clock */
  time(at: { date: string; hour: number } | undefined): void
  quality(q: Quality): void
  follow(on: boolean): void
  deselect(): void
}

export class Panel {
  private counts = new Map<Kind, HTMLElement>()
  private feeds = h('p', { className: 'feeds' })
  private clock = h('span', { className: 'clock' })
  private weather = h('p', { className: 'weather' })
  private areas = h('ul', { className: 'areas' })
  private card = h('section', { className: 'card', hidden: true, 'aria-label': 'Selected vehicle' })
  private cardAge = h('p', { className: 'age' })
  private hour = h('input', { type: 'range', min: '0', max: '24', step: '0.05', 'aria-label': 'Time of day for the light' })
  private date = h('input', { type: 'date', 'aria-label': 'Date for the light' })
  private now = h('button', { type: 'button', className: 'now', 'aria-pressed': 'true' }, 'Now')
  private timeNote = h('p', { className: 'note' })
  private quality = h('select', { 'aria-label': 'Detail' }, ...['low', 'medium', 'high'].map((q) => h('option', { value: q }, q[0].toUpperCase() + q.slice(1))))
  private message = h('p', { className: 'message', role: 'status', hidden: true })
  private states = new Map<string, FeedState>()
  private act: Actions
  private shownCard = ''

  constructor(root: HTMLElement, act: Actions, places: string[], quality: Quality) {
    this.act = act
    const lamps = h('ul', { className: 'kinds' })
    for (const [kind, name] of KINDS) {
      const n = h('span', { className: 'n' }, '–')
      this.counts.set(kind, n)
      lamps.append(h('li', {}, h('label', { style: `--c:${COLOURS[kind]}` },
        h('input', { type: 'checkbox', checked: true, onchange: (e: Event) => act.kind(kind, (e.target as HTMLInputElement).checked) }),
        h('span', { className: 'sign' }), h('span', { className: 'name' }, name), n)))
    }
    const setTime = () => {
      this.now.setAttribute('aria-pressed', 'false')
      act.time({ date: this.date.value, hour: Math.min(23.99, +this.hour.value) })
    }
    this.hour.addEventListener('input', setTime)
    this.date.addEventListener('change', () => this.date.value && setTime())
    this.now.addEventListener('click', () => {
      this.now.setAttribute('aria-pressed', 'true')
      act.time(undefined)
    })
    this.quality.value = quality
    this.quality.addEventListener('change', () => act.quality(this.quality.value as Quality))

    const body = h('div', { className: 'body', id: 'panel-body' },
      h('section', {}, h('h2', {}, 'Out there now'), lamps, this.feeds,
        h('label', { className: 'check' }, h('input', { type: 'checkbox', checked: true, onchange: (e: Event) => act.labels((e.target as HTMLInputElement).checked) }), 'Show line numbers')),
      h('section', {}, h('h2', {}, 'Go to'), h('div', { className: 'places' },
        ...places.map((p) => h('button', { type: 'button', onclick: () => act.place(p) }, p)))),
      h('section', {}, h('h2', {}, 'Newer than the base model'), this.areas),
      h('section', {}, h('h2', {}, 'Light'), h('div', { className: 'light' }, this.now, this.hour, this.date), this.timeNote),
      h('section', { className: 'row' }, h('label', {}, 'Detail ', this.quality)),
    )
    const toggle = h('button', { type: 'button', className: 'toggle', 'aria-controls': 'panel-body', 'aria-expanded': 'true', 'aria-label': 'Panel' })
    const panel = h('aside', { className: 'panel' }, h('header', {}, h('div', {}, h('h1', {}, 'Helsinki 3D'), this.clock, this.weather), toggle), body)
    const open = (on: boolean) => {
      panel.classList.toggle('shut', !on)
      toggle.setAttribute('aria-expanded', String(on))
    }
    toggle.addEventListener('click', () => open(panel.classList.contains('shut')))
    open(!matchMedia('(max-width: 640px)').matches)

    root.append(panel, this.card, this.message,
      h('footer', {},
        'Model, terrain, photo and plans: City of Helsinki · Transit: HSL · Ships and trains: Fintraffic / digitraffic.fi · Weather: FMI · CC BY 4.0 · Drawn with CesiumJS'))
  }

  setCounts(c: Partial<Record<Kind, number>>) {
    for (const [kind, el] of this.counts) el.textContent = String(c[kind] ?? 0)
  }

  setFeed(name: string, s: FeedState) {
    this.states.set(name, s)
    const text = { off: 'off', connecting: 'connecting', live: 'live', error: 'no connection' }
    this.feeds.replaceChildren(...[...this.states].map(([n, v]) => h('span', { className: `feed ${v}` }, `${n} ${text[v]}`)))
  }

  setClock(date: string, hour: number, live: boolean) {
    this.clock.textContent = clockText(hour)
    this.clock.classList.toggle('set', !live)
    if (live && document.activeElement !== this.hour) {
      this.hour.value = String(hour)
      if (this.date.value !== date) this.date.value = date
    }
    this.timeNote.textContent = live ? '' : `Light of ${date} at ${clockText(hour)}. Traffic and weather are still those of this moment.`
  }

  setWeather(w: Weather | undefined) {
    if (!w) return
    const sky = w.cloud === undefined ? undefined : w.cloud < 0.2 ? 'clear' : w.cloud < 0.7 ? 'partly cloudy' : 'overcast'
    this.weather.textContent = [
      w.temperature === undefined ? undefined : `${w.temperature.toFixed(1).replace('-', '−')} °C`,
      w.wind === undefined ? undefined : `${w.wind.toFixed(0)} m/s ${COMPASS[Math.round((w.windFrom ?? 0) / 45) % 8]}`,
      sky,
      w.rain ? (w.temperature !== undefined && w.temperature < 0.5 ? 'snowing' : 'rain') : undefined,
      w.snow ? `${w.snow} cm snow` : undefined,
    ].filter(Boolean).join(' · ')
  }

  setAreas(list: { entry: AreaEntry; on: boolean }[]) {
    this.areas.replaceChildren(...list.map(({ entry, on }) => h('li', {},
      h('label', { className: 'check' },
        h('input', { type: 'checkbox', checked: on, onchange: (e: Event) => this.act.area(entry.id, (e.target as HTMLInputElement).checked) }),
        h('span', {}, entry.title, entry.status === 'live' ? undefined : h('em', {}, entry.status))),
      h('small', {}, `${entry.source}, ${entry.updated}. ${entry.note ?? ''}`),
      entry.view || entry.bounds ? h('button', { type: 'button', onclick: () => this.act.visit(entry) }, 'Show') : undefined)))
  }

  setCard(p: Pose | undefined, following: boolean) {
    this.card.hidden = !p
    if (!p) return void (this.shownCard = '')
    const i = p.info
    const late = i.delay === undefined ? undefined : Math.abs(i.delay) < 60 ? 'On time' : `${Math.round(Math.abs(i.delay) / 60)} min ${i.delay > 0 ? 'late' : 'early'}`
    const speed = p.kind === 'ship' ? `${(p.speed / 0.514444).toFixed(1)} kn` : `${Math.round(p.speed * 3.6)} km/h`
    this.cardAge.textContent = `${speed}${late ? ` · ${late}` : ''} · position ${p.age < 90 ? `${Math.max(0, Math.round(p.age))} s` : `${Math.round(p.age / 60)} min`} old`
    const key = [p.id, i.label, i.destination, following].join('|')
    if (key === this.shownCard) return
    this.shownCard = key
    const size = i.length ? `${i.length} × ${i.width ?? '?'} m` : undefined
    this.card.replaceChildren(h('div', {},
      h('div', { className: 'head' }, h('span', { className: 'badge', style: `--c:${COLOURS[p.kind]};--t:${p.kind === 'ship' ? '#10191d' : '#fff'}${i.label ? '' : ';visibility:hidden'}` }, i.label),
        h('button', { type: 'button', className: 'close', 'aria-label': 'Close', onclick: () => this.act.deselect() }, '×')),
      h('p', { className: 'to' }, p.kind === 'ship' ? i.title : i.title === i.label ? '' : i.title, i.destination ? ` to ${i.destination}` : ''),
      this.cardAge,
      size ? h('p', { className: 'age' }, size) : undefined,
      h('p', { className: 'age' }, `Source: ${i.source}`),
      h('button', { type: 'button', className: 'follow', 'aria-pressed': String(following), onclick: () => this.act.follow(!following) }, following ? 'Stop following' : 'Follow'),
    ))
  }

  setQuality(q: Quality) {
    this.quality.value = q
  }

  say(text: string | undefined) {
    this.message.hidden = !text
    this.message.textContent = text ?? ''
  }
}
