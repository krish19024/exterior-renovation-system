/**
 * Drives the running app in a real browser, from a new project to the PDF.
 *
 *   npm run e2e                          app on http://127.0.0.1:8000, installed Microsoft Edge
 *   APP_URL=... BROWSER=chrome npm run e2e
 */
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'

import { chromium } from 'playwright-core'

const APP = process.env.APP_URL ?? 'http://127.0.0.1:8000'
const PHOTO = fileURLToPath(new URL('../../sample_data/house_gujarat_parapet.jpg', import.meta.url))
const [W, H] = [1600, 1200] // working size of the sample photo

const browser = await chromium.launch({ channel: process.env.BROWSER ?? 'msedge' })
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })
const page = await context.newPage()
page.setDefaultTimeout(20_000)
const problems = []
page.on('pageerror', (e) => problems.push(e.message))
page.on('console', (m) => m.type() === 'error' && problems.push(m.text()))

const step = async (name, run) => { await run(); console.log(`ok  ${name}`) }
const toScreen = async ([x, y]) => {
  const box = await page.locator('canvas').boundingBox()
  const s = Math.min(box.width / W, box.height / H)
  return [box.x + (box.width - W * s) / 2 + x * s, box.y + (box.height - H * s) / 2 + y * s]
}
const click = async (at) => { await page.mouse.click(...await toScreen(at)); await page.waitForTimeout(150) }
const drag = async (from, to) => {
  await page.mouse.move(...await toScreen(from))
  await page.mouse.down()
  await page.mouse.move(...await toScreen(to), { steps: 5 })
  await page.mouse.up()
}
const addAs = async (type, count) => {
  await page.selectOption('aside select', type)
  await page.click('text=Add section')
  await page.waitForSelector(`text=Sections (${count})`)
}
const tool = async (name) => {
  await page.click(`[aria-label=Tools] >> text=${name}`)
  await page.waitForTimeout(100) // the photo is redrawn on the next frame
}
const total = async () => Number((await page.locator('p:has-text("Estimated total") span').last().innerText()).replace(/[^\d.]/g, ''))
const rendered = async () => {
  await page.waitForSelector('main input[type=range]', { timeout: 60_000 })
  await page.waitForFunction(() => !document.querySelector('main [role=status]'), null, { timeout: 60_000 })
}

try {
  await step('create a project', async () => {
    await page.goto(APP)
    await page.click('text=Create new project')
    await page.fill('[name=name]', 'E2E house')
    await page.click('dialog button[type=submit]')
    await page.waitForURL(/photo/)
  })
  await step('upload a photo', async () => {
    await page.setInputFiles('input[type=file]', PHOTO)
    await page.waitForSelector('text=Your photo is ready')
    await page.click('footer >> text=Continue')
    await page.waitForURL(/regions/)
  })
  await step('AI finds sections, user removes them', async () => {
    await page.click('aside >> text=Find sections with AI')
    await page.waitForSelector('text=/Sections \\(/', { timeout: 120_000 }) // the first run downloads the models
    for (let n = await page.locator('aside li').count(); n > 0; n -= 1) {
      await page.locator('aside li button').first().click()
      await page.click('aside [aria-label^=Delete]')
      await page.waitForFunction((left) => document.querySelectorAll('aside li').length === left, n - 1)
    }
  })
  await step('magic select a pillar', async () => {
    await tool('Magic select')
    await click([737, 762])
    await page.waitForSelector('text=What is this section?', { timeout: 60_000 })
    await addAs('pillar', 1)
  })
  await step('draw a wall', async () => {
    await tool('Draw')
    const outline = [[1233, 476], [1566, 486], [1499, 648], [1518, 924], [813, 1063], [804, 905], [1271, 829]]
    for (const at of [...outline, outline[0]]) await click(at)
    await addAs('main_wall', 2)
  })
  await step('box a window', async () => {
    await tool('Box')
    await drag([1364, 491], [1471, 669])
    await addAs('window', 3)
  })
  await step('a click picks the section under the pointer, not its neighbour', async () => {
    await tool('Select')
    for (const [at, name] of [[[1340, 580], 'Main wall'], [[1417, 580], 'Window'], [[737, 762], 'Pillar']]) {
      await click(at)
      await page.waitForSelector(`aside h2:has-text("${name}")`)
    }
  })
  await step('move a wall point', async () => {
    await page.click('aside li >> text=Main wall')
    const saved = page.waitForResponse((r) => r.request().method() === 'PUT' && r.url().includes('/regions/'))
    await drag([1566, 486], [1560, 492])
    const wall = (await (await saved).json()).regions.find((r) => r.type === 'main_wall')
    assert.ok(wall.polygon.some(([x, y]) => Math.hypot(x - 1560, y - 492) < 4))
    await page.click('text=Confirm sections')
    await page.waitForURL(/materials/)
  })
  await step('apply materials', async () => {
    for (const [section, material] of [['Pillar', 'Sandstone ledge cladding'], ['Main wall', 'Weatherproof acrylic paint']]) {
      await page.locator('main ul button[aria-pressed]', { hasText: section }).first().click()
      await page.locator('article', { hasText: material }).getByRole('button', { name: 'Apply' }).click()
      await page.locator('main ul li', { hasText: section }).filter({ hasText: material }).waitFor()
    }
    await page.click('text=Continue to preview')
  })
  await step('preview before and after', rendered)
  await step('estimate recalculates', async () => {
    await page.click('text=Continue to estimate')
    await page.waitForSelector('text=Estimated total')
    const before = await total()
    await page.click('text=Add one real measurement')
    await page.waitForSelector('canvas')
    await page.waitForTimeout(500)
    await click([1208, 480])
    await click([1231, 819])
    await page.getByLabel('Real length in feet').fill('7')
    await page.click('text=Save scale')
    await page.waitForSelector('text=Set again')
    const scaled = await total()
    assert.notEqual(scaled, before)
    const rate = page.locator('[aria-label^="Pillar"][aria-label*="material rate"]')
    await rate.fill('360')
    const place = await page.evaluate(() => { window.scrollTo(0, 300); return window.scrollY })
    assert.ok(place > 0)
    await rate.press('Enter')
    await page.waitForFunction((old) => !document.body.innerText.includes(old), new Intl.NumberFormat('en-IN').format(scaled))
    assert.ok(await total() > scaled)
    assert.equal(await page.evaluate(() => window.scrollY), place) // saving must not move the page
  })
  await step('download the PDF', async () => {
    await page.click('text=Continue to report')
    const [file] = await Promise.all([page.waitForEvent('download'), page.click('text=Download PDF report')])
    assert.equal(file.suggestedFilename(), 'e2e-house-renovation-report.pdf')
  })
  await step('delete the project', async () => {
    await page.goto(APP)
    await page.click('[aria-label="Delete E2E house"]')
    await page.click('dialog >> text=Delete project')
    await page.waitForSelector('text=Saved projects appear here')
  })
  assert.deepEqual(problems, [])
  console.log('All steps passed, no browser errors.')
} catch (e) {
  console.error('FAILED', e.message, problems)
  process.exitCode = 1
} finally {
  await browser.close()
}
