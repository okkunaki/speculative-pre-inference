// What of a reply still arriving may go on screen: nothing while it can yet
// turn out to be SKIP.
export const visible = (soFar: string) => {
  const text = soFar.trim()

  return 'SKIP'.startsWith(text) ? '' : text
}
