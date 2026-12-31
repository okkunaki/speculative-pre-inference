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
  submitCommand,
  submitNotification,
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
  expect(calls[0]?.model).toBe('haiku')
})

test('M11 short drafts and commands are not drafted', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')

  for (const text of [
    'こんにちは',
    '          短い          ',
    '/compact を今すぐ実行',
    '!git status --short',
  ]) {
    await edit($, '', text)
    await clock.advance(2000)
  }

  expect(calls.length).toBe(0)

  await edit($, '', '十文字ちょうどの下書き'.slice(0, 10))
  await clock.advance(2000)

  expect(calls.length).toBe(1)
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

test('M17 one prompt gets twenty drafts at most', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')

  let box = ''
  for (let i = 1; i <= 21; i++) {
    await edit($, box, `${A}${i}`)
    box = `${A}${i}`
    await clock.advance(1000)
  }
  expect(calls.length).toBe(20)
  const ui = await $.ui.mount(BAND)
  expect(await shows(ui, /上限（20 回）に達しました。送信すると戻ります/)).toBe(true)
  await ui.unmount()

  await submit($, box)
  await edit($, '', B)
  await clock.advance(1000)

  // The twenty-first is the draft made of what was sent, and B the next.
  expect(calls.length).toBe(22)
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

test('M19 emptying the box keeps the draft and starts the count over', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  const ui = await $.ui.mount(BAND)
  await edit($, '', A)
  await clock.advance(1000)

  await clearBox($)
  await clock.advance(1000)

  expect(await shows(ui, /回答1/)).toBe(true)
  expect(await shows(ui, /下書き 0\/20/)).toBe(true)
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

test('M24 the band yields to a survey', async ($, on) => {
  engine(on)
  await start($)
  await draft($, 'on')

  const ui = await $.ui.mount({
    ...BAND,
    props: { ...BAND.props, hasSurvey: true },
  })

  expect(await shows(ui, /下書き/)).toBe(false)
  await ui.unmount()
})

test('M25 a long draft is cut to the room there is', async ($, on) => {
  const clock = engine(on)
  const long = Array.from({ length: 12 }, (_, i) => `行${i + 1}。`).join('\n')
  model(on, clock, { reply: () => ({ text: long }) })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  const tall = await $.ui.mount(BAND)
  expect(await shows(tall, /行8。/)).toBe(true)
  expect(await shows(tall, /行9。/)).toBe(false)
  await tall.unmount()

  const low = await $.ui.mount({
    ...BAND,
    props: { ...BAND.props, maxRows: 4 },
  })
  expect(await shows(low, /行3。/)).toBe(true)
  expect(await shows(low, /行4。/)).toBe(false)
  await low.unmount()
})

test('M26 a draft that is replaced has its request cut', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)
  expect(calls[0]?.signal.aborted).toBe(false)

  await edit($, A, B)
  await clock.advance(1000)

  expect(calls[0]?.signal.aborted).toBe(true)
})

test('M27 the same text is not drafted twice', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await edit($, A, `${A}ね`)
  await edit($, `${A}ね`, A)
  await clock.advance(1000)

  expect(calls.length).toBe(1)
})

test('M28 a failed request is said on the band', async ($, on) => {
  const clock = engine(on)
  model(on, clock, { reply: () => ({ isError: true }) })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /生成できませんでした/)).toBe(true)
  await ui.unmount()
})

test('M29 a draft still on its way at submit is shown', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await submit($, A)
  await clearBox($)
  await clock.advance(3000)
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /回答1/)).toBe(true)
  expect(calls.length).toBe(1)
  await ui.unmount()
})

test('M30 the end of a subagent turn leaves the draft', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)
  await submit($, A)

  await turnEnds($, 'agent-1')
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /回答1/)).toBe(true)
  await ui.unmount()
})

test('M31 typing the next prompt drops the kept draft', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)
  await submit($, A)

  await edit($, '', 'つぎ')
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /回答1/)).toBe(false)
  await ui.unmount()
})

test('M32 the box may empty just before the submit arrives', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await clearBox($)
  await clock.advance(100)
  await submit($, A)
  await clock.advance(1000)
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /回答1/)).toBe(true)
  await ui.unmount()
})

test('M33 commands and notifications leave the count alone', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')
  let box = ''
  for (let i = 1; i <= 20; i++) {
    await edit($, box, `${A}${i}`)
    box = `${A}${i}`
    await clock.advance(1000)
  }

  for (const send of [() => submitCommand($, 'status'), () => submitNotification($)]) {
    await send()
    await edit($, box, `${box}。`)
    box = `${box}。`
    await clock.advance(1000)
  }

  expect(calls.length).toBe(20)
})

test('M34 the band counts the drafts made for this prompt', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  const ui = await $.ui.mount(BAND)
  expect(await shows(ui, /下書き 0\/20/)).toBe(true)

  await edit($, '', A)
  await clock.advance(1000)
  expect(await shows(ui, /下書き 1\/20/)).toBe(true)
  await edit($, A, B)
  await clock.advance(1000)
  expect(await shows(ui, /下書き 2\/20/)).toBe(true)
  await submit($, B)

  expect(await shows(ui, /下書き 0\/20/)).toBe(true)
  await ui.unmount()
})

test('M50 the request carries the conversation as it stands', async ($, on) => {
  const clock = engine(on)
  const rows = [{ role: 'user' as const, text: '合言葉は青い灯台です', toolUses: [] }]
  const calls = model(on, clock, { rows })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)
  expect(calls[0]?.prompt.includes('<conversation>\n[user] 合言葉は青い灯台です\n</conversation>')).toBe(true)

  rows.push({ role: 'user', text: '次は赤い橋です', toolUses: [] })
  await edit($, A, B)
  await clock.advance(1000)

  expect(calls[1]?.prompt.includes('[user] 次は赤い橋です')).toBe(true)
})

test('M51 with no conversation yet a draft is still made', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)
  const ui = await $.ui.mount(BAND)

  expect(calls[0]?.prompt.includes('<conversation>')).toBe(false)
  expect(await shows(ui, /回答1/)).toBe(true)
  await ui.unmount()
})

test('M52 a draft replaced while the conversation is read is never sent', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { rowsDelay: 1500 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await edit($, A, B)
  await clock.advance(1000)
  await clock.advance(5000)

  expect(calls.length).toBe(1)
  expect(calls[0]?.prompt.includes(B)).toBe(true)
})

test('M60 sending what has no draft makes one without holding the send', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)

  await submit($, A)
  await clock.advance(3000)
  const ui = await $.ui.mount(BAND)

  expect(calls.length).toBe(1)
  expect(await shows(ui, /回答1/)).toBe(true)
  expect(await shows(ui, /下書き 0\/20/)).toBe(true)
  await turnEnds($)
  expect(await shows(ui, /回答1/)).toBe(false)
  await ui.unmount()
})

test('M61 no draft is made at send for short text, a path or mid-turn', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')

  await submit($, 'こんにちは')
  await clock.advance(1000)
  await submit($, '/usr/local/bin を確認してください')
  await clock.advance(1000)
  await $.prompt.submit({
    text: A,
    wait: false,
    origin: { kind: 'composer' },
    ...({ turnId: 't0' } as object),
  })
  await clock.advance(5000)

  expect(calls.length).toBe(0)
})

test('M62 a turn that ends before the send draft arrives drops it', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await submit($, A)
  await clock.advance(100)

  await turnEnds($)
  await clock.advance(5000)
  const ui = await $.ui.mount(BAND)

  expect(calls[0]?.signal.aborted).toBe(true)
  expect(await shows(ui, /回答1/)).toBe(false)
  await ui.unmount()
})

test('M70 emptying the box cuts a draft that has nothing to show', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock, { delay: 3000 })
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await edit($, A, '')
  await clock.advance(5000)
  const ui = await $.ui.mount(BAND)

  expect(calls[0]?.signal.aborted).toBe(true)
  expect(await shows(ui, /回答1/)).toBe(false)
  expect(await shows(ui, /生成中/)).toBe(false)
  await ui.unmount()
})

test('M71 typing again drops the draft left by emptying the box', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')
  const ui = await $.ui.mount(BAND)
  await edit($, '', A)
  await clock.advance(1000)
  await edit($, A, '')
  expect(await shows(ui, /回答1/)).toBe(true)

  await edit($, '', 'つぎ')
  expect(await shows(ui, /回答1/)).toBe(false)

  // The text that was drafted before is drafted anew.
  await edit($, 'つぎ', A)
  await clock.advance(1000)
  expect(calls.length).toBe(2)
  await ui.unmount()
})

test('M72 /draft off drops the draft left by emptying the box', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)
  await edit($, A, '')

  await draft($, 'off')
  await draft($, 'on')
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /回答1/)).toBe(false)
  await ui.unmount()
})

test('M73 emptying a box that reached the cap takes the notice away', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  await start($)
  await draft($, 'on')
  let box = ''
  for (let i = 1; i <= 21; i++) {
    await edit($, box, `${A}${i}`)
    box = `${A}${i}`
    await clock.advance(1000)
  }

  await edit($, box, '')
  const ui = await $.ui.mount(BAND)

  expect(await shows(ui, /上限/)).toBe(false)
  await ui.unmount()
})
