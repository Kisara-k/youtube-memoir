const tz = () => document.documentElement.dataset.tz || undefined

export function fmtNumber(n: number | null | undefined): string {
  if (n === null || n === undefined) return ''
  return n.toLocaleString('en-US')
}

export function fmtCompact(n: number): string {
  return new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 }).format(n)
}

export function fmtDate(seconds: number | null | undefined): string {
  if (!seconds) return ''
  return new Date(seconds * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: tz() })
}

export function fmtDateTime(seconds: number | null | undefined, ms?: number | null): string {
  if (!seconds) return ''
  const d = new Date(seconds * 1000 + (ms ?? 0))
  const date = d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: tz() })
  const time = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit', timeZone: tz() })
  return `${date}, ${time}`
}

export function fmtDay(day: string | null | undefined): string {
  if (!day) return ''
  const [y, m, d] = day.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
}

export function fmtDuration(s: number | null | undefined): string {
  if (s === null || s === undefined) return ''
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}` : `${m}:${String(sec).padStart(2, '0')}`
}

/** A clip's start as a timestamp (h:mm:ss or m:ss). */
export function clipStart(seconds: number | null | undefined): string {
  return seconds == null ? 'start unknown' : fmtDuration(Math.round(seconds))
}

/** A span of time in words for estimates and elapsed time: "45 s", "12 min", "2 h 5 min". */
export function fmtSpan(s: number): string {
  s = Math.max(0, Math.round(s))
  if (s < 60) return `${s} s`
  const m = Math.round(s / 60)
  if (m < 60) return `${m} min`
  const h = Math.floor(m / 60)
  return m % 60 ? `${h} h ${m % 60} min` : `${h} h`
}

export function fmtBytes(b: number): string {
  if (b < 1024) return `${b} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let v = b / 1024
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v.toFixed(v < 10 ? 1 : 0)} ${units[i]}`
}

export function fmtAgo(seconds: number | null | undefined): string {
  if (!seconds) return 'never'
  const diff = Date.now() / 1000 - seconds
  if (diff < 90) return 'just now'
  if (diff < 3600) return `${Math.round(diff / 60)} min ago`
  if (diff < 86400) return `${Math.round(diff / 3600)} h ago`
  return `${Math.round(diff / 86400)} days ago`
}

export function plural(n: number, word: string, many?: string): string {
  return `${fmtNumber(n)} ${n === 1 ? word : (many ?? word + 's')}`
}

export function seriesColor(accountIndex: number): string {
  return `var(--app-series-${(accountIndex % 8) + 1})`
}

export function blobUrl(sha: string): string {
  return `/api/blobs/${sha}`
}

export function ytThumb(videoId: string, size: 'mqdefault' | 'hqdefault' | 'maxresdefault' | '1' | '2' | '3' = 'mqdefault'): string {
  return `https://i.ytimg.com/vi/${videoId}/${size}.jpg`
}
