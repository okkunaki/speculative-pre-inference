import type { SessionMessage } from 'claude-code'

export const MAX_EXCERPT = 20_000
export const MAX_TOOL_RESULT = 2_000
export const MAX_TOOL_INPUT = 200

export const excerpt = (_rows: readonly SessionMessage[]): string => 'not implemented'
