// Three paired exports. Change just the cloud settings and retain identical soil and wind.
import { defaults } from './engine.js'
import { dataset } from './dataset.js'
import { writeFileSync, mkdirSync } from 'node:fs'
const folder = process.argv[2]
if (!folder) throw Error('Usage: node examples.js NEW_DIRECTORY')
mkdirSync(folder)
for (const [name, cover, tau] of [['clear', 0, 1.8], ['moving', 70, 1.8], ['overcast', 100, 4]]) {
  const { bytes, manifest } = await dataset({
    config: { ...defaults, cover, tau }, events: [], duration: 600, interval: 10,
  })
  writeFileSync(folder + '/' + name + '.zip', bytes, {flag:'wx'})
  console.log(name, manifest.run, manifest.ac_wh, manifest.clear_sky_wh, manifest.rover_wh)
}
