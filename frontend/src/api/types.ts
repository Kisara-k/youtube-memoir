import type { HexColor } from '../lib/colors'

export type AccountColor = number | HexColor
export type Platform = 'all' | 'youtube' | 'music'

export interface Filters {
  /** Selected account ids; empty means every account (unless `none`). */
  accounts: number[]
  /** Every account deselected: nothing matches. */
  none: boolean
  start: string | null
  end: string | null
  platform: Platform
  ads: boolean
}

export interface Account {
  id: number
  label: string
  channel_id: string | null
  channel_title: string | null
  imports: number
  watches: number
  searches: number
  first_day: string | null
  last_day: string | null
}

export type Archived = Partial<Record<'main' | 'frame1' | 'frame2' | 'frame3' | 'avatar' | 'banner', string>>

export interface VideoRow {
  video_id: string
  watches: number
  first_s: number
  last_s: number
  accounts: number
  /** Watched on YouTube Music at least once (a property of the video, not of these views). */
  music: boolean
  title: string | null
  channel_id: string | null
  channel_name: string | null
  availability: string
  title_changed: boolean
  duration_s: number | null
  per_account: Record<string, number>
  per_year: Record<string, number>
  archived?: Archived
}

export interface ChannelRow {
  channel_id: string
  watches: number
  videos: number
  first_s: number
  last_s: number
  accounts: number
  name: string | null
  handle: string | null
  avatar_url: string | null
  availability: string
  name_changed: boolean
  archived?: Archived
}

export interface SearchRow {
  term: string
  count: number
  first_s: number
  last_s: number
  accounts: number
  account_ids: number[]
}

export interface Page<T> {
  total: number
  page: number
  page_size: number
  rows: T[]
}

export interface Overview {
  totals: {
    watches: number
    videos: number
    channels: number
    active_days: number
    first_day: string | null
    last_day: string | null
    music_watches: number
    searches: number
    terms: number
    rewatched_videos: number
  }
  per_account: { account_id: number; label: string; watches: number; searches: number; videos: number; first_day: string; last_day: string }[]
}

export interface SeriesPoint {
  period: string
  account_id: number
  count: number
}

export interface HeatCell {
  weekday: number
  hour: number
  count: number
}

export interface Version<T = Record<string, unknown>> {
  payload: T
  first_seen: number
  last_confirmed: number
  source: string
}

export interface ImageVersion {
  slot: string
  variant: string
  format: string
  width: number | null
  height: number | null
  sha256: string
  first_seen: number
  last_confirmed: number
  size: number
  state: string | null
}

export interface VideoDetail {
  video_id: string
  summary: VideoRow | null
  watches: { account_id: number; time_s: number; time_ms: number | null; multiplicity: number; platform: string; title: string | null; is_ad: number }[]
  takeout_titles: { title: string; channel_id: string | null; channel_name: string | null; first_seen: number; last_seen: number }[]
  pinned: boolean
  catalog: {
    entity: { first_seen: number; last_fetched: number | null; availability: string } | null
    current: Record<string, unknown> | null
    versions: Record<string, Version[]>
  }
  images: ImageVersion[]
  archived: Archived
}

export interface ChannelDetail {
  channel_id: string
  summary: ChannelRow | null
  videos: VideoRow[]
  timeline: SeriesPoint[]
  takeout_names: { name: string; first_seen: number; last_seen: number }[]
  pinned: boolean
  catalog: VideoDetail['catalog']
  images: ImageVersion[]
  archived: Archived
}

export interface ImportInfo {
  id: number
  account_id: number
  account_label: string
  source_name: string
  export_time: number
  imported_at: number
  channel_id: string | null
  parser_version: number
  summary: { files: { kind: string; format: string; records: number }[]; counts: Record<string, number> }
  coverage: { kind: string; min_s: number; max_s: number; records: number }[]
}

export interface Staged {
  id: string
  name: string
  suggested_label: string
  channel_id: string | null
  channel_title: string | null
  has_history: boolean
  files: { kind: string; format: string; records: number }[]
  duplicate_of: number | null
  matched_account: { id: number; label: string } | null
  overlap: { account_id: number; label: string; share: number }[]
}

export interface NearPair {
  account_id: number
  account_label: string
  kind: string
  item_key: string
  title: string | null
  time_a: number
  time_b: number
  distance: number
  status: 'auto' | 'pending' | 'merged' | 'kept' | 'stale'
}

export interface Job {
  id: number
  kind: string
  params: Record<string, unknown>
  state: 'queued' | 'running' | 'done' | 'failed' | 'cancelled' | 'stopped'
  created_at: number
  started_at: number | null
  finished_at: number | null
  done: number
  total: number
  message: string | null
  result: Record<string, unknown> | null
  progress: JobProgress | null
}

export interface JobPhase {
  key: string
  label: string
  done: number
  total: number
  started_at: number
}

export interface JobProgress {
  phases: JobPhase[]
  counts: Record<string, number>
  current: string | null
  note: string | null
}

export interface Status {
  library: string
  timezone: string
  api_key: string | null
  quota_used: number
  daily_quota: number
  bounds: { first: string | null; last: string | null }
  accounts: number
  pending_pairs: number
  media: { blobs: number; bytes: number; videos?: number; channels?: number }
}

export interface Settings {
  display_timezone: string | null
  effective_timezone: string
  near_auto_seconds: number
  near_review_seconds: number
  refresh_days: number
  daily_quota: number
  extra_tz_offsets: Record<string, number>
  account_order: number[]
  account_colors: Record<string, AccountColor>
  api_key: string | null
}

export type RuleNode =
  | { op: 'any' | 'all'; items: RuleNode[] }
  | { op: 'not'; item: RuleNode }
  | { type: string; [key: string]: unknown }

export type DownloadKind = 'details' | 'images'
export type Scope = 'new' | 'stale' | 'all' | 'unavailable'

export interface Selection {
  videos: RuleNode
  channels: RuleNode
  scope: Scope
  days: number
  workers: number
}

export interface DownloadState {
  selection: Selection
  defaults: Selection
}

export interface DownloadPlan {
  kind: DownloadKind
  selected: { videos: number; channels: number }
  due: { videos: number; channels: number }
  estimated_seconds: number
  // details
  units?: number
  quota?: { used: number; limit: number; left: number }
  api_key?: string | null
  // images
  new?: { videos: number; channels: number }
  channels_without_details?: number
  estimated_bytes?: number
}
