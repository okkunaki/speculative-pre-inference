import type { Register, SessionMessage } from 'claude-code'

import { ask } from './ask'
import { rows, questions } from './data'
import { excerpt } from './excerpt'
import { visible } from './stream'

const REPS = 2

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'measure', description: 'time draft calls: <output file> [dry]' })

    return next(e)
  })

  on('command.run', { command: 'measure' }, async ($, e) => {
    const [out, mode] = e.args.trim().split(/\s+/)
    if (!out) {
      return { text: 'usage: /measure <output file> [dry]' }
    }
    const large = excerpt(rows as unknown as SessionMessage[])
    const sizes: [string, string][] = [['small', large.slice(-1400)], ['large', large]]
    const names = Object.keys(questions)
    if (mode === 'dry') {
      return { text: `dry: ${sizes.map(([n, p]) => n + '=' + p.length).join(' ')} questions=${names.length}` }
    }

    const results: unknown[] = []
    for (let rep = 1; rep <= REPS; rep++) {
      for (const [i, name] of names.entries()) {
        for (const [size, past] of (i + rep) % 2 ? sizes : [...sizes].reverse()) {
          const startedAt = await $.clock.now()
          let first: number | null = null
          let shown: number | null = null
          let pieces = 0
          let soFar = ''
          const reply = $.model.stream({ model: 'haiku', prompt: ask(questions[name]!, past), effort: 'low' })
          for await (const piece of reply) {
            pieces += 1
            first ??= (await $.clock.now()) - startedAt
            soFar += piece.text
            if (visible(soFar)) {
              shown ??= (await $.clock.now()) - startedAt
            }
          }
          const result = await reply.result
          const total = (await $.clock.now()) - startedAt
          results.push({ rep, name, size, chars: past.length, first, shown, total, pieces, result })
          await $.fs.write(out, JSON.stringify(results, null, 2))
        }
      }
    }

    return { text: `measured ${results.length}` }
  })
}
