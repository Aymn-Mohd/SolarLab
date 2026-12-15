import { dataset } from './dataset.js'
self.onmessage = async (e) => {
  try {
    const pack = await dataset(e.data, (p) => self.postMessage({ progress: p }))
    self.postMessage(pack, [pack.bytes.buffer])
  } catch (e) {
    self.postMessage({ error: e.message })
  }
}
