// Run with node tests/lan-smoke.cjs on the Windows host after startup.
// No staff credentials, content edits or chat submissions. Opening records
// can produce the same anonymous visit analytics as a normal visitor.
const assert = require('node:assert/strict')
const {decodeLabel} = require('./qr-frame.cjs')
const {execFileSync} = require('node:child_process')
const {readFileSync} = require('node:fs')
const {isIPv4} = require('node:net')
const {networkInterfaces} = require('node:os')
const path = require('node:path')
const {parseEnv} = require('node:util')
const {chromium} = require(require.resolve('playwright', {paths:[__dirname, path.dirname(process.execPath)]}))

const root = path.resolve(__dirname, '..')
const ip = parseEnv(readFileSync(path.join(root, '.env'), 'utf8')).MUSEUM_LAN_IP
assert(isIPv4(ip) && !ip.startsWith('127.') &&
  Object.values(networkInterfaces()).flat().some(n => !n.internal && n.address === ip),
  'MUSEUM_LAN_IP in .env must be a LAN IPv4 address assigned to this PC')
const guide = 'http://' + ip + ':8000'
const visitor = 'http://' + ip + ':8767'

// Never follow a QR code or an API redirect to a different server.
async function request(origin, route, options = {}, expected = 200) {
  const url = new URL(route, origin)
  assert.equal(url.origin, origin)
  const response = await fetch(url, {signal:AbortSignal.timeout(30000), redirect:'manual', ...options})
  assert.equal(response.status, expected, origin + url.pathname + ' returned HTTP ' + response.status)
  return response
}
const json = async (origin, route, options) => (await request(origin, route, options)).json()

async function indexedFolder() {
  const {items} = await json(guide, '/api/artifacts?limit=100')
  // The API selects covers only from approved, fully indexed documents.
  const covered = items.find(item => item.image_url && item.summary) || items.find(item => item.image_url)
  if (covered) return covered
  // An imageless folder can still be searchable. The public list does not
  // expose document status, so select an ID from the live catalogue read-only.
  const id = execFileSync('docker', ['compose', 'exec', '-T', 'app', 'python', '-B', '-c', `
import sqlite3
from backend.app.config import DATA
db = sqlite3.connect((DATA / "museum.db").as_uri() + "?mode=ro", uri=True)
row = db.execute("""SELECT folder_id FROM documents
    WHERE status='approved' AND index_status='indexed' AND chunk_count>0 AND cancel_requested=0
    ORDER BY has_images DESC, id LIMIT 1""").fetchone()
print(row[0] if row else "")
`], {cwd:root, encoding:'utf8', timeout:30000, windowsHide:true}).trim()
  assert(id, 'The catalogue has no indexed, published document')
  const result = await json(guide, '/api/artifacts?ids=' + encodeURIComponent(id))
  assert.equal(result.items[0]?.id, id, 'The indexed folder is missing from the public catalogue')
  return result.items[0]
}

async function checkApi() {
  const health = await json(guide, '/api/health')
  assert.equal(health.status, 'ok')
  assert.equal(health.llm_state, 'warm')
  const ready = health.readiness
  for (const key of ['database', 'mysql', 'models', 'indexes', 'ollama', 'knowledge'])
    assert.equal(ready[key], 'ready', key + ' is not ready')
  console.log('Catalogue documents', {indexed:ready.indexed, queued:ready.queued, errors:ready.knowledge_errors})
  assert(ready.indexed > 0, 'Wait for at least one indexed document')
  const {scan_to_chat:chain} = await json(guide, '/api/diagnostics')
  for (const stage of ['decode', 'match', 'artifact', 'retrieval'])
    assert.equal(chain.stages[stage]?.status, 'PASS', 'Diagnostics failed at ' + stage)
  assert.equal(chain.status, 'PASS')
  const cors = await request(guide, '/api/scan', {
    method:'OPTIONS', headers:{Origin:guide, 'Access-Control-Request-Method':'POST'}
  })
  assert.equal(cors.headers.get('access-control-allow-origin'), guide, 'Unexpected CORS origin')
  const user = await json(guide, '/api/auth/me')
  assert(user.guest && user.auth_enabled, 'Expected a guest session with staff authentication enabled')
  assert.equal((await json(visitor, '/api/health')).status, 'ready')
  assert.equal((await json(visitor, '/api/config')).turnstileSiteKey, null)

  const folder = await indexedFolder()
  assert.match(folder.id, /^[A-Za-z0-9_-]+$/)
  assert.equal(folder.folder_id, folder.id)
  const target = '/artifact/' + folder.id
  const png = await request(guide, '/api/folders/' + folder.id + '/qr')
  assert.equal(png.headers.get('content-type'), 'image/png')
  const image = Buffer.from(await png.arrayBuffer())
  const label = await decodeLabel(image, guide)
  const lookup = '/api/qr/resolve?code=' + label.pathname.slice(3)
  const resolved = await json(guide, lookup)
  assert.equal(resolved.folder_id, folder.id)
  assert.equal(resolved.url, target)
  const redirect = await request(guide, label.pathname, {}, 302)
  assert.equal(redirect.headers.get('location'), target)
  console.log('PASS guide and visitor health, diagnostics, public folder and QR redirect', folder.id)
  const qrData = image.toString('base64')
  return {folder, target, label, lookup, qrData}
}

async function checkBrowser({folder, target, label, lookup, qrData}) {
  const browser = await chromium.launch({channel:'msedge', headless:true, args:['--mute-audio', '--no-proxy-server']})
  const errors = []
  try {
    const context = await browser.newContext({serviceWorkers:'block'})
    const page = await context.newPage()
    page.setDefaultTimeout(25000)
    page.on('pageerror', err => errors.push(err.message))
    page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()) })
    // Playwright route handlers only intercept the first URL in a redirect chain.
    context.on('request', req => {
      const url = new URL(req.url())
      if (![guide, visitor].includes(url.origin)) errors.push('Unexpected origin ' + url.origin)
    })
    context.on('response', res => {
      if (res.status() >= 400) errors.push('HTTP ' + res.status() + ' ' + new URL(res.url()).pathname)
    })
    context.on('requestfailed', req => {
      const reason = req.failure()?.errorText
      // React cancels pending loads during route changes.
      if (reason !== 'net::ERR_ABORTED') errors.push(reason + ' ' + new URL(req.url()).pathname)
    })
    await context.route('**/*', route => {
      const url = new URL(route.request().url())
      if ([guide, visitor].includes(url.origin) && route.request().method() === 'GET') return route.continue()
      errors.push('Unexpected request to ' + url.origin + url.pathname)
      return route.abort()
    })
    async function checkLinks(origin = guide) {
      assert.equal(new URL(page.url()).origin, origin)
      const outside = await page.evaluate(() => {
        const origins = new Set()
        for (const attr of ['href', 'src', 'action', 'formaction']) {
          for (const node of document.querySelectorAll('[' + attr + ']')) {
            const url = new URL(node.getAttribute(attr), document.baseURI)
            if (/^https?:$/.test(url.protocol) && url.origin !== location.origin) origins.add(url.origin)
          }
        }
        return [...origins]
      })
      assert.deepEqual(outside, [], 'Found links or assets outside the page origin on ' + new URL(page.url()).pathname)
      assert.deepEqual(errors, [])
    }
    const button = name => page.getByRole('button', {name, exact:true})
    await page.goto(guide)
    await page.locator('.mg-card .mg-save').first().click()
    assert.equal(await page.getByText(/guide server is unreachable/i).count(), 0)
    await button('Scan QR code').click()
    await page.getByText(/Live video is blocked/).waitFor()
    await page.getByRole('dialog').getByText('Browse collection').waitFor()
    await checkLinks()
    await button('Close scanner').click()
    await page.locator('.topbar>.mg-nav a[href="/saved"]').click()
    await page.waitForURL(guide + '/saved')
    await page.reload()
    await page.locator('.mg-card .mg-save').click()
    await checkLinks()
    await page.getByText('Browse collection').click()
    await page.waitForURL(guide + '/collection')
    await page.getByRole('searchbox').fill(folder.id)
    const card = page.locator('.mg-card a[href="' + target + '"]')
    await card.waitFor()
    await checkLinks()
    await card.click()
    await page.waitForURL(guide + target)
    await page.locator('.mg-info h1').filter({hasText:folder.name}).waitFor()
    await button('Show QR code').click()
    await page.locator('.mg-qr img').evaluate(img => img.decode())
    await checkLinks()
    await button('Close QR code').click()
    await button('Ask the guide').click()
    assert(await page.locator('#question').evaluate(el => el === document.activeElement))
    await page.goto(label.href)
    await page.waitForURL(guide + target)
    await page.locator('.mg-info h1').filter({hasText:folder.name}).waitFor()
    await checkLinks()
    await page.getByRole('link', {name:'Staff sign in'}).click()
    await page.waitForURL(guide + '/login')
    await page.locator('input[type=password]').first().waitFor()
    await checkLinks()
    for (const route of ['/manager', '/curator', '/add-document', '/report']) {
      await page.goto(guide + route)
      await page.locator(route === '/report' ? '#report-message' : '.access-page a[href="/login"]').waitFor()
      await checkLinks()
    }
    console.log('PASS home, HTTP camera fallback, saved, collection, folder, staff gates and report page')

    const decoder = page.waitForEvent('worker', w => w.url().startsWith('blob:' + visitor))
    await page.goto(visitor)
    await button('Scan a folder QR code').click()
    await page.getByText(/Live scanning needs a trusted HTTPS connection/).waitFor()
    // Exercise Expo's own offline decoder without camera permissions.
    const pixels = await page.evaluate(async data => {
      const img = new Image()
      img.src = 'data:image/png;base64,' + data
      await img.decode()
      const canvas = document.createElement('canvas')
      canvas.width = canvas.height = 320
      const ctx = canvas.getContext('2d')
      ctx.imageSmoothingEnabled = false
      ctx.drawImage(img, 0, 0, 320, 320)
      return Array.from(ctx.getImageData(0, 0, 320, 320).data)
    }, qrData)
    const decoded = await (await decoder).evaluate(data =>
      self.func({data:new Uint8ClampedArray(data), width:320, height:320})?.data, pixels)
    assert.equal(decoded, label.href, 'Visitor camera worker did not decode the museum label')
    await page.getByLabel('Folder code').fill(label.href)
    const [response] = await Promise.all([
      page.waitForResponse(visitor + lookup), button('Open folder').click()
    ])
    const resolved = await response.json()
    assert.equal(resolved.folder_id, folder.id)
    if (folder.summary) {
      assert.equal(resolved.description_verified, true)
      assert.equal(resolved.description, folder.summary)
      await page.getByText(folder.summary, {exact:true}).waitFor()
    }
    await page.getByText(folder.name, {exact:true}).first().waitFor()
    await page.getByLabel('Question', {exact:true}).waitFor()
    await checkLinks(visitor)
  } finally {
    await browser.close()
    if (errors.length) console.error('Browser errors', errors)
  }
  assert.deepEqual(errors, [])
  console.log('PASS visitor page and folder resolution, no off-site links or requests')
}

checkApi().then(checkBrowser).catch(error => { console.error(error); process.exitCode = 1 })
