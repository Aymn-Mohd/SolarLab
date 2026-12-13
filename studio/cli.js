import { readFileSync, writeFileSync } from 'node:fs'
import { dataset } from './dataset.js'
import { defaults, VERSION } from './engine.js'
const [input, out] = process.argv.slice(2)
if (!input || !out) throw Error('Usage: node cli.js experiment.json|default output.zip')
const spec =
  input === 'default'
    ? { config: defaults, duration: 600, interval: 10, events: [] }
    : JSON.parse(readFileSync(input, 'utf8'))
if (spec.version && spec.version !== VERSION)
  throw Error('Use matching engine version ' + spec.version)
const { bytes, manifest } = await dataset(spec)
writeFileSync(out, bytes, { flag: 'wx' })
console.log(JSON.stringify(manifest, null, 2))
