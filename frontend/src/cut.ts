/** A clip's cut on the screen: start..end minus the removed parts, the same rules as the backend
 *  (pipeline/cut.py). The preview plays the kept parts joined, so its time is not the source's time. */
import type { Removal } from '@/api'

export const MIN_REMOVAL = 0.3 // seconds: a shorter removed part is a slip of the mouse
export const MIN_SECONDS = 5 // a Short's shortest length
export const MAX_SECONDS = 180 // YouTube Shorts: up to 3 minutes

type Span = [number, number]

/** The removed parts inside start..end, overlapping ones joined, in time order. */
export function merged(removals: Removal[], start: number, end: number): Span[] {
  const out: Span[] = []
  const spans = removals
    .map((r): Span => [Math.max(start, r.start), Math.min(end, r.end)])
    .filter(([a, b]) => b > a)
    .sort((x, y) => x[0] - y[0])
  for (const [a, b] of spans) {
    const last = out.at(-1)
    if (last && a <= last[1]) last[1] = Math.max(last[1], b)
    else out.push([a, b])
  }
  return out
}

/** The parts that stay, in source seconds. */
export function kept(removed: Span[], start: number, end: number): Span[] {
  const out: Span[] = []
  let at = start
  for (const [a, b] of removed) {
    if (a > at) out.push([at, a])
    at = b
  }
  if (end > at) out.push([at, end])
  return out
}

export const total = (spans: Span[]) => spans.reduce((s, [a, b]) => s + b - a, 0)

/** Source second -> second of the joined video (inside a removed part: where it was cut). */
export function toOutput(keep: Span[], t: number): number {
  let out = 0
  for (const [a, b] of keep) {
    if (t <= a) break
    out += Math.min(t, b) - a
  }
  return out
}

/** Second of the joined video -> source second. */
export function toSource(keep: Span[], t: number): number {
  for (const [a, b] of keep) {
    if (t <= b - a) return a + t
    t -= b - a
  }
  return keep.at(-1)?.[1] ?? 0
}
