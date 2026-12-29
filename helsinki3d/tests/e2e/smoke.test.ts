import { expect, test } from '@playwright/test'

// Every outside server is cut off: the test checks this project, not whether the city's servers are up today,
// and at the same time that the page survives when they are not. pipeline/check_sources.py checks the servers.
test('the built page starts, shows its areas and a live vehicle, and survives without the city', async ({ page, baseURL }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(String(e)))
  await page.route((u) => u.origin !== new URL(baseURL!).origin && u.protocol.startsWith('http'), (r) => r.abort())
  await page.routeWebSocket(/^wss:/, (ws) => ws.close())
  await page.goto('/?detail=low&time=2026-06-15T14:00#60.1640,24.9560,170,20,-22')
  await page.waitForFunction(() => 'h3d' in window, null, { timeout: 60_000 })
  await page.evaluate(() => { (window as any).h3d.viewer.resolutionScale = 0.25 }) // drawn by the processor on CI

  await expect(page.getByRole('heading', { name: 'Helsinki 3D' })).toBeVisible()
  await expect(page.getByRole('status')).toContainText('Could not load the 3D mesh and the terrain')
  await expect(page.getByText('Jätkäsaari as planned')).toBeVisible()
  await expect(page.getByText('14:00', { exact: true })).toBeVisible()
  await expect(page.getByText(/City of Helsinki · Transit: HSL/)).toBeVisible()

  // a tram on Aleksanterinkatu, as HSL would report it
  await page.evaluate(() => {
    const { fleet, vehicles } = (window as any).h3d
    const send = () => fleet.ingest({
      id: 'hsl:0040/00001', kind: 'tram', t: Date.now(), lon: 24.9517, lat: 60.16912, heading: 86, speed: 0, track: '1004:1',
      info: { label: '4', title: 'Tram 4', destination: 'Katajanokka', delay: 120, model: 'tram', source: 'HSL' },
    })
    send()
    setInterval(send, 1000)
    vehicles.selected = 'hsl:0040/00001'
  })
  const card = page.getByRole('region', { name: 'Selected vehicle' })
  await expect(card).toContainText('Tram 4 to Katajanokka')
  await expect(card).toContainText('2 min late')
  await expect.poll(() => page.evaluate(() => (window as any).h3d.vehicles.last.get('hsl:0040/00001')?.pose.track)).toBe('1004:1')
  await expect.poll(() => page.evaluate(() => {
    const d = (window as any).h3d.vehicles.drawn.get('hsl:0040/00001')
    return d.cars.filter((m: any) => m.ready).length
  })).toBe(3)

  // the camera goes along, and lets go
  await card.getByRole('button', { name: 'Follow' }).click()
  await expect(card.getByRole('button', { name: 'Stop following' })).toBeVisible()
  await card.getByRole('button', { name: 'Close' }).click()
  await expect(card).toBeHidden()

  // hiding a kind and an area
  await page.getByRole('checkbox', { name: 'Trams' }).uncheck({ force: true })
  await expect.poll(() => page.evaluate(() => (window as any).h3d.vehicles.drawn.size)).toBe(0)
  await page.getByRole('checkbox', { name: 'Jätkäsaari as planned' }).uncheck()
  await expect.poll(() => page.evaluate(() => (window as any).h3d.areas.list.find((a: any) => a.entry.id === 'jatkasaari_planned').on)).toBe(false)

  expect(errors).toEqual([])
})
