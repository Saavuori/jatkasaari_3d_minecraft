// Cesium loads its workers, textures and styles at run time from CESIUM_BASE_URL: public/cesium/.
import { cpSync, existsSync, readFileSync, writeFileSync } from 'node:fs'

const from = new URL('../node_modules/cesium/', import.meta.url)
const to = new URL('../public/cesium/', import.meta.url)
const { version } = JSON.parse(readFileSync(new URL('package.json', from), 'utf8'))
const stamp = new URL('version.txt', to)
if (!existsSync(stamp) || readFileSync(stamp, 'utf8') !== version) {
  for (const d of ['Assets', 'ThirdParty', 'Widgets', 'Workers'])
    cpSync(new URL(`Build/Cesium/${d}`, from), new URL(d, to), { recursive: true })
  writeFileSync(stamp, version)
}
