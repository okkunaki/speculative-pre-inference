export type Shown = { text: string; seconds: number }

export type Status =
  | 'idle'
  | 'running'
  | 'skipped'
  | 'unforkable'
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
