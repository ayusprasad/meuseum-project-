// Decode real labels offline with the same jsQR worker served by the guide.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')

async function decodeLabel(png, origin) {
  const {run} = require('./folder-browser.cjs')
  const assets = path.join(__dirname, '../MuseumGuide_Docker_Bundle/fixes/folder-dist/assets')
  const workers = fs.readdirSync(assets).filter(name => /^qr-worker-[a-f0-9]+\.js$/.test(name))
  assert.equal(workers.length, 1, 'Build the guide UI before testing labels')
  const source = fs.readFileSync(path.join(assets, workers[0]), 'utf8')
  let payload
  await run(async browser => {
    const page = await browser.newPage()
    payload = await page.evaluate(async ({source, png}) => {
      const image = new Image()
      image.src = 'data:image/png;base64,' + png
      await image.decode()
      const {width, height} = image
      const canvas = new OffscreenCanvas(width, height)
      const context = canvas.getContext('2d')
      context.drawImage(image, 0, 0)
      const {data} = context.getImageData(0, 0, width, height)
      const worker = new Worker(URL.createObjectURL(new Blob([source], {type:'text/javascript'})))
      return new Promise((resolve, reject) => {
        worker.onerror = e => reject(new Error(e.message))
        worker.onmessage = e => resolve(e.data)
        worker.postMessage({width, height, data}, [data.buffer])
      })
    }, {source, png:png.toString('base64')})
  })
  assert(payload, 'Generated QR did not decode')
  const url = new URL(payload)
  assert.equal(url.origin, origin)
  assert.match(url.pathname, /^\/f\/[a-zA-Z0-9_-]{43}$/)
  assert.equal(payload, origin + url.pathname)
  return url
}

// Use live video frames so the real preview, scanner, and navigation all run.
async function scanLabel(page, png) {
  await page.evaluate(async data => {
    const image = new Image()
    image.src = 'data:image/png;base64,' + data
    await image.decode()
    const canvas = document.createElement('canvas')
    canvas.width = image.width
    canvas.height = image.height
    const draw = () => canvas.getContext('2d').drawImage(image, 0, 0)
    navigator.mediaDevices.getUserMedia = async () => {
      const stream = canvas.captureStream(10)
      const track = stream.getVideoTracks()[0]
      const timer = setInterval(() => track.readyState === 'ended' ? clearInterval(timer) : draw(), 100)
      return stream
    }
  }, png.toString('base64'))
  await page.getByRole('button', {name:'Scan QR code', exact:true}).click()
}

module.exports = {decodeLabel, scanLabel}
