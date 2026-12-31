export type Change = { at: number; text: string }

export type Timing = {
  chars: number
  totalMs: number
  idleMs: number
  lead50Ms: number
  lead90Ms: number
  lead100Ms: number
  loose90Ms: number
  maxInsert: number
}

export const track = (log: readonly Change[], next: Change): Change[] => {
  const last = log.at(-1)
  if (next.text === (last?.text ?? '')) {
    return [...log]
  }

  // Typing into an emptied box is another prompt.
  return last?.text === '' ? [next] : [...log, next]
}

const headOf = (a: string, b: string) => {
  let n = 0
  while (n < a.length && n < b.length && a[n] === b[n]) {
    n++
  }

  return n
}

// The shared ending, leaving out the first `head` characters of either text.
const tailOf = (a: string, b: string, head: number) => {
  const room = Math.min(a.length, b.length) - head
  let n = 0
  while (n < room && a[a.length - 1 - n] === b[b.length - 1 - n]) {
    n++
  }

  return n
}

export const measure = (
  log: readonly Change[],
  sentAt: number,
): Timing | undefined => {
  // A submit empties the box, and word of that may arrive first.
  const typed = log.at(-1)?.text === '' ? log.slice(0, -1) : log
  const first = typed[0]
  const last = typed.at(-1)
  if (!first || !last) {
    return undefined
  }

  const final = last.text
  const byHead = (text: string) => headOf(text, final)
  const byEnds = (text: string) => {
    const head = headOf(text, final)

    return head + tailOf(text, final, head)
  }
  // Since when the box has held `percent` of the final text without a break.
  const lead = (percent: number, kept: (text: string) => number) => {
    const broken = typed.findLastIndex(
      c => kept(c.text) * 100 < percent * final.length,
    )

    return sentAt - (typed[broken + 1]?.at ?? sentAt)
  }

  return {
    chars: final.length,
    totalMs: sentAt - first.at,
    idleMs: sentAt - last.at,
    lead50Ms: lead(50, byHead),
    lead90Ms: lead(90, byHead),
    lead100Ms: lead(100, byHead),
    loose90Ms: lead(90, byEnds),
    maxInsert: typed.reduce(
      (max, c, i) => Math.max(max, c.text.length - (typed[i - 1]?.text.length ?? 0)),
      0,
    ),
  }
}
