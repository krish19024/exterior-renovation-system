/**
 * Drives the running app in a real browser, from the first page to the PDF.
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
const button = (name, within = page) => within.getByRole('button', { name, exact: true })
const heading = (name) => page.getByRole('heading', { name })
const saved = () => page.locator('header').getByText('Saved', { exact: true }).waitFor()
const project = () => page.evaluate((id) => fetch(`/api/projects/${id}`).then((r) => r.json()), page.url().match(/projects\/(\w+)/)[1])
const rupees = (text) => Number(text.replace(/[^\d.]/g, ''))

/** From a point on the photo to a point on the screen. */
const toScreen = async ([x, y]) => {
  const box = await page.locator('canvas').last().boundingBox()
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
const tool = async (name) => {
  await button(name, page.getByRole('toolbar', { name: 'Tools' })).click()
  await page.waitForTimeout(100) // the photo is redrawn on the next frame
}
const addAs = async (type, count) => {
  await heading('What did you mark?').waitFor({ timeout: 60_000 })
  await page.getByLabel('Part of the house').selectOption({ label: type })
  await button(`Add ${type.toLowerCase()}`).click()
  await heading(`${count} section${count > 1 ? 's' : ''} marked`).waitFor()
}

try {
  await step('the first page tells its story', async () => {
    await page.goto(APP)
    await heading('See it before you build it').waitFor()
    const story = page.getByRole('region', { name: 'An example, start to finish' })
    await story.locator('canvas, input[type=range]').first().waitFor() // 3D, or two photos where 3D is missing
    await story.evaluate((el) => window.scrollTo(0, el.offsetTop + el.offsetHeight - window.innerHeight))
    await page.waitForFunction(() => document.body.innerText.includes('₹76,779'))
  })
  await step('choosing a photo starts a project', async () => {
    await page.setInputFiles('input[type=file]', PHOTO)
    await page.waitForURL(/photo$/)
    await heading('Good photo').waitFor()
    await page.getByLabel('Project name').fill('E2E house')
    await page.getByLabel('Project name').press('Enter')
    await heading('E2E house').waitFor()
  })
  await step('AI finds sections by itself', async () => {
    await page.getByText(/\d+ sections found/).waitFor({ timeout: 180_000 }) // the first run downloads the models
    const found = (await project()).regions
    assert.ok(found.some((r) => r.type === 'main_wall') && found.some((r) => r.type === 'window'))
    await button('Check the sections').click()
    await heading(`${found.length} sections marked`).waitFor()
  })
  await step('remove a section and bring it back', async () => {
    const regions = (await project()).regions
    const pane = regions.find((r) => r.type === 'window')
    const middle = [0, 1].map((i) => pane.polygon.reduce((sum, p) => sum + p[i], 0) / pane.polygon.length)
    await page.waitForTimeout(400)
    await click(middle)
    await button(`Delete ${pane.name}`).click()
    await heading(`${regions.length - 1} sections marked`).waitFor()
    await tool('Undo')
    await heading(`${regions.length} sections marked`).waitFor()
  })
  await step('magic select a pillar', async () => {
    // From here on the test marks its own sections, so the numbers do not depend on the AI
    await page.evaluate(async () => {
      const base = `/api/projects/${window.location.pathname.split('/')[2]}`
      const { regions } = await fetch(base).then((r) => r.json())
      for (const r of regions) await fetch(`${base}/regions/${r.id}`, { method: 'DELETE' })
    })
    await page.reload()
    await heading('Mark the walls').waitFor()
    await page.waitForTimeout(400)
    await tool('Magic select')
    await click([737, 762])
    await addAs('Pillar', 1)
  })
  await step('draw a wall', async () => {
    await tool('Draw')
    const outline = [[1233, 476], [1566, 486], [1499, 648], [1518, 924], [813, 1063], [804, 905], [1271, 829]]
    for (const at of [...outline, outline[0]]) await click(at)
    await addAs('Wall', 2)
  })
  await step('box a window', async () => {
    await tool('Box')
    await drag([1364, 491], [1471, 669])
    await addAs('Window', 3)
  })
  await step('a click picks the section under the pointer, not its neighbour', async () => {
    await tool('Select')
    for (const [at, name] of [[[737, 762], 'Pillar'], [[1417, 580], 'Window'], [[1340, 580], 'Main wall']]) {
      await click(at)
      await page.locator('aside').getByRole('heading', { name }).waitFor()
    }
  })
  await step('move a wall point', async () => {
    const reply = page.waitForResponse((r) => r.request().method() === 'PUT' && r.url().includes('/regions/'))
    await drag([1566, 486], [1560, 492])
    const wall = (await (await reply).json()).regions.find((r) => r.type === 'main_wall')
    assert.ok(wall.polygon.some(([x, y]) => Math.hypot(x - 1560, y - 492) < 4))
    await button('Done with this one').click()
    await button('Choose materials').click()
    await page.waitForURL(/design$/)
  })
  await step('the assistant stays inside the budget', async () => {
    await page.getByLabel('Describe a look or a budget').filter({ visible: true }).fill('modern look under ₹60,000')
    await button('Send').click()
    await button('Keep this design').waitFor({ timeout: 60_000 })
    const text = await page.locator('aside .price').first().innerText()
    assert.ok(rupees(text) > 0 && rupees(text) <= 60_000, text)
    await button('Keep this design').click()
    await saved()
  })
  await step('change one material by hand', async () => {
    const before = (await project()).designs[0].assignments.find((a) => a.region_name === 'Pillar' || /pillar/i.test(a.region_name ?? ''))
    await page.locator('svg [role=button][aria-label^="Pillar"]').click()
    const other = before?.material_id === 'stone-rubble' ? 'Sandstone ledge' : 'Rubble stone'
    await page.getByRole('button', { name: new RegExp(other) }).click()
    await page.waitForFunction((name) => [...document.querySelectorAll('aside [aria-pressed=true]')].some((b) => b.innerText.includes(name)), other)
    await saved()
  })
  await step('one material for several parts', async () => {
    const part = (name) => page.locator(`svg [role=button][aria-label^="${name}"]`)
    await part('Pillar').click()
    await part('Main wall').press('Shift+Enter') // the same as Shift-click, without aiming between the windows
    await heading('2 parts').waitFor()
    await page.locator('aside').getByRole('button', { name: /^Grey slate/ }).click()
    await page.waitForFunction(() => [...document.querySelectorAll('aside [aria-pressed=true]')].some((b) => b.innerText.includes('Grey slate')))
    await saved()
    const p = await project()
    const given = p.designs.find((d) => d.id === p.active_design_id).assignments
    assert.equal(given.filter((a) => a.material_id === 'stone-slate').length, 2)
    await button('Choose one part').click()
  })
  await step('undo a change of type brings the material and size back', async () => {
    const state = async () => {
      const p = await project()
      const r = p.regions.find((x) => /^Pillar/.test(x.name))
      return { type: r?.type, size: r?.measurement, materials: p.designs.map((d) => d.assignments.find((a) => a.region_id === r?.id)?.material_id) }
    }
    await page.evaluate(async () => {
      const base = `/api/projects/${window.location.pathname.split('/')[2]}`
      const { regions } = await fetch(base).then((r) => r.json())
      const region_id = regions.find((r) => r.type === 'pillar').id
      await fetch(`${base}/measurements`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ regions: [{ region_id, width_ft: 2 }] }) })
    })
    const before = await state()
    assert.ok(before.materials.includes('stone-slate') && before.size.width_ft === 2)
    await page.reload()
    await page.getByRole('link', { name: 'Sections' }).click()
    await heading(/sections marked/).waitFor()
    await page.waitForTimeout(400)
    await click([737, 762])
    const changed = page.waitForResponse((r) => r.request().method() === 'PUT' && r.url().includes('/regions/'))
    await page.getByLabel('Part of the house').selectOption({ label: 'Railing' })
    await changed
    await tool('Undo')
    await page.waitForFunction(() => document.querySelector('header [role=status]')?.innerText === 'Saved')
    assert.deepEqual(await state(), before)
    await button('Choose materials').click()
    await page.waitForURL(/design$/)
  })
  await step('see today and the new design together', async () => {
    await page.getByRole('radio', { name: 'Slider' }).click()
    await page.getByLabel('Move the line between today and the new design').press('ArrowRight')
    await page.getByRole('radio', { name: /Side by side/ }).click()
    await page.getByRole('img', { name: 'Your house today' }).waitFor()
    await page.getByRole('radio', { name: 'Photo' }).click()
  })
  await step('look at the house in 3D', async () => {
    await page.getByRole('radio', { name: '3D' }).click()
    const view = page.getByRole('application')
    await view.locator('canvas').waitFor({ timeout: 60_000 })
    await view.press('ArrowLeft')
    await page.waitForFunction(() => !document.body.innerText.includes('Drag to look around'))
    await page.getByRole('radio', { name: 'Photo' }).click()
  })
  await step('compare two designs', async () => {
    await button('Copy into a new design').click()
    await button('Compare designs').click()
    await page.waitForURL(/compare$/)
    await page.getByRole('button', { name: /^Use / }).first().click()
    await page.waitForURL(/(design|cost)$/)
    if (page.url().endsWith('design')) await button('See the cost').click()
    await page.waitForURL(/cost$/)
  })
  await step('cost follows a real measurement and a real rate', async () => {
    const total = async () => rupees(await page.locator('main .sr-only[aria-live]').innerText())
    const changed = (from) => page.waitForFunction((old) => { const t = document.querySelector('main .sr-only[aria-live]')?.innerText; return t?.startsWith('Total') && t !== old }, from)
    const words = () => page.locator('main .sr-only[aria-live]').innerText()
    await changed('')
    const guessed = await total()
    let old = await words()
    await button('Measure one thing').click()
    await page.waitForTimeout(500)
    await click([1208, 480])
    await click([1231, 819])
    await page.getByLabel('Real length, ft').fill('7')
    await button('Use this size').click()
    await changed(old)
    const scaled = await total()
    assert.notEqual(scaled, guessed)
    old = await words()
    await page.getByRole('button', { name: /^Pillar/ }).click()
    const rate = page.getByLabel(/^Material, ₹/)
    await rate.fill(String(Number(await rate.inputValue()) + 100))
    await rate.press('Enter')
    await changed(old)
    assert.ok(await total() > scaled)
  })
  await step('type the size of a window', async () => {
    await page.getByText(/^Sizes of \d+ other part/).click()
    await button('Window').or(page.getByRole('button', { name: /^Window/ })).first().click()
    const width = page.getByLabel('Width, ft').last() // the pillar is still open too
    await width.fill('3.5')
    const reply = page.waitForResponse((r) => r.request().method() === 'POST' && r.url().endsWith('/measurements'))
    await width.press('Enter')
    await reply
    await page.getByLabel('I measured this on site').last().waitFor()
    assert.equal((await project()).regions.find((r) => r.type === 'window').measurement.width_ft, 3.5)
  })
  await step('download the PDF', async () => {
    await button('Make the report').click()
    const get = button('Download the PDF')
    await get.waitFor()
    await page.waitForFunction(() => [...document.querySelectorAll('button')].some((b) => b.innerText.includes('Download the PDF') && !b.disabled), null, { timeout: 60_000 })
    const [file] = await Promise.all([page.waitForEvent('download'), get.click()])
    assert.equal(file.suggestedFilename(), 'e2e-house-renovation-report.pdf')
  })
  await step('delete the project', async () => {
    await button('Rename').click()
    await button('Delete project').click()
    await button('Delete the project').click()
    await heading('See it before you build it').waitFor()
  })
  await step('ask for a look on the first page', async () => {
    await button('Low cost, no tiles').click()
    await page.waitForURL(/design/)
    await button('Keep this design').waitFor({ timeout: 60_000 })
    const panel = await page.locator('aside').innerText()
    assert.ok(!/tile/i.test(panel.split('How this was worked out')[0].replace(/no tiles/gi, '')), panel)
  })
  await step('delete a project from the list', async () => {
    await page.goto(APP)
    await page.waitForLoadState('networkidle') // its picture would answer 404 once the project is gone
    await page.getByRole('button', { name: /^Delete / }).first().click()
    await button('Delete the project').click()
    await heading('See it before you build it').waitFor()
  })
  await step('make an account, change the password and delete it', async () => {
    const [old, fresh] = ['purple wall 71', 'green gate 82']
    await page.goto(APP)
    await page.getByRole('link', { name: 'Sign in' }).click()
    await button('Create an account').click()
    await page.getByLabel('Name').fill('E2E')
    await page.getByLabel('Email').fill(`e2e-${Date.now()}@example.com`)
    await page.getByLabel('Password', { exact: true }).fill(old)
    await button('Create the account').click()
    await page.getByRole('link', { name: 'Account' }).click()
    await page.getByLabel('Current password').fill(old)
    await page.getByLabel('New password').fill(fresh)
    await button('Change the password').click()
    await page.getByText('Your password is changed').waitFor()
    await button('Sign out everywhere else').click()
    await page.getByText('Every other device is signed out').waitFor()
    await button('Delete account').click()
    await page.getByLabel('Password', { exact: true }).fill(fresh)
    await button('Delete the account').click()
    await page.getByRole('link', { name: 'Sign in' }).waitFor()
    assert.equal(await page.evaluate(() => fetch('/api/projects').then((r) => r.json()).then((list) => list.length)), 0)
  })
  assert.deepEqual(problems, [])
  console.log('All steps passed, no browser errors.')
} catch (e) {
  await page.screenshot({ path: fileURLToPath(new URL('failed.png', import.meta.url)) }).catch(() => {})
  console.error('FAILED', e.message, problems)
  process.exitCode = 1
} finally {
  await browser.close()
}
