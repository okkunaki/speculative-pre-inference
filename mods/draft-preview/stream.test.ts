import { expect, test } from 'claude-code/testing'

import { visible } from './hooks/stream'

test('M55 a reply still arriving is shown as far as it has come', () => {
  expect(visible('原因は')).toBe('原因は')
  expect(visible('原因は境界値です。')).toBe('原因は境界値です。')
})

test('M56 nothing is shown while the reply may yet be SKIP', () => {
  for (const soFar of ['', 'S', 'SK', 'SKI', 'SKIP', 'SKIP\n']) {
    expect(visible(soFar)).toBe('')
  }
})

test('M57 a reply that only begins like SKIP is shown', () => {
  expect(visible('SKY の話')).toBe('SKY の話')
  expect(visible('Set the value')).toBe('Set the value')
})

test('M58 blank space around the reply is not shown', () => {
  expect(visible('\n')).toBe('')
  expect(visible('\n回答 ')).toBe('回答')
})
