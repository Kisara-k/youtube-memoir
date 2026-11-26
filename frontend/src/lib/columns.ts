import { createElement, useEffect, useRef, useState, type CSSProperties, type DragEvent, type KeyboardEvent, type PointerEvent, type ReactNode, type TableHTMLAttributes, type ThHTMLAttributes } from 'react'

const MIN_WIDTH = 56
const KEY_STEP = 16

function load<V>(key: string, fallback: V): V {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as V) : fallback
  } catch {
    return fallback
  }
}

function save(key: string, value: unknown, keep: boolean) {
  try {
    if (keep) localStorage.setItem(key, JSON.stringify(value))
    else localStorage.removeItem(key)
  } catch { /* storage unavailable: the layout lasts for this page only */ }
}

/**
 * User-arranged table columns, kept in this browser.
 * - Order (`memoir-columns-<table>`): drag a header onto another, or Alt+Left / Alt+Right on a
 *   focused header.
 * - Widths (`memoir-colwidths-<table>`): drag the right edge of a header, or Alt+Shift+Left /
 *   Alt+Shift+Right. Until a column is resized the table fills its card; the first resize fixes
 *   every column at its current width, so only the dragged edge moves (the table may then scroll
 *   sideways or end short of the card's edge).
 */
export function useColumnLayout<T extends string>(table: string, defaults: readonly T[]) {
  const orderKey = `memoir-columns-${table}`
  const widthKey = `memoir-colwidths-${table}`
  const [order, setOrder] = useState<T[]>(() => {
    const saved = load<string[]>(orderKey, [])
    const known = Array.isArray(saved) ? [...new Set(saved.filter((id): id is T => defaults.includes(id as T)))] : []
    return [...known, ...defaults.filter((id) => !known.includes(id))]
  })
  const [widths, setWidths] = useState<Partial<Record<T, number>> | null>(() => {
    const saved = load<Record<string, unknown> | null>(widthKey, null)
    if (!saved || typeof saved !== 'object') return null
    const out: Partial<Record<T, number>> = {}
    for (const id of defaults) {
      const w = saved[id]
      if (typeof w === 'number' && Number.isFinite(w)) out[id] = Math.max(MIN_WIDTH, Math.round(w))
    }
    return Object.keys(out).length ? out : null
  })
  const reordered = order.some((id, i) => id !== defaults[i])
  useEffect(() => save(orderKey, order, reordered), [orderKey, order, reordered])
  useEffect(() => save(widthKey, widths, widths !== null), [widthKey, widths])

  const [dragging, setDragging] = useState<T | null>(null)
  const [drop, setDrop] = useState<{ id: T; after: boolean } | null>(null)
  const [resizing, setResizing] = useState<T | null>(null)
  const resize = useRef<{ id: T; startX: number; startW: number } | null>(null)

  const move = (id: T, target: T, after: boolean) => {
    if (id === target) return
    setOrder((o) => {
      const rest = o.filter((x) => x !== id)
      const at = rest.indexOf(target) + (after ? 1 : 0)
      return [...rest.slice(0, at), id, ...rest.slice(at)]
    })
  }
  const side = (e: DragEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    return e.clientX > r.left + r.width / 2
  }

  /** Current widths, measuring the rendered headers the first time so nothing jumps. */
  const current = (row: Element | null): Partial<Record<T, number>> => {
    if (widths) return widths
    const out: Partial<Record<T, number>> = {}
    row?.querySelectorAll<HTMLElement>('th[data-col]').forEach((th) => {
      // Round up: a header sized to its text would otherwise lose a fraction and show an ellipsis.
      out[th.dataset.col as T] = Math.ceil(th.getBoundingClientRect().width)
    })
    return out
  }
  const setWidth = (base: Partial<Record<T, number>>, id: T, w: number) =>
    setWidths({ ...base, [id]: Math.max(MIN_WIDTH, Math.round(w)) })

  const headerProps = (id: T): ThHTMLAttributes<HTMLTableCellElement> & { 'data-col': string } => ({
    'data-col': id,
    draggable: resizing === null,
    'aria-keyshortcuts': 'Alt+ArrowLeft Alt+ArrowRight Alt+Shift+ArrowLeft Alt+Shift+ArrowRight',
    style: widths ? { width: widths[id] ?? 120 } : undefined,
    className: ['col-move', dragging === id ? 'dragging' : '', drop?.id === id ? (drop.after ? 'drop-after' : 'drop-before') : ''].join(' ').trim(),
    onDragStart: (e) => {
      if (resize.current) { e.preventDefault(); return }
      setDragging(id); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', id)
    },
    onDragOver: (e) => {
      if (!dragging || dragging === id) return
      e.preventDefault()
      const after = side(e)
      if (drop?.id !== id || drop.after !== after) setDrop({ id, after })
    },
    onDragLeave: () => setDrop((d) => (d?.id === id ? null : d)),
    onDrop: (e) => { e.preventDefault(); if (dragging) move(dragging, id, side(e)); setDrop(null); setDragging(null) },
    onDragEnd: () => { setDrop(null); setDragging(null) },
    onKeyDown: (e: KeyboardEvent<HTMLTableCellElement>) => {
      if (!e.altKey || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return
      e.preventDefault()
      if (e.shiftKey) {
        const base = current(e.currentTarget.parentElement)
        setWidth(base, id, (base[id] ?? 120) + (e.key === 'ArrowRight' ? KEY_STEP : -KEY_STEP))
        return
      }
      const i = order.indexOf(id)
      const j = e.key === 'ArrowLeft' ? i - 1 : i + 1
      if (j < 0 || j >= order.length) return
      move(id, order[j], e.key === 'ArrowRight')
      // Keep focus on the moved header's button once it re-renders in its new place.
      const control = e.currentTarget.querySelector('button') ?? e.currentTarget
      requestAnimationFrame(() => control.focus({ preventScroll: true }))
    },
  })

  /** The drag handle on a header's right edge. Pointer only; the keyboard uses Alt+Shift+arrows. */
  const resizer = (id: T): ReactNode => createElement('span', {
    className: ['col-resize', resizing === id ? 'active' : ''].join(' ').trim(),
    'aria-hidden': true,
    onPointerDown: (e: PointerEvent<HTMLSpanElement>) => {
      if (e.button !== 0) return
      e.preventDefault()
      e.stopPropagation()
      const th = e.currentTarget.parentElement
      const base = current(th?.parentElement ?? null)
      if (!widths) setWidths(base)
      resize.current = { id, startX: e.clientX, startW: base[id] ?? th?.getBoundingClientRect().width ?? 120 }
      e.currentTarget.setPointerCapture(e.pointerId)
      setResizing(id)
    },
    onPointerMove: (e: PointerEvent<HTMLSpanElement>) => {
      const r = resize.current
      if (!r) return
      const w = Math.max(MIN_WIDTH, Math.round(r.startW + e.clientX - r.startX))
      setWidths((ws) => (ws && ws[r.id] === w ? ws : { ...ws, [r.id]: w }))
    },
    onPointerUp: () => { resize.current = null; setResizing(null) },
    onPointerCancel: () => { resize.current = null; setResizing(null) },
    // A click on the handle must not reach the sort button underneath.
    onClick: (e: { stopPropagation: () => void }) => e.stopPropagation(),
  })

  const tableProps = (className: string): TableHTMLAttributes<HTMLTableElement> => {
    if (!widths) return { className }
    const total = order.reduce((sum, id) => sum + (widths[id] ?? 120), 0)
    const style: CSSProperties = { width: total }
    return { className: [className, 'sized', resizing ? 'resizing' : ''].join(' ').trim(), style }
  }

  return {
    order,
    headerProps,
    resizer,
    tableProps,
    customized: reordered || widths !== null,
    reset: () => { setOrder([...defaults]); setWidths(null) },
  }
}
