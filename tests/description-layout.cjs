// Run after backfill with node tests/description-layout.cjs. Optional MUSEUM_URL
// selects a test instance. MUSEUM_LAYOUT_DIR saves the pictured examples.
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const path = require('node:path')
const {parseEnv} = require('node:util')
const {chromium} = require(require.resolve('playwright', {paths:[__dirname, path.dirname(process.execPath)]}))
const base = process.env.MUSEUM_URL ||
  'http://' + parseEnv(readFileSync(path.join(__dirname, '../.env'), 'utf8')).MUSEUM_LAN_IP + ':8000'
const origin = new URL(base).origin

async function catalogue() {
  const items = []
  let total
  do {
    const response = await fetch(origin + '/api/artifacts?limit=100&offset=' + items.length,
      {redirect:'error', signal:AbortSignal.timeout(30000)})
    assert.equal(response.status, 200)
    const data = await response.json()
    total ??= data.total
    assert.equal(data.total, total, 'Catalogue changed during the test')
    assert(data.items.length, 'Expected a populated catalogue')
    items.push(...data.items)
  } while (items.length < total)
  assert.equal(items.length, total)
  assert.equal(new Set(items.map(item => item.id)).size, total)
  for (const {id, folder_id, summary} of items) {
    assert.equal(folder_id, id)
    assert.equal(typeof summary, 'string', id)
    if (!summary) continue
    const lines = summary.split('\n')
    assert.equal(lines.length, 2, id)
    for (const line of lines) assert.match(line, /\S.*[.!?]$/, id)
    const words = summary.trim().split(/\s+/).length
    assert(words >= 24 && words <= 44, id + ' has ' + words + ' words')
  }
  return items
}

// Check the actual layout box and full rendered value, including hidden/clipped text.
async function checkLayout(page, selector, expected) {
  await page.evaluate(() => document.fonts.ready)
  const actual = await page.locator(selector).evaluateAll(nodes => nodes.map(node => {
    const image = node.querySelector('.mg-thumb, .mg-mat')
    const caption = node.querySelector('.mg-summary')
    const id = decodeURIComponent((node.querySelector('a') || location).pathname.split('/').pop())
    const row = {id, summary:caption?.textContent ?? '', count:node.querySelectorAll('.mg-summary').length}
    if (caption) {
      const box = caption.getBoundingClientRect()
      if (!caption.checkVisibility() || !box.width || !box.height ||
          box.top < image.getBoundingClientRect().bottom || box.left < 0 || box.right > innerWidth + 1 ||
          caption.scrollWidth > caption.clientWidth + 1 || caption.scrollHeight > caption.clientHeight + 1)
        throw new Error('Description misplaced or clipped on ' + id)
    }
    return row
  }))
  assert.deepEqual(actual, expected.map(({id, summary}) => ({id, summary, count:summary ? 1 : 0})))
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Horizontal overflow')
}

async function layout(browser, viewport, items, samples) {
  const context = await browser.newContext({viewport, isMobile:viewport.width < 600, hasTouch:viewport.width < 600})
  try {
    const page = await context.newPage()
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('response', res => {
      if (res.status() >= 400) errors.push(res.status() + ' ' + new URL(res.url()).pathname)
    })
    await page.goto(origin + '/collection')
    const cards = page.locator('.mg-card')
    await cards.first().waitFor()
    while (await cards.count() < items.length) {
      const next = await cards.count()
      await page.getByRole('button', {name:'Show more artworks'}).click()
      await cards.nth(next).waitFor()
    }
    await checkLayout(page, '.mg-card', items)
    for (const item of samples) {
      const url = '/artifact/' + encodeURIComponent(item.id)
      await page.goto(origin + url)
      await page.locator('.mg-info h1').filter({hasText:item.name}).waitFor()
      await page.locator('#question').waitFor()
      const figure = page.locator('.mg-figure')
      if (item.image_url) await figure.locator('img').evaluate(img => img.decode())
      else await figure.getByText('No picture available').waitFor()
      await checkLayout(page, '.mg-figure', [item])
      if (process.env.MUSEUM_LAYOUT_DIR) {
        const name = 'record-' + viewport.width + (item.summary ? '-caption.png' : '-empty.png')
        await page.locator('.mg-record').screenshot({path:path.join(process.env.MUSEUM_LAYOUT_DIR, name)})
      }
    }
    assert.deepEqual(errors, [])
    console.log('PASS width', viewport.width, 'all cards and representative records', samples.map(s => s.id))
  } finally {
    await context.close()
  }
}

async function main() {
  const items = await catalogue()
  const described = items.filter(item => item.summary)
  const empty = items.filter(item => !item.summary)
  const pictured = described.filter(item => item.image_url).sort((a,b) => b.summary.length - a.summary.length)
  console.log('Catalogue', {total:items.length, descriptions:described.length, omitted:empty.length})
  assert(pictured.length, 'Need a pictured artifact with a verified description')
  assert(empty.length, 'Need an artifact with insufficient evidence to exercise omission')
  const samples = [pictured[0], empty.find(item => item.image_url) || empty[0]]
  const browser = await chromium.launch({channel:'msedge', args:['--mute-audio','--no-proxy-server']})
  try {
    for (const viewport of [{width:1366,height:900},{width:390,height:844}])
      await layout(browser, viewport, items, samples)
  } finally {
    await browser.close()
  }
}
main().catch(error => {console.error(error); process.exitCode = 1})
