import type { SessionMessage } from 'claude-code'

export const MAX_EXCERPT = 20_000
export const MAX_TOOL_RESULT = 2_000
export const MAX_TOOL_INPUT = 200

// Half of a surrogate pair left by a cut is not valid text for the API.
const head = (text: string, length: number) =>
  text.slice(0, length).replace(/[\uD800-\uDBFF]$/, '')

const tail = (text: string, length: number) =>
  text.slice(-length).replace(/^[\uDC00-\uDFFF]/, '')

const entries = (row: SessionMessage) => {
  const said = row.text.trim() === '' ? [] : [`[${row.role}] ${row.text}`]
  const results = row.toolUses
    .filter(use => use.text)
    .map(use => {
      const input = head(JSON.stringify(use.input), MAX_TOOL_INPUT)

      return `[tool ${use.tool} ${input}] ${head(use.text ?? '', MAX_TOOL_RESULT)}`
    })

  // A user row's tool results repeat what the tool uses carry.
  return [...said, ...results]
}

// The newest end of the conversation, oldest first, at most MAX_EXCERPT long.
export const excerpt = (rows: readonly SessionMessage[]): string => {
  const all = rows.flatMap(entries)
  const kept: string[] = []
  let room = MAX_EXCERPT

  for (let i = all.length - 1; i >= 0; i--) {
    const entry = all[i] ?? ''
    const separator = kept.length > 0 ? 1 : 0
    if (entry.length + separator > room) {
      const left = room - separator
      if (left > 0) {
        kept.unshift(tail(entry, left))
      }
      break
    }
    kept.unshift(entry)
    room -= entry.length + separator
  }

  return kept.join('\n')
}
