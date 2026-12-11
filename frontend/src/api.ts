// Small typed client for the BFF (the dev server forwards /api to it).

export interface Brand {
  slug: string
  name: string
  niche: string
  tone: string
  preset: string
  format: string
  duration: number
  default_style: string
  styles: string[]
}

export interface Preset {
  name: string
  description: string
}

export interface ImageStyle {
  lora_weight: number
  character: string
  others: string
  style: string
  negative: string
}

/** The full brand config (every parameter), edited on the settings screen. */
export interface BrandConfig {
  slug: string
  name: string
  niche: string
  language: string
  tone: string
  format: 'short' | 'long'
  duration: number
  preset: 'facts' | 'story'
  voice: {
    engine: 'kokoro' | 'chatterbox'
    voice: string
    speed: number
    voice_ref: string | null
    exaggeration: number
    cfg_weight: number
    scene_emotions: boolean
  }
  images: {
    checkpoint: string
    lora: string | null
    default_style: string
    styles: Record<string, ImageStyle>
    steps: number
    cfg: number
    sampler: string
    scheduler: string
  }
  look: {
    motions: string[]
    transitions: string[]
    transition_seconds: number
    caption_font_size: number
    caption_max_words: number
  }
  pipeline: { research: boolean; fact_check: boolean }
  min_quality_score: number
  review_criteria: string[]
  review_model: string | null
  script_structures: string[]
  script_mode: 'facts' | 'story'
  topic_criteria: string[]
}

export interface Topic {
  id: number
  title: string
  angle: string
  score: number
  scores: Record<string, number>
}

export type JobStatus = 'queued' | 'running' | 'waiting' | 'failed' | 'done'

/** What every step-by-step item has (a video job, a ClipForge source). */
export interface PipelineItem {
  id: number
  stage: string
  status: JobStatus
  flags: Record<string, string[]>
  progress: string[] // live lines of the running stage
  error: string
  created_at: string
}

export interface StageInfo {
  name: string
  gate: boolean
}

export interface Job extends PipelineItem {
  brand: string
  topic: string
  style: string
  action: { type: string; scene?: number } | null // a queued change at the gate (one image / voice line)
}

/** ClipForge: a long video that clips are cut from. */
export interface Source extends PipelineItem {
  url: string
  file: string
  title: string
  channel: string
  duration: number // seconds
}

export interface Moment {
  id: number
  start: number // seconds in the source video
  end: number
  title: string
  reason: string
  scores: Record<string, number> // 1-10: hook, payoff, standalone
  signal: number // 0-1, how unusual loudness / action / replays / chat were
  score: number // final, 0-1
  text: string
  picked: boolean
}

export interface SourcePage {
  source: Source
  stages: StageInfo[]
  video: string | null
  moments: Moment[] // best first
  clips: Clip[] // made from the picked moments once the source is approved
}

export type Voices = 'remove' | 'quiet' | 'keep'

/** How a clip turns the wide video vertical, from `at` until the next frame. */
export interface Frame {
  at: number // seconds in the source video
  mode: 'crop' | 'fit' // a 9:16 part, or the whole picture on a blurred copy
  x: number // 0 = left edge, 1 = right edge
  y: number // 0 = top, 1 = bottom (moves only when zoomed in)
  zoom: number // 1 to 3
  glide: boolean // pan smoothly from the frame before
}

/** A part cut out of the middle of a clip (seconds in the source video); the parts around it are joined. */
export interface Removal {
  start: number
  end: number
}

/** ClipForge: one Short cut from a source's moment. */
export interface Clip extends PipelineItem {
  source_id: number
  moment_id: number
  title: string
  category: string // funny / interesting / horrible / weird
  start: number // seconds in the source video
  end: number
  voices: Voices
  game_volume: number
  commentary_lines: number // spoken lines in the commentary (5 to 15; the intro counts)
  frames: Frame[] // in time order; none = centre crop
  removals: Removal[] // in time order
  action: { type: string; line?: number } | null // a queued change at the gate
}

/** ClipForge: who talks over every Short (one for all videos). */
export interface Commentator {
  name: string
  engine: 'kokoro' | 'chatterbox'
  voice: string // kokoro preset voice
  voice_ref: string | null // chatterbox: a sample to clone (null = its own voice)
  speed: number // kokoro
  exaggeration: number // chatterbox: emotion, 0.25-1
  cfg_weight: number // chatterbox: pace, lower = faster
  persona: string // how the lines are written
}

export interface CommentatorPage {
  commentator: Commentator
  sample: string | null // the uploaded sample, to listen to
  kokoro_voices: string[]
}

export interface CommentaryLine {
  at: number // seconds from the clip's start
  text: string
  emotion: string // calm / serious / tense / excited / hyped / shocked / amused / disgusted
  seconds: number
  intro: boolean
  audio: string | null
}

export interface ClipPage {
  clip: Clip
  stages: StageInfo[]
  source: { id: number; title: string; duration: number }
  what_happens: string
  source_video: string | null // the whole source video, to pick where the cut starts and ends
  preview: string | null // the cut, vertical, original sound
  wide: string | null // the cut as it is (wide, silent): the frame editor draws on it
  audio: string | null // the mix the commentary goes on
  lines: CommentaryLine[]
  video: string | null // the final Short
}

export interface Finding {
  text: string
  sources: number[]
}

export interface ResearchResult {
  research: {
    core_fact: Finding
    established: Finding[]
    debated: Finding[]
    surprising_details: Finding[]
    misconceptions: { myth: string; truth: string; sources: number[] }[]
  }
  urls: string[]
}

export interface ScriptReview {
  status: string
  review_scores: Record<string, number>
  review_average: number
  weaknesses: { criterion: string; quote: string; problem: string }[]
  removed_sentences: string[]
  versions?: { structure: string; score: number; text: string; best: boolean }[]
}

export interface Scene {
  narration: string
  image_prompt: string
  image: string | null
  audio: string | null
  seconds: number | null
  style: string // this scene's image style
  check: { ok: boolean; reason: string } | null // vision check, when run
  outdated: boolean // the prompt or style changed after the image was drawn
}

/** Everything the job screen shows, in one call. */
export interface JobPage {
  job: Job
  format: 'short' | 'long'
  styles: string[] // the brand's image styles
  stages: StageInfo[]
  research: ResearchResult | null
  script: { text: string; review: ScriptReview | null } | null
  scenes: Scene[]
  thumbnail: { plan: { text: string; text_options: string[] }; image: string | null } | null
  metadata: {
    youtube_title: string
    youtube_description: string
    tags: string[]
    hashtags: string[]
  } | null
  video: string | null
}

export type BrandOptions = Record<
  | 'review_criteria'
  | 'motions'
  | 'transitions'
  | 'engines'
  | 'formats'
  | 'script_modes'
  | 'kokoro_voices',
  string[]
>

interface ValidationError {
  loc: (string | number)[]
  msg: string
}

/** Readable message from an API error body (validation errors name the field). */
function errorMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return (detail as ValidationError[])
      .map((d) => `${d.loc.slice(1).join(' › ')}: ${d.msg.replace(/^Value error, /, '')}`)
      .join('\n')
  }
  return fallback
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(errorMessage(body.detail, `${res.status} ${res.statusText}`))
  }
  // 204 No Content (saves) has an empty body: nothing to parse
  const text = await res.text()
  return (text ? JSON.parse(text) : undefined) as T
}

const send = (method: string, body?: unknown) => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
})

export const api = {
  get: <T>(path: string) => request<T>(path),
  /** multipart upload (field "file"); no JSON content type so the browser sets the boundary */
  upload: <T>(path: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<T>(path, { method: 'POST', body: form, headers: {} })
  },
  post: <T>(path: string, body?: unknown) => request<T>(path, send('POST', body)),
  put: <T>(path: string, body: unknown) => request<T>(path, send('PUT', body)),
  delete: (path: string) => request<void>(path, send('DELETE')),
}
