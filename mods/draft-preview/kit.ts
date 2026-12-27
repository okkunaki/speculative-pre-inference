import { mock } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { On } from 'claude-code'

export const BAND = {
  plugin: 'draft-preview',
  component: 'AbovePrompt',
  surface: 'terminal',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 20,
    bodyColumns: 80,
    scroll: { offset: 0, bodyRows: 20 },
    view: {},
  },
} as const

// Stands in for the engine: nothing else sits beneath the mod in a test.
export const engine = (on: On) => {
  const clock = mock.clock(on)
  on('command.register', () => ({ value: { command: 'draft' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('prompt.edit', (_, e) => ({
    text: e.text.slice(0, e.start) + e.inputText + e.text.slice(e.end),
    cursor: e.start + e.inputText.length,
  }))
  on('prompt.change', (_, e) => ({ text: e.text, cursor: e.cursor }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  return clock
}

export const start = ($: Engine) =>
  $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

export const draft = ($: Engine, args: string) =>
  $.command.run({
    command: 'draft',
    args,
    origin: { kind: 'composer' },
    presentation: { isHidden: false },
  })

// Replaces the whole box, which is enough to move from one draft to another.
export const edit = ($: Engine, from: string, to: string) =>
  $.prompt.edit({
    origin: { kind: 'composer' },
    text: from,
    cursor: from.length,
    start: 0,
    end: from.length,
    inputText: to,
  })

export const submit = ($: Engine, text: string) =>
  $.prompt.submit({ text, wait: false, origin: { kind: 'composer' } })

export const submitCommand = ($: Engine, name: string) =>
  $.prompt.submit({
    text: `/${name}`,
    wait: false,
    origin: { kind: 'composer' },
    command: { name, args: '' },
  })

export const submitNotification = ($: Engine) =>
  $.prompt.submit({
    text: 'background task finished',
    wait: false,
    origin: { kind: 'task-notification' },
  })

export const clearBox = ($: Engine) =>
  $.prompt.change({ text: '', cursor: 0, origin: { kind: 'clear' } })

export const turnEnds = ($: Engine, agentId?: string) =>
  $.turn.complete({
    agentId,
    answer: '',
    durationMs: 0,
    isAborted: false,
    turnId: 't1',
    reason: 'answer',
  })

type Reply = {
  text?: string
  cacheWrite?: number
  isUnforkable?: boolean
  isError?: boolean
}

// Stands in for the model. `delay` is on the mocked clock.
export const model = (
  on: On,
  clock: ReturnType<typeof engine>,
  { delay = 0, reply = (_: number): Reply => ({}) } = {},
) => {
  const calls: { prompt: string; effort?: string; signal: AbortSignal }[] = []
  on('model.fork', async (_, e, next) => {
    const n = calls.push({
      prompt: e.prompt,
      effort: e.effort,
      signal: next.signal,
    })
    if (delay > 0) {
      await clock.sleep(delay)
    }
    const { text = `回答${n}`, cacheWrite = 0, isUnforkable, isError } = reply(n)
    if (isError) {
      return { value: { isAnswered: false, reason: 'api-error' } }
    }
    if (isUnforkable) {
      return { value: { isAnswered: false, reason: 'nothing-to-fork' } }
    }

    return {
      value: {
        isAnswered: true,
        text,
        usage: {
          input_tokens: 10,
          output_tokens: 20,
          cache_read_input_tokens: 1000,
          cache_creation_input_tokens: cacheWrite,
        },
      },
    }
  })

  return calls
}
