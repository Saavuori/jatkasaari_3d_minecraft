import {
  Cartesian3, Cesium3DTileset, CesiumTerrainProvider, Color, type CustomShader, DynamicAtmosphereLightingType, ImageryLayer, Matrix4, Rectangle, ShadowMode, TileMapServiceImageryProvider,
  type TerrainProvider, Viewer, WebMapServiceImageryProvider, buildModuleUrl,
} from 'cesium'
import world from '../../config/world.json'

export type Quality = 'low' | 'medium' | 'high'
/** Screen-space error in pixels, shadow map size, resolution scale. */
export const QUALITY = {
  low: { sse: 28, shadow: 0, scale: 0.8, msaa: 1, ao: false },
  medium: { sse: 14, shadow: 2048, scale: 1, msaa: 2, ao: false },
  high: { sse: 6, shadow: 4096, scale: 1, msaa: 4, ao: true },
} as const

export async function createViewer(container: HTMLElement) {
  const { terrain, imagery } = world.base
  const b = imagery.bounds
  const viewer = new Viewer(container, {
    baseLayer: ImageryLayer.fromProviderAsync(TileMapServiceImageryProvider.fromUrl(buildModuleUrl('Assets/Textures/NaturalEarthII'))),
    animation: false, timeline: false, geocoder: false, homeButton: false, baseLayerPicker: false, sceneModePicker: false,
    navigationHelpButton: false, infoBox: false, selectionIndicator: false, fullscreenButton: false,
    shadows: true,
    terrainShadows: ShadowMode.RECEIVE_ONLY,
    contextOptions: { webgl: { powerPreference: 'high-performance' } },
  })
  const { scene, camera } = viewer
  const ortho = viewer.imageryLayers.addImageryProvider(
    new WebMapServiceImageryProvider({
      url: imagery.url,
      layers: imagery.layer,
      parameters: { format: 'image/jpeg', version: '1.1.1' },
      tileWidth: 512, tileHeight: 512, maximumLevel: 19,
      rectangle: Rectangle.fromDegrees(b[0], b[1], b[2], b[3]),
    }),
  )
  scene.globe.baseColor = Color.fromCssColorString('#1c2f33')
  scene.globe.enableLighting = false // the day and night of the ground is set with everything else's, see main.ts
  scene.globe.depthTestAgainstTerrain = true
  // The sky must have its night, but Cesium ties that to the lighting of the globe, which is off (above).
  const sky = scene.skyAtmosphere as unknown as { setDynamicLighting(v: number): void }
  const light = sky.setDynamicLighting?.bind(sky)
  if (light) sky.setDynamicLighting = () => light(DynamicAtmosphereLightingType.SUNLIGHT)
  scene.fog.enabled = true
  scene.screenSpaceCameraController.minimumZoomDistance = 3
  scene.screenSpaceCameraController.maximumZoomDistance = 40_000
  viewer.clock.shouldAnimate = false
  viewer.screenSpaceEventHandler.removeInputAction(3) // double click would lock the camera to an entity
  camera.frustum.near = 0.5

  // The city's own servers; if one is down the rest still works.
  const provider = await CesiumTerrainProvider.fromUrl(terrain.url, { requestVertexNormals: true }).catch(() => undefined)
  return { viewer, ortho, terrain: provider }
}

/** How far the terrain is lowered where it is not needed. */
const SINK = 3

/**
 * The terrain is needed where areas are cut out of the mesh. Everywhere else it lies just under the mesh, and because
 * both are coarser from afar, it would show through here and there, above all on the sea. So it is lowered out of
 * sight, except in tiles that touch a cut.
 * Heights for vehicles are still asked from the original.
 */
export function sunkTerrain(original: CesiumTerrainProvider, needed: (tile: Rectangle) => boolean): TerrainProvider {
  const twin = Object.create(original) as CesiumTerrainProvider
  twin.requestTileGeometry = (x, y, level, request) => {
    if (level >= 15 && needed(original.tilingScheme.tileXYToRectangle(x, y, level)))
      return original.requestTileGeometry(x, y, level, request)
    return original.requestTileGeometry(x, y, level, request)?.then((data) => {
      sink(data as unknown as Quantized)
      return data
    })
  }
  return twin
}

/** The part of Cesium's QuantizedMeshTerrainData this touches; tests/unit checks that it is still there. */
export interface Quantized {
  _minimumHeight?: number
  _maximumHeight?: number
}
export function sink(d: Quantized) {
  if (d._minimumHeight === undefined || d._maximumHeight === undefined) return
  d._minimumHeight -= SINK
  d._maximumHeight -= SINK
}

export async function loadMesh(viewer: Viewer, url: string, shader: CustomShader, heightOffset = 0) {
  const t = await Cesium3DTileset.fromUrl(url, {
    maximumScreenSpaceError: QUALITY.medium.sse,
    cacheBytes: 768 * 1024 * 1024,
    maximumCacheOverflowBytes: 512 * 1024 * 1024,
    foveatedTimeDelay: 0.1,
    skipLevelOfDetail: false,
    enablePick: true,
  })
  t.customShader = shader
  if (heightOffset) {
    const c = t.boundingSphere.center
    const up = Cartesian3.normalize(c, new Cartesian3())
    t.modelMatrix = Matrix4.fromTranslation(Cartesian3.multiplyByScalar(up, heightOffset, up))
  }
  viewer.scene.primitives.add(t)
  return t
}

export function applyQuality(viewer: Viewer, meshes: Cesium3DTileset[], q: Quality) {
  const c = QUALITY[q]
  for (const m of meshes) m.maximumScreenSpaceError = c.sse
  viewer.resolutionScale = c.scale
  viewer.scene.msaaSamples = c.msaa
  viewer.scene.globe.maximumScreenSpaceError = q === 'high' ? 1.5 : 2.5
  const sm = viewer.shadowMap
  sm.enabled = c.shadow > 0
  if (c.shadow) sm.size = c.shadow
  sm.softShadows = q === 'high'
  sm.maximumDistance = q === 'high' ? 2200 : 1300
  const ao = viewer.scene.postProcessStages.ambientOcclusion
  ao.enabled = c.ao
  ao.uniforms.intensity = 2.2
  ao.uniforms.lengthCap = 0.35
}
