// `seconds` is null while the reply is still arriving.
export type Shown = { text: string; seconds: number | null }

export type Status =
  | 'idle'
  | 'running'
  | 'skipped'
  | 'failed'
  | 'capped'

declare module 'claude-code' {
  interface PluginState {
    'draft-preview': {
      isEnabled: boolean
      chars: number
      used: number
      shown: Shown | null
      status: Status
    }
  }
}
