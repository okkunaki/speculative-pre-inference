import { expect, test } from 'claude-code/testing'
import type { SessionMessage, ToolUseSummary } from 'claude-code'

import { excerpt } from './hooks/excerpt'

const user = (text: string): SessionMessage => ({ role: 'user', text, toolUses: [] })

const assistant = (text: string, ...toolUses: ToolUseSummary[]): SessionMessage => ({
  role: 'assistant',
  text,
  toolUses,
})

const use = (text: string | undefined, input: Record<string, unknown> = {}): ToolUseSummary => ({
  tool_use_id: 'u1',
  tool: 'Read',
  input,
  text,
})

test('M40 no rows give an empty excerpt', () => {
  expect(excerpt([])).toBe('')
})

test('M41 the texts come out oldest first, each with who wrote it', () => {
  expect(excerpt([user('質問'), assistant('回答'), user('追質問')])).toBe(
    '[user] 質問\n[assistant] 回答\n[user] 追質問',
  )
})

test('M42 a tool result follows the text of its row', () => {
  const rows = [assistant('読みます', use('retry = 10', { file_path: 'a.ts' }))]

  expect(excerpt(rows)).toBe(
    '[assistant] 読みます\n[tool Read {"file_path":"a.ts"}] retry = 10',
  )
})

test('M43 a tool result is cut to its first 2000 characters', () => {
  const rows = [assistant('', use(`${'a'.repeat(2000)}b`))]

  expect(excerpt(rows)).toBe(`[tool Read {}] ${'a'.repeat(2000)}`)
})

test('M44 a long tool input is cut to 200 characters', () => {
  const input = { command: 'x'.repeat(500) }
  const head = JSON.stringify(input).slice(0, 200)

  expect(excerpt([assistant('', use('ok', input))])).toBe(`[tool Read ${head}] ok`)
})

test('M45 a result carried by both rows is counted once', () => {
  const rows: SessionMessage[] = [
    assistant('', use('中身')),
    {
      role: 'user',
      text: '',
      toolUses: [],
      toolResults: [{ tool_use_id: 'u1', text: '中身', isError: false }],
    },
  ]

  expect(excerpt(rows)).toBe('[tool Read {}] 中身')
})

test('M46 rows and tool uses without text are left out', () => {
  const rows = [user(''), assistant('  \n', use(undefined), use('')), user('質問')]

  expect(excerpt(rows)).toBe('[user] 質問')
})

test('M47 past the limit the oldest go and the one across it keeps its end', () => {
  const rows = [
    user('捨てる'),
    user(`${'x'.repeat(20_000)}END`),
    assistant('新しい回答'),
  ]
  const out = excerpt(rows)

  expect(out.length).toBe(20_000)
  expect(out.endsWith('END\n[assistant] 新しい回答')).toBe(true)
  expect(out.startsWith('xxx')).toBe(true)
  expect(out.includes('捨てる')).toBe(false)
})

test('M48 what fits exactly is kept whole, and nothing older is added', () => {
  const whole = `[user] ${'y'.repeat(20_000 - 7)}`

  expect(excerpt([user('古い'), user('y'.repeat(20_000 - 7))])).toBe(whole)
  expect(excerpt([user('古い'), user('y'.repeat(20_000 - 8))]).length).toBe(19_999)
})

test('M49 a cut never leaves half of a character', () => {
  const head = excerpt([assistant('', use(`${'a'.repeat(1999)}😀`))])
  expect(head).toBe(`[tool Read {}] ${'a'.repeat(1999)}`)

  // The cut at the total limit lands between the two halves of the emoji.
  const tail = excerpt([user(`😀${'b'.repeat(19_999)}`)])
  expect(tail).toBe('b'.repeat(19_999))
})
