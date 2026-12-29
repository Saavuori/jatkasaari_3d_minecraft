import '@fontsource-variable/schibsted-grotesk'
import {
  BoundingSphere, Cartesian2, Cartesian3, Cartographic, type Cesium3DTileset, Color, HeadingPitchRange, JulianDate, Math as CMath, Matrix4, ScreenSpaceEventHandler,
  ScreenSpaceEventType, Transforms, defined,
} from 'cesium'
import world from '../config/world.json'
import { ShipFeed, TrainFeed } from './live/digitraffic.ts'
import { Fleet } from './live/fleet.ts'
import { HslFeed } from './live/hsl.ts'
import { VehicleLayer } from './live/render.ts'
import { fetchWeather } from './live/weather.ts'
import { type Actions, Panel } from './ui/panel.ts'
import { fromHelsinki, helsinki } from './ui/time.ts'
import './ui/style.css'
import { type AreaEntry, Areas } from './world/areas.ts'
import { QUALITY, type Quality, applyQuality, createViewer, loadMesh, sunkTerrain } from './world/base.ts'
import { Heights } from './world/heights.ts'
import { Look, windowsLit } from './world/look.ts'
import { Water } from './world/water.ts'

/** lon, lat, height of what to look at; then heading, pitch (degrees) and distance (m). */
const PLACES: Record<string, [number, number, number, number, number, number]> = {
  'Senate Square': [24.9522, 60.1695, 20, 8, -20, 420],
  'South Harbour': [24.957, 60.1655, 0, 325, -22, 900],
  'Railway Station': [24.9414, 60.1712, 15, 12, -28, 520],
  Jätkäsaari: [24.9145, 60.1555, 5, 330, -24, 1100],
  Töölönlahti: [24.9345, 60.1765, 5, 350, -24, 1000],
  'Olympic Stadium': [24.927, 60.1869, 15, 25, -26, 620],
  Pasila: [24.9335, 60.1985, 20, 200, -24, 800],
  Kalasatama: [24.9775, 60.1875, 20, 320, -20, 900],
  Kruunusillat: [24.985, 60.1755, 15, 55, -14, 1100],
  Suomenlinna: [24.985, 60.1465, 5, 335, -26, 1000],
}
const box = world.bounds
/** Ships and trains are shown somewhat past the edge of the city. */
const liveBox = [box[0] - 0.05, box[1] - 0.03, box[2] + 0.05, box[3] + 0.02]
const params = new URLSearchParams(location.search)

async function main() {
  const root = document.getElementById('ui')!
  const small = matchMedia('(max-width: 640px), (pointer: coarse)').matches
  let quality = ((params.get('detail') ?? localStorage.getItem('detail') ?? (small ? 'low' : 'medium')) as Quality)
  if (!(quality in QUALITY)) quality = 'medium'
  const { viewer, terrain } = await createViewer(document.getElementById('globe')!)
  const { scene, camera } = viewer

  // ---------------------------------------------------------------- the city
  const look = new Look()
  const photo = look.shader('photo')
  const meshes: Cesium3DTileset[] = []
  const problems: string[] = []
  const mesh = await loadMesh(viewer, world.base.mesh.url, photo).catch(() => void problems.push('the 3D mesh'))
  if (mesh) meshes.push(mesh)
  if (!terrain) problems.push('the terrain')
  const water = new Water(look)
  const areas = new Areas(viewer, mesh, look, photo)
  areas.onMesh = (m) => {
    meshes.push(m)
    applyQuality(viewer, meshes, quality)
  }
  const heights = new Heights(terrain, mesh, scene)
  const fleet = new Fleet()
  const vehicles = new VehicleLayer(viewer, fleet, heights, areas, look)
  applyQuality(viewer, meshes, quality)

  // ---------------------------------------------------------------- the camera
  let following = false
  const fly = (p: [number, number, number, number, number, number], duration?: number) => {
    follow(false)
    camera.flyToBoundingSphere(new BoundingSphere(Cartesian3.fromDegrees(p[0], p[1], p[2]), 0), {
      offset: new HeadingPitchRange(CMath.toRadians(p[3]), CMath.toRadians(p[4]), p[5]), duration,
    })
  }
  const fromHash = () => {
    const v = location.hash.slice(1).split(',').map(Number)
    if (v.length < 5 || v.some((x) => !Number.isFinite(x))) return false
    camera.setView({ destination: Cartesian3.fromDegrees(v[1], v[0], v[2]), orientation: { heading: CMath.toRadians(v[3]), pitch: CMath.toRadians(v[4]), roll: 0 } })
    return true
  }
  if (!fromHash()) fly(PLACES['South Harbour'], 0)
  addEventListener('hashchange', fromHash)
  camera.moveEnd.addEventListener(() => {
    heights.forgetDecks()
    if (following) return
    const c = camera.positionCartographic
    const d = CMath.toDegrees
    history.replaceState(null, '', `#${d(c.latitude).toFixed(5)},${d(c.longitude).toFixed(5)},${c.height.toFixed(0)},${d(camera.heading).toFixed(0)},${d(camera.pitch).toFixed(0)}`)
  })

  function follow(on: boolean) {
    if (on === following) return
    following = on
    if (!on) camera.lookAtTransform(Matrix4.IDENTITY)
  }
  const track = () => {
    const at = vehicles.selected && vehicles.last.get(vehicles.selected)
    if (!following || !at) return
    const frame = Transforms.eastNorthUpToFixedFrame(at.position)
    // in the vehicle's own frame the camera stays put unless the visitor moves it
    const offset = Matrix4.equals(camera.transform, Matrix4.IDENTITY)
      ? Matrix4.multiplyByPoint(Matrix4.inverseTransformation(frame, new Matrix4()), camera.positionWC, new Cartesian3())
      : Cartesian3.clone(camera.position)
    const far = Cartesian3.magnitude(offset)
    const most = at.pose.kind === 'ship' ? 900 : 180
    if (far > most * 4) Cartesian3.multiplyByScalar(offset, (most * 4) / far, offset)
    camera.lookAtTransform(frame, offset)
  }

  // ---------------------------------------------------------------- the panel
  let set: { date: string; hour: number } | undefined
  const act: Actions = {
    kind: (k, on) => (on ? vehicles.hidden.delete(k) : vehicles.hidden.add(k)),
    labels: (on) => (vehicles.labels = on),
    area: (id, on) => void areas.set(id, on).then(() => panel.setAreas(areas.list)),
    visit: (a: AreaEntry) => {
      follow(false)
      const v = a.view
      if (v)
        camera.flyTo({
          destination: Cartesian3.fromDegrees(v.lon, v.lat, v.height),
          orientation: { heading: CMath.toRadians(v.heading), pitch: CMath.toRadians(v.pitch), roll: 0 },
        })
      else if (a.bounds) fly([(a.bounds[0] + a.bounds[2]) / 2, (a.bounds[1] + a.bounds[3]) / 2, 0, 0, -45, Math.min(14_000, (a.bounds[2] - a.bounds[0]) * 70_000)])
    },
    place: (n) => fly(PLACES[n]),
    time: (t) => (set = t),
    quality: (q) => {
      quality = q
      localStorage.setItem('detail', q)
      applyQuality(viewer, meshes, q)
    },
    follow,
    deselect: () => {
      follow(false)
      vehicles.selected = undefined
    },
  }
  const panel = new Panel(root, act, Object.keys(PLACES), quality)
  if (params.get('ui') === '0') root.hidden = true
  panel.say('Loading the city…')
  const given = params.get('time')?.split('T')
  if (given?.length === 2) set = { date: given[0], hour: +given[1].split(':')[0] + +(given[1].split(':')[1] ?? 0) / 60 }

  new ScreenSpaceEventHandler(scene.canvas).setInputAction((e: { position: Cartesian2 }) => {
    const id = scene.pick(e.position, 9, 9)?.id
    if (id?.vehicle) vehicles.selected = id.vehicle
    else act.deselect()
  }, ScreenSpaceEventType.LEFT_CLICK)

  // ---------------------------------------------------------------- data
  const json = async (f: string) => (await fetch(`./world/${f}`)).json()
  await Promise.all([
    areas.load(params.has('drafts')).then(() => {
      if (terrain) viewer.terrainProvider = sunkTerrain(terrain, (r) => areas.touches(r))
      return areas.show()
    }).then(() => panel.setAreas(areas.list)),
    water.add(viewer),
    json('tracks.json').then((t) => fleet.loadTracks(t)),
    json('track_heights.json').then((t) => heights.loadTracks(t)),
    json('bridges.json').then((b) => heights.loadBridges(b)),
  ])
  const weather = () => fetchWeather().then((w) => {
    look.weather = w ?? look.weather
    panel.setWeather(w)
  }).catch(() => {})
  weather()
  setInterval(weather, 10 * 60_000)

  // ---------------------------------------------------------------- live
  const feeds = params.get('live') === '0' ? [] : [new HslFeed(box), new ShipFeed(liveBox), new TrainFeed(liveBox)]
  const start = () => feeds.forEach((f) => f.start((x) => fleet.ingest(x), (s) => panel.setFeed(f.name, s)))
  start()
  // a hidden tab draws nothing: do not keep the public servers busy for it
  let asleep: ReturnType<typeof setTimeout> | undefined
  let stopped = false
  document.addEventListener('visibilitychange', () => {
    clearTimeout(asleep)
    if (document.hidden) asleep = setTimeout(() => {
      feeds.forEach((f) => f.stop())
      stopped = true
    }, 60_000)
    else if (stopped) {
      stopped = false
      start()
    }
  })

  // ---------------------------------------------------------------- every frame
  let loaded = false
  let slowTick = 0
  let frames = 0
  let slow = 0
  const layerLight = () => {
    const l = look.light
    const flat = l.sky.y + l.sun.y * (0.35 + 0.65 * Math.max(0, l.sunDir.z))
    const b = Math.min(1.25, Math.max(0.06, flat ** (1 / 2.2)))
    for (let i = 0; i < viewer.imageryLayers.length; i++) viewer.imageryLayers.get(i).brightness = b
  }
  scene.preUpdate.addEventListener(() => {
    const now = Date.now()
    const at = set ? fromHelsinki(set.date, set.hour) : now
    look.windows = windowsLit(set ? set.hour : helsinki(at).hour)
    JulianDate.fromDate(new Date(at), viewer.clock.currentTime)
    look.update(viewer, at)
    water.update(look)
    vehicles.update(now)
    track()
    frames++
    if (now - slowTick < 1000) return

    // ---- once a second
    const fps = (frames * 1000) / (now - slowTick)
    slowTick = now
    frames = 0
    areas.update()
    layerLight()
    const w = look.weather
    const cloud = w?.cloud ?? 0.3
    const s = viewer.shadowMap
    s.enabled = QUALITY[quality].shadow > 0 && look.sun.elevation > 1 && cloud < 0.9
    // the photos have shadows of their own: a new one is a touch, not a hole
    s.darkness = 0.62 + 0.3 * cloud
    const sky = scene.skyAtmosphere!
    sky.saturationShift = -0.75 * look.day * Math.max(0, cloud - 0.35) / 0.65
    sky.brightnessShift = -0.12 * cloud * look.day
    // Cesium's sky is black as soon as the sun is down. Twilight goes on until it is 14 degrees under; then come the stars.
    const dusk = 1 - Math.min(1, Math.max(0, -look.sun.elevation / 14))
    scene.skyBox!.show = dusk === 0
    scene.backgroundColor = new Color(0.1 * dusk ** 2, 0.17 * dusk ** 1.7, 0.36 * dusk ** 1.4)
    const haze = w?.visibility ? Math.min(6, 30_000 / Math.max(500, w.visibility)) : 1
    scene.fog.density = 0.0002 * haze
    const h = helsinki(at)
    panel.setClock(h.date, h.hour, !set)
    panel.setCounts(vehicles.counts)
    if (vehicles.selected && !vehicles.last.has(vehicles.selected)) act.deselect()
    panel.setCard(vehicles.selected ? vehicles.last.get(vehicles.selected)?.pose : undefined, following)

    // a machine that cannot keep up gets less detail, once per step, unless the visitor chose
    slow = fps < 14 && !document.hidden && loaded ? slow + 1 : 0
    if (slow >= 12 && quality !== 'low' && !localStorage.getItem('detail') && !params.has('detail')) {
      slow = 0
      quality = quality === 'high' ? 'medium' : 'low'
      applyQuality(viewer, meshes, quality)
      panel.setQuality(quality)
    }
  })

  const done = () => {
    loaded = true
    panel.say(problems.length ? `Could not load ${problems.join(' and ')} from the city's server. Everything else works; reload to try again.` : undefined)
  }
  if (mesh) mesh.initialTilesLoaded.addEventListener(done)
  setTimeout(() => !loaded && done(), mesh ? 20_000 : 0)

  // for the browser test and the console
  Object.assign(window, { h3d: { viewer, fleet, vehicles, areas, heights, look, meshes, Cartographic, defined, act } })
}

main().catch((e) => {
  console.error(e)
  const p = document.createElement('p')
  p.className = 'message'
  p.textContent = `Helsinki 3D could not start: ${e?.message ?? e}. It needs WebGL 2.`
  document.getElementById('ui')!.append(p)
})
