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

test('M05 /draft alone lists the commands with what each does', async ($, on) => {
  engine(on)
  await start($)

  const { text } = await draft($, '')
  expect(text).toBe(
    [
      '下書き: off ／ keep: off ／ time: off',
      '',
      '/draft on        下書きを表示する',
      '/draft off       下書きを止める',
      '/draft keep on   送信時に、下書きを回答にするか選べるようにする',
      '/draft keep off  Enter では常に本物の回答を作る',
      '/draft time on   送信ごとに入力の時間を記録する',
      '/draft time off  記録を止める',
    ].join('\n'),
  )

  await draft($, 'on')
  await draft($, 'keep on')

  expect((await draft($, '')).text).toMatch(/^下書き: on ／ keep: on ／ time: off\n/)
  expect((await draft($, 'help')).text).toMatch(/\/draft keep off /)
})

test('M06 a command that changes a setting answers without the list', async ($, on) => {
  engine(on)
  await start($)

  for (const args of ['on', 'keep on', 'keep off', 'off']) {
    expect((await draft($, args)).text).not.toMatch(/\/draft keep /)
  }
})

