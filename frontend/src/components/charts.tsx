import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { HeatCell, SeriesPoint } from '../api/types'
import { axisTicks, labelWidth, weekRange } from '../lib/axisTicks'
import { fmtCompact, fmtNumber } from '../lib/format'
import { useAccounts } from '../state/queries'
import { ToggleBar } from '../theme-kit/ui/ToggleBar'
import { useAppearance } from '../theme-kit/ui/useAppearance'

export type Granularity = 'day' | 'week' | 'month' | 'year'

export function GranularityToggle(props: { value: Granularity; onChange: (value: Granularity) => void }) {
  return <ToggleBar aria-label="Granularity" {...props}
    options={[{ value: 'day', label: 'Day' }, { value: 'week', label: 'Week' }, { value: 'month', label: 'Month' }, { value: 'year', label: 'Year' }]} />
}

/** Width of an element, tracked with a ResizeObserver. Pass the returned callback as `ref`. */
function useWidth(): [number, (el: HTMLDivElement | null) => void] {
  const [width, setWidth] = useState(800)
  const [el, setEl] = useState<HTMLDivElement | null>(null)
  useLayoutEffect(() => {
    if (!el) return
    const ro = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [el])
  return [width, setEl]
}

function ChartTooltip({ id, width, barLeft, barRight, children }: {
  id: string; width: number; barLeft: number; barRight: number; children: ReactNode
}) {
  const ref = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const element = ref.current!
    const gap = 8
    element.style.maxWidth = `${width}px`
    const naturalWidth = element.offsetWidth
    const leftRoom = Math.max(0, barLeft - gap)
    const rightRoom = Math.max(0, width - barRight - gap)
    const placeRight = naturalWidth <= rightRoom || (naturalWidth > leftRoom && rightRoom >= leftRoom)
    element.style.maxWidth = `${placeRight ? rightRoom : leftRoom}px`
    element.style.left = `${placeRight ? barRight + gap : leftRoom - element.offsetWidth}px`
  }, [width, barLeft, barRight, children])

  return <div id={id} role="tooltip" ref={ref} className="tooltip chart-tooltip">{children}</div>
}

/** Every period between the first and last present one, so gaps show as empty columns. */
function fillPeriods(present: string[], g: Granularity): string[] {
  if (!present.length) return []
  const sorted = [...present].sort()
  const first = sorted[0]
  const last = sorted[sorted.length - 1]
  if (g === 'year') {
    const out = []
    for (let y = Number(first); y <= Number(last); y++) out.push(String(y))
    return out
  }
  if (g === 'month') {
    const out = []
    let [y, m] = first.split('-').map(Number)
    const [ly, lm] = last.split('-').map(Number)
    while (y < ly || (y === ly && m <= lm)) {
      out.push(`${y}-${String(m).padStart(2, '0')}`)
      m++
      if (m > 12) { m = 1; y++ }
    }
    return out
  }
  if (g === 'day') {
    const out = []
    const d = new Date(`${first}T00:00:00Z`)
    const end = new Date(`${last}T00:00:00Z`)
    while (d <= end && out.length < 20000) {
      out.push(d.toISOString().slice(0, 10))
      d.setUTCDate(d.getUTCDate() + 1)
    }
    return out
  }
  if (g === 'week') {
    const out = []
    const [fy, fw] = first.split('-W').map(Number)
    const [ly, lw] = last.split('-W').map(Number)
    for (let y = fy; y <= ly; y++) {
      const [w0, w1] = weekRange(y)
      for (let w = y === fy ? fw : w0; w <= (y === ly ? lw : w1); w++) out.push(`${y}-W${String(w).padStart(2, '0')}`)
    }
    return out
  }
  return Array.from(new Set(sorted))
}

function niceTicks(max: number, count = 4): number[] {
  if (max <= 0) return [0]
  const raw = max / count
  const pow = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((s) => s * pow).find((s) => s >= raw) ?? raw
  const ticks = []
  for (let v = 0; v <= max + step * 0.001; v += step) ticks.push(Math.round(v))
  if (ticks[ticks.length - 1] < max) ticks.push(Math.round(ticks[ticks.length - 1] + step))
  return ticks
}

function periodLabel(p: string, g: Granularity): string {
  if (g === 'month') {
    const [y, m] = p.split('-').map(Number)
    return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' })
  }
  if (g === 'day') {
    return new Date(`${p}T00:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
  }
  if (g === 'week') return p.replace('-W', ', week ')
  return p
}

/**
 * Stacked columns of activity per period, one segment per account (2 px surface gap between).
 * Loading (no data yet) and empty states keep the chart's full size, legend row included, so the
 * card never changes height while data loads or filters change.
 */
export function ActivityChart({ data, granularity, height = 240, unit = 'watches' }: {
  data: SeriesPoint[] | undefined; granularity: Granularity; height?: number; unit?: string
}) {
  const { colorFor, labelFor, accounts } = useAccounts()
  const [width, setWrap] = useWidth()
  // The axis text grows with the Text size setting; the room left for it does too.
  const textScale = (useAppearance().state?.settings.text_size ?? 100) / 100
  const tooltipId = useId()
  const [hover, setHover] = useState<number | null>(null)
  const dismissedPeriod = useRef<number | null>(null)
  useEffect(() => {
    if (hover === null) return
    const dismiss = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      dismissedPeriod.current = hover
      setHover(null)
    }
    document.addEventListener('keydown', dismiss)
    return () => document.removeEventListener('keydown', dismiss)
  }, [hover])
  const { periods, byPeriod, accountIds, max } = useMemo(() => {
    const rows = data ?? []
    const periods = fillPeriods(rows.map((d) => d.period), granularity)
    const byPeriod = new Map<string, Map<number, number>>()
    for (const d of rows) {
      if (!byPeriod.has(d.period)) byPeriod.set(d.period, new Map())
      byPeriod.get(d.period)!.set(d.account_id, d.count)
    }
    // Accounts come in the chosen display order; unknown ids go last.
    const order = new Map(accounts.map((a, i) => [a.id, i]))
    const pos = (id: number) => order.get(id) ?? accounts.length + id
    const accountIds = Array.from(new Set(rows.map((d) => d.account_id))).sort((a, b) => pos(a) - pos(b))
    let max = 0
    for (const m of byPeriod.values()) max = Math.max(max, [...m.values()].reduce((s, n) => s + n, 0))
    return { periods, byPeriod, accountIds, max }
  }, [data, granularity, accounts])

  if (!data) {
    return (
      <div className="chart" aria-busy="true">
        <div className="skeleton" style={{ height }} />
        <div className="legend chart-legend" />
      </div>
    )
  }
  if (!periods.length) {
    return (
      <div className="chart" ref={setWrap}>
        <div className="chart-empty" style={{ height }}>No activity in this selection</div>
        <div className="legend chart-legend" />
      </div>
    )
  }

  const W = Math.max(320, width)
  const padL = Math.round(44 * textScale)
  const padB = Math.round(22 * textScale)
  const plotW = W - padL
  const plotH = height - padB
  const ticks = niceTicks(max)
  const top = ticks[ticks.length - 1] || 1
  const band = plotW / periods.length
  const barW = Math.max(1, Math.min(24, band * 0.7))
  const y = (v: number) => plotH - (v / top) * plotH
  // Calendar-aligned labels; one that would run past either edge of the chart is left out.
  const xTicks = axisTicks(periods, granularity, band / textScale)
    .map((t) => ({ ...t, x: padL + band * t.index + band / 2 }))
    .filter((t) => t.x - labelWidth(t.label) * textScale / 2 >= 0 && t.x + labelWidth(t.label) * textScale / 2 <= W)
  const gap = barW >= 6 ? 2 : 0
  // One path per account holds all its segments: the day view has thousands, and an element for each
  // froze the page for over half a second.
  const bars = new Map<number, string[]>(accountIds.map((id) => [id, []]))
  periods.forEach((p, i) => {
    const m = byPeriod.get(p)
    if (!m) return
    let acc = 0
    const x = padL + band * i + (band - barW) / 2
    const segs = accountIds.filter((id) => m.get(id))
    segs.forEach((id, si) => {
      const isTop = si === segs.length - 1
      const v = m.get(id)!
      const top = y(acc + v)
      const h = Math.max(0, y(acc) - top - (isTop ? 0 : gap))
      acc += v
      const r = isTop ? Math.min(4, barW / 2, h) : 0
      bars.get(id)!.push(r > 0
        ? `M${x},${top + h} V${top + r} Q${x},${top} ${x + r},${top} H${x + barW - r} Q${x + barW},${top} ${x + barW},${top + r} V${top + h} Z`
        : `M${x},${top + h} V${top} H${x + barW} V${top + h} Z`)
    })
  })

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (e.pointerType === 'touch') return
    const rect = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - rect.left) / rect.width) * W - padL
    const i = Math.floor(px / band)
    if (dismissedPeriod.current === i) return
    dismissedPeriod.current = null
    setHover(i >= 0 && i < periods.length ? i : null)
  }
  const clearHover = () => {
    dismissedPeriod.current = null
    setHover(null)
  }
  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    event.preventDefault()
    setHover((current) => {
      if (current === null) return event.key === 'ArrowRight' ? 0 : periods.length - 1
      return Math.max(0, Math.min(periods.length - 1, current + (event.key === 'ArrowRight' ? 1 : -1)))
    })
  }
  const hp = hover === null ? null : periods[hover]
  const barLeft = hover === null ? 0 : padL + band * hover + (band - barW) / 2
  const hm = hp ? byPeriod.get(hp) : null
  const htotal = hm ? [...hm.values()].reduce((s, n) => s + n, 0) : 0

  return (
    <div className="chart" ref={setWrap} tabIndex={0} role="group" aria-label={`Activity chart. Use the arrow keys to explore ${unit} by ${granularity}.`}
      aria-describedby={hp ? tooltipId : undefined} onBlur={clearHover} onKeyDown={onKeyDown}>
      <svg viewBox={`0 0 ${W} ${height}`} width={W} height={height} role="img" aria-label={`${unit} per ${granularity}, ${periods.length} periods, peak ${fmtNumber(max)}`}
        onPointerMove={onMove} onPointerLeave={clearHover}>
        <g className="grid">
          {ticks.map((t) => <line key={t} x1={padL} x2={W} y1={y(t)} y2={y(t)} />)}
        </g>
        <g className="axis">
          {ticks.map((t) => <text key={t} x={padL - 8} y={y(t) + 4} textAnchor="end">{fmtCompact(t)}</text>)}
          {xTicks.map((t) => (
            <text key={periods[t.index]} x={t.x} y={height - 4} textAnchor="middle">{t.label}</text>
          ))}
        </g>
        {hp && hover !== null && <rect className="hover-band" x={padL + band * hover} y={0} width={band} height={plotH} />}
        {accountIds.map((id) => <path key={id} d={bars.get(id)!.join('')} fill={colorFor(id)} />)}
        <line x1={padL} x2={W} y1={plotH} y2={plotH} stroke="var(--t-control-border)" strokeWidth={1} />
      </svg>
      {hp && (
        <ChartTooltip id={tooltipId} width={width} barLeft={barLeft * width / W} barRight={(barLeft + barW) * width / W}>
          <div className="tt-title">{periodLabel(hp, granularity)}</div>
          {accountIds.filter((id) => hm?.get(id)).map((id) => (
            <div className="tt-row" key={id}><span><span className="dot" style={{ background: colorFor(id) }} />{labelFor(id)}</span><b className="num">{fmtNumber(hm!.get(id)!)}</b></div>
          ))}
          {accountIds.length > 1 && <div className="tt-row"><span>Total</span><b className="num">{fmtNumber(htotal)}</b></div>}
          {!htotal && <div className="muted">No {unit}</div>}
        </ChartTooltip>
      )}
      <div className="legend chart-legend">
        {accountIds.length > 1 && accountIds.map((id) => <span key={id}><span className="dot" style={{ background: colorFor(id) }} />{labelFor(id)}</span>)}
      </div>
    </div>
  )
}

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/**
 * Weekday by hour pattern on a one-hue sequential ramp. The grid is drawn in every state (loading,
 * empty, data), so its size never changes.
 */
export function Heatmap({ cells, unit = 'watches' }: { cells: HeatCell[] | undefined; unit?: string }) {
  const list = cells ?? []
  const grid = new Map(list.map((c) => [`${c.weekday}-${c.hour}`, c.count]))
  const max = Math.max(1, ...list.map((c) => c.count))
  const step = (n: number) => (n === 0 ? 0 : Math.min(5, 1 + Math.floor((n / max) * 4.999)))
  return (
    <div aria-busy={!cells}>
      <div className={`heat${cells ? '' : ' loading'}`} role="table" aria-label={`${unit} by weekday and hour`}>
        <span />
        {Array.from({ length: 24 }, (_, h) => <span key={h} className="hx">{h % 3 === 0 ? h : ''}</span>)}
        {DAYS.map((d, wd) => (
          <div key={d} style={{ display: 'contents' }} role="row">
            <span className="hl" role="rowheader">{d}</span>
            {Array.from({ length: 24 }, (_, h) => {
              const n = grid.get(`${wd}-${h}`) ?? 0
              const color = `var(--app-seq-${step(n)})`
              return <span key={h} role="cell" className="cell" data-tooltip={`${d} ${String(h).padStart(2, '0')}:00, ${fmtNumber(n)} ${unit}`}
                data-tooltip-color={color} aria-label={`${d} ${h}:00, ${n} ${unit}`} style={{ background: color }} />
            })}
          </div>
        ))}
      </div>
      <div className="legend" style={{ marginTop: 'var(--ui-space-md)', alignItems: 'center' }}>
        <span>Fewer</span>
        {[1, 2, 3, 4, 5].map((s) => <span key={s} style={{ width: 16, height: 10, borderRadius: 'var(--app-chart-cell-radius)', background: `var(--app-seq-${s})` }} />)}
        <span>{!cells ? 'More' : list.length ? `More (peak ${fmtNumber(max)})` : 'More (no activity in this selection)'}</span>
      </div>
    </div>
  )
}
