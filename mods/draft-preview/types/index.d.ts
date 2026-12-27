export type DraftStatus = 'idle'

declare module 'claude-code' {
  interface PluginState {
    'draft-preview': { isEnabled: boolean; chars: number }
  }
}
