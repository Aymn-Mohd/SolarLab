import { build } from 'esbuild'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
const read = (f) => readFileSync(f, 'utf8')
const bundle = async (file, define = {}) =>
  (
    await build({
      entryPoints: [file],
      bundle: true,
      minify: true,
      write: false,
      format: 'iife',
      target: 'es2022',
      define,
    })
  ).outputFiles[0].text
const worker = await bundle('worker.js')
const js = await bundle('app.js', { WORKER_SOURCE: JSON.stringify(worker) })
const credits = ['three', 'fflate']
  .map((name) => name + '\n' + read('node_modules/' + name + '/LICENSE'))
  .join('\n')
mkdirSync('dist', { recursive: true })
writeFileSync(
  'dist/SolarLab-Studio.html',
  read('index.html').replace(
    '<!--APP-->',
    () =>
      '<script>' +
      js.replaceAll('</script', '<\\/script') +
      '</script>\n<!--\n' +
      credits +
      '\n-->',
  ),
)
