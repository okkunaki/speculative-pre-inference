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
