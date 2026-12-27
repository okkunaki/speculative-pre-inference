import { expect, test } from 'claude-code/testing'
import type { Engine, Mounted } from 'claude-code/testing'

import {
  asks,
  BAND,
  draft,
  edit,
  engine,
  model,
  start,
  step,
  submit,
  turnEnds,
  turnStarts,
} from './kit'

const A = 'この関数の不具合を直してください'
const B = 'テストを追加してもらえますか'
const YES = '下書きを回答にする'
const NO = '本物の回答を作る'
const NOTE = '（Haiku の下書き。直近の会話だけを参照し、ツールでは確認していません）'

const shows = async (ui: Mounted, text: RegExp) =>
  (await ui.find({ type: 'Text', text })) !== undefined

// A session with the preview and the setting on, and the draft of A up.
const drafted = async ($: Engine, clock: ReturnType<typeof engine>) => {
  await start($)
  await draft($, 'on')
  await draft($, 'keep on')
  await edit($, '', A)
  await clock.advance(1000)
}

test('M80 keep is set apart from on and off, and both are said', async ($, on) => {
  engine(on)
  await start($)

  expect((await draft($, '')).text).toMatch(/下書きは off[\s\S]*keep は off/)
  expect((await draft($, 'keep on')).text).toMatch(/下書きは off[\s\S]*keep は on/)
  expect((await draft($, 'on')).text).toMatch(/下書きは on[\s\S]*keep は on/)
  expect((await draft($, 'keep off')).text).toMatch(/下書きは on[\s\S]*keep は off/)
})

test('M81 keep is off at first, so nothing is asked', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  const asked = asks(on, YES)
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await submit($, A)

  expect(asked.length).toBe(0)
})

test('M82 the draft chosen becomes the answer of that turn', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  const asked = asks(on, YES)
  await drafted($, clock)

  await submit($, A)
  await turnStarts($, A)
  const ui = await $.ui.mount(BAND)
  const got = await step($)

  expect(asked.map(a => a.labels)).toEqual([[YES, NO]])
  expect(got.shown).toBe(`回答1\n\n${NOTE}`)
  expect(got.answer).toBe(`回答1\n\n${NOTE}`)
  expect(await shows(ui, /回答1/)).toBe(false)
  await ui.unmount()
})

test('M83 choosing the real answer asks the model', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  asks(on, NO)
  await drafted($, clock)

  await submit($, A)
  await turnStarts($, A)

  expect((await step($)).answer).toBe('本物の回答')
})

test('M84 a dismissed question sends as usual', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  const asked = asks(on)
  await drafted($, clock)

  const sent = await submit($, A)
  await turnStarts($, A)

  expect(asked.length).toBe(1)
  expect(sent).toEqual({ text: A })
  expect((await step($)).answer).toBe('本物の回答')
})

test('M85 nothing is asked without a whole draft of what is sent', async ($, on) => {
  const clock = engine(on)
  model(on, clock, { delay: 3000 })
  const asked = asks(on, YES)
  await drafted($, clock)

  // Still on its way.
  await submit($, A)
  await clock.advance(5000)
  await turnEnds($)
  // Another text than the drafted one.
  await edit($, '', A)
  await clock.advance(5000)
  await submit($, B)
  await turnEnds($)
  // A picture the draft never saw.
  await edit($, '', A)
  await clock.advance(5000)
  await $.prompt.submit({
    text: A,
    wait: false,
    origin: { kind: 'composer' },
    attachments: [{ type: 'image' } as never],
  })
  await turnEnds($)
  // While a turn runs.
  await edit($, '', A)
  await clock.advance(5000)
  await $.prompt.submit({
    text: A,
    wait: false,
    origin: { kind: 'composer' },
    ...({ turnId: 't0' } as object),
  })

  expect(asked.length).toBe(0)
})

test('M86 the draft answers the first step of the main turn only', async ($, on) => {
  const clock = engine(on)
  model(on, clock)
  asks(on, YES)
  await drafted($, clock)
  await submit($, A)
  await turnStarts($, A)

  expect((await step($, 't1', 0, 'agent-1')).answer).toBe('本物の回答')
  expect((await step($, 't2', 0)).answer).toBe('本物の回答')
  expect((await step($, 't1', 1)).answer).toBe('本物の回答')
  expect((await step($)).answer.startsWith('回答1')).toBe(true)
  expect((await step($)).answer).toBe('本物の回答')
})

test('M87 the setting is there again in the next session', async ($, on) => {
  const clock = engine(on, { keep: true })
  model(on, clock)
  const asked = asks(on, NO)
  await start($)
  await draft($, 'on')
  await edit($, '', A)
  await clock.advance(1000)

  await submit($, A)

  expect(asked.length).toBe(1)
})
