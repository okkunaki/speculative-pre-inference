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
  throw new Error('NotImplementedError')
}

export const measure = (
  log: readonly Change[],
  sentAt: number,
): Timing | undefined => {
  throw new Error('NotImplementedError')
}
