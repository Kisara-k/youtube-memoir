/**
 * Calendar-aligned x-axis labels for period charts.
 *
 * Instead of labelling every n-th column (which lands on different months from one chart to the
 * next), each scheme keeps the same calendar positions every year: every month, every second
 * month, quarters, January and July, January only, then January of every 2nd, 5th, 10th ... year.
 * The densest scheme whose labels fit without overlapping is used.
 */

export type PeriodGranularity = 'day' | 'week' | 'month' | 'year'

export interface AxisTick {
  index: number
  label: string
}

interface Parts { y: number; m: number; d: number; w: number }

interface Scheme {
  keep: (p: Parts) => boolean
  label: (p: Parts) => string
}

const YEAR_STEPS = [1, 2, 5, 10, 20, 50, 100]
const CHAR_WIDTH = 6.4    // 11 px axis text, tabular figures
const LABEL_GAP = 14

/** Week of the year as SQLite's strftime('%W') counts it: weeks start on Monday, days before the
 * first Monday are week 00. */
export function sqliteWeek(date: Date): number {
  const yday = Math.round((Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate())
    - Date.UTC(date.getUTCFullYear(), 0, 1)) / 86400000)
  return Math.floor((yday + 7 - ((date.getUTCDay() + 6) % 7)) / 7)
}

/** First and last week number of a year in SQLite's %W numbering. */
export function weekRange(year: number): [number, number] {
  return [sqliteWeek(new Date(Date.UTC(year, 0, 1))), sqliteWeek(new Date(Date.UTC(year, 11, 31)))]
}

function parse(period: string, g: PeriodGranularity): Parts {
  if (g === 'week') {
    const [y, w] = period.split('-W').map(Number)
    return { y, m: 0, d: 0, w }
  }
  const [y, m = 1, d = 1] = period.split('-').map(Number)
  return { y, m, d, w: 0 }
}

const monthName = (m: number) =>
  new Date(Date.UTC(2000, m - 1, 1)).toLocaleDateString('en-GB', { month: 'short', timeZone: 'UTC' })

const yearSchemes = (anchor: (p: Parts) => boolean): Scheme[] =>
  YEAR_STEPS.map((n) => ({ keep: (p) => anchor(p) && p.y % n === 0, label: (p) => String(p.y) }))

const monthSchemes = (onFirstDay: (p: Parts) => boolean): Scheme[] => [
  ...[1, 2, 3, 6].map((s): Scheme => ({
    keep: (p) => onFirstDay(p) && (p.m - 1) % s === 0,
    label: (p) => `${monthName(p.m)} ${p.y}`,
  })),
  ...yearSchemes((p) => onFirstDay(p) && p.m === 1),
]

function schemes(g: PeriodGranularity): Scheme[] {
  if (g === 'year') return yearSchemes(() => true)
  if (g === 'month') return monthSchemes(() => true)
  if (g === 'week') {
    return [
      ...[1, 2, 4, 13].map((s): Scheme => ({
        keep: (p) => (p.w - weekRange(p.y)[0]) % s === 0,
        label: (p) => `${p.y}, week ${String(p.w).padStart(2, '0')}`,
      })),
      ...yearSchemes((p) => p.w === weekRange(p.y)[0]),
    ]
  }
  const dayLabel = (p: Parts) => `${p.d} ${monthName(p.m)} ${p.y}`
  return [
    { keep: () => true, label: dayLabel },
    { keep: (p) => [1, 8, 15, 22].includes(p.d), label: dayLabel },
    { keep: (p) => p.d === 1 || p.d === 15, label: dayLabel },
    ...monthSchemes((p) => p.d === 1),
  ]
}

export function labelWidth(label: string): number {
  return label.length * CHAR_WIDTH
}

/** Ticks for `periods` laid out in columns `band` pixels wide. */
export function axisTicks(periods: string[], g: PeriodGranularity, band: number): AxisTick[] {
  if (!periods.length) return []
  const parts = periods.map((p) => parse(p, g))
  let fallback: AxisTick[] | null = null
  for (const scheme of schemes(g)) {
    const ticks: AxisTick[] = []
    parts.forEach((p, index) => { if (scheme.keep(p)) ticks.push({ index, label: scheme.label(p) }) })
    if (!ticks.length) continue
    fallback = ticks
    const widest = Math.max(...ticks.map((t) => labelWidth(t.label)))
    let closest = Infinity
    for (let i = 1; i < ticks.length; i++) closest = Math.min(closest, (ticks[i].index - ticks[i - 1].index) * band)
    if (closest >= widest + LABEL_GAP) return ticks
  }
  // Nothing fits (or the range holds no anchor of any scheme): show the sparsest found, else the start.
  return fallback ? fallback.slice(0, 1) : [{ index: 0, label: schemes(g)[0].label(parts[0]) }]
}
