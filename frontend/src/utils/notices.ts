export function noticeKind(seen: string | null | undefined, current: string): 'welcome' | 'updates' | null {
  if (seen === undefined) return null // Old backend: do not pretend account state is known.
  return seen === current ? null : seen === null ? 'welcome' : 'updates'
}
