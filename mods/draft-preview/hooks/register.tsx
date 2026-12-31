import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, Timer } from 'claude-code'

import type { Shown, Status } from '../types'
import { excerpt } from './excerpt'
import { visible } from './stream'
import { measure, track } from './timing'
import type { Change } from './timing'

const PAUSE_MS = 1000
const CLEAR_MS = 300
const MIN_CHARS = 10
const MAX_PER_PROMPT = 20
const MAX_LINES = 8
const MODEL = 'haiku'
const KEEP = 'keep'
const TIME = 'time'
const USE_DRAFT = '下書きを回答にする'
const ASK_MODEL = '本物の回答を作る'
const NOTE = '（Haiku の下書き。直近の会話だけを参照し、ツールでは確認していません）'

const isEnabled = atom({ plugin: 'draft-preview', key: 'isEnabled' } as const, false)
const chars = atom({ plugin: 'draft-preview', key: 'chars' } as const, 0)
const used = atom({ plugin: 'draft-preview', key: 'used' } as const, 0)
const shown = atom({ plugin: 'draft-preview', key: 'shown' } as const, null)
const status = atom({ plugin: 'draft-preview', key: 'status' } as const, 'idle')

const USAGE = [
  '/draft on        下書きを表示する',
  '/draft off       下書きを止める',
  '/draft keep on   送信時に、下書きを回答にするか選べるようにする',
  '/draft keep off  Enter では常に本物の回答を作る',
  '/draft time on   送信ごとに入力の時間を記録する',
  '/draft time off  記録を止める',
].join('\n')

const LABELS: Record<Status, string> = {
  idle: '',
  running: '・生成中',
  skipped: '・回答を作るには情報が足りません',
  failed: '・生成できませんでした',
  capped: `・このプロンプトの上限（${MAX_PER_PROMPT} 回）に達しました。送信すると戻ります`,
}

const ask = (draft: string, past: string) =>
  [
    ...(past === ''
      ? []
      : [
          'The conversation so far, its most recent part only:',
          '<conversation>',
          past,
          '</conversation>',
          '',
        ]),
    'The message inside <draft> is still being typed and has not been sent.',
    'Write a short preview of your answer to it as if it had been sent:',
    'conclusion first, at most 5 lines, in the language of the draft, no preamble.',
    'You cannot use tools now, so answer straight away without deliberating.',
    'If it is too incomplete to tell what is asked, or answering needs files,',
    'command output or earlier talk that is not given here, reply with exactly',
    'SKIP.',
    '',
    '<draft>',
    draft,
    '</draft>',
  ].join('\n')

// A slash command or a shell line, which is not a prompt.
const isCommandLine = (text: string) => {
  const t = text.trim()

  return t.startsWith('/') || t.startsWith('!')
}

const isDraftable = (text: string) =>
  text.trim().length >= MIN_CHARS && !isCommandLine(text)

type Draft = {
  latest: string
  timer: Timer | undefined
  running: { draft: string; stop: AbortController; hasPart: boolean } | undefined
  tried: string
  shownFor: string
  count: number
  submits: number
  isHeld: boolean
  isKept: boolean
  // The draft chosen as the answer, waiting for its turn.
  chosen: { sent: string; answer: string; turnId?: string } | undefined
  // What the box has held since the last submit, while the times are recorded.
  typed: Change[]
}

const cancelTimer = (s: Draft) => {
  s.timer?.cancel()
  s.timer = undefined
}

// The band reads the count, so it is kept in state as well.
const setCount = async ($: EngineInterface, s: Draft, count: number) => {
  s.count = count
  await update($, used, () => count)
}

const abort = (s: Draft) => {
  // What was cut short was never drafted.
  if (s.running) {
    s.tried = ''
  }
  s.running?.stop.abort()
  s.running = undefined
}

const discard = async ($: EngineInterface, s: Draft) => {
  cancelTimer(s)
  abort(s)
  s.tried = ''
  s.shownFor = ''
  s.isHeld = false
  s.isKept = false
  await update($, shown, () => null)
  await update($, status, () => 'idle')
}

// The box was emptied without sending. What is on screen may be all that was
// wanted, so it stays until typing starts again.
const leave = async ($: EngineInterface, s: Draft) => {
  cancelTimer(s)
  if (s.running && !s.running.hasPart) {
    abort(s)
  }
  s.isKept = true
  await setCount($, s, 0)
  if (!s.running) {
    await update($, status, () => 'idle')
  }
}

const isKeepOn = async ($: EngineInterface) => (await $.store.get(KEEP)) === true

const isTimeOn = async ($: EngineInterface) => (await $.store.get(TIME)) === true

const note = async ($: EngineInterface, s: Draft, text: string) => {
  if (await isTimeOn($)) {
    s.typed = track(s.typed, { at: await $.clock.now(), text })
  }
}

// Writes down how long the prompt being sent took to type, and none of its text.
const record = async (
  $: EngineInterface,
  s: Draft,
  sent: { text: string; command?: unknown; turnId?: string },
) => {
  const typed = s.typed
  s.typed = []
  if (sent.command || isCommandLine(sent.text) || !(await isTimeOn($))) {
    return
  }
  const at = await $.clock.now()
  const timing = measure(typed, at)
  const home = await $.env.get('HOME')
  if (!timing || !home) {
    return
  }
  const row = {
    at,
    sentChars: sent.text.length,
    ...timing,
    draft: await read($, isEnabled),
    during: sent.turnId !== undefined,
  }
  const name = `${at}-${Math.random().toString(36).slice(2, 8)}.json`
  // Not awaited: the send does not wait for the disk.
  void $.fs
    .write(`${home}/.claude/draft-preview/timing/${name}`, JSON.stringify(row))
    .catch(() => {})
}

// Whether the person takes the draft on screen for the answer. A dialog that
// is dismissed means no, so that what was typed is still sent.
const takesDraft = async ($: EngineInterface) => {
  try {
    const choice = await $.ui.ask('この下書きを回答にしますか？', [USE_DRAFT, ASK_MODEL])

    return choice === USE_DRAFT
  } catch {
    return false
  }
}

// Makes the draft of `text`, whatever the pause and the cap say about it.
const make = async ($: EngineInterface, s: Draft, text: string): Promise<void> => {
  const mine = { draft: text, stop: new AbortController(), hasPart: false }
  s.running = mine
  s.tried = text
  await update($, status, () => 'running')
  const startedAt = await $.clock.now()
  const past = excerpt(await $.session.messages())
  const reply = $.model.stream(
    { model: MODEL, prompt: ask(text, past), effort: 'low' },
    { signal: mine.stop.signal },
  )
  let soFar = ''
  for await (const piece of reply) {
    soFar += piece.text
    const part = visible(soFar)
    if (part && s.running === mine) {
      mine.hasPart = true
      s.shownFor = ''
      await update($, shown, () => ({ text: part, seconds: null }))
    }
  }
  const result = await reply.result
  if (s.running !== mine) {
    return
  }
  s.running = undefined

  if (!result.isAnswered) {
    await update($, status, () => 'failed')
  } else {
    const answer = result.text.trim()
    if (answer === 'SKIP') {
      s.shownFor = ''
      await update($, shown, () => null)
      await update($, status, () => 'skipped')
    } else {
      const next: Shown = {
        text: answer,
        seconds: ((await $.clock.now()) - startedAt) / 1000,
      }
      s.shownFor = mine.draft
      await update($, shown, () => next)
      await update($, status, () => 'idle')
    }
  }

  // Typing may have gone on meanwhile and already paused: draft the newest.
  if (!s.timer && !s.isHeld && s.latest !== mine.draft) {
    await run($, s)
  }
}

const run = async ($: EngineInterface, s: Draft): Promise<void> => {
  const text = s.latest
  if (s.running) {
    // A draft being typed onwards is still worth finishing.
    if (text.startsWith(s.running.draft)) {
      return
    }
    abort(s)
    await update($, status, () => 'idle')
  }
  if (!isDraftable(text) || text === s.tried) {
    return
  }
  if (s.count >= MAX_PER_PROMPT) {
    await update($, status, () => 'capped')

    return
  }

  await setCount($, s, s.count + 1)
  await make($, s, text)
}

// Nobody awaits a draft, so a failure of one ends on the band.
const start = ($: EngineInterface, s: Draft, work: Promise<void>) => {
  work.catch(() => {
    s.running = undefined
    void update($, status, () => 'failed')
  })
}

const follow = async ($: EngineInterface, s: Draft, text: string) => {
  s.latest = text
  await update($, chars, () => text.length)
  if (s.isHeld || s.isKept) {
    await discard($, s)
  }
  cancelTimer(s)
  s.timer = $.clock.after(PAUSE_MS, () => {
    s.timer = undefined
    start($, s, run($, s))
  })
}

export const register: Register = on => {
  const s: Draft = {
    latest: '',
    timer: undefined,
    running: undefined,
    tried: '',
    shownFor: '',
    count: 0,
    submits: 0,
    isHeld: false,
    isKept: false,
    chosen: undefined,
    typed: [],
  }

  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'draft',
      description: '入力中のプロンプトから回答の下書きを作る（on / off / keep / time）',
    })

    return next(e)
  })

  on('command.run', { command: 'draft' }, async ($, e) => {
    const arg = e.args.trim().split(/\s+/).join(' ')
    if (arg === 'on' || arg === 'off') {
      await update($, isEnabled, () => arg === 'on')
      if (arg === 'off') {
        await discard($, s)
      }
    }
    if (arg === 'keep on' || arg === 'keep off') {
      await $.store.set(KEEP, arg === 'keep on')
    }

    if (arg === 'time on' || arg === 'time off') {
      await $.store.set(TIME, arg === 'time on')
      s.typed = []
    }

    // Anything that changes nothing asks what there is.
    if (!['on', 'off', 'keep on', 'keep off', 'time on', 'time off'].includes(arg)) {
      const state = `下書き: ${(await read($, isEnabled)) ? 'on' : 'off'}`
      const kept = `keep: ${(await isKeepOn($)) ? 'on' : 'off'}`

      const timed = `time: ${(await isTimeOn($)) ? 'on' : 'off'}`

      return { text: `${state} ／ ${kept} ／ ${timed}\n\n${USAGE}` }
    }

    const preview = (await read($, isEnabled))
      ? '下書きは on です。未送信の入力が API に送られます。'
      : '下書きは off です。/draft on で有効にします。'
    const keep = (await isKeepOn($))
      ? 'keep は on です。送信時に、下書きを回答にするか選べます。'
      : 'keep は off です。Enter では常に本物の回答を作ります。'

    const time = (await isTimeOn($))
      ? 'time は on です。送信ごとに入力の時間を記録します。本文は保存しません。'
      : 'time は off です。入力の時間は記録しません。'

    return { text: `${preview}\n${keep}\n${time}` }
  })

  on('prompt.edit', async ($, e, next) => {
    const box = await next(e)
    // A failure to record leaves the typing alone.
    await note($, s, box.text).catch(() => {})
    if (await read($, isEnabled)) {
      if (box.text === '') {
        s.latest = ''
        await update($, chars, () => 0)
        await leave($, s)
      } else {
        await follow($, s, box.text)
      }
    }

    return box
  })

  on('prompt.change', async ($, e, next) => {
    await note($, s, e.text).catch(() => {})
    if (await read($, isEnabled)) {
      if (e.origin.kind === 'clear' && e.text === '') {
        // A submit empties the box too, so wait to see whether one follows.
        s.latest = ''
        cancelTimer(s)
        await update($, chars, () => 0)
        const seen = s.submits
        $.clock.after(CLEAR_MS, () => {
          if (s.submits === seen && s.latest === '' && !s.isHeld) {
            void leave($, s)
          }
        })
      } else {
        await follow($, s, e.text)
      }
    }

    return next(e)
  })

  on('prompt.submit', async ($, e, next) => {
    s.chosen = undefined
    // Before anything that may wait for the person, so the time is that of sending.
    if (e.origin.kind === 'composer') {
      await record($, s, e).catch(() => {})
    }
    if (e.origin.kind === 'composer' && !e.command && (await read($, isEnabled))) {
      const sent = e.text.trim()
      const isShown = s.shownFor !== '' && s.shownFor.trim() === sent
      const isComing = s.running?.draft.trim() === sent
      s.submits += 1
      await setCount($, s, 0)
      s.latest = ''
      cancelTimer(s)

      // Only a whole draft of exactly this can stand in for the answer, and not
      // beside a running turn or a picture the draft never saw.
      const draft = await read($, shown)
      if (isShown && !isComing && !e.turnId && !e.attachments?.length && (await isKeepOn($))) {
        // The box empties while the question is up: hold the draft against that.
        s.isHeld = true
        if (draft && (await takesDraft($))) {
          s.chosen = { sent: e.text, answer: `${draft.text}\n\n${NOTE}` }
          await discard($, s)

          return next(e)
        }
      }

      // A draft made from exactly what was sent stays up until the real answer.
      if (isShown || isComing) {
        s.isHeld = true
        if (!isComing) {
          abort(s)
          await update($, status, () => 'idle')
        }
        if (!isShown) {
          // Part of the draft on its way may be up already, and stays.
          await update($, shown, was => (was?.seconds === null ? was : null))
        }
      } else {
        await discard($, s)
        // Nothing was drafted from this: draft it beside the real answer. A
        // turn that is still running would take the draft away as it ends.
        if (!e.turnId && isDraftable(e.text)) {
          s.isHeld = true
          start($, s, make($, s, e.text))
        }
      }
    }

    return next(e)
  })

  on('turn.start', async ($, e, next) => {
    if (!e.agentId && s.chosen && e.text === s.chosen.sent) {
      s.chosen.turnId = e.turnId
    }

    return next(e)
  })

  // The chosen draft is the turn's response: no request is made for it.
  on('turn.step', async function* ($, e, next) {
    const chosen = s.chosen
    if (e.agentId || e.index !== 0 || chosen?.turnId !== e.turnId) {
      return yield* next(e)
    }
    s.chosen = undefined
    yield { kind: 'text', index: 0, text: chosen.answer }

    return {
      turnId: e.turnId,
      index: e.index,
      answer: chosen.answer,
      toolUses: [],
      stopReason: 'end_turn',
      usage: null,
    }
  })

  on('turn.complete', async ($, e, next) => {
    if (!e.agentId && s.isHeld) {
      await discard($, s)
    }

    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey || !(await read($, isEnabled))) {
      return next(e)
    }

    const draft = await read($, shown)
    const state = await read($, status)
    const room = Math.max(1, Math.min(MAX_LINES, e.props.maxRows - 1))
    const lines = (draft?.text.split('\n') ?? [])
      .filter(line => line.trim() !== '')
      .slice(0, room)
    const made =
      draft?.seconds != null && state === 'idle'
        ? `・${draft.seconds.toFixed(1)} 秒で生成（実際の回答とは違うことがあります）`
        : ''

    const { Box, Text } = $.ui.resolve(e)

    return (
      <Box flexDirection="column">
        <Text dimColor>
          下書き {await read($, used)}/{MAX_PER_PROMPT}（入力 {await read($, chars)} 文字）
          {LABELS[state]}
          {made}
        </Text>
        {lines.map(line => (
          <Text>{line}</Text>
        ))}
      </Box>
    )
  })
}
