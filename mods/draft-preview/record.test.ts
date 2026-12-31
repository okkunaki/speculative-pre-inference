import { expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { On } from 'claude-code'

import {
  clearBox,
  draft,
  edit,
  engine,
  model,
  start,
  submit,
  submitCommand,
  submitNotification,
} from './kit'

const A = 'この関数の不具合を直してください'
const B = 'テストを追加してもらえますか'
const HEAD = A.slice(0, 8)
const DIR = /^\/home\/me\/\.claude\/draft-preview\/timing\//

// Stands in for the disk and keeps what was written to it.
const disk = (on: On) => {
  const written: { path: string; text: string }[] = []
  mock.env(on, { HOME: '/home/me' })
  on('fs.write', (_, e) => {
    written.push({ path: e.path, text: e.text })
    return { value: undefined }
  })

  return written
}

const records = (written: { text: string }[]) => written.map(w => JSON.parse(w.text))

// Types A in two goes, two seconds apart, and sends it three seconds later.
const compose = async ($: Engine, clock: ReturnType<typeof engine>) => {
  await edit($, '', HEAD)
  await clock.advance(2000)
  await edit($, HEAD, A)
  await clock.advance(3000)
  return submit($, A)
}

const recording = async ($: Engine) => {
  await start($)
  await draft($, 'time on')
}

test('N20 nothing is written at first', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  await start($)

  await compose($, clock)
  await clock.settle()

  expect(written.length).toBe(0)
})

test('N21 one send writes one file with what was designed', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  await recording($)

  await edit($, '', HEAD)
  await clock.advance(2000)
  await edit($, HEAD, A)
  await clock.advance(3000)
  await submit($, `${A}\n`)
  await clock.settle()

  expect(written.length).toBe(1)
  expect(written[0]?.path).toMatch(DIR)
  expect(written[0]?.path).toMatch(/\/5000-[a-z0-9]+\.json$/)
  expect(records(written)[0]).toEqual({
    at: 5000,
    chars: A.length,
    sentChars: A.length + 1,
    totalMs: 5000,
    idleMs: 3000,
    lead50Ms: 5000,
    lead90Ms: 3000,
    lead100Ms: 3000,
    loose90Ms: 3000,
    maxInsert: HEAD.length,
    draft: false,
    during: false,
  })
})

test('N22 the file holds none of what was typed', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  await recording($)

  await compose($, clock)
  await clock.settle()

  expect(written.length).toBe(1)
  expect(written[0]?.text.includes(HEAD)).toBe(false)
  expect(written[0]?.path.includes(HEAD)).toBe(false)
})

test('N23 off stops it, and nothing typed before is carried over', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  await recording($)
  await draft($, 'time off')

  await compose($, clock)
  await draft($, 'time on')
  await edit($, '', A)
  await draft($, 'time off')
  await draft($, 'time on')
  await submit($, A)
  await clock.settle()

  expect(written.length).toBe(0)
})

test('N24 the setting is there again in the next session', async ($, on) => {
  const clock = engine(on, { time: true })
  const written = disk(on)
  await start($)

  await compose($, clock)
  await clock.settle()

  expect(written.length).toBe(1)
})

test('N25 it records with the preview off, and asks no model', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  const calls = model(on, clock)
  await recording($)

  await compose($, clock)
  await clock.advance(5000)

  expect(records(written)[0]?.draft).toBe(false)
  expect(calls.length).toBe(0)
})

test('N26 the preview and a running turn are marked', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  model(on, clock)
  await recording($)
  await draft($, 'on')

  await edit($, '', A)
  await clock.advance(1000)
  await $.prompt.submit({
    text: A,
    wait: false,
    origin: { kind: 'composer' },
    ...({ turnId: 't0' } as object),
  })
  await clock.settle()

  expect(records(written)[0]?.draft).toBe(true)
  expect(records(written)[0]?.during).toBe(true)
})

test('N27 commands, shell lines, other origins and untyped sends are left out', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  await recording($)

  await edit($, '', '/status')
  await submitCommand($, 'status')
  await edit($, '', '!git status')
  await submit($, '!git status')
  await edit($, '', '/usr/local/bin を確認')
  await submit($, ' /usr/local/bin を確認')
  await submit($, A)
  await clock.settle()
  expect(written.length).toBe(0)

  // A notification leaves what is being typed alone.
  await edit($, '', A)
  await clock.advance(4000)
  await submitNotification($)
  await clock.advance(1000)
  await submit($, A)
  await clock.settle()

  expect(written.length).toBe(1)
  expect(records(written)[0]?.totalMs).toBe(5000)
})

test('N28 the next prompt counts from its own start', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  await recording($)

  await compose($, clock)
  await clearBox($)
  await clock.advance(60000)
  await compose($, clock)
  // The notice of the emptied box may also never come.
  await clock.advance(60000)
  await compose($, clock)
  await clock.settle()

  expect(records(written).map(r => r.totalMs)).toEqual([5000, 5000, 5000])
})

test('N29 the box may empty just before the submit arrives', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  await recording($)
  await edit($, '', A)
  await clock.advance(3000)

  await clearBox($)
  await clock.advance(100)
  await submit($, A)
  await clock.settle()

  expect(records(written)[0]?.chars).toBe(A.length)
  expect(records(written)[0]?.idleMs).toBe(3100)
})

test('N30 a write that fails leaves the send alone', async ($, on) => {
  const clock = engine(on)
  mock.env(on, { HOME: '/home/me' })
  let tries = 0
  on('fs.write', () => {
    tries += 1
    throw new Error('disk full')
  })
  await recording($)

  const sent = await compose($, clock)
  await clock.settle()

  expect(tries).toBe(1)
  expect(sent).toEqual({ text: A })
})

test('N31 a write that never ends does not hold the send', async ($, on) => {
  const clock = engine(on)
  mock.env(on, { HOME: '/home/me' })
  let tries = 0
  on('fs.write', () => {
    tries += 1
    return new Promise<never>(() => {})
  })
  await recording($)

  const sent = await compose($, clock)
  await clock.settle()

  expect(tries).toBe(1)
  expect(sent).toEqual({ text: A })
})

test('N32 the time of sending is taken before the question', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  model(on, clock)
  on('tool.call', { tool: 'AskUserQuestion' }, async () => {
    await clock.sleep(10000)
    return { deny: 'dismissed' }
  })
  await recording($)
  await draft($, 'on')
  await draft($, 'keep on')
  await edit($, '', A)
  await clock.advance(1000)

  const sent = submit($, A)
  await clock.advance(20000)
  await sent

  expect(records(written)[0]?.at).toBe(1000)
  expect(records(written)[0]?.totalMs).toBe(1000)
})

test('N33 /draft says whether it records, and how to change that', async ($, on) => {
  engine(on)
  await start($)

  expect((await draft($, '')).text).toMatch(/time: off[\s\S]*\/draft time on [\s\S]*\/draft time off /)
  expect((await draft($, 'time on')).text).toMatch(/time は on/)
  expect((await draft($, '')).text).toMatch(/time: on/)
  expect((await draft($, 'time off')).text).toMatch(/time は off/)
})

test('N34 a change that is not an edit counts as one', async ($, on) => {
  const clock = engine(on)
  const written = disk(on)
  await recording($)

  await edit($, '', HEAD)
  await clock.advance(2000)
  await $.prompt.change({ text: A, cursor: A.length, origin: { kind: 'history' } })
  await clock.advance(1000)
  await submit($, A)
  await clock.settle()

  expect(records(written)[0]?.idleMs).toBe(1000)
  expect(records(written)[0]?.maxInsert).toBe(A.length - HEAD.length)
})

test('N35 a failure to record at send leaves the preview at work', async ($, on) => {
  const clock = engine(on)
  const calls = model(on, clock)
  on('env.get', () => {
    throw new Error('no environment')
  })
  await recording($)
  await draft($, 'on')
  await edit($, '', A)

  await submit($, A)
  await clock.settle()

  // Made at the send, without waiting for a pause in typing.
  expect(calls.length).toBe(1)
})

test('N36 nothing is written without a home directory', async ($, on) => {
  const clock = engine(on)
  mock.env(on, {})
  const written: string[] = []
  on('fs.write', (_, e) => {
    written.push(e.path)
    return { value: undefined }
  })
  await recording($)

  await compose($, clock)
  await clock.settle()

  expect(written).toEqual([])
})

test('N37 a failure to collect leaves the preview at work', async ($, on) => {
  let isBroken = false
  const clock = engine(on, {}, key => {
    if (isBroken && key === 'time') {
      throw new Error('store unreadable')
    }
  })
  const calls = model(on, clock)
  await start($)
  await draft($, 'on')
  isBroken = true

  await edit($, '', A)
  await clock.advance(1000)
  await $.prompt.change({ text: B, cursor: B.length, origin: { kind: 'history' } })
  await clock.advance(1000)

  expect(calls.length).toBe(2)
})

test('N38 turned off from another session, it writes no more', async ($, on) => {
  let isOff = false
  const clock = engine(on, { time: true }, () => (isOff ? { value: false } : undefined))
  const written = disk(on)
  await start($)
  await edit($, '', A)
  isOff = true

  await submit($, A)
  await clock.settle()

  expect(written.length).toBe(0)
})
