import { readFileSync, writeFileSync } from 'node:fs'
import { dataset } from './dataset.js'
import { defaults, VERSION } from './engine.js'
import { SOILING, upgrade } from './kimber.js'
// node cli.js experiment.json|default output.zip [--soiling kimber|legacy]
// A v0.6-dev spec without config.soiling is upgraded to the named legacy law.
const args = process.argv.slice(2)
const flag = args.indexOf('--soiling')
const soiling = flag >= 0 ? args.splice(flag, 2)[1] : undefined
const [input, out] = args
if (!input || !out)
  throw Error('Usage: node cli.js experiment.json|default output.zip [--soiling ' + SOILING.join('|') + ']')
if (flag >= 0 && !SOILING.includes(soiling)) throw Error('--soiling must be ' + SOILING.join(' or '))
let spec =
  input === 'default'
    ? { config: defaults, duration: 600, interval: 10, events: [] }
    : upgrade(JSON.parse(readFileSync(input, 'utf8')))
if (spec.version && spec.version !== VERSION && spec.version !== '0.6-dev')
  throw Error('Use matching engine version ' + spec.version)
if (soiling) spec = { ...spec, config: { ...spec.config, soiling } }
const { bytes, manifest } = await dataset(spec)
writeFileSync(out, bytes, { flag: 'wx' })
console.log(JSON.stringify(manifest, null, 2))
