import {
  Cartesian3, CustomShader, LightingModel, Matrix3, Matrix4, TextureUniform, Transforms, UniformType, type Viewer, Cartesian2, buildModuleUrl,
} from 'cesium'
import type { Weather } from '../live/weather.ts'
import world from '../../config/world.json'
import { SEA_GLSL } from './water.ts'
import { type Sun, daylight, smooth, sunAt, sunColour } from './sun.ts'

const { origin, groundmap: gm } = world

/**
 * One light for everything: the photographed mesh, the modelled buildings and the vehicles.
 *
 * The mesh's photos already contain daylight, so it is not lit again from scratch. The shader brightens and tints it
 * by the real sun, darkens it at night, and then adds what is really there after dark: light from the city's
 * registered street lamps (groundmap.webp) and windows. Snow and wet ground follow the weather observation.
 *
 * Positions are taken relative to the camera and only then moved to the city's east-north-up frame, because 32-bit
 * numbers from the centre of the Earth are half a metre coarse.
 */
const GLSL = `${SEA_GLSL}
float hash13(vec3 p) { p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
float noise2(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash13(vec3(i, 1.0)), hash13(vec3(i + vec2(1, 0), 1.0)), f.x),
             mix(hash13(vec3(i + vec2(0, 1), 1.0)), hash13(vec3(i + vec2(1, 1), 1.0)), f.x), f.y);
}
void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
  vec3 pe = fsInput.attributes.positionEC;
  mat3 toCity = u_ecefToEnu * czm_inverseViewRotation;
  vec3 p = u_camera + toCity * pe;
  p.z += dot(p.xy, p.xy) * 7.84e-8; // the Earth curves away under the flat frame: 2 m at 5 km
  vec3 facet = normalize(cross(dFdx(pe), dFdy(pe)));
  #ifdef HAS_NORMALS
    vec3 ne = u_photo > 0.5 ? facet : normalize(material.normalEC);
  #else
    vec3 ne = facet;
  #endif
  if (dot(ne, pe) > 0.0) ne = -ne;
  vec3 n = normalize(toCity * ne);
  vec3 col = material.diffuse;

  vec2 uv = (p.xy - u_mapOrigin) / u_mapSize;
  vec4 map = texture(u_map, vec2(uv.x, uv.y));
  float inMap = step(0.0, uv.x) * step(uv.x, 1.0) * step(0.0, uv.y) * step(uv.y, 1.0);
  float ground = map.g * 255.0 * u_dem.y + u_dem.x;
  float above = p.z - ground;
  float up = smoothstep(0.55, 0.88, n.z);

  // weather on surfaces
  float patchy = noise2(p.xy * 0.35) * 0.6 + noise2(p.xy * 2.3) * 0.4;
  float snow = up * smoothstep(1.0 - u_snow, 1.25 - u_snow, patchy + 0.25 * u_snow) * step(0.01, u_snow);
  col *= mix(1.0, 0.68, u_wet * up);
  col = mix(col, vec3(0.80, 0.84, 0.90), snow * (1.0 - u_vehicle));

  // day: sky from above, sun from its side
  float ndl = max(dot(n, u_sunDir), 0.0);
  vec3 sky = u_sky * (0.72 + 0.28 * n.z);
  vec3 direct = u_sun * (u_photo > 0.5 ? 0.35 + 0.65 * ndl : 1.25 * ndl);
  vec3 lit = col * (sky + direct);

  // glass and wet or polished surfaces mirror the sky
  if (u_photo < 0.5) {
    vec3 v = normalize(toCity * pe);
    vec3 r = reflect(v, n);
    float gloss = 1.0 - smoothstep(0.08, 0.4, material.roughness);
    float fres = 0.05 + 0.95 * pow(1.0 - max(dot(-v, n), 0.0), 5.0);
    vec3 mirror = u_skyMirror * (0.45 + 0.55 * smoothstep(-0.1, 0.5, r.z));
    lit = mix(lit, mirror, gloss * clamp(fres + 0.12, 0.0, 0.85));
    lit += u_sun * gloss * pow(max(dot(r, u_sunDir), 0.0), 350.0) * 6.0;
  }

  // night: street lamps on the ground and the lower storeys, then windows
  if (u_night > 0.01) {
    float lamp = map.r * inMap * exp(-max(above - 1.0, 0.0) / 7.0);
    lit += col * vec3(1.0, 0.70, 0.40) * lamp * u_night * 1.5;
    lit += col * vec3(1.0, 0.72, 0.45) * map.r * inMap * 0.05 * u_night;
    if (u_photo > 0.5) {
      float wall = 1.0 - smoothstep(0.22, 0.45, abs(n.z));
      float lum = dot(col, vec3(0.3, 0.6, 0.1));
      float pane = 1.0 - smoothstep(0.035, 0.10, lum);
      float leaf = smoothstep(1.02, 1.16, col.g / max(max(col.r, col.b), 0.001));
      vec3 room = vec3(floor(p.xy / 3.1), floor(above / 3.05));
      float on = step(1.0 - u_windows, hash13(room));
      vec3 tone = mix(vec3(1.0, 0.56, 0.22), vec3(1.0, 0.82, 0.58), hash13(room + 7.7));
      lit += tone * wall * pane * (1.0 - leaf) * on * smoothstep(1.2, 2.2, above) * inMap * u_night * (0.25 + 0.5 * hash13(room + 3.3));
    }
  }
  lit += material.emissive * (u_vehicle > 0.5 ? max(u_night, 0.12) : u_night * 0.8);

  // the photographed sea becomes a moving one; ships, piers and bridges stand higher than this
  if (u_photo > 0.5) {
    float sea = map.b * inMap * step(0.02, map.b);
    float low = 1.0 - smoothstep(0.0, 0.25, p.z - 0.95 - 1.5 * sea);
    float wet = smoothstep(0.02, 0.12, sea) * low;
    if (wet > 0.0) {
      float dist = length(pe);
      vec3 water = seaColour(u_waves, p.xy, toCity * pe / dist, dist, u_wind, u_seconds, u_skyMirror, u_sun, u_sunDir, 1.0 - u_night);
      water += vec3(1.0, 0.70, 0.40) * map.r * 0.05 * u_night;
      lit = mix(lit, water, wet);
    }
  }
  material.diffuse = lit;
}`

export class Look {
  sun!: Sun
  /** 0 night .. 1 day */
  day = 1
  weather: Weather | undefined
  /** share of windows with a light on */
  windows = 0.3
  /** what update() worked out, for the water */
  light = { camera: new Cartesian3(), sunDir: new Cartesian3(0, 0, 1), sun: new Cartesian3(), sky: new Cartesian3(), skyMirror: new Cartesian3(), wind: new Cartesian3(), seconds: 0 }
  private rot = new Matrix3()
  private inv = new Matrix4()
  private shaders: CustomShader[] = []

  constructor() {
    const frame = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(origin.lon, origin.lat, 0))
    Matrix4.inverseTransformation(frame, this.inv)
    Matrix4.getMatrix3(this.inv, this.rot)
  }

  /** Columns of the matrix that turns earth-fixed directions into east, north, up. */
  axes() {
    return [0, 1, 2].map((i) => Matrix3.getColumn(this.rot, i, new Cartesian3()))
  }

  /** @param kind photo: textures with daylight in them; model: a modelled surface */
  shader(kind: 'photo' | 'model' | 'vehicle'): CustomShader {
    const v3 = UniformType.VEC3
    const f = UniformType.FLOAT
    const s = new CustomShader({
      lightingModel: LightingModel.UNLIT,
      uniforms: {
        u_ecefToEnu: { type: UniformType.MAT3, value: this.rot },
        u_camera: { type: v3, value: new Cartesian3() },
        u_sunDir: { type: v3, value: new Cartesian3(0, 0, 1) },
        u_sun: { type: v3, value: new Cartesian3(1, 1, 1) },
        u_sky: { type: v3, value: new Cartesian3(1, 1, 1) },
        u_skyMirror: { type: v3, value: new Cartesian3(1, 1, 1) },
        u_wind: { type: v3, value: new Cartesian3(0.7, 0.7, 0.06) },
        u_seconds: { type: f, value: 0 },
        u_waves: { type: UniformType.SAMPLER_2D, value: new TextureUniform({ url: buildModuleUrl('Assets/Textures/waterNormals.jpg') }) },
        u_night: { type: f, value: 0 },
        u_windows: { type: f, value: 0.3 },
        u_snow: { type: f, value: 0 },
        u_wet: { type: f, value: 0 },
        u_photo: { type: f, value: kind === 'photo' ? 1 : 0 },
        u_vehicle: { type: f, value: kind === 'vehicle' ? 1 : 0 },
        u_map: { type: UniformType.SAMPLER_2D, value: new TextureUniform({ url: `./world/groundmap${kind === 'photo' ? '' : '_small'}.webp`, repeat: false }) },
        u_mapOrigin: { type: UniformType.VEC2, value: new Cartesian2(gm.west, gm.south) },
        u_mapSize: { type: UniformType.VEC2, value: new Cartesian2(gm.east - gm.west, gm.north - gm.south) },
        u_dem: { type: UniformType.VEC2, value: new Cartesian2(gm.demMin, gm.demStep) },
      },
      fragmentShaderText: GLSL,
    })
    this.shaders.push(s)
    return s
  }

  /** Every frame, before drawing. */
  update(viewer: Viewer, ms: number) {
    Matrix4.multiplyByPoint(this.inv, viewer.camera.positionWC, this.light.camera)
    this.sun = sunAt(ms, origin.lon, origin.lat)
    const { elevation, dir } = this.sun
    const day = (this.day = daylight(elevation))
    const cloud = this.weather?.cloud ?? 0.3
    const clear = 1 - 0.85 * smooth(0.4, 1, cloud)
    const sc = sunColour(elevation)
    const strength = 0.8 * clear
    const dusk = smooth(-8, 0, elevation) * (1 - smooth(2, 14, elevation)) * clear
    // under cloud the whole sky is the lamp
    const base = 0.012 + day * (0.52 + 0.28 * (1 - clear))
    const l = this.light
    l.sunDir = new Cartesian3(...dir)
    l.sun = new Cartesian3(sc[0] * strength, sc[1] * strength, sc[2] * strength)
    l.sky = new Cartesian3(base * (0.9 + 0.25 * dusk), base * 0.98, base * (1.1 + 0.5 * (1 - day)))
    l.skyMirror = new Cartesian3(0.02 + day * (0.42 + 0.3 * dusk), 0.025 + day * 0.52, 0.045 + day * 0.68)
    const to = (((this.weather?.windFrom ?? 220) + 180) * Math.PI) / 180
    // slope of the waves: nearly a mirror when it is still, rough at 12 m/s
    l.wind = new Cartesian3(Math.sin(to), Math.cos(to), 0.02 + 0.011 * Math.min(14, this.weather?.wind ?? 4))
    l.seconds = (performance.now() / 1000) % 36_000
    const values: Record<string, unknown> = {
      u_camera: l.camera,
      u_sunDir: l.sunDir,
      u_sun: l.sun,
      u_sky: l.sky,
      u_skyMirror: l.skyMirror,
      u_wind: l.wind,
      u_seconds: l.seconds,
      u_night: 1 - smooth(-5, 3, elevation),
      u_windows: this.windows,
      u_snow: smooth(0.5, 12, this.weather?.snow ?? 0),
      u_wet: smooth(0, 1.2, this.weather?.rain ?? 0),
    }
    for (const s of this.shaders) for (const k in values) s.setUniform(k, values[k] as never)
  }
}

/** How many windows are lit at a local hour: most in the evening, few at four in the morning. */
export function windowsLit(hour: number): number {
  const points = [[0, 0.24], [1.5, 0.12], [4, 0.05], [6, 0.18], [8, 0.34], [16, 0.38], [20, 0.5], [22, 0.42], [24, 0.24]]
  for (let i = 1; i < points.length; i++)
    if (hour <= points[i][0]) {
      const [a, b] = [points[i - 1], points[i]]
      return a[1] + ((b[1] - a[1]) * (hour - a[0])) / (b[0] - a[0])
    }
  return 0.24
}
