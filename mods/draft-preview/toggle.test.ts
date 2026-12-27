import { expect, test } from 'claude-code/testing'

import { BAND, draft, edit, engine, start } from './kit'

test('M01 the band is absent until the preview is turned on', async ($, on) => {
  engine(on)
  await start($)
  await edit($, '', 'こんにちは')

  const ui = await $.ui.mount(BAND)

  expect(await ui.find({ type: 'Text', text: /下書き/ })).toBeUndefined()
  await ui.unmount()
})

test('M02 on shows the length of the draft, off removes it', async ($, on) => {
  engine(on)
  await start($)
  await draft($, 'on')
  await edit($, '', 'こんにちは')
  const ui = await $.ui.mount(BAND)

  expect(await ui.find({ type: 'Text', text: /5 文字/ })).toBeDefined()

  await draft($, 'off')

  expect(await ui.find({ type: 'Text', text: /下書き/ })).toBeUndefined()
  await ui.unmount()
})

test('M03 the edit lands unchanged', async ($, on) => {
  engine(on)
  await start($)
  await draft($, 'on')

  const box = await edit($, '', 'abc')

  expect(box).toEqual({ text: 'abc', cursor: 3 })
})

test('M04 the length follows a change that is not an edit', async ($, on) => {
  engine(on)
  await start($)
  await draft($, 'on')
  await edit($, '', 'abc')

  await $.prompt.change({
    text: '履歴から呼び出した文',
    cursor: 10,
    origin: { kind: 'history' },
  })
  const ui = await $.ui.mount(BAND)

  expect(await ui.find({ type: 'Text', text: /10 文字/ })).toBeDefined()
  await ui.unmount()
})
