import {
  Cartesian3, GeometryInstance, Material, MaterialAppearance, PolygonGeometry, PolygonHierarchy, Primitive, type Viewer, buildModuleUrl,
} from 'cesium'
import type { Look } from './look.ts'

/** Mean sea level is close to N2000 zero; the mesh's photographed sea lies up to half a metre above it. */
export const SEA_LEVEL = 0.62

/**
 * The colour of the sea in linear light. The flat sea outside the mesh and the photographed sea inside it (look.ts)
 * both use this, so no seam shows. p: metres east and north, v: direction of view, wind: xy where it blows to, z slope.
 */
export const SEA_GLSL = /* glsl */ `
vec3 seaColour(sampler2D normals, vec2 p, vec3 v, float dist, vec3 wind, float t, vec3 sky, vec3 sun, vec3 sunDir, float day) {
  vec2 d = wind.xy;
  vec2 q = vec2(dot(p, d), dot(p, vec2(-d.y, d.x)));
  vec3 w = texture(normals, q / vec2(83.0, 131.0) - vec2(t * 0.030, 0.0)).xyz * 2.0 - 1.0;
  w += texture(normals, q.yx / vec2(41.0, 33.0) + vec2(t * 0.011, -t * 0.035)).xyz * 2.0 - 1.0;
  w += (texture(normals, q / vec2(11.0, 17.0) - vec2(t * 0.070, t * 0.020)).xyz * 2.0 - 1.0) * 0.8;
  float far = 1.0 / (1.0 + dist / 1400.0);
  vec3 n = normalize(vec3(w.xy * wind.z * (0.25 + 0.75 * far), 1.0));
  vec3 mirror = reflect(v, n);
  mirror.z = abs(mirror.z);
  // a rough sea never becomes a full mirror at the horizon: its waves face the eye
  float fres = 0.02 + 0.98 * pow(1.0 - max(dot(-v, n), 0.0), 5.0);
  fres = min(fres, 0.62 - 1.2 * wind.z);
  vec3 above = mix(sky * vec3(1.05, 1.02, 1.0), sky * vec3(0.42, 0.62, 0.92), pow(mirror.z, 0.45));
  vec3 deep = mix(vec3(0.0010, 0.0022, 0.0034), vec3(0.015, 0.040, 0.045), day);
  float facing = max(dot(mirror, sunDir), 0.0);
  return mix(deep, above, fres) + sun * (pow(facing, 420.0) * 7.0 + pow(facing, 40.0) * 0.10);
}
`

const SOURCE = `${SEA_GLSL}
czm_material czm_getMaterial(czm_materialInput i) {
  czm_material m = czm_getDefaultMaterial(i);
  mat3 toCity = mat3(axes_0, axes_1, axes_2) * czm_inverseViewRotation;
  vec3 r = toCity * -i.positionToEyeEC;
  float dist = length(r);
  m.diffuse = vec3(0.0);
  m.emission = pow(seaColour(normals, camera.xy + r.xy, r / dist, dist, wind, seconds, sky, sun, sunDir, day), vec3(1.0 / 2.2));
  m.alpha = 1.0;
  return m;
}`

/** A level, moving, reflecting sea. Shores, quays and islands of the mesh stand up through it. */
export class Water {
  private material: Material
  primitive!: Primitive

  constructor(look: Look) {
    const [a, b, c] = look.axes() // columns; the names below must not have a trailing [i], which Cesium would read as an array
    this.material = new Material({
      translucent: false,
      fabric: {
        type: 'HelsinkiSea',
        uniforms: {
          normals: buildModuleUrl('Assets/Textures/waterNormals.jpg'),
          axes_0: a, axes_1: b, axes_2: c,
          camera: new Cartesian3(), sunDir: new Cartesian3(0, 0, 1), sun: new Cartesian3(), sky: new Cartesian3(),
          wind: new Cartesian3(0.7, 0.7, 0.1), day: 1, seconds: 0,
        },
        source: SOURCE,
      },
    })
  }

  async add(viewer: Viewer) {
    const gj = await (await fetch('./world/water.geojson')).json()
    this.primitive = viewer.scene.primitives.add(
      new Primitive({
        geometryInstances: gj.features.map(
          (f: { geometry: { coordinates: number[][][] } }) =>
            new GeometryInstance({
              geometry: new PolygonGeometry({
                polygonHierarchy: new PolygonHierarchy(Cartesian3.fromDegreesArray(f.geometry.coordinates[0].slice(0, -1).flat())),
                height: SEA_LEVEL,
                granularity: 1.3e-4, // a point every 800 m, so the sea follows the Earth's curve to a centimetre
                vertexFormat: MaterialAppearance.MaterialSupport.BASIC.vertexFormat,
              }),
            }),
        ),
        appearance: new MaterialAppearance({
          material: this.material, flat: true, translucent: false, closed: false, materialSupport: MaterialAppearance.MaterialSupport.BASIC,
        }),
      }),
    )
  }

  update(look: Look) {
    const u = this.material.uniforms
    const l = look.light
    u.camera = l.camera
    u.sunDir = l.sunDir
    u.sun = l.sun
    u.sky = l.skyMirror
    u.wind = l.wind
    u.day = look.day
    u.seconds = l.seconds
  }
}
