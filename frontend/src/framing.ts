/** Clip framing on the screen: the same rules as the backend (pipeline/framing.py). */
import type { Frame } from '@/api'

export const GLIDE_SECONDS = 0.6
export const MIN_PART = 0.5 // seconds: the shortest part
export const MAX_ZOOM = 3
export const CENTRE: Frame = { at: 0, mode: 'crop', x: 0.5, y: 0.5, zoom: 1, glide: false }

const round2 = (n: number) => Math.round(n * 100) / 100

/** The clip's frames as parts of the cut: `at` in seconds from its start, the first one at 0
 *  (the frame in effect at the start); frames after the end are left out. */
export function partsOf(frames: Frame[], start: number, end: number): Frame[] {
  const sorted = [...frames].sort((a, b) => a.at - b.at)
  if (!sorted.length) return [{ ...CENTRE }]
  const first = { ...(sorted.filter((f) => f.at <= start).at(-1) ?? sorted[0]!), at: 0, glide: false }
  const rest = sorted.filter((f) => f.at > start && f.at < end).map((f) => ({ ...f, at: round2(f.at - start) }))
  return [first, ...rest]
}

/** Parts back to frames in seconds of the source video. */
export const toFrames = (parts: Frame[], start: number): Frame[] =>
  parts.map((p) => ({ ...p, at: round2(start + p.at) }))

/** Index of the part playing at `t` (seconds from the cut's start). */
export function partAt(parts: Frame[], t: number): number {
  let i = 0
  while (i + 1 < parts.length && parts[i + 1]!.at <= t) i++
  return i
}

/** The framing at `t`, easing in during a glide (only between two crops). */
export function frameAt(parts: Frame[], t: number): Frame {
  const i = partAt(parts, t)
  const now = parts[i]!
  const before = parts[i - 1]
  if (!before || !now.glide || now.mode !== 'crop' || before.mode !== 'crop') return now
  const p = Math.min(1, (t - now.at) / GLIDE_SECONDS)
  const e = p * p * (3 - 2 * p)
  const mix = (k: 'x' | 'y' | 'zoom') => before[k] + (now[k] - before[k]) * e
  return { ...now, x: mix('x'), y: mix('y'), zoom: mix('zoom') }
}

/** The 9:16 part a crop takes, in fractions of the wide picture (`aspect` = its width / height). */
export function box(f: Frame, aspect: number) {
  const width = Math.min(1, 9 / 16 / aspect / f.zoom)
  const height = 1 / f.zoom
  return { left: f.x * (1 - width), top: f.y * (1 - height), width, height }
}
