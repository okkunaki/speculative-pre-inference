import { mock } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { On, SessionMessage } from 'claude-code'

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
// `read` may answer a `store.get` in the store's place, or make it fail.
export const engine = (
  on: On,
  stored: Record<string, unknown> = {},
  read?: (key: string) => { value: unknown } | undefined,
) => {
  const clock = mock.clock(on)
  if (read) {
    const kept = { ...stored }
    on('store.get', (_, e) => read(e.key) ?? { value: kept[e.key] })
    on('store.set', (_, e) => {
      kept[e.key] = e.value
      return { value: undefined }
    })
  } else {
    mock.store(on, stored)
  }
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('turn.step', async function* (_, e) {
    return {
      turnId: e.turnId,
      index: e.index,
      answer: '本物の回答',
      toolUses: [],
      stopReason: 'end_turn' as const,
      usage: null,
    }
  })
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

type Reply = { text?: string; isError?: boolean }

// Stands in for the model and for the conversation it is told about. `delay`
// and `rowsDelay` are on the mocked clock.
export const model = (
  on: On,
  clock: ReturnType<typeof engine>,
  {
    delay = 0,
    reply = (_: number): Reply => ({}),
    rows = [] as SessionMessage[],
    rowsDelay = 0,
  } = {},
) => {
  const calls: {
    model: string
    prompt: string
    effort?: string
    signal: AbortSignal
  }[] = []
  on('session.messages', async () => {
    if (rowsDelay > 0) {
      await clock.sleep(rowsDelay)
    }

    return { value: [...rows] }
  })
  on('model.complete', async (_, e, next) => {
    const n = calls.push({
      model: e.model,
      prompt: String(e.prompt),
      effort: e.effort,
      signal: next.signal,
    })
    if (delay > 0) {
      await clock.sleep(delay)
    }
    const { text = `回答${n}`, isError } = reply(n)
    if (isError) {
      return { value: { isAnswered: false, reason: 'api-error' } }
    }

    return {
      value: {
        isAnswered: true,
        text,
        usage: {
          input_tokens: 10,
          output_tokens: 20,
          cache_read_input_tokens: 0,
          cache_creation_input_tokens: 0,
        },
      },
    }
  })

  return calls
}

// Stands in for the person at the dialog; `choose` undefined dismisses it.
export const asks = (on: On, choose?: string) => {
  const asked: { question: string; labels: string[] }[] = []
  on('tool.call', { tool: 'AskUserQuestion' }, (_, e: any) => {
    const questions = e.questions ?? e.input.questions
    const [{ question, options }] = questions
    asked.push({ question, labels: options.map((o: { label: string }) => o.label) })

    return choose === undefined
      ? { deny: 'dismissed' }
      : { result: { questions, answers: { [question]: choose } } }
  })

  return asked
}

export const turnStarts = ($: Engine, text: string, turnId = 't1') =>
  $.turn.start({ text, turnId })

export const step = async ($: Engine, turnId = 't1', index = 0, agentId?: string) => {
  const stream = $.turn.step({ turnId, index, agentId, model: 'sonnet', messageCount: 1 })
  let shown = ''
  let item = await stream.next()
  while (!item.done) {
    if (item.value.kind === 'text') {
      shown += item.value.text
    }
    item = await stream.next()
  }

  return { shown, answer: item.value.answer }
}
