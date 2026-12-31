import { AlertTriangle, ArrowDown, ArrowUp, CircleAlert, CircleCheck, Film, History, Inbox, Info } from 'lucide-react'
import { useState, type CSSProperties, type ReactNode, type ThHTMLAttributes } from 'react'
import type { Archived } from '../api/types'
import { blobUrl, fmtNumber, ytThumb } from '../lib/format'
import { useAccounts } from '../state/queries'

export function AccountDot({ id }: { id: number }) {
  const { colorFor } = useAccounts()
  return <span className="dot" data-mark style={{ background: colorFor(id) }} aria-hidden="true" />
}

const FRAME_VARIANT = { frame1: '1', frame2: '2', frame3: '3' } as const

/** Archived image when present, otherwise YouTube's own image, otherwise a placeholder. */
export function Thumb({ videoId, archived, slot = 'main', size = 'mqdefault', className = '', alt = '' }: {
  slot?: 'main' | keyof typeof FRAME_VARIANT
  videoId: string; archived?: Archived; size?: 'mqdefault' | 'hqdefault' | 'maxresdefault'; className?: string; alt?: string
}) {
  const [failedSources, setFailedSources] = useState<string[]>([])
  const local = archived?.[slot]
  const remote = videoId ? ytThumb(videoId, slot === 'main' ? size : FRAME_VARIANT[slot]) : undefined
  const localSrc = local ? blobUrl(local) : undefined
  const src = [localSrc, remote].find((url) => url && !failedSources.includes(url))
  return (
    <div className={`thumb ${className}`}>
      {src ? <img key={src} src={src} alt={alt} loading="lazy" onError={() => setFailedSources((failed) => [...failed, src])} />
        : <div className="ph" role={alt ? 'img' : undefined} aria-label={alt ? `${alt} unavailable` : undefined}><Film aria-hidden="true" /></div>}
    </div>
  )
}

export function Avatar({ name, src, large = false }: { name: string | null; src?: string | null; large?: boolean }) {
  const [failed, setFailed] = useState(false)
  if (src && !failed) return <img className={`avatar${large ? ' lg' : ''}`} src={src} alt="" loading="lazy" onError={() => setFailed(true)} />
  return <span className={`avatar${large ? ' lg' : ''}`} aria-hidden="true">{(name || '?').trim().charAt(0).toUpperCase()}</span>
}

export function Empty({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="empty">
      {icon ?? <Inbox aria-hidden="true" />}
      <h3 className="empty-title">{title}</h3>
      {children}
    </div>
  )
}

const NOTICE_ICON = { info: Info, good: CircleCheck, warn: AlertTriangle, danger: CircleAlert } as const

/** A message that stays in the page, with an optional button after it. */
export function Notice({ kind = 'info', role = 'status', style, action, children }: {
  kind?: keyof typeof NOTICE_ICON; role?: 'status' | 'alert'; style?: CSSProperties; action?: ReactNode; children: ReactNode
}) {
  const Icon = NOTICE_ICON[kind]
  return <div className={`notice ${kind}`} role={role} style={style}><Icon aria-hidden="true" /><p>{children}</p>{action}</div>
}

export function ErrorBox({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : String(error)
  return <Notice kind="danger" role="alert"><strong>Something went wrong.</strong> {message}</Notice>
}

export function Skeleton({ height = 16, width = '100%' }: { height?: number; width?: number | string }) {
  return <div className="skeleton" style={{ height, width }} aria-hidden="true" />
}

/**
 * Placeholder for a line of text that is still loading: it sits in the text's own line box, so the
 * line keeps the height it will have once the text arrives.
 */
export function Ph({ width = '6em' }: { width?: number | string }) {
  return <span className="ph-text" style={{ width }} aria-hidden="true">&nbsp;</span>
}

export function LoadingRows({ rows = 8 }: { rows?: number }) {
  return (
    <div className="stack" style={{ padding: 'var(--ui-space-xl)' }} aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} height={28} />)}
    </div>
  )
}

/** A sortable column header. A new column sorts descending first (`firstDesc`), text ascending. */
export function SortHeader({ label, field, sort, desc, onSort, right = false, title, firstDesc = true, thProps, children }: {
  label: string; field: string; sort: string; desc: boolean; onSort: (field: string, desc: boolean) => void; right?: boolean; title?: string
  firstDesc?: boolean; thProps?: ThHTMLAttributes<HTMLTableCellElement>; children?: ReactNode
}) {
  const active = sort === field
  return (
    <th {...thProps} className={[right ? 'r' : '', thProps?.className ?? ''].join(' ').trim() || undefined}
      aria-sort={active ? (desc ? 'descending' : 'ascending') : 'none'} title={title}>
      <button onClick={() => onSort(field, active ? !desc : firstDesc)}>
        <span className="truncate">{label}</span>
        {active && (desc ? <ArrowDown aria-hidden="true" /> : <ArrowUp aria-hidden="true" />)}
      </button>
      {children}
    </th>
  )
}

export function YearBars({ perYear, years }: { perYear: Record<string, number>; years: string[] }) {
  const max = Math.max(1, ...years.map((y) => perYear[y] ?? 0))
  const label = years.filter((y) => perYear[y]).map((y) => `${y}: ${perYear[y]}`).join(', ')
  return (
    <span className="yearbars" role="img" aria-label={`Watches per year: ${label || 'none'}`} title={label}>
      {years.map((y) => {
        const n = perYear[y] ?? 0
        return <span key={y} className={n ? '' : 'zero'} style={{ height: n ? `${Math.max(12, (n / max) * 100)}%` : undefined }} />
      })}
    </span>
  )
}

export function AccountSplit({ perAccount }: { perAccount: Record<string, number> }) {
  const { colorFor, labelFor, positionOf } = useAccounts()
  const entries = Object.entries(perAccount).sort(([a], [b]) => positionOf(Number(a)) - positionOf(Number(b)))
  const total = entries.reduce((s, [, n]) => s + n, 0)
  const label = entries.map(([id, n]) => `${labelFor(Number(id))}: ${n}`).join(', ')
  return (
    <span className="acct-stack" role="img" aria-label={label} title={label}>
      {entries.map(([id, n]) => <span key={id} style={{ width: `${(n / total) * 100}%`, background: colorFor(Number(id)) }} />)}
    </span>
  )
}

/** A count with its per-account split beside it, right-aligned so the numbers line up. */
export function CountSplit({ n, perAccount, none = 'None' }: { n: number; perAccount?: Record<string, number>; none?: string }) {
  if (!n) return <span className="muted">{none}</span>
  return (
    <span className="count-split">
      {perAccount && Object.keys(perAccount).length > 0 && <AccountSplit perAccount={perAccount} />}
      <b>{fmtNumber(n)}</b>
    </span>
  )
}

export function Availability({ value }: { value: string }) {
  if (value === 'available' || value === 'unknown') return null
  const text: Record<string, string> = { private: 'Private', unavailable: 'Unavailable', restricted: 'Restricted' }
  return <span className={`badge ${value === 'private' ? 'warn' : 'danger'}`} title="Reported by YouTube when details were last fetched">{text[value] ?? value}</span>
}

export function Changed({ label = 'Changed' }: { label?: string }) {
  return <span className="changed" title="Earlier versions are kept; see the details page"><History aria-hidden="true" />{label}</span>
}
