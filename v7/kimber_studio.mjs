// Isolated Studio bundle for the Kimber UI smoke test (does not touch studio/dist).
// cd studio && node ../v7/kimber_studio.mjs  -> ../data/v7/kimber/studio/SolarLab-Studio.html
import { createRequire } from 'node:module'
const { build } = createRequire(process.cwd() + '/')('esbuild')
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
const bundle = async (file, define = {}) =>
  (await build({ entryPoints: [file], bundle: true, minify: true, write: false, format: 'iife', target: 'es2022', define })).outputFiles[0].text
const worker = await bundle('worker.js')
const js = await bundle('app.js', { WORKER_SOURCE: JSON.stringify(worker) })
mkdirSync('../data/v7/kimber/studio', { recursive: true })
writeFileSync('../data/v7/kimber/studio/SolarLab-Studio.html',
  readFileSync('index.html', 'utf8').replace('<!--APP-->', () => '<script>' + js.replaceAll('</script', '<\\/script') + '</script>'))
