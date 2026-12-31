import { expect, test } from 'claude-code/testing'

import { measure, track } from './hooks/timing'
import type { Change } from './hooks/timing'

// Plays `[at, text]` pairs through `track`, as the mod does.
const typed = (...steps: [number, string][]) =>
  steps.reduce<Change[]>((log, [at, text]) => track(log, { at, text }), [])

const GROWING: [number, string][] = [
  [1000, 'abc'],
  [2000, 'abcde'],
  [4000, 'abcdefghi'],
  [8000, 'abcdefghij'],
]

test('N01 no change or only emptiness measures nothing', () => {
  expect(measure([], 1000)).toBeUndefined()
  expect(measure(typed([0, '']), 1000)).toBeUndefined()
})

test('N02 length, total and idle time follow the clock', () => {
  const got = measure(typed(...GROWING), 11000)

  expect(got?.chars).toBe(10)
  expect(got?.totalMs).toBe(10000)
  expect(got?.idleMs).toBe(3000)
})

test('N03 each lead runs from when its share was reached', () => {
  const got = measure(typed(...GROWING), 11000)

  expect(got?.lead50Ms).toBe(9000)
  expect(got?.lead90Ms).toBe(7000)
  expect(got?.lead100Ms).toBe(3000)
})

test('N04 exactly ninety percent counts, less does not', () => {
  expect(measure(typed([0, 'abcdefghi'], [500, 'abcdefghij']), 1000)?.lead90Ms).toBe(1000)
  expect(measure(typed([0, 'abcdefgh'], [500, 'abcdefghi']), 1000)?.lead90Ms).toBe(500)
  expect(measure(typed([0, 'abcd'], [500, 'abcdefghij']), 1000)?.lead50Ms).toBe(500)
})

test('N05 a share lost by deleting counts from when it came back', () => {
  const got = measure(
    typed([0, 'abcdefghij'], [1000, 'abc'], [2000, 'abcdefghij']),
    5000,
  )

  expect(got?.lead50Ms).toBe(3000)
  expect(got?.lead90Ms).toBe(3000)
  expect(got?.lead100Ms).toBe(3000)
})

test('N06 a late fix at the start shortens lead but not loose', () => {
  const body = 'abcdefghijklmnopqrst'
  const got = measure(typed([0, body], [60000, `XY${body}`]), 61000)

  expect(got?.lead90Ms).toBe(1000)
  expect(got?.loose90Ms).toBe(61000)
})

test('N07 head and tail that overlap are not counted twice', () => {
  const got = measure(typed([0, 'aaaaa'], [4000, 'aaaaaaaaaa']), 5000)

  expect(got?.loose90Ms).toBe(1000)
  // Eight of ten, and no ninth from the overlap.
  expect(measure(typed([0, 'aaaaaaaa'], [4000, 'aaaaaaaaaa']), 5000)?.loose90Ms).toBe(1000)
})

test('N08 the same text again leaves the idle time alone', () => {
  const got = measure(typed([0, 'abc'], [1000, 'abc']), 3000)

  expect(got?.idleMs).toBe(3000)
  expect(got?.totalMs).toBe(3000)
})

test('N09 emptiness at the end is left out', () => {
  const got = measure(typed(...GROWING, [10500, '']), 11000)

  expect(got).toEqual(measure(typed(...GROWING), 11000))
  expect(got?.chars).toBe(10)
})

test('N10 typing after emptying starts over', () => {
  const got = measure(
    typed([0, 'first try'], [1000, ''], [5000, 'a'], [6000, 'ab']),
    8000,
  )

  expect(got?.totalMs).toBe(3000)
  expect(got?.maxInsert).toBe(1)
})

test('N11 the largest single growth is kept', () => {
  expect(measure(typed([0, 'pasted words']), 1000)?.maxInsert).toBe(12)
  expect(
    measure(
      typed([0, 'a'], [100, `a${'b'.repeat(30)}`], [200, 'a'], [300, 'ab']),
      1000,
    )?.maxInsert,
  ).toBe(30)
})
