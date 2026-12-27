import { expect, test } from 'claude-code/testing'
import type { Mounted } from 'claude-code/testing'

import {
  BAND,
  clearBox,
  draft,
  edit,
  engine,
  model,
  start,
  submit,
  turnEnds,
} from './kit'

const A = 'この関数の不具合を直してください'
const B = 'テストを追加してもらえますか'

const shows = async (ui: Mounted, text: RegExp) =>
  (await ui.find({ type: 'Text', text })) !== undefined

test('M10 one draft is made after a second without typing', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')
  await edit($, '', A)

  await clock.advance(999)
  expect(calls.length).toBe(0)
  await clock.advance(1)
  await clock.advance(5000)

  expect(calls.length).toBe(1)
  expect(calls[0]?.prompt.includes(A)).toBe(true)
  expect(calls[0]?.effort).toBe('low')
})

test('M11 short drafts and commands are not drafted', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')

  for (const text of ['こんにちは', '/compact を今すぐ実行', '!git status --short']) {
    await edit($, '', text)
    await clock.advance(2000)
  }

  expect(calls.length).toBe(0)
})

test('M12 nothing is sent while off', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)

  await edit($, '', A)
  await clock.advance(5000)

  expect(calls.length).toBe(0)
})

test('M13 the draft is shown with the time it took', async ($, on) => {
  const clock = engine(on)
  model(on, clock, { delay: 3000, reply: () => ({ text: '原因は境界値です。\n修正案です。' }) })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  const ui = await $.ui.mount(BAND)

  await clock.advance(1000)
  expect(await shows(ui, /生成中/)).toBe(true)
  await clock.advance(3000)

  expect(await shows(ui, /原因は境界値です。/)).toBe(true)
  expect(await shows(ui, /修正案です。/)).toBe(true)
  expect(await shows(ui, /3\.0 秒/)).toBe(true)
  await ui.unmount()
})

test('M14 a SKIP reply is not shown as a draft', async ($, on) => {
  const clock = engine(on)
  model(on, clock, { reply: () => ({ text: 'SKIP' }) })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /SKIP/)).toBe(false)
  expect(await shows(ui, /情報が足りません/)).toBe(true)
  await ui.unmount()
})

test('M15 typing on lets the running draft finish first', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await edit($, A, `${A}。理由も`)
  await clock.advance(1000)
  expect(calls.length).toBe(1)
  await clock.advance(2000)

  expect(calls.length).toBe(2)
  expect(calls[1]?.prompt.includes(`${A}。理由も`)).toBe(true)
})

test('M16 a draft that diverged is replaced', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await edit($, A, B)
  await clock.advance(1000)
  expect(calls.length).toBe(2)
  await clock.advance(5000)
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /回答2/)).toBe(true)
  expect(await shows(ui, /回答1/)).toBe(false)
  await ui.unmount()
})

test('M17 one prompt gets five drafts at most', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')

  let box = ''
  for (let i = 1; i <= 6; i++) {
    await edit($, box, `${A}${i}`)
    box = `${A}${i}`
    await clock.advance(1000)
  }
  expect(calls.length).toBe(5)

  await submit($, box)
  await edit($, '', B)
  await clock.advance(1000)

  expect(calls.length).toBe(6)
})

test('M18 submitting the drafted text keeps the draft for the turn', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  const ui = await $.ui.mount(BAND)

  await edit($, '', A)
  await clock.advance(1000)
  await submit($, `${A}\n`)
  await clearBox($)
  await clock.advance(1000)
  expect(await shows(ui, /回答1/)).toBe(true)
  await turnEnds($)
  expect(await shows(ui, /回答1/)).toBe(false)

  await edit($, '', B)
  await clock.advance(1000)
  await submit($, `${B}。今すぐ`)

  expect(await shows(ui, /回答2/)).toBe(false)
  await ui.unmount()
})

test('M19 emptying the box without submitting drops the draft', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  const ui = await $.ui.mount(BAND)
  await edit($, '', A)
  await clock.advance(1000)

  await clearBox($)
  await clock.advance(1000)

  expect(await shows(ui, /回答1/)).toBe(false)
  await ui.unmount()
})

test('M20 a large cache write stops naming the effort', async ($, on) => {
  const clock = engine(on)
  const toasts: string[] = []
  on('ui.toast', (_, e) => {
    toasts.push(JSON.stringify(e))

    return { value: undefined }
  })
  const calls = model(on, clock, {
    reply: n => ({ cacheWrite: n === 1 ? 50_000 : 0 }),
  })
  await start($)
  await draft($, 'on')

  await edit($, '', A)
  await clock.advance(1000)
  await edit($, A, B)
  await clock.advance(1000)

  expect(toasts.length).toBe(1)
  expect(calls[1]?.effort).toBeUndefined()
})

test('M21 before the first turn the band says why', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { reply: n => ({ isUnforkable: n === 1 }) })
  await start($)
  await draft($, 'on')
  const ui = await $.ui.mount(BAND)

  await edit($, '', A)
  await clock.advance(1000)
  expect(await shows(ui, /最初のやり取りの後/)).toBe(true)

  let box = A
  for (let i = 1; i <= 6; i++) {
    await edit($, box, `${B}${i}`)
    box = `${B}${i}`
    await clock.advance(1000)
  }

  expect(calls.length).toBe(6)
  await ui.unmount()
})

test('M22 turning off drops a running draft', async ($, on) => {
  const clock = engine(on)
  model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await draft($, 'off')
  await draft($, 'on')
  await clock.advance(5000)
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /回答1/)).toBe(false)
  await ui.unmount()
})

test('M23 a draft cut short is made again when typed again', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await edit($, A, '短い')
  await clock.advance(1000)
  await edit($, '短い', A)
  await clock.advance(1000)

  expect(calls.length).toBe(2)
})
