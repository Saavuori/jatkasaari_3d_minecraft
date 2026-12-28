/** Helsinki's wall clock, whatever the visitor's own time zone is. */
const parts = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/Helsinki', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
})

/** Local date (YYYY-MM-DD) and hours since midnight. */
export function helsinki(ms: number): { date: string; hour: number } {
  const p = Object.fromEntries(parts.formatToParts(ms).map((x) => [x.type, x.value]))
  return { date: `${p.year}-${p.month}-${p.day}`, hour: +p.hour + +p.minute / 60 + +p.second / 3600 }
}

/** The moment when Helsinki's clocks show this. */
export function fromHelsinki(date: string, hour: number): number {
  const asUtc = Date.parse(`${date}T00:00:00Z`) + hour * 3600_000
  const offset = (ms: number) => {
    const h = helsinki(ms)
    return Date.parse(`${h.date}T00:00:00Z`) + h.hour * 3600_000 - ms
  }
  const first = asUtc - offset(asUtc)
  return Math.round(asUtc - offset(first)) // the second round settles the days when the clocks change
}

export const clockText = (hour: number) => {
  const m = Math.floor(hour * 60 + 1e-6)
  return `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}
